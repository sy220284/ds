"""Camera-look references are authored grading intent, not camera calibration."""
from copy import deepcopy
from pathlib import Path
import json
import unittest

from test_goal_context_catalog import cli, field, with_file
from ds.adaptive_parameters import recommend_parameters
from ds.adaptive_recommendations import recommend_scheme
from ds.compiler import compile_scene
from ds.domain_errors import OperationError
from ds.method_application import apply_method, compose_methods
from ds.methods import load_methods, method_schema, render_method, MethodError

ROOT = Path(__file__).resolve().parents[1]
BASE = 'ds-camera-look-neutral-baseline'
CANON_PORTRAIT = 'ds-camera-look-canon-portrait'
CANON_NEUTRAL = 'ds-camera-look-canon-neutral'
NIKON_FLAT = 'ds-camera-look-nikon-flat'
NIKON_PORTRAIT = 'ds-camera-look-nikon-portrait'
PENTAX_BRIGHT = 'ds-camera-look-pentax-bright'
PENTAX_MUTED = 'ds-camera-look-pentax-muted'
PROFILES = {BASE, CANON_PORTRAIT, CANON_NEUTRAL, NIKON_FLAT, NIKON_PORTRAIT, PENTAX_BRIGHT, PENTAX_MUTED}
THIRDS = 'atl-04-cf9e3946d821'
TONE = 'ds-aesthetic-tonal-scale'
GRAIN = 'ds-aesthetic-grain-halation'


def example(name='00-portrait-single.json'):
    return json.loads((ROOT/'examples'/name).read_text())


def apply(scene, method, params=None, *, append=False):
    return apply_method(scene, render_method(method, params), subject=None, append=append, overrides=params)


class CameraLookTests(unittest.TestCase):
    def test_discovery_metadata_and_registered_ranges(self):
        self.assertEqual({x for x in load_methods() if x.startswith('ds-camera-look-')}, PROFILES)
        rc, rows = cli('method', 'list', '--query', '相机观感', data={})
        self.assertEqual(rc, 0, rows)
        self.assertEqual({r['id'] for r in rows}, PROFILES)
        for mid in PROFILES:
            spec = method_schema(mid)
            self.assertEqual(spec['target'], 'grading')
            self.assertFalse(spec.get('writes'))
            self.assertEqual(spec['camera_look']['scope'], 'visual_intent_only')
            if mid != BASE:
                self.assertTrue(spec['camera_look']['source_url'].startswith('https://'))
            self.assertEqual(spec['params']['contrast']['min'], -2)
            self.assertEqual(spec['params']['contrast']['max'], 2)
        self.assertEqual(render_method(BASE)['parameters'], {k:0 for k in ('contrast','midtone','saturation','highlight','shadow','sharpness')})
        for value in (3, -3, 1.1, True):
            with self.assertRaises(MethodError):
                render_method(PENTAX_BRIGHT, {'contrast':value})

    def test_portrait_owned_face_ready_replay_and_prompt_without_vendor_claims(self):
        source = example()
        params = {'actor_a':'a','skin_region':'face','skin_detail':-1,'highlight':2}
        before = deepcopy(source)
        old_prompt = compile_scene(source, delivery=True)
        self.assertTrue(old_prompt['ok'], old_prompt)
        self.assertNotIn('grading', source['fields'])
        report = recommend_parameters(CANON_PORTRAIT, params, scene=source)
        self.assertEqual(report['status'], 'ready', report)
        self.assertEqual(report['recommended']['preview']['changed_fields'], ['grading'])
        rc, cli_report = with_file(('recommend','-','--method',CANON_PORTRAIT), source, '--params', params)
        self.assertEqual(rc, 0, cli_report)
        # CLI adds a versioned replay envelope without changing the domain advisor.
        self.assertEqual({k: cli_report[k] for k in report}, report)
        self.assertEqual(cli_report['recommendation_report_version'], 1)
        self.assertEqual(cli_report['results'][0]['flow_replay']['selection']['selections'][0]['params'],
                         report['recommended']['parameters'])
        witness = report['recommended']['parameters']
        result = apply(source, CANON_PORTRAIT, witness)
        rc, actual = with_file(('method','apply','-',CANON_PORTRAIT), source, '--params', witness)
        self.assertEqual(rc, 0, actual)
        self.assertEqual(actual, result)
        self.assertEqual({k:v for k,v in result['fields'].items() if k != 'grading'}, before['fields'])
        self.assertEqual(result['goal'], before['goal'])
        marker = result['fields']['grading']['value']['camera_look']
        self.assertEqual(marker, {'method': CANON_PORTRAIT, 'parameters':witness})
        self.assertEqual(source, before)
        self.assertEqual(apply(result, CANON_PORTRAIT, witness), result)
        for mode in ('full','compact','legacy'):
            rc, compiled = cli('compile','-','--delivery','--require-coordination','--prompt-style',mode,data=result)
            self.assertEqual(rc,0,compiled)
            self.assertTrue(compiled['ok'])
            prompt=compiled['prompt']
            self.assertIn('高光',prompt)
            self.assertIn('肤质',prompt)
            self.assertIn('面部',prompt)
            self.assertNotIn('EOS 5D Mark II',prompt)
            self.assertNotIn('ds-camera-look-',prompt)
            self.assertNotIn('camera_look',prompt)
        self.assertNotEqual(compile_scene(apply(source,CANON_PORTRAIT,{**witness,'highlight':-2}),delivery=True)['prompt'],
                            compile_scene(result,delivery=True)['prompt'])

    def test_every_registered_profile_has_an_actual_cli_delivery_witness(self):
        for mid in sorted(PROFILES):
            with self.subTest(profile=mid):
                local = mid in {CANON_PORTRAIT, NIKON_PORTRAIT}
                source = example('00-portrait-single.json' if local else '03-product.json')
                params = {'actor_a':'a','skin_region':'face'} if local else {}
                rc, report = with_file(('recommend','-','--method',mid), source, '--params', params)
                self.assertEqual(rc,0,report)
                self.assertEqual(report['status'],'ready',report)
                witness = report['recommended']['parameters']
                rc, result = with_file(('method','apply','-',mid), source, '--params', witness)
                self.assertEqual(rc,0,result)
                self.assertEqual({k:v for k,v in result['fields'].items() if k!='grading'},source['fields'])
                rc, compiled = cli('compile','-','--delivery','--require-coordination','--prompt-style','compact',data=result)
                self.assertEqual(rc,0,compiled)
                self.assertTrue(compiled['ok'])
                self.assertNotIn('camera_look',compiled['prompt'])
                self.assertNotIn(mid,compiled['prompt'])

    def test_bright_is_grading_only_even_overcast_and_locked_color(self):
        source = example('02-scene.json')
        source['fields']['weather'] = field('阴天，无阳光投影')
        source['fields']['palette']['locked'] = True
        source['fields']['light']['locked'] = True
        source['fields']['grading'] = field({'grain':'仅保留既有细颗粒'})
        before = deepcopy(source)
        result = apply(source, PENTAX_BRIGHT)
        self.assertEqual(source,before)
        self.assertEqual({k:v for k,v in result['fields'].items() if k!='grading'}, {k:v for k,v in source['fields'].items() if k!='grading'})
        self.assertEqual(result['fields']['grading']['value']['grain'], '仅保留既有细颗粒')
        rc, compiled = cli('compile','-','--delivery','--require-coordination','--prompt-style','compact',data=result)
        self.assertEqual(rc,0,compiled)
        self.assertIn('阴天',compiled['prompt'])
        self.assertIn('既有细颗粒',compiled['prompt'])
        self.assertNotIn('蓝天',compiled['prompt'])
        self.assertNotIn('晴天',compiled['prompt'])
        self.assertNotIn('Pentax',compiled['prompt'])
        self.assertIn('固有色',compiled['prompt'])
        self.assertIn('已有光线',compiled['prompt'])

    def test_grading_conflict_and_reverse_protection(self):
        source=example()
        source['fields']['grading']=field('作者已有高反差黑场安排')
        before=deepcopy(source)
        r=recommend_parameters(CANON_NEUTRAL, {}, scene=source)
        self.assertEqual(r['status'],'conditional',r)
        self.assertIn('camera_look_grading_review_required',{x['code'] for x in r['reasons']})
        with self.assertRaises(OperationError):apply(source,CANON_NEUTRAL)
        self.assertEqual(source,before)
        source['fields'].pop('grading')
        result=apply(source,CANON_NEUTRAL)
        with self.assertRaises(OperationError):apply(result,TONE,append=True)
        with self.assertRaises(OperationError):apply(result,PENTAX_MUTED)
        grained=apply(result,GRAIN,append=True)
        self.assertEqual(grained['fields']['grading']['value']['camera_look'], result['fields']['grading']['value']['camera_look'])
        self.assertIn('grain',grained['fields']['grading']['value'])
        result['fields']['grading']['locked']=True
        r=recommend_parameters(CANON_NEUTRAL,{},scene=result)
        self.assertEqual(r['status'],'disabled',r)

    def test_independent_grain_asset_preserves_marker_and_cannot_replace_grain(self):
        from ds.assets import AssetError, apply_assets, normalize_asset_catalog
        source=apply(example(),NIKON_FLAT)
        catalog=normalize_asset_catalog({'schema_version':1,'assets':[
            {'id':'local.grain','name':'原有细颗粒','target':'grading','value':{'grain':'保留细颗粒'}},
            {'id':'local.other','name':'另一颗粒','target':'grading','value':{'grain':'粗颗粒'}},
            {'id':'local.grade','name':'另设反差','target':'grading','value':'强烈反差'}]})
        output=apply_assets(source,[{'id':'local.grain'}],catalog)
        self.assertEqual(output['fields']['grading']['value']['camera_look'],source['fields']['grading']['value']['camera_look'])
        self.assertEqual(output['fields']['grading']['value']['grain'],'保留细颗粒')
        for identity in ('local.other','local.grade'):
            with self.assertRaises(AssetError):apply_assets(output,[{'id':identity}],catalog)

    def test_typed_camera_look_not_a_prose_composition_layer(self):
        from ds.composition_plan import CompositionPlanError, plan_composition
        source=example()
        with self.assertRaises(CompositionPlanError) as ctx:
            plan_composition(source,{'layers':[{'id':'look','role':'look','method':PENTAX_BRIGHT}]})
        self.assertEqual(ctx.exception.code,'PLAN_TYPED_CONTROLS')
        planned=plan_composition(source,{'layers':[{'id':'look','role':'look','method':TONE,'params':{'subject':'已有阅读动作'}}]})['scene']
        self.assertEqual(recommend_parameters(PENTAX_BRIGHT,{},scene=planned)['status'],'conditional')
        with self.assertRaises(OperationError):apply(planned,PENTAX_BRIGHT)

    def test_no_implicit_portrait_skin_or_incompatible_medium(self):
        source=example()
        r=recommend_parameters(CANON_PORTRAIT,{},scene=source)
        self.assertNotEqual(r['status'],'ready',r)
        with self.assertRaises((OperationError, MethodError)):apply(source,CANON_PORTRAIT)
        r=recommend_parameters(CANON_PORTRAIT,{'actor_a':'a','skin_region':'face'},scene=example('03-product.json'))
        self.assertEqual(r['status'],'disabled',r)
        source['fields']['framing']=field({'subject_visibility': {'a':{'mode':'partial','parts':['hands']}}})
        r=recommend_parameters(CANON_PORTRAIT,{'actor_a':'a','skin_region':'face'},scene=source)
        self.assertNotEqual(r['status'],'ready',r)
        source=example()
        source['fields']['style']=field({'scope':'whole_frame','render_medium':'illustration'})
        r=recommend_parameters(NIKON_FLAT,{},scene=source)
        self.assertNotEqual(r['status'],'ready',r)
        source=example()
        source['fields']['palette']=field({'scope':'whole_frame','color_mode':'black_and_white'})
        r=recommend_parameters(PENTAX_BRIGHT,{},scene=source)
        self.assertNotEqual(r['status'],'ready',r)

    def test_canonical_compose_compatible_and_conflicting_grading(self):
        source=example()
        selected={'selections':[{'id':THIRDS,'params':{'subject_line':'右侧纵向三分线','minor_clue':'窗框'}},
                                {'id':NIKON_FLAT,'append':True}]}
        report=recommend_scheme(source,selected)
        self.assertEqual(report['status'],'ready',report)
        witness=report['recommended']['selection']
        result=compose_methods(source,witness,render_method)
        self.assertTrue(compile_scene(result,delivery=True)['ok'])
        self.assertEqual(with_file(('method','compose','-'),source,'--selections',witness),(0,result))
        conflict={'selections':[{'id':TONE,'params':{'subject':'已有阅读动作'}},{'id':NIKON_FLAT,'append':True}]}
        report=recommend_scheme(source,conflict)
        self.assertNotEqual(report['status'],'ready',report)
        self.assertIsNone(report['recommended'])

    def test_shared_style_engine_preserves_camera_marker_and_blocks_second_grade(self):
        from test_style_presets import flash_case, window_case, request_cli
        source, request = flash_case()
        source = apply(source, BASE)
        before = deepcopy(source)
        rc, report = request_cli(source, 'direct-flash-snapshot', request)
        self.assertEqual(rc, 0, report)
        self.assertEqual(report['status'], 'ready', report)
        witness = report['recommended']['selection']
        rc, result = with_file(('method', 'compose', '-'), source, '--selections', witness)
        self.assertEqual(rc, 0, result)
        self.assertEqual(result['fields']['grading']['value']['camera_look'],
                         source['fields']['grading']['value']['camera_look'])
        self.assertIn('grain', result['fields']['grading']['value'])
        self.assertEqual(source, before)
        rc, compiled = cli('compile','-','--delivery','--require-coordination',data=result)
        self.assertEqual(rc, 0, compiled)
        self.assertTrue(compiled['ok'])

        source, request = window_case()
        source = apply(source, BASE)
        before = deepcopy(source)
        rc, report = request_cli(source, 'window-intimate', request)
        self.assertEqual(rc,0,report)
        self.assertNotEqual(report['status'],'ready',report)
        self.assertIsNone(report['recommended'])
        self.assertIn('method_structured_controls',{r['code'] for r in report['reasons']})
        self.assertEqual(source,before)

    def test_marker_is_validated_without_source_metadata(self):
        source=example()
        result=apply(source,NIKON_FLAT)
        result['fields']['grading'].pop('source')
        self.assertTrue(compile_scene(result,delivery=True)['ok'])
        result['fields']['grading']['value']['camera_look']['parameters']['contrast']=10
        invalid=compile_scene(result,delivery=True)
        self.assertFalse(invalid['ok'])
        self.assertTrue(any(i['code'].startswith('CAMERA_LOOK_') for i in invalid['issues']))
