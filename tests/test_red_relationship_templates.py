"""Concrete relation recipes use authored objects, never invent them or replace identity."""
from copy import deepcopy
import importlib.util
import unittest

from ds.compiler import validate_scene
from ds.scene_templates import _args
from ds.workflow import WorkflowError


IDS = ('palm-far-object-alignment', 'window-plane-separation', 'two-hand-prop-support', 'supported-reach-to-prop')


def specified(value):
    return {'status': 'specified', 'value': value}


def example():
    return {'schema_version': 1, 'goal': '画面关系试验', 'profile': 'portrait', 'fields': {
        'scene': specified('陌生场景'), 'aspect_ratio': specified('4:5'),
        'subjects.a.appearance': {**specified('既有成年访客'), 'locked': True},
        'subjects.a.gaze': specified('画外左侧'), 'subjects.a.clothing': specified('既有穿搭'),
        'style': specified('铅笔淡彩'), 'light': specified('既有侧光'),
    }, 'production': {'blocking': {'actors': {}, 'objects': {
        'target': {'kind': 'prop', 'label': '远处山峰'},
        'pane': {'kind': 'prop', 'label': '窗玻璃'},
        'prop': {'kind': 'prop', 'label': '柳篮'},
        'grip': {'kind': 'prop', 'label': '柳篮提梁', 'part_of':'object:prop'},
        'base': {'kind': 'prop', 'label': '柳篮底', 'part_of':'object:prop'},
        'support': {'kind': 'support', 'label': '石台'},
    }}}}


def params(identity):
    return {'actor': 'a', **({
        IDS[0]: {'target': 'target'},
        IDS[1]: {'pane': 'pane', 'target': 'target'},
        IDS[2]: {'prop': 'prop', 'grip_part': 'grip', 'bearing_part': 'base', 'support': 'support'},
        IDS[3]: {'target': 'target', 'support': 'support'},
    }[identity])}


def built(identity, overrides=None, scene=None):
    from ds.red_relationship_templates import RECIPES, BUILD, CHECK
    scene = scene or example()
    p = _args(RECIPES[identity]['parameters'], {**params(identity), **(overrides or {})})
    CHECK[identity](scene, p)
    objects = scene['production']['blocking']['objects']
    names = {key: objects[p[key]]['label'] for key, value in RECIPES[identity]['parameters'].items()
             if value['type'] == 'object_id'}
    payload = BUILD[identity](p, names, .8)
    result = deepcopy(scene)
    result['fields'].update({key: specified(value) for key, value in payload.items()})
    return result, payload, p


class RedRelationshipTemplatesTests(unittest.TestCase):
    def test_relationship_module_is_available(self):
        self.assertIsNotNone(importlib.util.find_spec('ds.red_relationship_templates'))

    def test_all_templates_are_partial_opt_in_single_person_with_qc(self):
        from ds.red_relationship_templates import RECIPES, BUILD, CHECK
        self.assertEqual(set(RECIPES), set(IDS))
        self.assertEqual(set(BUILD), set(IDS))
        self.assertEqual(set(CHECK), set(IDS))
        for row in RECIPES.values():
            self.assertEqual(row['actor_count'], 1)
            self.assertEqual(row['framing_policy'], 'partial')
            self.assertTrue(row['checks'])
            self.assertTrue(row['prefix'].startswith('tpl-'))

    def test_real_payloads_validate_and_preserve_unrelated_author_values(self):
        for identity in IDS:
            for side in ('left', 'right'):
                with self.subTest(identity=identity, side=side):
                    source = example()
                    old = deepcopy(source)
                    scene, payload, _ = built(identity, {'side': side}, source)
                    self.assertEqual(source, old)
                    self.assertEqual(scene['production'], old['production'])
                    self.assertEqual({k: scene['fields'][k] for k in old['fields']}, old['fields'])
                    self.assertEqual(set(payload), {'composition','framing','layout'})
                    report = validate_scene(scene)
                    self.assertTrue(report['ok'], report)

    def test_projected_palm_matches_far_base_but_never_has_physical_contact(self):
        for side in ('left', 'right'):
            for height in (.08, .22):
                with self.subTest(side=side,height=height):
                    _, payload, _ = built(IDS[0], {'side': side, 'target_height': height})
                    layout = payload['layout']; rows = {a['id']: a for a in layout['anchors']}
                    palm, target = rows['tpl-palm-hand'], rows['tpl-palm-target']
                    self.assertAlmostEqual(palm['box'][1], target['box'][1]+target['box'][3], places=6)
                    self.assertAlmostEqual(palm['box'][0]+palm['box'][2]/2, target['box'][0]+target['box'][2]/2, places=6)
                    self.assertEqual((palm['layer'], target['layer']), ('foreground','background'))
                    self.assertNotIn('touch', [r['kind'] for r in layout['relations']])
                    self.assertIn('屏幕', payload['composition']['description'])
                    self.assertIn('不是托住', payload['composition']['description'])

    def test_palm_rejects_hand_already_holding_anything(self):
        scene=example(); scene['production']['blocking']['actors']['a']={'hands':{'left':'object:prop'}}
        with self.assertRaisesRegex(WorkflowError, '手'):
            built(IDS[0], {'hand':'left'}, scene)
        built(IDS[0], {'hand':'right'}, scene)

    def test_window_sides_have_visible_pane_gap_and_no_touch_or_new_animal(self):
        for side in ('left', 'right'):
            _, payload, _=built(IDS[1], {'side':side,'clearance':.025})
            layout=payload['layout']; rows={a['id']:a for a in layout['anchors']}
            face,pane,target=(rows['tpl-pane-'+x] for x in ('face','boundary','target'))
            a,b=(face,target) if side=='left' else (target,face)
            self.assertLess(a['box'][0]+a['box'][2],pane['box'][0])
            self.assertGreater(b['box'][0],pane['box'][0]+pane['box'][2])
            self.assertAlmostEqual(face['box'][1]+face['box'][3]/2,target['box'][1]+target['box'][3]/2)
            self.assertNotIn('touch',[r['kind'] for r in layout['relations']])
            self.assertNotIn('猫',str(payload)); self.assertNotIn('subject:b',str(payload))
        source=example();source['production']['blocking']['objects']['target']['label']='室内已有狸花猫的鼻端'
        _,payload,_=built(IDS[1],scene=source)
        self.assertIn('狸花猫',str(payload))

    def test_window_rejects_pane_target_alias_and_touch_across_pane(self):
        for override in ({'target':'pane'},):
            with self.assertRaises(WorkflowError):built(IDS[1],override)
        source=example(); source['production']['blocking']['actors']['a']={'hands':{'right':'object:target'}}
        with self.assertRaises(WorkflowError):built(IDS[1],scene=source)

    def test_two_hands_bind_distinct_declared_parts_and_torso_support(self):
        for hand in ('left','right'):
            scene,payload,p=built(IDS[2],{'grip_hand':hand,'stance':'seated'})
            layout=payload['layout']; binding=layout['controls']['bindings']
            self.assertEqual(binding['tpl-hold-grip-part'],'object:grip')
            self.assertEqual(binding['tpl-hold-bearing-part'],'object:base')
            self.assertEqual(binding['tpl-hold-ground'],'object:support')
            self.assertIn('柳篮提梁',str(payload));self.assertIn('柳篮底',str(payload))
            self.assertEqual(len([r for r in layout['relations'] if r['kind']=='touch']),3)
            self.assertNotIn('object:prop.',str(payload))

    def test_two_hands_rejects_unknown_wrong_or_same_parts_and_conflicting_support(self):
        for override in ({'grip_part':'unknown'},{'grip_part':'prop'},{'bearing_part':'grip'},{'support':'target'}):
            with self.subTest(override=override):
                with self.assertRaises(WorkflowError):built(IDS[2],override)
        source=example();source['production']['blocking']['actors']['a']={'airborne':True}
        with self.assertRaises(WorkflowError):built(IDS[2],scene=source)
        source=example();source['production']['blocking']['actors']['a']={'hands':{'left':'object:target'}}
        with self.assertRaises(WorkflowError):built(IDS[2],{'grip_hand':'left'},source)

    def test_reach_and_contact_are_different_stages_not_synonyms(self):
        for stage in ('reach','contact'):
            _,payload,p=built(IDS[3],{'stage':stage,'hand':'right'})
            relations=payload['layout']['relations']
            hand_relation=next(r for r in relations if r['a']=='tpl-reach-hand' and r['b']=='tpl-reach-target')
            self.assertEqual(hand_relation['kind'], 'touch' if stage=='contact' else 'no_overlap')
        source=example();source['production']['blocking']['actors']['a']={'phase':'hold'}
        with self.assertRaises(WorkflowError):built(IDS[3],{'stage':'reach'},source)

    def test_excluded_required_hands_and_head_are_not_reintroduced(self):
        for identity,part in ((IDS[0],'left_hand'),(IDS[1],'head'),(IDS[2],'hands'),(IDS[3],'left_hand')):
            with self.subTest(identity=identity):
                source=example();source['fields']['framing']=specified({'excluded':[f'subjects.a.{part}']})
                with self.assertRaises(WorkflowError):built(identity,scene=source)

    def test_side_changes_holding_layout_without_swapping_anatomical_hands(self):
        _,left,_=built(IDS[2],{'side':'left','grip_hand':'right'})
        _,right,_=built(IDS[2],{'side':'right','grip_hand':'right'})
        l={a['id']:a for a in left['layout']['anchors']}
        r={a['id']:a for a in right['layout']['anchors']}
        self.assertNotEqual(l['tpl-hold-prop']['box'],r['tpl-hold-prop']['box'])
        for key in l:
            self.assertAlmostEqual(l[key]['box'][0],1-r[key]['box'][0]-r[key]['box'][2],places=6)
            self.assertEqual(l[key]['label'],r[key]['label'])

    def test_standing_support_recipe_rejects_half_body_framing(self):
        for identity in (IDS[2],IDS[3]):
            source=example();source['fields']['framing']=specified({'shot':'half body','excluded':[]})
            with self.assertRaises(WorkflowError):built(identity,scene=source)

    def test_existing_typed_action_stage_is_not_silently_overruled(self):
        for identity in (IDS[0],IDS[2],IDS[3]):
            source=example()
            source['fields']['subjects.a.action']=specified({'action_stage':{'action':'jar_open','phase':'twist','target':'object:prop'}})
            with self.subTest(identity=identity):
                with self.assertRaises(WorkflowError):built(identity,scene=source)

    def test_frame_local_scope_rejects_hidden_parts_and_accepts_seated_hands_torso(self):
        for identity in IDS:
            for scope in ({'mode':'offscreen'}, {'mode':'partial','parts':['hair']}):
                source=example();source['fields']['framing']=specified({'subject_visibility':{'a':scope}})
                with self.subTest(identity=identity,scope=scope):
                    with self.assertRaises(WorkflowError):built(identity,scene=source)
        source=example();source['fields']['framing']=specified({'subject_visibility':{'a':{'mode':'partial','parts':['hands','torso']}}})
        built(IDS[2],{'stance':'seated'},source)
        with self.assertRaises(WorkflowError):built(IDS[2],{'stance':'standing'},source)

    def test_explicit_scalar_half_body_cannot_hide_standing_support(self):
        source=example();source['fields']['framing']=specified('半身')
        with self.assertRaises(WorkflowError):built(IDS[2],scene=source)

    def test_parameters_reject_boolean_nan_unknown_and_out_of_range(self):
        from ds.red_relationship_templates import RECIPES
        for override in ({'target_height':True},{'target_height':float('nan')},{'target_height':.99},{'clothes':'red'}):
            with self.subTest(override=override):
                with self.assertRaises(WorkflowError):_args(RECIPES[IDS[0]]['parameters'],{**params(IDS[0]),**override})


if __name__=='__main__':unittest.main()
