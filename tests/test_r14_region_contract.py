"""Exact region/physical-axis conflicts visible through the real CLI."""
import json
from pathlib import Path
import tempfile
import unittest
from test_adaptive_parameters import cli, fixture

METHOD = "atl-10-9e6897e37d8e"

def field(value):
    return {"status":"specified","value":value}

def color(region, value, kind="object", **kw):
    return {"kind":kind,"region":region,"color":value,**kw}

def material(identity, region, value, opacity, **kw):
    return {"id":identity,"region":region,"material":value,"opacity":opacity,**kw}

def scene(colors=None, materials=None):
    s=fixture("03-product.json")
    if colors is not None:
        s["fields"]["palette"]=field({"controls":{"colors":colors}})
    if materials is not None:
        s["fields"]["material"]=field({"controls":{"surfaces":materials}})
    return s

def codes(report):
    return {r["code"] for r in report.get("issues",report.get("reasons",[]))}

class RegionContract(unittest.TestCase):
    def test_same_region_pure_colors_are_contradictory_in_all_ingress(self):
        s=scene([color("杯身釉面","纯红"),color("杯身釉面","纯蓝")])
        rc, result=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,result.get("prompt"))
        self.assertIn("GLOBAL_LOOK_COLOR_CONFLICT",codes(result))
        rc,result=cli("recommend","-","--method",METHOD,data=s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["status"],"disabled")
        self.assertIn("GLOBAL_LOOK_COLOR_CONFLICT",codes(result))
        rc,result=cli("method","apply","-",METHOD,data=s)
        self.assertNotEqual(rc,0)
        self.assertIn("GLOBAL_LOOK_COLOR_CONFLICT",codes(result))

    def test_same_declared_surface_opacity_extremes_are_contradictory(self):
        s=scene(materials=[material("glass","杯身釉面","玻璃",0),
                           material("clay","杯身釉面","黑陶",1)])
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,result.get("prompt"))
        self.assertIn("GLOBAL_LOOK_OPACITY_CONFLICT",codes(result))

    def test_different_regions_lights_mixed_color_and_positional_layers(self):
        cases=[
            scene([color("杯身釉面","纯红"),color("杯把釉面","纯蓝")]),
            scene([color("杯身釉面","纯红"),color("杯身釉面","纯蓝","reflection")]),
            scene([color("杯身釉面","红蓝混合"),color("杯身釉面","蓝色斑点")]),
            scene([color("杯身釉面","纯红"),color("杯身釉面","非纯蓝")]),
            scene(materials=[material("body","杯身","陶",1),material("lid","杯盖","透明玻璃",0)]),
            scene(materials=[material("body","杯身","黑陶",1,layer="坯体"),
                             material("glaze","杯身","透明玻璃",0,layer="面釉")]),
        ]
        for i,s in enumerate(cases):
            with self.subTest(case=i):
                rc,result=cli("compile","-","--delivery",data=s)
                self.assertEqual(rc,0,result.get("issues"))
                self.assertNotIn("surface_id",result["prompt"])

    def test_bound_colors_revalidated_when_surface_changes(self):
        surfaces=[material("body","杯身","黑陶",1),material("lid","杯盖","透明玻璃",0)]
        s=scene([{"kind":"object","surface_id":"body","color":"纯红"},
                 {"kind":"object","surface_id":"lid","color":"纯蓝"}],surfaces)
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertEqual(rc,0,result.get("issues"))
        self.assertIn("杯身",result["prompt"])
        self.assertIn("杯盖",result["prompt"])
        s["fields"]["material"]["value"]["controls"]["surfaces"][1]["region"]="杯身"
        s["fields"]["material"]["value"]["controls"]["surfaces"][1]["opacity"]=1
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,result.get("prompt"))
        self.assertIn("GLOBAL_LOOK_COLOR_CONFLICT",codes(result))

    def test_unresolved_region_is_review_not_proven_conflict(self):
        s=scene([color("待定","纯红"),color("待定","纯蓝")])
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertEqual(rc,0,result.get("issues"))
        self.assertIn("GLOBAL_LOOK_REGION_REVIEW_REQUIRED",codes(result))
        self.assertEqual(result["coordination_status"],"needs_review")
        rc,result=cli("recommend","-","--method",METHOD,data=s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["status"],"conditional",result.get("reasons"))
        self.assertIn("GLOBAL_LOOK_REGION_REVIEW_REQUIRED",codes(result))

    def test_registered_object_identity_and_readable_label(self):
        s=scene([color("釉面","纯红",object_id="cup-a"),color("釉面","纯蓝",object_id="cup-b")],
                [material("a","釉面","黑陶",1,object_id="cup-a"),material("b","釉面","玻璃",0,object_id="cup-b")])
        s["production"]={"blocking":{"actors":{},"objects":{
            "cup-a":{"kind":"prop","label":"左边陶杯"},
            "cup-b":{"kind":"prop","label":"右边玻璃杯"}}}}
        s["fields"]["texture"]=field({"controls":{"surfaces":[{"surface_id":"a","pattern":"细颗粒"}]}})
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertEqual(rc,0,result.get("issues"))
        for label in ("左边陶杯","右边玻璃杯","细颗粒"):
            self.assertIn(label,result["prompt"])
        self.assertNotIn("cup-a",result["prompt"])
        self.assertNotIn("cup-b",result["prompt"])
        s["fields"]["palette"]["value"]["controls"]["colors"][1]["object_id"]="cup-a"
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,result.get("prompt"))
        self.assertIn("GLOBAL_LOOK_COLOR_CONFLICT",codes(result))
        s["fields"]["palette"]["value"]["controls"]["colors"][1]["object_id"]="not-declared"
        rc,result=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,result.get("prompt"))
        self.assertIn("GLOBAL_LOOK_UNKNOWN_OBJECT",codes(result))

    def test_ready_method_replay_keeps_valid_controls_and_no_override(self):
        s=scene([color("杯身釉面","纯红"),color("杯身釉面","纯蓝","reflection")],
                [material("body","杯身","黑陶",1,layer="坯体"),material("glaze","杯身","玻璃",0,layer="面釉")])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"params.json"
            p.write_text(json.dumps({"short":70,"anchor":"杯口中心亮点"},ensure_ascii=False))
            rc,report=cli("recommend","-","--method",METHOD,"--params",p,data=s)
            self.assertEqual(rc,0,report)
            self.assertEqual(report["status"],"ready",report.get("reasons"))
            p.write_text(json.dumps(report["recommended"]["parameters"],ensure_ascii=False))
            rc,result=cli("method","apply","-",METHOD,"--params",p,data=s)
            self.assertEqual(rc,0,result.get("issues"))
            self.assertEqual(result["fields"]["palette"],s["fields"]["palette"])
            self.assertEqual(result["fields"]["material"],s["fields"]["material"])
            rc,out=cli("compile","-","--delivery",data=result)
            self.assertEqual(rc,0,out.get("issues"))
            p.write_text(json.dumps({"background_detail":"杯后的浅灰背景"},ensure_ascii=False))
            rc,error=cli("method","apply","-","atl-07-2d8e9bd44287","--params",p,data=s)
            self.assertNotEqual(rc,0)
            self.assertEqual(error["error"]["code"],"method_structured_controls")
