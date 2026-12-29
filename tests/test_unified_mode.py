"""New user mode is canonical; historical source and all dimensions still count."""
import json
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ds.compiler import validate_scene
from ds.dimensions import ASSET_DIMENSIONS

ROOT = Path(__file__).resolve().parents[1]
TEXT = '一位成年女生在海边回眸，右三分构图，左侧留白，全身，竖幅3:4，自然摄影'

def cli(*args, data=None):
    p = subprocess.run([sys.executable, '-m', 'ds', *args, '--json'], cwd=ROOT,
                       input=json.dumps(data, ensure_ascii=False) if data is not None else None,
                       capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


class UnifiedModeTests(unittest.TestCase):
    def test_new_cli_help_exposes_only_one_creation_mode(self):
        for module, args, deprecated in (
            ("ds", ("compile",), "--prompt-style"),
            ("ds", ("series-plan",), "--prompt-style"),
            ("ds", ("plan",), "--detail-level"),
            ("ds.compare", ("create",), "--prompt-style"),
        ):
            with self.subTest(module=module, args=args):
                result = subprocess.run([sys.executable, "-m", module, *args, "--help"],
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(deprecated, result.stdout)
                self.assertIn("统一", result.stdout)

    def test_new_plan_aliases_identical_and_all_axes_accounted(self):
        plans = []
        for flags in ((), ('--detail-level', 'core'), ('--detail-level', 'professional')):
            rc, p = cli('plan', '--text', TEXT, *flags)
            self.assertEqual(rc, 0, p)
            plans.append(p)
        self.assertEqual(plans[0], plans[1])
        self.assertEqual(plans[0], plans[2])
        p = plans[0]
        self.assertEqual(p['constraints']['detail_level'], 'unified')
        self.assertEqual(p['plan_version'], 2)
        c = p['candidates'][0]
        self.assertTrue(c['ready'], c['next'])
        axes = c['validation']['dimension_coverage']
        self.assertEqual(axes['evaluated'], 91)
        self.assertEqual({r['dimension'] for r in axes['dimensions']}, set(ASSET_DIMENSIONS))
        self.assertEqual(sum(axes['counts'].values()), 91)
        self.assertNotIn('subjects.a.clothing', c['scene']['fields'])
        rc,scene=cli('apply-plan','-','--candidate','literal',data=p)
        self.assertEqual(rc,0,scene)
        self.assertEqual(scene,c['scene'])

    def test_draft_and_mature_and_quick_create(self):
        brief = {'goal': '街角人像', 'profile': 'portrait', 'detail_level': 'professional'}
        rc, out = cli('draft', '-', data=brief)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out['scene']['detail_level'], 'unified')
        self.assertEqual(out['dimension_coverage']['evaluated'], 91)
        rc,p = cli('plan','--mature','--text',TEXT)
        self.assertEqual(rc,0,p)
        self.assertEqual(p['constraints']['detail_level'],'unified')
        with tempfile.TemporaryDirectory() as d:
            saved = str(Path(d)/'create.json')
            rc,p = cli('create','女生在雨后街角回头微笑','--out',saved,'--verbose')
            self.assertEqual(rc,0,p)
            self.assertEqual(p['options'][0]['scene']['detail_level'],'unified')
            self.assertEqual(p['options'][0]['dimension_coverage']['evaluated'],91)
            rc,scene=cli('choose',saved,'--number','1')
            self.assertEqual(rc,0,scene)
            self.assertEqual(scene,p['options'][0]['scene'])

    def test_existing_professional_contract_not_downgraded(self):
        old = {'schema_version':1,'profile':'portrait','goal':'街角人像','detail_level':'professional',
               'fields':{'scene':{'status':'specified','value':'街角','locked':True},
                         'subjects.a.appearance':{'status':'specified','value':'20岁女性'}}}
        oldr=validate_scene(old, strict=True)
        self.assertIn('subjects.a.clothing', oldr['coverage']['required'])
        self.assertFalse(oldr['ok'])
        rc,out=cli('draft','-',data=old)
        self.assertEqual(rc,0,out)
        self.assertEqual(out['scene']['detail_level'],'professional')
        self.assertEqual(out['scene']['fields']['scene'],old['fields']['scene'])
        self.assertIn('subjects.a.clothing',out['coverage']['missing'])
        rc,prepared=cli('draft','-',data={**old,'prepare':['subjects.a.mouth_expression']})
        self.assertEqual(rc,0,prepared)
        self.assertEqual(prepared['scene']['detail_level'],'professional')
        self.assertIn('subjects.a.clothing',prepared['coverage']['missing'])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'old.json';f.write_text(json.dumps(old,ensure_ascii=False))
            rc,p=cli('plan','--text','自然光','--scene',str(f),'--detail-level','core')
            self.assertEqual(rc,0,p)
            self.assertTrue(p['conflicts'])
            self.assertFalse(p['candidates'])

    def test_product_unowned_and_active_constraints(self):
        rc,p=cli('draft','-',data={'goal':'白瓷杯','profile':'product','fields':{
            'product':{'status':'specified','value':'白瓷杯','locked':True},
            'camera.lens_mm':{'status':'specified','value':85,'source':'user','locked':True},
            'light':{'status':'unknown','value':None}}})
        self.assertEqual(rc,0,p)
        rows={r['dimension']:r for r in p['dimension_coverage']['dimensions']}
        self.assertEqual(rows['camera.lens_mm']['state'],'active')
        self.assertEqual(rows['appearance']['state'],'not_applicable')
        self.assertEqual(rows['light']['state'],'unknown')
        self.assertEqual(rows['preset']['state'],'container')
        self.assertEqual(p['scene']['fields']['camera.lens_mm']['value'],85)

    def test_pre_upgrade_plan_replays_exactly(self):
        from ds.intent_planner import plan_intent, apply_plan
        request = {'goal': '雨后街角人像', 'profile': 'portrait', 'subjects': ['a'],
                   'detail_level': 'professional', 'fields': {
                    k:{'status':'specified','value':v} for k,v in {
                    'scene':'雨后街角','composition':'居中','framing':'半身',
                    'style':'写实摄影','aspect_ratio':'4:5'}.items()}}
        p=plan_intent(request,_historical=True)
        digest=hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.assertEqual(digest,'6200c23840ae2983cb6bbce2eee2f9896d1205497f2c0527f9dccd8bb4abce29')
        self.assertEqual(apply_plan(p,'literal'),p['candidates'][0]['scene'])

    def test_visibility_is_per_owner_and_source_preserved(self):
        from test_frame_visibility import fixture, field
        scene=fixture()
        scene['detail_level']='unified'
        for path,item in list(scene['fields'].items()):
            if path.startswith('subjects.a.'):
                scene['fields'][path.replace('subjects.a.','subjects.b.')]=field(str(item['value']).replace('甲','乙'))
        scene['fields']['interaction']={'status':'not_applicable','value':None}
        scene['fields']['framing']=field({'subject_visibility':{
           'a':{'mode':'partial','parts':['hands']},'b':{'mode':'full'}}})
        report=validate_scene(scene)
        self.assertTrue(report['ok'],report['issues'])
        rows={r['dimension']:r for r in report['dimension_coverage']['dimensions']}
        self.assertEqual(rows['appearance']['state'],'mixed')
        records={r['path']:r for r in rows['appearance']['records']}
        self.assertEqual(records['subjects.a.appearance']['state'],'out_of_frame')
        self.assertTrue(records['subjects.a.appearance']['locked'])
        self.assertEqual(records['subjects.b.appearance']['state'],'active')
        self.assertEqual(scene['fields']['subjects.a.appearance']['value'],'身份甲')

    def test_versioned_structured_brief_is_new_with_declared_subjects(self):
        brief={'schema_version':1,'goal':'雨夜人像','profile':'portrait','subjects':['a'],
               'fields':{'subjects.a.appearance':{'status':'specified','value':'20岁女性','locked':True},
                         'scene':{'status':'specified','value':'雨夜街角'}}}
        reports=[]
        for level in (None,'core','professional','unified'):
            rc,out=cli('draft','-',data={**brief,**({'detail_level':level} if level else {})})
            self.assertEqual(rc,0,out)
            reports.append(out)
        self.assertEqual(reports,[reports[0]]*4)
        self.assertEqual(reports[0]['scene']['detail_level'],'unified')
        self.assertEqual(reports[0]['dimension_coverage']['evaluated'],91)
        self.assertEqual(reports[0]['scene']['fields']['subjects.a.appearance'],brief['fields']['subjects.a.appearance'])

    def test_new_plan_with_legacy_base_has_ledger_without_migration(self):
        for level in ('core','professional',None):
            with self.subTest(level=level), tempfile.TemporaryDirectory() as d:
                old={'schema_version':1,'profile':'portrait','goal':'街角人像',
                     'fields':{'scene':{'status':'specified','value':'街角','locked':True},
                               'subjects.a.appearance':{'status':'specified','value':'20岁女性','source':'user','locked':True}}}
                if level:
                    old['detail_level']=level
                f=Path(d)/'old.json'
                f.write_text(json.dumps(old,ensure_ascii=False))
                rc,p=cli('plan','--text','自然光','--scene',str(f))
                self.assertEqual(rc,0,p)
                self.assertEqual(p['plan_version'],2)
                self.assertEqual(p['source_scene'],old)
                c=p['candidates'][0]
                self.assertEqual(c['scene']['fields']['subjects.a.appearance'],old['fields']['subjects.a.appearance'])
                self.assertEqual(c['scene'].get('detail_level'),level)
                axes=c['validation']['dimension_coverage']
                self.assertEqual(axes['evaluated'],91)
                self.assertEqual(axes['admission_policy'],level or 'professional')
                self.assertEqual({r['dimension'] for r in axes['dimensions']},set(ASSET_DIMENSIONS))
                direct=validate_scene(c['scene'],strict=True)
                self.assertEqual({k:v for k,v in c['validation'].items() if k!='dimension_coverage'},direct)
                self.assertNotIn('dimension_coverage',direct)
                rc,out=cli('apply-plan','-','--scene',str(f),'--candidate','literal',data=p)
                self.assertEqual(rc,0,out)
                self.assertEqual(out,c['scene'])


class DerivedDimensionLedgerTests(unittest.TestCase):
    def test_visible_cast_values_and_locks_are_not_mislabeled_unknown(self):
        from test_identity_contract import authored
        from test_compiler import field
        s = authored()
        s["detail_level"] = "unified"
        s["fields"]["interaction"] = field("两位分别站立")
        for path in ("subjects.a.appearance", "subjects.a.hair"):
            s["fields"].pop(path)
        rc, out = cli("compile", "-", "--delivery", "--handoff", data=s)
        self.assertEqual(rc, 0, out)
        rows = {d["dimension"]: d for d in out["prompt_projection"]["dimension_coverage"]["dimensions"]}
        appearance = next(r for r in rows["appearance"]["records"] if r["path"] == "subjects.a.appearance")
        hair = next(r for r in rows["hair"]["records"] if r["path"] == "subjects.a.hair")
        self.assertEqual(appearance["state"], "active")
        self.assertTrue(appearance["locked"])
        self.assertIn("production.cast.a.face", appearance["derived_from"])
        self.assertEqual(hair["state"], "active")
        self.assertIn("production.cast.a.hair", hair["derived_from"])
        self.assertIn("深棕长发", out["prompt"])
        self.assertNotIn("production.cast.a.hair", out["prompt"])

    def test_structured_visible_wardrobe_counts_as_present_without_inventing_field(self):
        from test_wardrobe_items import scene, request, WardrobeItemTests
        s = scene()
        s["detail_level"] = "unified"
        for path in ("subjects.a.clothing", "material", "texture"):
            s["fields"].pop(path, None)
        rc, after = WardrobeItemTests().cli("apply", s, request())
        self.assertEqual(rc, 0, after)
        rc, out = cli("compile", "-", "--delivery", data=after)
        self.assertEqual(rc, 0, out)
        rows = {d["dimension"]: d for d in out["prompt_projection"]["dimension_coverage"]["dimensions"]}
        for axis in ("clothing", "material", "texture"):
            self.assertEqual(rows[axis]["state"], "active", rows[axis])
            self.assertTrue(rows[axis]["records"][0]["derived_from"])
        self.assertNotIn("subjects.a.clothing", out["scene"]["fields"])

    def test_derived_identity_stays_out_of_frame_and_never_leaks(self):
        from test_identity_contract import authored
        from test_compiler import field
        s = authored()
        s["detail_level"] = "unified"
        s["fields"]["interaction"] = field("画外有人，另一位站在原地")
        for path in ("subjects.a.appearance", "subjects.a.hair"):
            s["fields"].pop(path)
        s["fields"]["framing"] = field({"subject_visibility":{"a":{"mode":"offscreen"}}})
        rc, out = cli("compile", "-", data=s)
        self.assertEqual(rc, 0, out)
        rows = {d["dimension"]: d for d in out["prompt_projection"]["dimension_coverage"]["dimensions"]}
        for axis in ("appearance", "hair"):
            record = next(r for r in rows[axis]["records"] if r["path"] == "subjects.a."+axis)
            self.assertEqual(record["state"], "out_of_frame")
            self.assertNotIn("derived_from", record)
        self.assertNotIn("深棕长发", out["prompt"])

    def test_wardrobe_material_does_not_supply_product_material(self):
        from test_wardrobe_items import scene, request, WardrobeItemTests
        from test_compiler import field
        s = scene()
        s["detail_level"] = "unified"
        s["profile"] = "product"
        s["fields"]["product"] = field("白瓷杯")
        for path in ("material", "texture"):
            s["fields"].pop(path, None)
        rc, after = WardrobeItemTests().cli("apply", s, request())
        self.assertEqual(rc, 0, after)
        rc, out = cli("compile", "-", data=after)
        self.assertEqual(rc, 0, out)
        rows = {d["dimension"]: d for d in out["prompt_projection"]["dimension_coverage"]["dimensions"]}
        self.assertEqual(rows["product"]["state"], "active")
        self.assertEqual(rows["clothing"]["state"], "active")
        for axis in ("material", "texture"):
            self.assertEqual(rows[axis]["state"], "unknown")
            self.assertNotIn("derived_from", rows[axis]["records"][0])
