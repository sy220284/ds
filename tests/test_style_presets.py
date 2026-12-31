"""Style preset resolver: actual CLI witnesses and domain policy through the shared advisor."""
from copy import deepcopy
import json
import tempfile
from pathlib import Path
import subprocess
import sys
import unittest

from ds.adaptive_parameters import recommend_parameters
from ds.methods import render_method
from ds.compiler import compile_scene
from ds.production import coordination_report
from test_art_routes import fixture, archive, text, ref, portrait_request, cup_request, wind

ROOT=Path(__file__).resolve().parents[1]
TONAL='ds-aesthetic-tonal-scale'
THIRDS='atl-04-cf9e3946d821'
FOCUS='atl-24-0ecf5009b206'
LAYERS='atl-08-b9848fbb764d'
APERTURE='atl-25-12643494021f'
BALANCE='atl-23-725c9f8d4f6d'
GRAIN='ds-aesthetic-grain-halation'


def call(*args,data=None):
    p=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],cwd=ROOT,
                     input=json.dumps(data,ensure_ascii=False) if data is not None else None,
                     capture_output=True,text=True)
    return p.returncode,json.loads(p.stdout)


class StyleDomainPolicyTests(unittest.TestCase):
    def test_intersection_and_preference_use_existing_solver(self):
        policy={'spread_cm':{'min':1,'max':2,'prefer':{'target':1.5}}, 'penumbra_cm':{'min':.2,'max':1.6}}
        report=recommend_parameters('atl-08-c4b660dbe054',{'contact_patch':'物件底边','key_side':'从画面左上照来'},domain_policy=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['recommended']['parameters']['spread_cm'],1.5)
        self.assertEqual(report['recommended']['sources']['spread_cm'],'style_preferred')
        self.assertEqual(report['parameters']['spread_cm']['range']['min'],1)
        self.assertEqual(report['parameters']['spread_cm']['range']['max'],2)
        self.assertLessEqual(report['recommended']['parameters']['penumbra_cm'],1.5)
        self.assertEqual(report['domain_policy'],policy)
        conflict=recommend_parameters('atl-08-c4b660dbe054',{'spread_cm':3},domain_policy=policy)
        self.assertEqual(conflict['status'],'disabled',conflict)
        self.assertEqual(conflict['selected']['spread_cm'],3)
        self.assertIn('STYLE_PARAMETER_CONFLICT',{r['code'] for r in conflict['reasons']})

    def test_fixed_enum_and_allowed_set_not_independent_hints(self):
        policy={'scale':{'allowed':['高中调','高长调'],'prefer':'高中调'},'shadow_detail':{'fixed':5}}
        report=recommend_parameters(TONAL,{'subject':'原有脸与书'},domain_policy=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['recommended']['parameters']['scale'],'高中调')
        self.assertEqual(report['recommended']['parameters']['shadow_detail'],5)
        self.assertEqual(report['recommended']['sources']['shadow_detail'],'preset_fixed')
        self.assertEqual(report['parameters']['scale']['available'],['高长调','高中调'])
        conflict=recommend_parameters(TONAL,{'scale':'低中调'},domain_policy=policy)
        self.assertEqual(conflict['status'],'disabled',conflict)
        self.assertIsNone(conflict['recommended'])

    def test_policy_and_atomic_context_guards_share_one_solver(self):
        from test_adaptive_goal_atomic import restoration
        from ds.adaptive_recommendations import recommend_scheme
        from ds.method_application import compose_methods
        source,replace,restore=restoration()
        choices={'selections':[replace,restore]}
        policy={replace['id']:{'gaze_room_pct':{'fixed':35}}}
        before=deepcopy(source)
        report=recommend_scheme(source,choices,domain_policies=policy)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['steps'][0]['report']['status'],'conditional')
        self.assertTrue(any(r.get('deferred_in_scheme') for r in report['steps'][0]['report']['reasons']))
        witness=report['recommended']['selection']
        self.assertEqual(witness['selections'][0]['params']['gaze_room_pct'],35)
        after=compose_methods(source,witness,render_method)
        self.assertTrue(compile_scene(after,delivery=True)['ok'])
        bad={replace['id']:{'subject_line':{'fixed':'左侧纵向三分线'}}}
        rejected=recommend_scheme(source,choices,domain_policies=bad)
        self.assertEqual(rejected['status'],'disabled',rejected)
        self.assertIn('STYLE_PARAMETER_CONFLICT',{r['code'] for r in rejected['reasons']})
        self.assertEqual(source,before)

    def test_style_catalog_and_cli_entry(self):
        from ds.directions import list_directions
        code,report=call("style-preset","list")
        self.assertEqual(code,0,report)
        self.assertEqual(report["presets"],list_directions(include_writes=True))
        code,one=call("style-preset","show","soft-side-light")
        self.assertEqual(code,0,one)
        self.assertEqual(one["id"],"soft-side-light")
        self.assertIn("fields",one)

def candid_case():
    scene=wind()
    req=portrait_request('左侧纵向三分线',text('远处低矮屋顶'),text('近侧眼与靠脸白衬衫边缘'),text('抓布边与挡脸的两手'),text('远处屋顶轮廓'))
    req['bindings']['action_context_confirmed']=True
    return scene,req
