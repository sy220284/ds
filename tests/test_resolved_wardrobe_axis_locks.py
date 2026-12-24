"""Narrow wardrobe fields authoritatively protect equivalent item facts."""
from copy import deepcopy
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ds.production import apply_production_patch, production_series_audit
from ds.series import audit_series
from ds.workflow import WorkflowError, revise_scene
from ds.reference_edit import validate_reference_edits
from ds.identity_contract import audit_identity
from test_method_cli import run
from ds.wardrobe_items import plan_wardrobe, WardrobeError
from test_visual_lock_resolution import wardrobe, cli_series


def narrow(axis, *, alias=False, fixed=False):
    scene = wardrobe()
    scene['fields']['subjects.a.clothing'].pop('locked')
    scene['fields']['subjects.a.' + axis] = {'status':'specified','value':'纯棉' if axis=='garment_material' else '蓝灰色'}
    path = 'subjects.a.' + axis
    if alias:
        scene['fields'] = {p.replace('subjects.a.','character.'):v for p,v in scene['fields'].items()}
        scene['production']['look']['subjects']['main'] = scene['production']['look']['subjects'].pop('a')
        path = 'character.' + axis
    if fixed:
        scene['coherence'] = {'fixed': {path:scene['fields'][path]['value']}}
    else:
        scene['fields'][path]['locked'] = True
    actor = 'main' if alias else 'a'
    scene['production']['look']['subjects'][actor]['garments'][0]['fiber'] = '纯棉'
    return scene,actor,path


class ResolvedNarrowWardrobeTests(unittest.TestCase):
    def test_palette_lock_protects_referenced_swatch_with_no_clothing_lock(self):
        for alias in (False,True):
            for fixed in (False, True):
                with self.subTest(alias=alias,fixed=fixed):
                    base,actor,path = narrow('garment_palette',alias=alias,fixed=fixed)
                    look = deepcopy(base['production']['look']); look['palette']['shirt-blue']['color']='鲜红色'
                    with self.assertRaises(WorkflowError):
                        apply_production_patch(base, {'look':look})
                    after=deepcopy(base); after['production']['look']=look
                    self.assertFalse(production_series_audit([after],base)['ok'])
                    self.assertFalse(audit_series([after],base)['ok'])
                    code,result=cli_series(base,{'production':{'look':look}},
                        {'must_lock':[],'allow':['production.look.palette.shirt-blue.color']})
                    self.assertEqual(code,2,result)
                    self.assertEqual(result['error']['code'],'variation_lock_conflict')

    def test_material_lock_protects_fiber_and_leaves_color_cut_unlocked(self):
        base,actor,path = narrow('garment_material')
        look=deepcopy(base['production']['look']); look['subjects'][actor]['garments'][0]['fiber']='全涤纶'
        with self.assertRaises(WorkflowError):apply_production_patch(base,{'look':look})
        after=deepcopy(base);after['production']['look']=look
        self.assertFalse(production_series_audit([after],base)['ok'])
        self.assertFalse(audit_series([after],base)['ok'])
        code,result=cli_series(base,{'production':{'look':look}})
        self.assertEqual(code,2,result)
        look=deepcopy(base['production']['look']);look['palette']['shirt-blue']['color']='鲜红色'
        look['subjects'][actor]['garments'][0]['cut']='修身'
        self.assertEqual(apply_production_patch(base,{'look':look})['production']['look'],look)
        self.assertTrue(production_series_audit([apply_production_patch(base,{'look':look})],base)['ok'])

    def test_same_narrow_material_lock_applies_to_item_planner_fiber(self):
        base,actor,path = narrow('garment_material')
        with self.assertRaises(WardrobeError) as err:
            plan_wardrobe(base,{'subject':actor,'items':[{'id':'shirt','kind':'garment','values':{'fiber':'全涤纶'}}]},
                        replace=['production.look.subjects.a.garments.shirt.fiber'])
        self.assertEqual(err.exception.code,'wardrobe_locked')

    def test_explicit_unlock_remains_a_one_edit_field_permission(self):
        base,actor,path = narrow('garment_material')
        after = revise_scene(base,{path:'全涤纶'},unlock=[path])
        self.assertTrue(after['fields'][path]['locked'])
        self.assertEqual(after['fields'][path]['value'],'全涤纶')
        self.assertEqual(base['fields'][path]['value'],'纯棉')


class NarrowReferenceAndUnlockTests(unittest.TestCase):
    def test_clothing_crop_and_region_respect_independent_material_lock(self):
        base,actor,path = narrow('garment_material')
        base['refs']=[{'id':'shirt','role':'clothing','subject':actor}]
        binding={'ref_id':'shirt','parts':['clothing'],'regions':{'clothing':[.1,.1,.3,.3]}}
        base['production']['reference_bindings']=[binding]
        after=deepcopy(base)
        after['production']['reference_bindings'][0]['regions']['clothing']=[.5,.5,.3,.3]
        self.assertIn('IDENTITY_REFERENCE_DRIFT',{i['code'] for i in audit_identity(base,[after])})
        after['production']['reference_edits']=[{'ref_id':'shirt','target':'region:clothing','policy':'change','evidence':'observed'}]
        self.assertIn('REFERENCE_EDIT_LOCK_CONFLICT',{i['code'] for i in validate_reference_edits(after)})

    def revision(self, base, path, look, value):
        with TemporaryDirectory() as folder:
            changes=Path(folder)/'changes.json'; patch=Path(folder)/'patch.json'
            changes.write_text(json.dumps({path:value}),encoding='utf-8')
            patch.write_text(json.dumps({'look':look}),encoding='utf-8')
            return run('revise','-','--changes',str(changes),'--unlock',path,'--production',str(patch),'--json',data=json.dumps(base))

    def test_explicit_unlock_allows_corresponding_typed_update_in_same_revision_only(self):
        base=wardrobe();path='subjects.a.clothing'
        look=deepcopy(base['production']['look']);look['palette']['shirt-blue']['color']='鲜红色'
        code, result = self.revision(base,path,look,'鲜红棉布衬衣')
        self.assertEqual(code,0,result)
        self.assertTrue(result['fields'][path]['locked'])
        self.assertEqual(result['production']['look'],look)
        look=deepcopy(look);look['palette']['shirt-blue']['color']='绿色'
        with self.assertRaises(WorkflowError): apply_production_patch(result,{'look':look})

    def test_unlock_does_not_remove_an_independent_shared_palette_owner(self):
        base=wardrobe();path='subjects.a.clothing'
        for key,value in list(base['fields'].items()):
            if key.startswith('subjects.a.'):
                base['fields'][key.replace('subjects.a.','subjects.b.')]=deepcopy(value)
        base['production']['look']['subjects']['b']=deepcopy(base['production']['look']['subjects']['a'])
        look=deepcopy(base['production']['look']);look['palette']['shirt-blue']['color']='鲜红色'
        code,result=self.revision(base,path,look,'鲜红棉布衬衣')
        self.assertEqual(code,2,result)
        self.assertEqual(result['error']['code'],'locked_production_look')
