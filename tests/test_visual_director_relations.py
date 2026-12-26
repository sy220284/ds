"""Bounded product and pair direction through actual delivery and review."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_visual_director_flow import call, compile_style
from ds.visual_director import build_visual_director

ROOT = Path(__file__).resolve().parents[1]


def field(value):
    return {"value": value, "status": "specified"}


def fixture(name):
    return json.loads((ROOT / "examples" / name).read_text())


def product(matte=False):
    spec = fixture("03-product.json")
    label = "陶杯"
    spec["goal"] = "第一眼看陶杯"
    spec["fields"].update({
        "product": field("哑光陶杯" if matte else "光滑亮釉陶杯"),
        "material": field("哑光粗陶" if matte else "光滑亮釉陶器"),
        "texture": field("细颗粒纹理" if matte else "亮釉细色差"),
        "light": field("左上方大面积柔光"),
        "layout": field({"anchors": [{"id":"cup", "label":label, "role":"产品", "box":[.1,.1,.6,.7]}],
                         "attention":["cup"]}),
        "visual_priority": field({"anchor":"cup"}),
    })
    return spec


def pair():
    spec = fixture("01-portrait.json")
    spec["goal"] = "第一眼看女性"
    spec["fields"].update({
        "interaction": field({"participants":["a","b"], "description":"两人相对站立",
                              "gaze_targets":{"a":"subject:b","b":"subject:a"}}),
        "subjects.a.gaze": field({"target":"subject:b"}),
        "subjects.b.gaze": field({"target":"subject:a"}),
        "subjects.a.pose": field("半转身站立"),
        "subjects.b.pose": field("面对对方站立"),
        "layout": field({"anchors":[
            {"id":"a","subject":"a","label":"女性","role":"人物","box":[.1,.1,.3,.7]},
            {"id":"b","subject":"b","label":"男性","role":"人物","box":[.6,.1,.3,.7]}],
            "attention":["a","b"]}),
        "visual_priority": field({"anchor":"a"}),
    })
    return spec


def ready(spec):
    return [r for r in build_visual_director(spec)["relations"] if r["status"] == "ready"]


class OtherDirectorTests(unittest.TestCase):
    def assert_flow(self, spec, relation_id):
        before = deepcopy(spec)
        plan = build_visual_director(spec)
        relation = next(r for r in plan["relations"] if r["id"] == relation_id)
        self.assertEqual(relation["status"], "ready")
        self.assertGreaterEqual(len({x["path"] for x in relation["evidence"]}), 3)
        for w in relation["evidence"]:
            self.assertEqual(w["value"], spec["fields"][w["path"][7:-6]]["value"])
        for style in ("compact", "full", "legacy"):
            receipt = compile_style(spec, style)
            self.assertEqual(receipt["director_plan"], plan)
            self.assertEqual(receipt["prompt"].count(relation["cue"]), 1)
            self.assertEqual(receipt["actual_image"], "not_inspected")
            with tempfile.TemporaryDirectory() as folder:
                handoff = Path(folder)/"handoff.json"
                handoff.write_text(json.dumps(receipt,ensure_ascii=False))
                review = call("frame-review", "-", "--handoff", str(handoff), data=spec)
                row = next(r for r in review["requirements"] if r["id"] == "director:" + relation_id)
                self.assertTrue(row["required"] and row["evidence_required"])
                self.assertEqual(row["expected"]["cue"], relation["cue"])
                self.assertTrue(review["handoff_admission"]["prompt_replayed"])
        self.assertEqual(spec, before)
        return relation

    def test_distinct_product_surface_and_light(self):
        polished = self.assert_flow(product(), "product.surface-light")
        matte = self.assert_flow(product(True), "product.surface-light")
        self.assertIn("高光", polished["cue"])
        self.assertIn("颗粒", matte["cue"])
        self.assertNotIn("高光", matte["cue"])
        self.assertNotRegex(polished["cue"] + matte["cue"], "人脸|人物|眼神")

    def test_product_missing_or_competing_witness(self):
        for key in ("material", "light", "layout"):
            candidate = product()
            del candidate["fields"][key]
            self.assertFalse(ready(candidate))
        candidate = product()
        candidate["fields"]["material"] = field("不是亮釉")
        self.assertFalse(ready(candidate))
        candidate = product()
        candidate["fields"]["negative"] = field("不要高光")
        self.assertFalse(ready(candidate))
        candidate = product()
        candidate["fields"]["layout"]["value"]["anchors"].append(
            {"id":"bg", "label":"灰台", "role":"背景", "box":[0,0,1,1]})
        candidate["fields"]["visual_priority"] = field({"anchor":"bg"})
        self.assertFalse(ready(candidate))

    def test_product_surface_and_light_do_not_borrow_from_neighbors(self):
        cases = [
            {"product":"亮釉茶壶与陶杯", "material":"亮釉茶壶，陶杯表面无釉"},
            {"product":"陶杯旁边放着光滑亮釉茶壶", "material":"茶壶为亮釉陶器"},
            {"product":"光滑亮釉陶杯", "material":"茶壶为亮釉陶器"},
            {"light":"背景柔光，陶杯完全不受光"},
            {"light":"柔光照亮茶壶"},
            {"light":"不照亮陶杯的柔光"},
            {"product":"光滑亮釉陶杯与哑光茶壶"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                spec = product()
                spec["fields"].update({k:field(v) for k,v in changes.items()})
                self.assertFalse(ready(spec))
                receipt = compile_style(spec)
                self.assertFalse(any(r["status"]=="ready" for r in
                                     receipt.get("director_plan",{}).get("relations",[])))

    def test_product_multiple_owned_anchors_need_explicit_receiver(self):
        spec = product()
        spec["fields"]["layout"]["value"]["anchors"].append(
            {"id":"pot","label":"茶壶","role":"产品","box":[.75,.15,.2,.5]})
        self.assertFalse(ready(spec))
        self.assertNotIn("director_plan", compile_style(spec))
        spec["fields"]["material"] = field("陶杯为光滑亮釉陶器")
        spec["fields"]["light"] = field("左上方大面积柔光照亮陶杯")
        self.assertEqual(compile_style(spec)["director_plan"], build_visual_director(spec))
        self.assertTrue(ready(spec))

    def test_product_explicit_no_light_blocks_surface_relationship(self):
        for key in ("negative","framing"):
            spec = product()
            spec["fields"][key] = field("陶杯完全不受光")
            self.assertFalse(ready(spec))
            self.assertNotIn("director_plan", compile_style(spec))
        spec = product()
        spec["goal"] = "第一眼看陶杯；陶杯完全不受光"
        self.assertFalse(ready(spec))
        self.assertNotIn("director_plan", compile_style(spec))

    def test_explicit_product_light_and_surface_binding(self):
        spec = product()
        spec["fields"].update({"product":field("陶杯表面为光滑亮釉"),
                               "material":field("陶杯为光滑亮釉陶器"),
                               "light":field("左上方大面积柔光照亮陶杯")})
        self.assert_flow(spec, "product.surface-light")

    def test_mutual_gaze_with_explicit_owner(self):
        relation = self.assert_flow(pair(), "actors.mutual-gaze")
        self.assertIn("视线", relation["cue"])
        self.assertNotRegex(relation["cue"], "锐利|触唇|发丝|慵懒")

    def test_shared_gaze_requires_a_bound_visible_object(self):
        spec = pair()
        spec["goal"] = "第一眼看木盒"
        layout = spec["fields"]["layout"]["value"]
        layout["anchors"].append({"id":"box", "label":"木盒", "role":"道具", "box":[.45,.6,.1,.1]})
        layout["attention"] = ["box","a","b"]
        layout["controls"] = {"bindings":{"box":"object:parcel"}}
        spec["fields"]["visual_priority"] = field({"anchor":"box"})
        spec["fields"]["interaction"] = field({"participants":["a","b"],"description":"两人观察木盒",
                                              "gaze_targets":{"a":"object:parcel","b":"object:parcel"}})
        for actor in ("a","b"):
            spec["fields"][f"subjects.{actor}.gaze"] = field({"target":"object:parcel"})
        relation = self.assert_flow(spec, "actors.shared-object-gaze")
        self.assertIn("木盒",relation["cue"])
        del layout["controls"]
        self.assertFalse(ready(spec))

    def test_pair_explicit_blockers_are_not_overridden(self):
        for changes in (
            {"interaction.description":"两人各自看向镜头，从不相互注视"},
            {"negative":"相互注视"},
            {"negative":"眼睛不入画"},
            {"interaction.description":"两人相对站立，均闭眼"},
            {"subjects.b.pose":"背对镜头，背部朝向画面，脸部不可见"},
            {"framing":"双人远景"},
        ):
            with self.subTest(changes=changes):
                spec = pair()
                for key,value in changes.items():
                    if key == "interaction.description":
                        spec["fields"]["interaction"]["value"]["description"] = value
                    else:
                        spec["fields"][key] = field(value)
                self.assertFalse(ready(spec))
                receipt = compile_style(spec)
                self.assertFalse(any(r["status"]=="ready" for r in
                                     receipt.get("director_plan",{}).get("relations",[])))

    def test_shared_gaze_does_not_bind_background_as_concrete_prop(self):
        spec = pair()
        spec["goal"] = "第一眼看背景"
        layout = spec["fields"]["layout"]["value"]
        layout["anchors"].append({"id":"bg","label":"背景","role":"背景","box":[0,0,1,1]})
        layout["attention"] = ["bg","a","b"]
        layout["controls"] = {"bindings":{"bg":"object:parcel"}}
        spec["fields"]["visual_priority"] = field({"anchor":"bg"})
        spec["fields"]["interaction"] = field({"participants":["a","b"],"description":"两人观察背景",
                                               "gaze_targets":{"a":"object:parcel","b":"object:parcel"}})
        for actor in ("a","b"):
            spec["fields"][f"subjects.{actor}.gaze"] = field({"target":"object:parcel"})
        self.assertFalse(ready(spec))
        receipt = compile_style(spec)
        self.assertFalse(any(r["status"]=="ready" for r in
                             receipt.get("director_plan",{}).get("relations",[])))

    def test_pair_never_guesses_relation(self):
        candidate = pair()
        candidate["fields"]["subjects.b.gaze"] = field({"target":"camera:lens"})
        self.assertFalse(ready(candidate))
        candidate = pair()
        candidate["fields"]["interaction"] = field({"participants":["a","b"],"description":"两人独立站立"})
        self.assertFalse(ready(candidate))
        candidate = pair()
        candidate["fields"]["framing"] = field({"description":"双人中景", "excluded":["subject:b.eyes"]})
        self.assertFalse(ready(candidate))
        candidate = pair()
        del candidate["fields"]["layout"]
        self.assertFalse(ready(candidate))


if __name__ == "__main__":
    unittest.main()
