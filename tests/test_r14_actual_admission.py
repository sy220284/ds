"""Canonical admission of exact stock triangle recipe and typed focal slots."""
import json
import tempfile
from copy import deepcopy
from pathlib import Path
import unittest

from ds.methods import render_method
from test_adaptive_parameters import cli, fixture

TRIANGLE = "atl-04-75612c4f7aa2"
LEADS = "atl-04-05aa77ec19ba"


def field(value, **kw):
    return {"status": "specified", "value": value, **kw}


def argument(args, scene, flag, value):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"arg.json"
        path.write_text(json.dumps(value, ensure_ascii=False))
        return cli(*args, flag, path, data=scene)


class ActualAdmissionTests(unittest.TestCase):
    def test_product_actor_defaults_render_as_example_but_not_apply_or_deliver(self):
        s = fixture("03-product.json")
        rendered = render_method(TRIANGLE)
        self.assertIn("两个人物的脸部", rendered["instruction"])
        rc, advice = cli("recommend", "-", "--method", TRIANGLE, data=s)
        self.assertEqual(rc, 0, advice)
        self.assertEqual(advice["status"], "conditional", advice)
        self.assertFalse(advice["results"][0].get("replay_ready", False))
        self.assertIn("--params", advice["results"][0]["next_command"])
        self.assertIn("vertex_subject", advice["results"][0]["binding_parameters"])
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"source.json"
            source.write_text(json.dumps(s,ensure_ascii=False))
            rc, rejected=cli("choose","-","--id",TRIANGLE,"--scene",source,data=advice)
            self.assertNotEqual(rc,0,rejected)
            self.assertEqual(rejected["error"]["code"],"recommendation_not_ready")
        rc,out=cli("method","apply","-",TRIANGLE,data=s)
        self.assertNotEqual(rc,0,out)
        self.assertEqual(out["error"]["code"],"ATLAS_VISIBLE_ACTOR_REQUIRED")
        rc, out = argument(("method","compose","-"),s,"--selections",{"selections":[{"id":TRIANGLE}]})
        self.assertNotEqual(rc,0,out)
        self.assertEqual(out["error"]["code"],"ATLAS_VISIBLE_ACTOR_REQUIRED")
        s["fields"]["composition"]=field(rendered["instruction"],source="method:"+TRIANGLE)
        rc, out=cli("compile","-","--delivery",data=s)
        self.assertNotEqual(rc,0,out)
        self.assertIn("ATLAS_VISIBLE_ACTOR_REQUIRED",{i["code"] for i in out["issues"]})

    def test_explicit_nonhuman_geometry_still_applies_and_delivers(self):
        s=fixture("03-product.json")
        s["fields"].pop("composition",None)
        params={"vertex_subject":"陶杯杯把","opposite_pair":"杯沿左端与杯底右端"}
        rc,r=argument(("recommend","-","--method",TRIANGLE),s,"--params",params)
        self.assertEqual((rc,r["status"]),(0,"ready"),r)
        rc,after=argument(("method","apply","-",TRIANGLE),s,"--params",r["recommended"]["parameters"])
        self.assertEqual(rc,0,after)
        self.assertIn(params["opposite_pair"],after["fields"]["composition"]["value"])
        rc,delivery=cli("compile","-","--delivery",data=after)
        self.assertEqual(rc,0,delivery)

    def test_explicit_faces_require_two_visible_faces(self):
        s=fixture("01-portrait.json")
        s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"partial","parts":["hands"]},"b":{"mode":"partial","parts":["face"]}}})
        params={"vertex_subject":"道具","opposite_pair":"两个人物的脸部"}
        rc,r=argument(("method","apply","-",TRIANGLE),s,"--params",params)
        self.assertNotEqual(rc,0,r)
        self.assertEqual(r["error"]["code"],"ATLAS_VISIBLE_FACE_REQUIRED")
        s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"partial","parts":["face"]},"b":{"mode":"partial","parts":["face"]}}})
        rc,r=argument(("method","apply","-",TRIANGLE),s,"--params",params)
        self.assertEqual(rc,0,r)

    def test_triangle_alias_and_exact_hidden_binding_not_usable(self):
        s=fixture("03-product.json")
        s["fields"]["layout"]=field({"anchors":[{"id":"cup","label":"杯子","role":"主物件","box":[.2,.2,.3,.3]}]})
        params={"vertex_subject":"anchor:cup","opposite_pair":"杯子"}
        rc,out=argument(("method","apply","-",TRIANGLE),s,"--params",params)
        self.assertNotEqual(rc,0,out)
        self.assertEqual(out["error"]["code"],"ATLAS_BINDING_SELF_REFERENCE")
        s["fields"]["framing"]=field({"excluded":["anchor:cup"]})
        params["opposite_pair"]="杯底与杯沿"
        rc,out=argument(("method","apply","-",TRIANGLE),s,"--params",params)
        self.assertNotEqual(rc,0,out)

    def test_exact_carrier_cannot_silently_rebind_after_scene_edit(self):
        from test_visual_method_witness import scene
        s = scene()
        params = {"line_feature":"anchor:gate", "destination":"anchor:figure"}
        rc, after = argument(("method","apply","-", LEADS),s,"--params",params)
        self.assertEqual(rc,0,after)
        from ds.method_parameter_receipts import trusted_method_render
        rc, output = cli("compile","-","--delivery",data=after)
        self.assertEqual(rc,0,output)
        self.assertIn("朱红立柱的透视线",output["prompt"])
        self.assertNotIn("anchor:gate",output["prompt"])
        after["fields"]["layout"]["value"]["anchors"][1]["id"] = "replacement"
        rc, output = cli("compile","-","--delivery",data=after)
        self.assertNotEqual(rc,0,output)
        self.assertIn("ATLAS_VISIBLE_BINDING_REQUIRED",{r["code"] for r in output["issues"]})
        # Current exact source keeps a replayable selection receipt.
        s = scene()
        rc, after = argument(("method","apply","-", LEADS),s,"--params",params)
        replay,_ = trusted_method_render(after,"composition")
        self.assertEqual(replay["parameters"]["line_feature"],"anchor:gate")

    def test_whole_scheme_cross_candidate_conflict_not_ranked_ready(self):
        from ds.adaptive_parameters import recommend_parameters
        from ds.adaptive_recommendations import recommend_scheme
        s=fixture("00-portrait-single.json")
        s["fields"].pop("framing",None)
        before=deepcopy(s)
        choices=[{"id": identity, "params":render_method(identity)["parameters"]}
                 for identity in ("atl-02-3daa593fc128","atl-02-d75a4d2a92ee")]
        for row in choices:
            self.assertEqual(recommend_parameters(row["id"],row["params"],scene=s)["status"],"ready")
        choices[1]["append"]=True
        scheme={"selections":choices}
        r=recommend_scheme(s,scheme)
        self.assertNotEqual(r["status"],"ready",r)
        self.assertIsNone(r["recommended"])
        self.assertIn("FRAME_SHOT_SCALE_CONFLICT",{r["code"] for r in r["reasons"]})
        rc,out=argument(("method","compose","-"),s,"--selections",scheme)
        self.assertNotEqual(rc,0,out)
        self.assertEqual(s,before)

    def test_ambiguous_literal_carrier_requires_specific_reference(self):
        from test_visual_method_witness import scene
        s = scene()
        duplicate = deepcopy(s["fields"]["layout"]["value"]["anchors"][1])
        duplicate["id"] = "another-gate"
        duplicate["box"] = [.8,.35,.1,.55]
        s["fields"]["layout"]["value"]["anchors"].append(duplicate)
        params={"line_feature":duplicate["label"],"destination":"anchor:figure"}
        rc,r=argument(("recommend","-","--method",LEADS),s,"--params",params)
        self.assertEqual((rc,r["status"]),(0,"conditional"),r)
        self.assertIn("ATLAS_VISIBLE_BINDING_REQUIRED",{x["code"] for x in r["reasons"]})
        rc,r=argument(("method","apply","-",LEADS),s,"--params",params)
        self.assertNotEqual(rc,0,r)
        self.assertEqual(r["error"]["code"],"ATLAS_VISIBLE_BINDING_REQUIRED")
