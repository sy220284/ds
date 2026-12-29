"""Scene-grounded Atlas methods must not contradict their own witnesses."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_adaptive_parameters import cli, fixture
from test_atlas_recommendation import with_method

LEADS = "atl-04-05aa77ec19ba"
DIAGONAL = "atl-04-7d2bebc94d76"
FRAME = "atl-04-f67358ac8452"
EYE_THIRDS = "atl-04-cf9e3946d821"
EMPTY_SHOT = "atl-11-50e36abc7cc1"
LOW_LIGHT = "atl-05-4d25c7c404fb"
BUTTERFLY = "atl-05-1d520a8d7878"


def field(value, **properties):
    return {"status": "specified", "value": value, **properties}


def scene():
    s = fixture("00-portrait-single.json")
    s["goal"] = "一位女生站在朱红色长廊"
    s["fields"]["scene"] = field("朱红色长廊")
    s["fields"].pop("composition", None)
    s["fields"]["framing"] = field("全身")
    s["fields"]["layout"] = field({"anchors": [
        {"id": "figure", "label": "人物全身", "role": "人物全身", "subject": "a",
         "box": [.4, .2, .2, .64], "keep": True},
        {"id": "gate", "label": "朱红立柱的透视线", "role": "引导线", "layer": "foreground",
         "box": [.04, .35, .1, .55]},
        {"id": "opening", "label": "入口门框", "role": "框景", "layer": "foreground",
         "box": [.05, .05, .25, .8]},
    ]})
    return s


def codes(report):
    return {r["code"] for r in report.get("reasons", [])}


class VisualMethodWitness(unittest.TestCase):
    def rec(self, s, identity, params=None):
        rc, r = with_method(s, identity, params)
        self.assertEqual(rc, 0, r)
        return r

    def choose(self, s, r, identity):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"scene.json"
            p.write_text(json.dumps(s, ensure_ascii=False))
            return cli("choose", "-", "--id", identity, "--scene", p, data=r)

    def test_leading_line_role_options_and_ref_projection(self):
        s = scene()
        missing = self.rec(s, LEADS)
        lead_options = missing["parameters"]["line_feature"]["binding_options"]
        target_options = missing["parameters"]["destination"]["binding_options"]
        self.assertIn("gate", {o["id"] for o in lead_options})
        self.assertNotIn("figure", {o["id"] for o in lead_options})
        self.assertNotIn("gate", {o["id"] for o in target_options})
        self.assertTrue(any(o["id"] == "figure" for o in target_options))
        ready = self.rec(s, LEADS, {"line_feature": "anchor:gate", "destination": "anchor:figure"})
        self.assertEqual(ready["status"], "ready", ready)
        self.assertEqual(ready["recommended"]["parameters"]["line_feature"], "anchor:gate")
        rc, after = self.choose(s, ready, LEADS)
        self.assertEqual(rc, 0, after)
        rc, out = cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", data=after)
        self.assertEqual(rc, 0, out)
        self.assertIn("朱红立柱的透视线", out["prompt"])
        self.assertIn("人物全身", out["prompt"])
        self.assertNotIn("anchor:gate", out["prompt"])
        self.assertNotIn("anchor:figure", out["prompt"])

    def test_self_reference_alias_and_role_reversal_rejected(self):
        s = scene()
        for first, second in (("人物全身", "人物全身"), ("anchor:figure", "subject:a"),
                              ("人物全身", "朱红立柱的透视线")):
            with self.subTest(first=first, second=second):
                r = self.rec(s, LEADS, {"line_feature": first, "destination": second})
                self.assertNotEqual(r["status"], "ready", r)
                self.assertTrue({"ATLAS_BINDING_ROLE_CONFLICT", "ATLAS_BINDING_SELF_REFERENCE"} & codes(r), r)
                self.assertNotEqual(self.choose(s, r, LEADS)[0], 0)

    def test_unknown_carrier_not_assumed_and_extra_slots_exposed(self):
        s = scene()
        unknown = self.rec(s, LEADS, {"line_feature": "不存在的玻璃地板边线", "destination": "人物全身"})
        self.assertEqual(unknown["status"], "conditional", unknown)
        self.assertIn("ATLAS_VISIBLE_BINDING_REQUIRED", codes(unknown))
        for identity, slot, anchor in ((DIAGONAL, "diagonal_element", "gate"), (FRAME, "frame_element", "opening")):
            r = self.rec(s, identity)
            self.assertIn(anchor, {o["id"] for o in r["parameters"][slot].get("binding_options", [])})
            self.assertNotIn("figure", {o["id"] for o in r["parameters"][slot]["binding_options"]})

    def test_eyes_outside_face_box_cannot_be_admitted(self):
        s = scene()
        s["fields"]["framing"] = field("面部特写")
        s["fields"]["layout"] = field({"anchors":[
            {"id":"figure","label":"面部","role":"面部","subject":"a","box":[.388,.12,.558,.62],"keep":True}]})
        bad = self.rec(s, EYE_THIRDS, {"subject_line": "左侧纵向三分线", "minor_clue": "窗框"})
        self.assertNotEqual(bad["status"], "ready", bad)
        self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED", codes(bad))
        good = self.rec(s, EYE_THIRDS, {"subject_line": "右侧纵向三分线", "minor_clue": "窗框"})
        self.assertEqual(good["status"], "ready", good)

    def test_eye_thirds_gaze_room_is_shared_by_recommendation_application_and_delivery(self):
        from ds.methods import render_method
        from test_atlas_recommendation import argument
        for gaze, correct, incorrect in (
            ("视线向左", "右侧纵向三分线", "左侧纵向三分线"),
            ("望向右方", "左侧纵向三分线", "右侧纵向三分线"),
            ({"target": "offscreen:left", "description": "看向画外左侧"},
             "右侧纵向三分线", "左侧纵向三分线"),
        ):
            with self.subTest(gaze=gaze):
                s = scene()
                s["fields"]["framing"] = field("面部特写")
                s["fields"]["layout"] = field({"anchors": [
                    {"id": "figure", "label": "面部", "role": "面部", "subject": "a",
                     "box": [.21, .12, .57, .62], "keep": True}]})
                s["fields"]["subjects.a.gaze"] = field(gaze, source="intent:literal")
                # Both grid lines are geometrically possible for this face box;
                # only one preserves the actual gaze direction and wider space.
                params = {"minor_clue": "窗框"}
                for atlas in (False, True):
                    rc, picked = with_method(s, EYE_THIRDS, params, atlas=atlas)
                    self.assertEqual(rc, 0, picked)
                    self.assertEqual(picked["status"], "ready", picked)
                    self.assertEqual(picked["recommended"]["parameters"]["subject_line"], correct)
                    if atlas:
                        rc, chosen = self.choose(s, picked, EYE_THIRDS)
                        self.assertEqual(rc, 0, chosen)
                        self.assertEqual(chosen["fields"]["subjects.a.gaze"], s["fields"]["subjects.a.gaze"])
                        self.assertEqual(cli("compile", "-", "--delivery", "--require-coordination", data=chosen)[0], 0)
                    rc, refused = with_method(s, EYE_THIRDS, {**params, "subject_line": incorrect}, atlas=atlas)
                    self.assertEqual(rc, 0, refused)
                    self.assertNotEqual(refused["status"], "ready", refused)
                    self.assertIn("ATLAS_GAZE_ROOM_CONFLICT", codes(refused))
                right = {**params, "subject_line": correct}
                wrong = {**params, "subject_line": incorrect}
                rc, applied = argument(("method", "apply", "-", EYE_THIRDS), s, "--params", right)
                self.assertEqual(rc, 0, applied)
                self.assertEqual(applied["fields"]["subjects.a.gaze"], s["fields"]["subjects.a.gaze"])
                self.assertEqual(cli("compile", "-", "--delivery", "--require-coordination", data=applied)[0], 0)
                rc, blocked = argument(("method", "apply", "-", EYE_THIRDS), s, "--params", wrong)
                self.assertNotEqual(rc, 0, blocked)
                old = deepcopy(s)
                old["fields"]["composition"] = field(render_method(EYE_THIRDS, wrong)["instruction"], source="method:" + EYE_THIRDS)
                rc, delivery = cli("compile", "-", "--delivery", "--require-coordination", data=old)
                self.assertNotEqual(rc, 0, delivery)
                self.assertIn("ATLAS_GAZE_ROOM_CONFLICT", {i["code"] for i in delivery["issues"]})

    def test_persisted_exclusive_eye_lines_are_not_deliverable(self):
        from ds.methods import render_method
        s = scene()
        s["fields"]["framing"] = field("面部特写")
        s["fields"]["layout"] = field({"anchors": [
            {"id": "figure", "label": "面部", "role": "面部", "subject": "a",
             "box": [.21, .12, .57, .62], "keep": True}]})
        lines = [render_method(EYE_THIRDS, {"subject_line": line, "minor_clue": "窗框"})["instruction"]
                 for line in ("左侧纵向三分线", "右侧纵向三分线")]
        # The transaction already rejects these simultaneous placements;
        # persisted composition must not evade the same exclusive-axis rule.
        s["fields"]["composition"] = field("；".join(lines), source="method:" + EYE_THIRDS + " + method:" + EYE_THIRDS)
        rc, delivery = cli("compile", "-", "--delivery", "--require-coordination", data=s)
        self.assertNotEqual(rc, 0, delivery)
        self.assertIn("ATLAS_EYE_LINE_CONFLICT", {i["code"] for i in delivery["issues"]})
        # A quoted example is not a second active recipe.
        s["fields"]["composition"] = field("引用“" + lines[0] + "”；" + lines[1], source="author + method:" + EYE_THIRDS)
        self.assertEqual(cli("compile", "-", "--delivery", "--require-coordination", data=s)[0], 0)

    def test_atlas_prefilters_all_finite_matches_before_bounded_dry_run(self):
        s=scene()
        s["fields"]["framing"]=field("远景")
        rc, report=cli("recommend","-","--atlas","--dimension","composition","--limit","12",data=s)
        self.assertEqual(rc,0,report)
        search=report["search"]
        self.assertIn("static_evaluated",search)
        self.assertEqual(search["static_evaluated"],report["total_matches"])
        self.assertGreater(search["static_disabled"],0)
        self.assertEqual(search["evaluated"]+search["static_disabled"]+report["unexamined"],report["total_matches"])
        self.assertLessEqual(search["evaluated"],search["max_candidates"])
        rejected=next(item for item in report["disabled"] if item["id"]==EMPTY_SHOT)
        self.assertEqual(rejected["status"],"disabled")
        self.assertIsNone(rejected["recommended"])
        self.assertIn("ATLAS_EMPTY_SHOT_ACTOR_CONFLICT",codes(rejected))

        # Retain a positive actorless empty-shot candidate as conditional
        # until its true text binding is supplied, not statically excluded.
        land=fixture("02-scene.json")
        land["fields"].pop("composition",None)
        rc, report=cli("recommend","-","--atlas","--query",EMPTY_SHOT,data=land)
        self.assertEqual(rc,0,report)
        self.assertEqual(report["search"]["static_disabled"],0)
        self.assertEqual(report["search"]["evaluated"],1)

    def test_declared_visible_anchor_blocks_empty_shot_even_without_named_crop(self):
        s = scene()
        s["fields"]["framing"] = field("远景")
        params = {"place":"朱红色长廊", "trace":"地面石纹"}
        r = self.rec(s, EMPTY_SHOT, params)
        self.assertNotEqual(r["status"], "ready", r)
        self.assertTrue({"ATLAS_EMPTY_SHOT_ACTOR_CONFLICT","FRAME_EMPTY_SHOT_ACTOR_CONFLICT"} & codes(r), r)
        rc, after = self.choose(s, r, EMPTY_SHOT)
        self.assertNotEqual(rc, 0, after)
        land = fixture("02-scene.json")
        land["fields"].pop("composition", None)
        r = self.rec(land, EMPTY_SHOT, params)
        self.assertEqual(r["status"], "ready", r)

    def test_generic_anchor_role_is_review_not_hard_conflict(self):
        # A previously mature bound route uses a real pre-validated pathway
        # anchor with a non-specialized label for its layout role. Lack of a
        # specific role is not a proven contradiction for strict old scenes.
        from test_art_routes import archive, space_request, ref
        from ds.art_routes import recommend_route
        prior=archive("S2")
        request=space_request(ref("anchor:aisle"),ref("anchor:lamp-table"),
                              ref("anchor:aisle"),ref("anchor:lamp-table"),ref("anchor:arches"),"中景主体")
        self.assertEqual(recommend_route(prior,"empty-space-reading-path",request)["status"],"ready")
        s=scene()
        s["fields"]["layout"]["value"]["anchors"][1]["role"]="近参照"
        r=self.rec(s,LEADS,{"line_feature":"anchor:gate","destination":"anchor:figure"})
        self.assertEqual(r["status"],"conditional",r)
        self.assertIn("ATLAS_BINDING_ROLE_REQUIRED",codes(r))

    def test_unresolved_namespaced_binding_is_not_rendered_as_model_language(self):
        s=scene()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"params.json"
            path.write_text(json.dumps({"line_feature":"anchor:unknown","destination":"anchor:figure"}))
            rc,out=cli("method","apply","-",LEADS,"--params",path,data=s)
            self.assertEqual(rc,2,out)
            self.assertEqual(out["error"]["code"],"ATLAS_VISIBLE_BINDING_REQUIRED")

    def test_distinct_bound_ids_cannot_collapse_to_ambiguous_model_label(self):
        s=scene()
        s["fields"]["layout"]["value"]["anchors"][1]["label"] = "石栏"
        s["fields"]["layout"]["value"]["anchors"].append({"id":"end","role":"主体","label":"石栏","box":[.6,.2,.2,.4]})
        r=self.rec(s,LEADS,{"line_feature":"anchor:gate","destination":"anchor:end"})
        self.assertNotEqual(r["status"],"ready",r)
        self.assertIn("ATLAS_BINDING_LABEL_REQUIRED",codes(r))

    def test_legacy_bound_text_projects_known_labels_without_mutating_source(self):
        from ds.methods import render_method
        s=scene()
        raw=render_method(LEADS,{"line_feature":"anchor:gate","destination":"subject:a"})["instruction"]
        s["fields"]["composition"]=field(raw,source="method:"+LEADS)
        for style in ("full","compact","legacy"):
            with self.subTest(style=style):
                rc,out=cli("compile","-","--delivery","--require-coordination","--prompt-style",style,data=s)
                self.assertEqual(rc,0,out)
                self.assertEqual(out["scene"],s)
                self.assertIn("朱红立柱的透视线",out["prompt"])
                self.assertNotIn("anchor:gate",out["prompt"])
                self.assertNotIn("subject:a",out["prompt"])
        s["fields"]["composition"]=field(raw.replace("anchor:gate","anchor:missing"),source="method:"+LEADS)
        rc,out=cli("compile","-","--delivery","--require-coordination",data=s)
        self.assertEqual(rc,2,out)
        self.assertTrue(any(i["code"]=="ATLAS_VISIBLE_BINDING_REQUIRED" for i in out["issues"]),out)

    def test_persisted_registered_prose_cannot_bypass_known_slot_or_geometry_conflicts(self):
        from ds.methods import render_method
        # A previous scene may contain a canonical registered method without a
        # recommendation report; strict compilation must still use the hard
        # evidence in its own current layout.
        cases = []
        s = scene()
        cases.append((deepcopy(s), LEADS, {"line_feature": "人物全身", "destination": "人物全身"},
                      "ATLAS_BINDING_ROLE_CONFLICT"))
        s["fields"]["framing"] = field("远景")
        cases.append((deepcopy(s), EMPTY_SHOT, {"place": "朱红色长廊", "trace": "地面石纹"},
                      "FRAME_EMPTY_SHOT_ACTOR_CONFLICT"))
        s["fields"]["framing"] = field("面部特写")
        s["fields"]["layout"] = field({"anchors":[
            {"id":"figure","label":"面部","role":"面部","subject":"a","box":[.388,.12,.558,.62],"keep":True}]})
        cases.append((s, EYE_THIRDS, {"subject_line":"左侧纵向三分线","minor_clue":"窗框"},
                      "ATLAS_GEOMETRY_REFRAME_REQUIRED"))
        for s, mid, params, code in cases:
            with self.subTest(mid=mid):
                s["fields"]["composition"] = field(render_method(mid, params)["instruction"], source="method:"+mid)
                rc, out = cli("compile", "-", "--delivery", "--require-coordination", data=s)
                self.assertEqual(rc, 2, out)
                self.assertTrue(any(i["code"]==code for i in out["issues"]), out)

    def test_sunlight_is_not_replaceable_by_invented_practical_or_studio_light(self):
        # Reproduce the residual accepted light from the actual corridor flow.
        rc, r = cli("create", "女生在朱红色鸟居长廊中漫步，斜射阳光穿过立柱，竖幅4:5", "--count", "1", "--accept-prose")
        self.assertEqual(rc, 0, r)
        s = r["options"][0]["scene"]
        for mid in (LOW_LIGHT, BUTTERFLY):
            with self.subTest(mid=mid):
                report = self.rec(s, mid)
                self.assertNotEqual(report["status"], "ready", report)
                self.assertTrue({"ATLAS_LIGHT_SOURCE_REVIEW","ATLAS_AUTHOR_FIELD_REVIEW"} & codes(report))
        # No assertion that the lamp was in any image; an explicitly declared
        # sole lamp in the source gives the corresponding practical a witness.
        s = scene()
        s["goal"] = "一位女生在室内暖黄矮台灯旁"
        s["fields"]["scene"] = field("室内暖黄矮台灯旁")
        s["fields"].pop("light", None)
        s["fields"]["composition"] = field("人物居中")
        r = self.rec(s, LOW_LIGHT)
        self.assertEqual(r["status"], "ready", r)


if __name__ == "__main__":
    unittest.main()
