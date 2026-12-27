"""R2b original audit regressions: prepared before implementation."""
import json
from copy import deepcopy
from pathlib import Path
import unittest
from ds.assets import AssetError, apply_asset
from ds.compiler import compile_scene, validate_scene
from ds.create import create_portraits
from ds.core.domain_errors import OperationError
from ds.method_application import apply_method, compose_methods
from ds.methods import render_method
from ds.relocate import relocation_requirements, relocate_scene
from ds.wardrobe_items import WardrobeError, confirm_wardrobe, preview_wardrobe
from ds.workflow import variants, revise_scene, merge_scenes, WorkflowError

ROOT = Path(__file__).resolve().parents[1]

def example():
    return json.loads((ROOT/'examples/00-portrait-single.json').read_text())

class MutationContractTests(unittest.TestCase):
    def test_variant_ratio_change_requires_reframe_at_final_candidate(self):
        s = create_portraits('雨后街角，一个女生回头微笑')['options'][0]['scene']
        s['fields']['aspect_ratio']['status'] = 'variable'
        before = deepcopy(s)
        self.assertEqual(s['fields']['aspect_ratio']['value'], '9:16')
        for ratio in ('16:9', '4:5', '3:2', '1:1'):
            with self.subTest(ratio=ratio):
                report = variants(s, {'aspect_ratio':[ratio]}, count=1, seed=1,
                                  report=True, validator=lambda c:validate_scene(c,delivery=True))
                self.assertFalse(report['ok'])
                self.assertEqual(report['variants'], [])
                self.assertIn('atlas_reframe_required',{i['code'] for i in report['common_issues']})
                self.assertIn('reframe', str(report['suggestions']))
                self.assertEqual(s,before)

    def test_variant_explicit_new_layout_can_change_ratio_atomically(self):
        s=create_portraits('女生在雨后街角，4:5',count=1)['options'][0]['scene']
        new=create_portraits('女生在雨后街角，16:9',count=1)['options'][0]['scene']
        s['fields']['aspect_ratio']['status']='variable'
        s['fields']['layout']['status']='variable'
        before=deepcopy(s)
        report=variants(s,{'aspect_ratio':['16:9'],'layout':[new['fields']['layout']['value']]},
                        count=1,seed=1,report=True,validator=lambda c:validate_scene(c,delivery=True))
        self.assertTrue(report['ok'])
        self.assertNotEqual(report['variants'][0]['fields']['layout']['value'],before['fields']['layout']['value'])
        self.assertTrue(compile_scene(report['variants'][0],delivery=True)['ok'])
        unchanged=variants(s,{'aspect_ratio':['16:9'],'layout':[before['fields']['layout']['value']]},
                           count=1,seed=1,report=True,validator=lambda c:validate_scene(c,delivery=True))
        self.assertFalse(unchanged['ok'])
        self.assertIn('atlas_reframe_required',{i['code'] for i in unchanged['common_issues']})
        self.assertEqual(s,before)

    def test_revise_and_merge_same_layout_cannot_bypass_reframe(self):
        s=create_portraits('女生在雨后街角，4:5',count=1)['options'][0]['scene']
        before=deepcopy(s)
        changes={'aspect_ratio':'16:9','layout':deepcopy(s['fields']['layout']['value'])}
        with self.assertRaises(WorkflowError) as exc:
            revise_scene(s,changes)
        self.assertEqual(exc.exception.code,'atlas_reframe_required')
        overlay={'fields':{path:{'status':'specified','value':value} for path,value in changes.items()}}
        with self.assertRaises(WorkflowError) as exc:
            merge_scenes(s,overlay)
        self.assertEqual(exc.exception.code,'atlas_reframe_required')
        self.assertEqual(s,before)

    def test_ratio_change_needs_geometry_not_only_new_anchor_wording(self):
        s=create_portraits('女生在雨后街角，4:5',count=1)['options'][0]['scene']
        layout=deepcopy(s['fields']['layout']['value'])
        layout['anchors'][0]['label']='主体新标签'
        with self.assertRaises(WorkflowError) as exc:
            revise_scene(s,{'aspect_ratio':'16:9','layout':layout})
        self.assertEqual(exc.exception.code,'atlas_reframe_required')

    def test_asset_replacement_cannot_silently_change_old_scene_goal(self):
        s = example(); before = deepcopy(s)
        for asset in ('scene-coastal-steps','scene-street-crossing','scene-public-library'):
            with self.subTest(asset=asset):
                with self.assertRaises(AssetError) as err:
                    apply_asset(s,asset)
                self.assertEqual(err.exception.code,'goal_context_review_required')
                self.assertEqual(s,before)

    def test_method_replacement_cannot_silently_change_old_scene_goal(self):
        s = example(); before=deepcopy(s)
        for mid in ('atl-24-890dc49af7a2','atl-24-6d090877b7a4','atl-24-8b0a5978b656','ds-impact-one-anomaly'):
            with self.subTest(mid=mid):
                with self.assertRaises(OperationError) as err:
                    apply_method(s,render_method(mid),subject=None,append=False)
                self.assertEqual(err.exception.data['error']['code'],'goal_context_review_required')
                self.assertIn('revise',str(err.exception))
                self.assertEqual(s,before)

    def test_compose_cannot_bypass_scene_replacement(self):
        s = example(); before=deepcopy(s)
        with self.assertRaises(OperationError) as err:
            compose_methods(s,{'selections':[{'id':'atl-24-890dc49af7a2'}]},render_method)
        self.assertEqual(err.exception.data['error']['code'],'goal_context_review_required')
        self.assertEqual(s,before)

    def test_series_goal_decision_is_bound_to_the_actual_beat_purpose(self):
        from ds.series_planning import plan_series
        s=example();before=deepcopy(s)
        purpose='临海步道的石阶上人物静静阅读'
        result=plan_series(s,{'beats':[{'id':'coast','purpose':purpose,
                                      'assets':[{'id':'scene-coastal-steps'}]}]},delivery=True)
        self.assertEqual(result['scenes'][0]['goal'],purpose)
        self.assertEqual(s,before)

    def test_compatible_scene_append_retains_old_location_and_goal(self):
        s=create_portraits('女生在街角',count=1)['options'][0]['scene'];before=deepcopy(s)
        a=apply_method(s,render_method('atl-24-6d090877b7a4'),subject=None,append=True)
        self.assertIn(s['fields']['scene']['value'], a['fields']['scene']['value'])
        self.assertEqual(s['goal'],a['goal']); self.assertEqual(s,before)

    def test_append_cannot_introduce_unbound_scene_use(self):
        s=example();before=deepcopy(s)
        mid='atl-24-890dc49af7a2'
        with self.assertRaises(OperationError) as err:
            apply_method(s,render_method(mid),subject=None,append=True)
        self.assertEqual(err.exception.data['error']['code'],'goal_context_review_required')
        self.assertEqual(s,before)
        grounded=render_method(mid,{'area':'素净的窗边','object':'一本翻开的书','evidence':'刚翻动的书页'})
        a=apply_method(s,grounded,subject=None,append=True)
        self.assertIn(s['fields']['scene']['value'],a['fields']['scene']['value'])
        self.assertEqual(a['goal'],s['goal'])

    def test_method_recommendation_does_not_offer_unreviewed_location_replacement(self):
        from ds.adaptive_parameters import recommend_parameters
        from ds.adaptive_recommendations import recommend_scheme
        s=example();m='atl-24-890dc49af7a2';params=render_method(m)['parameters']
        for report in (recommend_parameters(m,params,scene=s),
                       recommend_scheme(s,{'selections':[{'id':m,'params':params}]})):
            self.assertNotEqual(report['status'],'ready')
            self.assertIsNone(report['recommended'])
            self.assertIn('goal_context_review_required',{row['code'] for row in report['reasons']})

    def test_unknown_scene_fill_keeps_authored_goal(self):
        s=example(); s['goal']='海边阅读的人物'; s['fields']['scene']={'status':'unknown','value':None}
        a=apply_asset(s,'scene-coastal-steps')
        self.assertEqual(a['goal'],s['goal'])
        self.assertTrue(compile_scene(a,delivery=True)['ok'])

    def test_prior_goal_revision_authorizes_only_matching_scene(self):
        s=example();s['goal']='在书房安静阅读。'
        s['fields']['scene']={'status':'specified','value':'在书房安静阅读'}
        revised=revise_scene(s,{'goal':'海边安静阅读。'})
        after=apply_asset(revised,'scene-coastal-steps')
        self.assertEqual(after['goal'],revised['goal'])
        with self.assertRaises(AssetError) as exc:
            apply_asset(revised,'scene-public-library')
        self.assertEqual(exc.exception.code,'goal_context_review_required')

    def test_quoted_old_location_does_not_authorize_wrong_explicit_new_location(self):
        s=example();s['goal']='在书房安静阅读。'
        s['fields']['scene']={'status':'specified','value':'在书房安静阅读'}
        revised=revise_scene(s,{'goal':'在海边看书，书上文字“在书房安静阅读”'})
        with self.assertRaises(AssetError) as exc:
            apply_asset(revised,'scene-public-library')
        self.assertEqual(exc.exception.code,'goal_context_review_required')
        after=apply_asset(revised,'scene-coastal-steps')
        self.assertEqual(after['goal'],revised['goal'])

    def test_multiple_authored_location_changes_do_not_reuse_first_original_goal(self):
        s=example();s['goal']='在书房安静阅读。'
        s['fields']['scene']={'status':'specified','value':'在书房安静阅读'}
        first=apply_asset(revise_scene(s,{'goal':'在海边阅读。'}),'scene-coastal-steps')
        second=revise_scene(first,{'goal':'在图书馆阅读。'})
        self.assertEqual(second['provenance']['original_goal'],s['goal'])
        after=apply_asset(second,'scene-public-library')
        self.assertEqual(after['goal'],second['goal'])
        with self.assertRaises(AssetError) as exc:
            apply_asset(second,'scene-street-crossing')
        self.assertEqual(exc.exception.code,'goal_context_review_required')

    def test_goal_change_without_matching_actor_field_cannot_compile(self):
        s=create_portraits('女生在海边，4:5',count=1)['options'][0]['scene']
        self.assertTrue(compile_scene(s,delivery=True)['ok'])
        s['goal']='35岁男士在海边，4:5'
        result=compile_scene(s,delivery=True)
        self.assertFalse(result['ok'])
        self.assertTrue(any(i['code']=='GOAL_LITERAL_CONFLICT' and i.get('related_path')=='subjects.a.appearance'
                            for i in result['issues']))

    def test_explicit_identity_synonyms_and_nonphysical_mentions_remain_valid(self):
        s=create_portraits('35岁男士在海边，4:5',count=1)['options'][0]['scene']
        for goal in ('35岁男性在海边，4:5', '35岁男士在海边，照片里的女性，4:5',
                     '35岁男士在海边，海报“20岁女性”，4:5'):
            with self.subTest(goal=goal):
                candidate=deepcopy(s);candidate['goal']=goal
                self.assertTrue(compile_scene(candidate,delivery=True)['ok'])
        aligned=revise_scene(s,{'goal':'35岁女性在海边，4:5',
                                'subjects.a.appearance':'35岁女性'})
        self.assertTrue(compile_scene(aligned,delivery=True)['ok'])

    def test_wardrobe_confirmation_cannot_remove_exact_goal_clothing(self):
        s=example();s['goal']='虚构成年访客身穿蓝灰色棉布衬衣'
        req={'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'cut':'鲜红色麻料上衣'}}],'summary_policy':{'clothing':'items'}}
        before=deepcopy(s)
        with self.assertRaises(WardrobeError) as exc:
            confirm_wardrobe(s,req,preview_wardrobe(s,req))
        self.assertEqual(exc.exception.code,'goal_context_review_required')
        self.assertEqual(s,before)

    def test_wardrobe_can_transfer_exact_goal_clothing_into_visible_item(self):
        s=example();s['goal']='虚构成年访客身穿蓝灰色棉布衬衣'
        req={'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'cut':'蓝灰色棉布衬衣'}}],'summary_policy':{'clothing':'items'}}
        after=confirm_wardrobe(s,req,preview_wardrobe(s,req))['scene']
        self.assertEqual(after['goal'],s['goal'])
        self.assertTrue(compile_scene(after,delivery=True)['ok'])

    def test_second_wardrobe_edit_cannot_bypass_transferred_goal_clothing(self):
        s=example();s['goal']='虚构成年访客身穿蓝灰色棉布衬衣'
        req={'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'cut':'蓝灰色棉布衬衣'}}],'summary_policy':{'clothing':'items'}}
        first=confirm_wardrobe(s,req,preview_wardrobe(s,req))['scene']
        before=deepcopy(first)
        changed={'subject':'a','items':[{'id':'shirt','kind':'garment','values':{'cut':'鲜红色麻料上衣'}}]}
        with self.assertRaises(WardrobeError) as exc:
            confirm_wardrobe(first,changed,preview_wardrobe(first,changed))
        self.assertEqual(exc.exception.code,'goal_context_review_required')
        self.assertEqual(first,before)

    def test_production_look_revision_cannot_bypass_transferred_goal_clothing(self):
        from ds.production import apply_production_patch
        s=example();s['goal']='虚构成年访客身穿蓝灰色棉布衬衣'
        req={'subject':'a','items':[{'id':'shirt','kind':'garment','region':'上身','values':{'cut':'蓝灰色棉布衬衣'}}],'summary_policy':{'clothing':'items'}}
        first=confirm_wardrobe(s,req,preview_wardrobe(s,req))['scene']
        before=deepcopy(first)
        new_look=deepcopy(first['production']['look'])
        new_look['subjects']['a']['garments'][0]['cut']='鲜红色麻料上衣'
        with self.assertRaises(WorkflowError) as exc:
            apply_production_patch(first,{'look':new_look})
        self.assertEqual(exc.exception.code,'goal_context_review_required')
        self.assertEqual(first,before)

    def test_relocated_refs_are_independent(self):
        s=example();s['refs']=[{'id':'person','role':'identity','subject':'a','path':'original.png'},{'id':'window','role':'scene'}]
        p={'goal':'新地点人物肖像','scene':'海边','decisions':{x['path']:'keep' for x in relocation_requirements(s)['required']}}
        p['decisions']['refs']='clear'
        before=deepcopy(s);a=relocate_scene(s,p)
        self.assertEqual(a['refs'][0], s['refs'][0])
        a['refs'][0]['path']='new.png'
        self.assertEqual(s,before)

if __name__=='__main__':
    unittest.main()
