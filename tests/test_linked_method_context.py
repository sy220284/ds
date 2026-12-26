"""Source-qualified linked recipe text must agree with canonical authored scalar facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.domain_errors import OperationError
from ds.assets import AssetError,apply_asset
from ds.method_application import apply_method,compose_methods
from ds.methods import render_method,load_methods
from ds.adaptive_recommendations import recommend_scheme
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]
APERTURE="atl-25-12643494021f"
STANDARD="atl-01-3ebfb6c88887"
TELE="atl-01-61d1e85d673f"
LAYERS="atl-08-b9848fbb764d"
RATIO="atl-14-f595550aeeda"
F8={"plane":"陶杯前缘","back":"杯把后缘","aperture":8}
L50={"focal_mm":50,"distance_m":2.0,"background_clue":"窗边浅木桌"}


def fixture(name):
    return json.loads((ROOT/'examples'/name).read_text())


def cli(*args,scene):
    return run(*args,'--json',data=json.dumps(scene,ensure_ascii=False))


def with_file(args,scene,flag,value):
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'request.json';p.write_text(json.dumps(value,ensure_ascii=False))
        return cli(*args,flag,p,scene=scene)


def prepare(scene,method,params,append=False):
    flags=('--append',) if append else ()
    code,result=with_file(('method','apply','-',method,*flags),scene,'--params',params)
    if code!=0: raise AssertionError(result)
    return result


def field(value,source=None):
    return {'status':'specified','value':value,**({'source':source} if source else {})}


def issue_rows(report):
    return report.get('issues',report.get('error',{}).get('details',{}).get('issues',[]))


class LinkedMethodContextTests(unittest.TestCase):
    def assert_rejected(self,code,result,primary,linked):
        self.assertEqual(code,2,result)
        rows=issue_rows(result)
        matches=[r for r in rows if r['code'] in {'METHOD_LINKED_VALUE_CONFLICT','METHOD_LINKED_RECIPE_REVIEW_REQUIRED'}
                 and r['path']==primary and r.get('related_path')==linked]
        self.assertTrue(matches,result)
        self.assertIn('revise',matches[0]['message'])
        return matches[0]

    def test_real_aperture_asset_does_not_leave_f8_in_f28_prompt(self):
        source=prepare(fixture('03-product.json'),APERTURE,F8)
        before=deepcopy(source)
        self.assertTrue(compile_scene(source,delivery=True)['ok'])
        code,r=cli('assets','apply','-','precision-aperture-f28',scene=source)
        row=self.assert_rejected(code,r,'focus','camera.aperture')
        self.assertEqual(row['recipe_value'],8)
        self.assertEqual(row['authored_value'],2.8)
        self.assertEqual(source,before)
        with self.assertRaises(AssetError):apply_asset(source,'precision-aperture-f28')
        # An already exported inconsistent SceneSpec is rejected directly.
        stale=deepcopy(source);stale['fields']['camera.aperture']=field(2.8,'asset:precision-aperture-f28')
        code,result=cli('compile','-',scene=stale)
        self.assert_rejected(code,result,'focus','camera.aperture')
        self.assertFalse(result['prompt'])

    def test_lens_actual_vs_equivalent_and_declared_sensor(self):
        s=fixture('00-portrait-single.json');s['fields']['camera.sensor']=field({'width_mm':36,'height_mm':24});s['fields']['camera.lens_mm']=field(50)
        s=prepare(s,STANDARD,L50)
        self.assertTrue(compile_scene(s,delivery=True)['ok'])
        code,r=cli('assets','apply','-','precision-lens-actual-85mm',scene=s)
        self.assertEqual(code,2,r)
        self.assertIn('OPTICS_EQUIVALENT_FOCAL_CONFLICT',{e['code'] for e in issue_rows(r)})
        self.assertEqual(s['fields']['camera.equivalent_focal_mm']['value'],50)
        self.assertEqual(s['fields']['camera.lens_mm']['value'],50)
        # A smaller explicitly declared effective imaging area can give the
        # same 50mm-equivalent perspective with a shorter *actual* focal.
        code,correct=with_file(('revise','-'),s,'--changes',{'camera.sensor':{'width_mm':17.3,'height_mm':13},'camera.lens_mm':25})
        self.assertEqual(code,0,correct)
        self.assertEqual(correct['fields']['camera.distance'],s['fields']['camera.distance'])
        self.assertTrue(compile_scene(correct,delivery=True)['ok'])
        self.assertEqual(correct['fields']['camera.lens_mm']['value'],25)

    def test_fixed_horizontal_ratio_and_explicit_atomic_edit(self):
        source=prepare(fixture('00-portrait-single.json'),RATIO,{})
        code,r=with_file(('revise','-'),source,'--changes',{'aspect_ratio':'4:5'})
        self.assert_rejected(code,r,'framing','aspect_ratio')
        code,same=with_file(('revise','-'),source,'--changes',{'aspect_ratio':'6:4'})
        self.assertEqual(code,0,same);self.assertTrue(compile_scene(same,delivery=True)['ok'])
        code,changed=with_file(('revise','-'),source,'--changes',{'aspect_ratio':'4:5','framing':'竖幅保留近侧眼、手与书页'})
        self.assertEqual(code,0,changed)
        self.assertTrue(compile_scene(changed,delivery=True)['ok'])
        self.assertNotIn('3:2 横框',changed['fields']['framing']['value'])

    def test_exact_append_custom_parameters_same_value_and_replacement(self):
        source=fixture('03-product.json');source['fields']['focus']=field('原有杯沿重要细节')
        source=prepare(source,APERTURE,{**F8,'aperture':8.5},True)
        self.assertTrue(compile_scene(source,delivery=True)['ok'])
        code,r=cli('assets','apply','-','precision-aperture-f28',scene=source)
        row=self.assert_rejected(code,r,'focus','camera.aperture')
        self.assertEqual(row['recipe_value'],8.5)
        # Explicit reapplication of the same linked recipe or simultaneous
        # author revision of both fields remains permitted.
        new=prepare(source,APERTURE,{**F8,'aperture':11})
        self.assertEqual(new['fields']['camera.aperture']['value'],11)
        self.assertIn('f/11',new['fields']['focus']['value'])
        self.assertTrue(compile_scene(new,delivery=True)['ok'])
        unchanged=prepare(source,APERTURE,F8)
        same=apply_asset(unchanged,'precision-aperture-f8')
        self.assertEqual(same['fields']['focus'],unchanged['fields']['focus'])
        self.assertTrue(compile_scene(same,delivery=True)['ok'])
        edited=with_file(('revise','-'),unchanged,'--changes',{'focus':'杯沿前缘最清楚，杯把后缘自然柔化','camera.aperture':2.8})
        self.assertEqual(edited[0],0,edited[1]);self.assertTrue(compile_scene(edited[1],delivery=True)['ok'])

    def test_unknown_sensor_no_conflation_and_no_free_prose_guess(self):
        s=prepare(fixture('00-portrait-single.json'),STANDARD,L50)
        self.assertTrue(compile_scene(s,delivery=True)['ok'])
        code,r=cli('assets','apply','-','precision-lens-actual-85mm',scene=s)
        self.assertEqual(code,0,r)
        self.assertEqual(r['fields']['camera.lens_mm']['value'],85)
        self.assertEqual(r['fields']['camera.equivalent_focal_mm']['value'],50)
        from ds.optics import camera_report
        self.assertEqual(camera_report(r['fields'])['equivalence_status'],'unverified_sensor')
        code,conflict=with_file(('revise','-'),r,'--changes',{'camera.equivalent_focal_mm':85})
        row=self.assert_rejected(code,conflict,'camera.distance','camera.equivalent_focal_mm')
        self.assertEqual(row['code'],'METHOD_LINKED_VALUE_CONFLICT')
        # No registered provenance: the tool must never turn arbitrary prose
        # containing a number into a validated method or guess a correction.
        p=fixture('03-product.json')
        p['fields']['focus']=field('客户提供的 f/8 参考与文字标识，不自动解析')
        p['fields']['camera.aperture']=field(2.8)
        self.assertTrue(compile_scene(p,delivery=True)['ok'])
        p['fields']['focus']['source']='method:'+APERTURE
        code,r=cli('compile','-',scene=p)
        row=self.assert_rejected(code,r,'focus','camera.aperture')
        self.assertEqual(row['code'],'METHOD_LINKED_RECIPE_REVIEW_REQUIRED')
        self.assertNotIn('recipe_value',row)

    def test_compound_repair_and_adaptive_witness_keep_final_boundary_atomic(self):
        scene=fixture('00-portrait-single.json')
        tele={'far_anchor':'原有窗外建筑边缘','overlap':'远景只叠在主体侧后方','focal_mm':180,'camera_distance_m':25}
        scene=prepare(scene,TELE,tele)
        prefix=render_method(STANDARD,L50)
        with self.assertRaises(OperationError):apply_method(scene,prefix,subject=None,append=False)
        layout={'near_anchor':'浅木桌边','middle_anchor':'原有人物','far_anchor':'窗外建筑','focus_layer':'中景主体','near_area_pct':12}
        choices={'selections':[{'id':STANDARD,'params':L50},{'id':LAYERS,'params':layout}]}
        before=deepcopy(scene)
        code,after=with_file(('method','compose','-'),scene,'--selections',choices)
        self.assertEqual(code,0,after);self.assertTrue(compile_scene(after,delivery=True)['ok'])
        self.assertEqual(after,compose_methods(scene,choices,render_method))
        report=recommend_scheme(scene,choices)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(compose_methods(scene,report['recommended']['selection'],render_method),after)
        self.assertEqual(scene,before)


    def test_all_registered_linked_recipe_writes_roundtrip_and_drift(self):
        from ds.linked_method_contract import linked_method_issues
        count=0
        for identity,record in load_methods().items():
            if not record.get("writes"):continue
            with self.subTest(method=identity):
                result=render_method(identity)
                primary=result["target"]
                fields={primary:field(result["instruction"],"method:"+identity)}
                fields.update({path:field(value,"method:"+identity) for path,value in result["writes"].items()})
                self.assertEqual(linked_method_issues(fields),[])
                for path,value in result["writes"].items():
                    stale=deepcopy(fields)
                    stale[path]=field("4:5" if value!="4:5" else "3:2") if path=="aspect_ratio" else field(value+1)
                    issues=linked_method_issues(stale)
                    self.assertTrue(any(r['path']==primary and r['related_path']==path and r.get('recipe_value')==value for r in issues),issues)
                count+=1
        self.assertGreaterEqual(count,15)

    def test_actual_focus_distance_and_protected_scalar(self):
        method="atl-26-b5f933f20b6c"
        scene=prepare(fixture('03-product.json'),method,{'distance_m':2.5,'anchor':'陶杯杯沿','secondary':'杯把后缘'})
        before=deepcopy(scene)
        code,result=with_file(('revise','-'),scene,'--changes',{'camera.focus_distance_m':3.2})
        row=self.assert_rejected(code,result,'focus','camera.focus_distance_m')
        self.assertEqual(row['recipe_value'],2.5)
        self.assertEqual(row['authored_value'],3.2)
        self.assertEqual(scene,before)
        scene=prepare(fixture('03-product.json'),APERTURE,F8)
        scene['fields']['camera.aperture']['locked']=True
        before=deepcopy(scene)
        code,result=cli('assets','apply','-','precision-aperture-f28',scene=scene)
        self.assertEqual(code,2,result)
        self.assertEqual(result['error']['code'],'asset_locked_field')
        self.assertEqual(scene,before)
