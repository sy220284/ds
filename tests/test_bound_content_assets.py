"""Minimal scene-bound typed atoms; no assumed identities or destructive fill."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.assets import AssetError, apply_assets, asset_coverage, asset_schema, load_asset_catalog, normalize_asset_catalog
from ds.compiler import compile_scene
from ds.production import coordination_report
from test_art_routes import archive, cli

GLASS='material-bound-clear-glass'
GLASS_TEXTURE='texture-bound-glass-edges'
GLAZE='material-bound-glazed-ceramic'
GLAZE_TEXTURE='texture-bound-glaze-detail'
GRADE='grading-neutral-material-fidelity'
IDS={GLASS,GLASS_TEXTURE,GLAZE,GLAZE_TEXTURE,GRADE}


def base():
    # Explicitly new/unfilled material and texture fields on an existing
    # fictional product scene; the archived source itself is never modified.
    scene=archive('R1')
    for key in ('material','texture','grading'):
        scene['fields'].pop(key,None)
    scene['production']={'blocking':{'actors':{},'objects':{'bottle':{'kind':'prop','label':'透明玻璃香水瓶'}}}}
    old=scene['fields']['framing']['value']
    scene['fields']['framing']['value']={'description':old,'visible':['object:bottle']}
    return scene


def selected(id):
    return {'id':id,**({'bindings':{'prop':'bottle'}} if id!=GRADE else {})}


class BoundContentAssetsTests(unittest.TestCase):
    def test_new_inventory_is_small_distinct_and_inspectable(self):
        catalog=load_asset_catalog();assets={a['id']:a for a in catalog['assets']}
        self.assertTrue(IDS<=assets.keys())
        self.assertEqual({a['target'] for a in [assets[id] for id in IDS]},{'material','texture','grading'})
        self.assertTrue(all(assets[id]['provenance']['kind']=='synthetic' for id in IDS))
        self.assertIn('empty_fields',asset_schema()['requirements'])
        for id in IDS:
            code,row=cli('assets','show',id)
            self.assertEqual(code,0,row)
            self.assertEqual(row['requirements']['empty_fields'],[row['target']])
        report=asset_coverage(catalog)
        rows={r['dimension']:r for r in report['dimensions']}
        self.assertEqual(rows['material']['primary_assets'],4)
        self.assertEqual(rows['texture']['primary_assets'],4)
        self.assertEqual(rows['grading']['primary_assets'],1)
        self.assertEqual(rows['product']['primary_assets'],0)
        self.assertEqual(rows['scene']['primary_assets'],11)
        self.assertTrue(rows['product']['capability_routes'])
        self.assertFalse(rows['product']['structured_capability'])
        self.assertEqual(report['catalog_methods'],365)

    def test_actual_cli_atomic_material_texture_grading_roundtrip(self):
        scene=base();before=deepcopy(scene)
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'selection.json';file.write_text(json.dumps({'selections':[selected(GLASS),selected(GLASS_TEXTURE),selected(GRADE)]}))
            code,result=cli('assets','compose','-','--selections',file,data=scene)
        self.assertEqual(code,0,result)
        self.assertEqual(result,apply_assets(scene,[selected(GLASS),selected(GLASS_TEXTURE),selected(GRADE)]))
        self.assertEqual(scene,before)
        changed={k for k in scene['fields'].keys()|result['fields'].keys() if scene['fields'].get(k)!=result['fields'].get(k)}
        self.assertEqual(changed,{'material','texture','grading'})
        self.assertEqual(result['production'],scene['production'])
        self.assertEqual(result['fields']['product'],scene['fields']['product'])
        surface=result['fields']['material']['value']['controls']['surfaces'][0]
        texture=result['fields']['texture']['value']['controls']['surfaces'][0]
        self.assertEqual(surface['id'],texture['surface_id'])
        self.assertEqual(surface['id'],'bottle')
        self.assertIn('透明玻璃香水瓶',surface['region'])
        self.assertTrue(all(k in result['fields']['grading']['value'] for k in ('tonal_scale','black_point','white_point','colour_treatment','grain')))
        self.assertTrue(compile_scene(result,delivery=True)['ok'])
        self.assertTrue(coordination_report(result)['ok'])

    def test_visible_binding_cannot_use_undeclared_or_hidden_object(self):
        scene=base()
        for bad in ('missing',):
            with self.assertRaises(AssetError) as cm:apply_assets(scene,[{'id':GLASS,'bindings':{'prop':bad}}])
            self.assertEqual(cm.exception.code,'asset_invalid_binding')
        hidden=deepcopy(scene)
        hidden['fields']['framing']['value']={'description':'产品近景','excluded':['object:bottle']}
        with self.assertRaises(AssetError) as cm:apply_assets(hidden,[selected(GLASS)])
        self.assertEqual(cm.exception.code,'asset_requirement')
        self.assertIn('required_visible',cm.exception.details)
        nested=deepcopy(scene)
        nested['fields']['framing']['value']={'description':'产品近景','visible':['object:bottle'],'controls':{'excluded':['object:bottle']}}
        with self.assertRaises(AssetError):apply_assets(nested,[selected(GLASS)])

    def test_kept_typed_object_anchor_can_confirm_visibility(self):
        scene=base()
        scene['fields']['framing']['value']={'description':'产品近景'}
        scene['fields']['layout']['value']['controls']={'bindings':{'bottle':'object:bottle'}}
        after=apply_assets(scene,[selected(GLASS),selected(GLASS_TEXTURE)])
        self.assertTrue(compile_scene(after,delivery=True)['ok'])
        self.assertEqual(after['fields']['material']['value']['controls']['surfaces'][0]['id'],'bottle')

    def test_fill_only_never_overwrites_plain_typed_or_locked_fields(self):
        for id,path in ((GLASS,'material'),(GLASS_TEXTURE,'texture'),(GRADE,'grading')):
            scene=base();scene['fields'][path]={'status':'specified','value':'作者已有规格'}
            before=deepcopy(scene)
            with self.assertRaises(AssetError) as cm:apply_assets(scene,[selected(id)])
            self.assertEqual(cm.exception.code,'asset_requirement')
            self.assertEqual(cm.exception.details.get('field'),path)
            self.assertEqual(scene,before)
            scene['fields'][path]['locked']=True
            with self.assertRaises(AssetError) as cm:apply_assets(scene,[selected(id)])
            self.assertEqual(cm.exception.code,'asset_locked_field')
        scene=base();scene['fields']['material']={'status':'specified','value':{'controls':{'surfaces':[{'id':'original','region':'玻璃瓶','material':'哑光陶瓷'}]}}}
        with self.assertRaises(AssetError):apply_assets(scene,[selected(GLASS)])

    def test_texture_requires_real_surface_and_cross_material_conflict(self):
        scene=base();before=deepcopy(scene)
        with self.assertRaises(AssetError) as cm:apply_assets(scene,[selected(GLASS_TEXTURE)])
        self.assertEqual(cm.exception.code,'asset_invalid_output')
        for pair in ((GLASS,GLAZE_TEXTURE),(GLAZE,GLASS_TEXTURE)):
            with self.assertRaises(AssetError) as cm:apply_assets(scene,[selected(x) for x in pair])
            self.assertEqual(cm.exception.code,'asset_conflict')
        self.assertEqual(scene,before)
        ceramic=deepcopy(scene)
        ceramic['fields']['product']['value']='单件已声明的虚构陶釉瓶'
        ceramic['production']['blocking']['objects']['bottle']['label']='陶釉瓶'
        after=apply_assets(ceramic,[selected(GLAZE),selected(GLAZE_TEXTURE)])
        self.assertTrue(compile_scene(after,delivery=True)['ok'])

    def test_empty_fields_original_gate_and_legacy_asset_behavior(self):
        record={'id':'synthetic.guard','name':'合成填空','target':'grading','value':'中性影调',
                'requirements':{'empty_fields':['grading']}}
        catalog=normalize_asset_catalog({'schema_version':1,'assets':[record]})
        scene=base();scene['fields']['grading']={'status':'unknown','value':None}
        self.assertEqual(apply_assets(scene,[{'id':'synthetic.guard'}],catalog)['fields']['grading']['value'],'中性影调')
        scene['fields']['grading']={'status':'specified','value':'既有影调'}
        with self.assertRaises(AssetError):apply_assets(scene,[{'id':'synthetic.guard'}],catalog)
        # Records without the optional gate retain their original explicit
        # replacement behavior; the C content is not a breaking global policy.
        record.pop('requirements')
        legacy=normalize_asset_catalog({'schema_version':1,'assets':[record]})
        self.assertEqual(apply_assets(scene,[{'id':'synthetic.guard'}],legacy)['fields']['grading']['value'],'中性影调')

    def test_texture_material_contract_uses_exact_bound_surface_without_source(self):
        def compose(scene, selections):
            with tempfile.TemporaryDirectory() as folder:
                file=Path(folder)/'selection.json'
                file.write_text(json.dumps({'selections':selections}),encoding='utf-8')
                return cli('assets','compose','-','--selections',file,data=scene)
        for material,matching,opposite,expected,other in (
            (GLASS,GLASS_TEXTURE,GLAZE_TEXTURE,'透明玻璃','有釉陶瓷'),
            (GLAZE,GLAZE_TEXTURE,GLASS_TEXTURE,'有釉陶瓷','透明玻璃'),
        ):
            with self.subTest(material=material):
                scene=base()
                if material==GLAZE:
                    scene['fields']['product']['value']='单件已声明陶釉瓶'
                    scene['production']['blocking']['objects']['bottle']['label']='陶釉瓶'
                scene=apply_assets(scene,[selected(material)])
                authored=scene['fields']['material'];authored.pop('source');authored['locked']=True
                authored['value']['controls']['surfaces'].append({'id':'other','region':'另一已有表面','material':other})
                before=deepcopy(scene)
                code,error=compose(scene,[selected(opposite)])
                self.assertEqual(code,2,error)
                self.assertEqual(error['error']['code'],'asset_requirement')
                self.assertEqual(error['error']['details']['surface_id'],'bottle')
                self.assertEqual(error['error']['details']['actual_material'],expected)
                self.assertEqual(error['error']['details']['expected_material'],other)
                self.assertEqual(scene,before)
                code,result=compose(scene,[selected(matching)])
                self.assertEqual(code,0,result)
                self.assertEqual(result['fields']['material'],authored)
                self.assertEqual(result['fields']['texture']['value']['controls']['surfaces'][0]['surface_id'],'bottle')
                self.assertTrue(compile_scene(result,delivery=True)['ok'])
                self.assertTrue(coordination_report(result)['ok'])
                self.assertEqual(scene,before)
                unknown=deepcopy(scene)
                unknown['fields']['material']['value']['controls']['surfaces'][0]['material']='作者未明确材质类别'
                code,error=compose(unknown,[selected(matching)])
                self.assertEqual(code,2,error)
                self.assertEqual(error['error']['code'],'asset_requirement')
                self.assertEqual(error['error']['details']['actual_material'],'作者未明确材质类别')

    def test_surface_material_requirement_is_inspectable_and_final_batch_order_independent(self):
        code,row=cli('assets','show',GLASS_TEXTURE)
        self.assertEqual(code,0,row)
        self.assertEqual(row['requirements']['surface_materials'],{'{prop}':'透明玻璃'})
        self.assertIn('surface_materials',asset_schema()['requirements'])
        scene=base()
        after=apply_assets(scene,[selected(GLASS_TEXTURE),selected(GLASS)])
        self.assertTrue(compile_scene(after,delivery=True)['ok'])
        self.assertTrue(coordination_report(after)['ok'])
        record={'id':'synthetic.surface','name':'精确表面先决条件','target':'grading','value':'中性',
                'requirements':{'surface_materials':{'{unknown}':'透明玻璃'}}}
        with self.assertRaises(AssetError) as cm:
            normalize_asset_catalog({'schema_version':1,'assets':[record]})
        self.assertEqual(cm.exception.code,'asset_invalid_catalog')
