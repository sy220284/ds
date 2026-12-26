"""Physiological cues are explicit, grouped visual controls, never symptoms."""
from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog,list_assets,show_asset
from ds.inspection_views import asset_list_view
from ds.intent_search import discover_choices
from ds.intent_planner import _choices
from ds.physiology import format_physiology
from test_physiology_states import base, field


class PhysiologyFamilies(unittest.TestCase):
    def test_ordinary_create_never_adds_a_physiological_detail(self):
        from ds.create import create_portraits
        for text in ('成年女性在窗边，面部特写，竖幅4:5','成年女性在窗边，面部特写，竖幅4:5，神情：紧张'):
            s=create_portraits(text,count=1)['options'][0]['scene']
            self.assertNotIn('subjects.a.physiology',s['fields'])
    def test_archive_ids_retire_real_overlap_without_losing_channel(self):
        from ds.physiology_families import PHYSIOLOGY_RETIREMENTS,PHYSIOLOGY_DISPOSITIONS
        rows=list_assets(load_asset_catalog(),dimension='physiology')
        ids={x['id'] for x in rows}
        self.assertEqual(len(rows),44)
        self.assertFalse(ids&set(PHYSIOLOGY_RETIREMENTS))
        self.assertEqual(ids,set(PHYSIOLOGY_DISPOSITIONS))
        self.assertEqual(len({x['physiology_review']['family'] for x in rows}),11)
        for old,(new,reason) in PHYSIOLOGY_RETIREMENTS.items():self.assertIn(new,ids)
        for a in load_asset_catalog()['presets']:
            self.assertFalse(set(PHYSIOLOGY_RETIREMENTS)&{x['id'] for x in a['selections']},a['id'])

    def test_browse_summary_groups_regions_and_strength_without_inference(self):
        catalog=load_asset_catalog();rows=list_assets(catalog,dimension='physiology')
        summary=asset_list_view(catalog,rows,{'dimension':'physiology'})
        self.assertEqual(len(summary['physiology_families']),11)
        self.assertEqual(sum(len(x['variants']) for x in summary['physiology_families']),44)
        choice=show_asset(catalog,'phys-pupil-wide')
        self.assertEqual(choice['physiology_review']['family'],'pupil')
        self.assertTrue(choice['physiology_review']['opt_in_only'])
        self.assertIn('strength',choice['physiology_review']['editable_parameters'])
        modified=deepcopy(catalog)
        next(a for a in modified['assets'] if a['id']=='phys-pupil-wide')['value']['channels']['pupil']['cue']='自定义'
        self.assertNotIn('physiology_review',show_asset(modified,'phys-pupil-wide'))

    def test_cli_browse_groups_and_context_search(self):
        from test_method_cli import run
        rc,report=run('assets','list','--dimension','生理状态','--summary','--json')
        self.assertEqual(rc,0,report)
        self.assertEqual(report['total'],44)
        self.assertEqual(len(report['physiology_families']),11)
        rc,found=run('discover','冷风','--kind','asset','--json')
        self.assertEqual(rc,0,found)
        self.assertFalse(any(row['id'].startswith(('phys-','preset-phys-')) for row in found['results']))
        rc,found=run('discover','内眼角极少短浅红络','--kind','asset','--json')
        self.assertEqual(rc,0,found)
        self.assertIn('phys-redness-inner-corner',{r['id'] for r in found['results']})
    def test_context_search_does_not_recommend_symptoms(self):
        for query in ('逆光','冷风','疲劳','运动后','紧张','刚醒','疲倦'):
            with self.subTest(query=query):
                results=discover_choices(query,kind='asset',limit=50)['results']
                self.assertFalse(any(x['id'].startswith(('phys-','preset-phys-')) for x in results))
        for query,identity in (('内眼角红血丝','phys-redness-inner-corner'),('双瞳略宽','phys-pupil-wide'),('指尖微颤','phys-tremor-fingertip-edge')):
            ids={x['id'] for x in discover_choices(query,kind='asset',dimension='physiology',limit=50)['results']}
            self.assertIn(identity,ids)

    def test_readonly_candidates_require_specific_cue_and_known_visible_parts(self):
        scene=base();snapshot=deepcopy(scene)
        def selected(clause):return [r for r in _choices([clause],scene,1) if r['id'].startswith(('phys-','preset-phys-'))]
        self.assertEqual(selected('内眼角红血丝'),[])
        scene['fields']['framing']=field({'shot':'局部近景','visible':['a.left_eye']})
        self.assertEqual([r['id'] for r in selected('内眼角红血丝')],['phys-redness-inner-corner'])
        self.assertEqual(selected('双瞳略宽'),[]) # both eyes needed
        self.assertEqual(selected('汗珠'),[])     # region not given
        self.assertEqual(selected('刚醒'),[])
        self.assertEqual(selected('背景照片上的内眼角红血丝'),[])
        scene['fields']['framing']=field({'shot':'局部近景','visible':['a.left_eye','a.right_eye']})
        self.assertEqual([r['id'] for r in selected('双瞳略宽')],['phys-pupil-wide'])
        scene['fields']['subjects.a.eyelids']=field({'state':'closed'})
        self.assertEqual(selected('双瞳略宽'),[])
        self.assertNotIn('subjects.a.physiology',scene['fields'])
        self.assertNotIn('subjects.a.physiology',snapshot['fields'])

    def test_declared_back_view_never_recommends_eye_microdetails(self):
        s=base()
        s['fields']['framing']=field({'shot':'头部近景','subject_visibility':{'a':{'mode':'partial','parts':['head']}}})
        s['fields']['camera.angle']=field('从主体背后观察，正面五官不入画。')
        self.assertNotIn('phys-pupil-wide',{r['id'] for r in _choices(['双瞳略宽'],s,1)})
    def test_compatible_parameter_edit_retains_fact_and_body_witness(self):
        from ds.compiler import compile_scene
        from ds.physiology import physiology_value_problem
        from test_r10_physiology_scope import portrait
        s=portrait('，不要红血丝')
        v=deepcopy(show_asset(load_asset_catalog(),'phys-redness-inner-corner')['value'])
        v['channels']['eye_redness']['strength']='moderate'
        v['channels']['eye_redness']['region']='人物左眼内眼角的眼白边缘'
        v['channels']['eye_redness']['parts']=[['left_eye']]
        self.assertIsNone(physiology_value_problem(v))
        s['fields']['subjects.a.physiology']=field(v)
        self.assertFalse(compile_scene(s,delivery=True)['ok'])
        v['channels']['eye_redness']['parts']=[['left_hand']]
        self.assertIsNotNone(physiology_value_problem(v))
        v['channels']['eye_redness'].pop('parts')
        self.assertIsNotNone(physiology_value_problem(v))
    def test_explicit_negative_or_lock_never_becomes_candidate(self):
        scene=base()
        scene['fields']['framing']=field({'shot':'局部近景','visible':['a.left_eye','a.right_eye']})
        scene['goal']='女生，禁止红血丝'
        self.assertNotIn('phys-redness-inner-corner',{r['id'] for r in _choices(['内眼角红血丝'],scene,1)})
        scene['goal']='女生，面部自然'
        scene['fields']['subjects.a.physiology']={'status':'not_applicable','value':None}
        self.assertNotIn('phys-redness-inner-corner',{r['id'] for r in _choices(['内眼角红血丝'],scene,1)})
    def test_no_touch_no_contact_tremor_candidate(self):
        scene=base();scene['fields']['framing']=field({'shot':'局部近景','visible':['a.left_hand']})
        ids={r['id'] for r in _choices(['指腹接触边缘微颤'],scene,1)}
        self.assertNotIn('phys-tremor-adrenaline-finger',ids)
        from test_contact_interoperability import fixture
        scene=fixture()
        self.assertIn('phys-tremor-adrenaline-finger',{r['id'] for r in _choices(['指腹接触边缘微颤'],scene,1)})

    def test_canonical_cues_keep_regions_and_static_wording(self):
        scene=base()
        v=apply_asset(scene,'phys-tremor-fingertip-edge',subject='a')['fields']['subjects.a.physiology']['value']
        prompt=format_physiology(v)
        self.assertIn('指尖',prompt)
        self.assertNotRegex(prompt,r'冷风|释然|颤动速度|频率')
        pupil=apply_asset(scene,'phys-pupil-wide',subject='a')['fields']['subjects.a.physiology']['value']
        self.assertNotRegex(format_physiology(pupil),r'逆光|弱光')
        with self.assertRaises(AssetError):
            apply_asset(scene,'phys-pupil-backlight-shade',subject='a')

class BacklightDiscoveryTests(unittest.TestCase):
    def test_backlight_retrieves_actual_light_not_retired_pupil(self):
        from ds.assets import load_asset_catalog,list_assets
        rows=list_assets(load_asset_catalog(),query='背光')
        self.assertTrue(rows)
        self.assertIn('light-side-back-strand',{r['id'] for r in rows})
        self.assertTrue(all(r['target']=='light' for r in rows))
        self.assertNotIn('phys-pupil-wide',{r['id'] for r in rows})
        rows=list_assets(load_asset_catalog(),query='不要背光')
        self.assertFalse(any(r['id']=='light-side-back-strand' for r in rows))
