"""Typed single-frame causality: author evidence, not interpretation of arbitrary prose."""
import json
import unittest
from copy import deepcopy

from test_coherent_frame import rooftop, portrait, story
from test_compiler import field, make_scene
from test_cli import run_cli
from ds.compiler import validate_scene, compile_scene
from ds.frame_review import frame_review_plan


def cli(scene, gate=True, style="compact", include_source=False):
    args = ["compile", "-", "--delivery", "--prompt-style", style, "--json"]
    if gate:
        args.append("--require-coordination")
    if include_source:
        args.append("--include-source")
    proc = run_cli(*args, data=json.dumps(scene, ensure_ascii=False))
    return proc.returncode, json.loads(proc.stdout)


def declared_duties():
    return [{"anchor":"face","role":"primary","reason":"人物"},
            {"anchor":"clip","role":"support","reason":"交代动作"},
            {"anchor":"jar","role":"support","reason":"提供装饰和层次"}]


def action(identity, motion, motivation, *, kind="event_response", **kw):
    return {"id":identity,"subject":"a","kind":kind,"action":motion,
            **({"event":"gust"} if kind=="event_response" else {}),
            "motivation":motivation, **kw}


def wind_scene():
    s = rooftop()
    s["goal"] = "屋顶收衣，阵风打断动作"
    layout = s["fields"]["layout"]["value"]
    layout["anchors"] = [a for a in layout["anchors"] if a["id"] != "jar"]
    layout["attention"] = ["face","shirt","clip"]
    blocking = s["production"]["blocking"]
    del blocking["objects"]["jar"]
    actor = blocking["actors"]["a"]
    actor.update(phase="hold",hands={"right":"object:clip"},
                 gaze={"target":"object:shirt","head_direction":"right","mouth":"smile"})
    s["fields"]["subjects.a.gaze"] = field({"target":"object:shirt"})
    s["fields"]["subjects.a.pose"] = field("右手捏住衣夹，空着的左手抬到脸侧挡住白布，偏头")
    s["fields"]["subjects.a.expression"] = field("被风逗出自然笑意")
    s["fields"]["scene"] = field({"description":"雨后屋顶，风吹白衬衫靠向脸","controls":{
        "event_beat":{"id":"gust","event":"阵风吹起白衬衫","phase":"in_progress",
                      "cue":"object:shirt","affected":["object:clip"],"evidence":"白布朝脸翻起"},
        "causal_actions":[action("shield","shield_free_hand","防止白布遮住脸",
                                 hand="left",target="object:shirt",hand_contact="free"),
                          action("grip","hold","收衣动作尚未完成，需要稳住布夹",
                                 hand="right",target="object:clip"),
                          action("turn","turn_head","避开掠来的布边",head_direction="right"),
                          action("look","look","留意靠近的布边",target="object:shirt"),
                          action("smile","express","被风逗笑",mouth="smile")],
        "element_duties":[{"anchor":"face","role":"primary","reason":"反应优先"},
                          {"anchor":"shirt","role":"support","reason":"触发"},
                          {"anchor":"clip","role":"support","reason":"未完成的任务"}]
    }})
    return s


class CausalCoordinationTest(unittest.TestCase):
    def test_parallel_held_props_cannot_pass_gate_by_adding_decorative_duty_reasons(self):
        original = rooftop()
        original["production"]["blocking"]["actors"]["a"]["phase"] = "hold"
        original["fields"]["scene"] = field({"controls":{"element_duties":declared_duties()}})
        rc, permissive = cli(original,gate=False)
        self.assertEqual(rc,0,permissive)
        self.assertEqual(permissive["coordination_status"],"needs_review")
        self.assertIn("HARMONY_PROP_CAUSAL_REVIEW",{x["code"] for x in permissive["issues"]})
        rc, gated = cli(original)
        self.assertEqual(rc,2,gated)
        self.assertFalse(gated["prompt"])
        self.assertIsNone(gated["scene"])
        self.assertEqual(gated["source_trace"]["status"], "omitted")
        code, explicit = cli(original, include_source=True)
        self.assertEqual(code, 2, explicit)
        self.assertFalse(explicit["prompt"])
        self.assertEqual(explicit["scene"],permissive["scene"])
        self.assertEqual(explicit["scene"]["production"],original["production"])

    def test_declared_single_event_and_reactions_pass_all_prompt_routes(self):
        s = wind_scene()
        original = deepcopy(s)
        for style in ("full","compact","legacy"):
            rc, result = cli(s,style=style)
            self.assertEqual(rc,0,result)
            self.assertEqual(result["coordination_status"],"ready")
            for phrase in ("白衬衫","左手","右手","防止白布遮住脸","被风逗笑"):
                self.assertIn(phrase,result["prompt"])
            self.assertNotIn("causal_actions",result["prompt"])
            self.assertNotIn("object:shirt",result["prompt"])
        self.assertEqual(s,original)
        review = frame_review_plan(s)
        event = next(x for x in review["requirements"] if x["id"]=="harmony.event")
        self.assertTrue(event["evidence_required"])
        self.assertEqual(len(event["expected"]["causal_actions"]),5)
        self.assertFalse(review["media_read"])

    def test_explicit_conflicts_in_hand_direction_gaze_and_mouth(self):
        changes = (
            ("hands", {"right":"object:clip","left":"object:shirt"}, "HARMONY_CAUSAL_HAND_CONFLICT"),
            ("head_direction", "left", "HARMONY_CAUSAL_HEAD_CONFLICT"),
            ("target", "object:clip", "HARMONY_CAUSAL_GAZE_CONFLICT"),
            ("mouth", "parted", "HARMONY_CAUSAL_MOUTH_CONFLICT"),
        )
        for key,value,expected in changes:
            with self.subTest(key=key):
                s = wind_scene()
                actor = s["production"]["blocking"]["actors"]["a"]
                if key=="hands":
                    actor[key] = value
                elif key=="target":
                    actor["gaze"][key] = value
                    s["fields"]["subjects.a.gaze"] = field({"target":value})
                elif key=="mouth":
                    actor["gaze"][key] = value
                    s["fields"]["scene"]["value"]["controls"]["causal_actions"][-1]["mouth"] = "closed"
                else:
                    actor["gaze"][key] = value
                rc, result = cli(s)
                self.assertEqual(rc,2,result)
                self.assertEqual(result["coordination_status"],"blocked")
                self.assertIn(expected,{i["code"] for i in result["issues"]})

    def test_free_hand_requires_explicit_evidence_not_absent_mapping(self):
        s=wind_scene()
        del s["fields"]["scene"]["value"]["controls"]["causal_actions"][0]["hand_contact"]
        rc,result=cli(s,gate=False)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"needs_review")
        self.assertIn("HARMONY_CAUSAL_CONTACT_REVIEW",{i["code"] for i in result["issues"]})
        s["fields"]["scene"]["value"]["controls"]["causal_actions"][0]["hand_contact"]="free"
        s["fields"]["scene"]["value"]["controls"]["event_beat"]["affected"]=["object:clip"]
        rc,result=cli(s)
        self.assertEqual(rc,0,result)

    def test_event_physical_target_must_bind_to_cue_or_affected_entity(self):
        s=wind_scene()
        del s["fields"]["scene"]["value"]["controls"]["event_beat"]["affected"]
        s["fields"]["scene"]["value"]["controls"]["causal_actions"][0]["hand_contact"]="free"
        rc,result=cli(s,gate=False)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"needs_review")
        self.assertIn("HARMONY_CAUSAL_TARGET_REVIEW",{i["code"] for i in result["issues"]})
        s["fields"]["scene"]["value"]["controls"]["event_beat"]["affected"]=["object:clip"]
        rc,result=cli(s)
        self.assertEqual(rc,0,result)

    def test_gaze_at_excluded_known_entity_needs_explicit_offscreen_scope(self):
        s=wind_scene()
        controls=s["fields"]["scene"]["value"]["controls"]
        controls["event_beat"]["affected"]=["object:clip"]
        controls["causal_actions"][0]["hand_contact"]="free"
        s["production"]["blocking"]["objects"]["city"]={"kind":"prop","label":"远方物件"}
        s["production"]["blocking"]["actors"]["a"]["gaze"]["target"]="object:city"
        s["fields"]["subjects.a.gaze"]=field({"target":"object:city"})
        look=controls["causal_actions"][3]
        look["target"]="object:city"
        s["fields"]["framing"]=field({"shot":"中景","excluded":["object:city"]})
        rc,result=cli(s,gate=False)
        self.assertEqual(rc,0,result)
        self.assertIn("HARMONY_CAUSAL_GAZE_SCOPE_REVIEW",{i["code"] for i in result["issues"]})
        look["gaze_scope"]="offscreen"
        rc,result=cli(s)
        self.assertEqual(rc,0,result)
        look["gaze_scope"]="visible"
        rc,result=cli(s)
        self.assertEqual(rc,2,result)
        self.assertIn("HARMONY_CAUSAL_GAZE_SCOPE_CONFLICT",{i["code"] for i in result["issues"]})

    def test_unknown_contact_is_review_not_proven_free_or_conflict(self):
        s = wind_scene()
        del s["production"]["blocking"]["actors"]["a"]["hands"]
        rc, permissive = cli(s,gate=False)
        self.assertEqual(rc,0,permissive)
        self.assertEqual(permissive["coordination_status"],"needs_review")
        self.assertIn("HARMONY_CAUSAL_CONTACT_REVIEW",{i["code"] for i in permissive["issues"]})
        rc, gated = cli(s)
        self.assertEqual(rc,2,gated)
        self.assertFalse(gated["prompt"])
        s["production"]["blocking"]["actors"]["a"]["hands"] = {}
        rc, result=cli(s)
        self.assertEqual(rc,2,result)
        self.assertIn("HARMONY_CAUSAL_HAND_CONFLICT",{i["code"] for i in result["issues"]})

    def test_clear_own_parallel_task_can_keep_second_prop(self):
        s = rooftop()
        s["production"]["blocking"]["actors"]["a"]["phase"] = "hold"
        s["fields"]["scene"] = field({"controls":{"element_duties":declared_duties(),
            "causal_actions":[action("laundry","operate","完成收衣",kind="parallel_task",
                                     target="object:clip",hand="right"),
                              action("flowers","carry","准备把捡起的花带回室内",kind="parallel_task",
                                     target="object:jar",hand="left")]}})
        rc, result = cli(s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"ready")
        self.assertIn("插花玻璃罐",result["prompt"])

    def test_event_cue_and_visible_reaction_are_checked(self):
        for kind in ("unknown_event","hidden_cue","hidden_hand"):
            with self.subTest(kind=kind):
                s = wind_scene()
                if kind=="unknown_event":
                    s["fields"]["scene"]["value"]["controls"]["causal_actions"][0]["event"]="other"
                    expected = "HARMONY_CAUSAL_EVENT_CONFLICT"
                elif kind=="hidden_cue":
                    s["fields"]["framing"]=field({"shot":"中景","excluded":["object:shirt"]})
                    # Isolate the causal check from independent layout attention/keep checks.
                    layout = s["fields"]["layout"]["value"]
                    layout["anchors"] = [a for a in layout["anchors"] if a["id"]!="shirt"]
                    layout["attention"].remove("shirt")
                    s["fields"]["scene"]["value"]["controls"]["element_duties"] = [
                        a for a in s["fields"]["scene"]["value"]["controls"]["element_duties"] if a["anchor"]!="shirt"]
                    expected = "HARMONY_CAUSAL_HIDDEN_CUE"
                else:
                    s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"partial","parts":["face","right_hand"]}}})
                    expected = "HARMONY_CAUSAL_OUTSIDE_FRAME"
                rc,result=cli(s)
                self.assertNotEqual(rc,0,result)
                self.assertIn(expected,{i["code"] for i in result["issues"]})

    def test_causal_cue_and_visible_hand_target_survive_crop_protection(self):
        from ds.global_scene_controls import story_cue_anchor_ids
        from ds.global_layout_controls import layout_for_global_prompt
        s=wind_scene()
        for anchor in s["fields"]["layout"]["value"]["anchors"]:
            anchor["keep"]=False
        self.assertTrue({"shirt","clip"} <= story_cue_anchor_ids(s["fields"]))
        visible = {r["id"]:r for r in layout_for_global_prompt(s)["anchors"]}
        self.assertTrue(visible["shirt"]["keep"])
        self.assertTrue(visible["clip"]["keep"])

    def test_anchor_and_exact_object_binding_refer_to_same_event_cue(self):
        s=wind_scene()
        s["fields"]["layout"]["value"]["controls"]={"bindings":{"shirt":"object:shirt","clip":"object:clip"}}
        e=s["fields"]["scene"]["value"]["controls"]["event_beat"]
        e["cue"]="anchor:shirt"
        e["affected"]=["anchor:clip"]
        rc,result=cli(s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"ready")

    def test_smile_does_not_imply_open_lips_or_visible_teeth(self):
        s=wind_scene()
        s["production"]["blocking"]["actors"]["a"]["gaze"]["mouth"]="closed"
        rc,result=cli(s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"ready")

    def test_carry_cannot_be_grounded_only_in_declared_light_touch(self):
        s=rooftop()
        s["production"]["blocking"]["actors"]["a"]={"phase":"hold","hands":{"right":"object:clip"},
            "contacts":[{"part":"left_hand","target":"object:jar","mode":"touch"}]}
        s["fields"]["scene"] = field({"controls":{"element_duties":declared_duties(),
            "causal_actions":[action("laundry","operate","完成收衣",kind="parallel_task",target="object:clip",hand="right"),
                              action("flowers","carry","把花带回室内",kind="parallel_task",target="object:jar",hand="left")]}})
        rc,result=cli(s)
        self.assertEqual(rc,2,result)
        self.assertIn("HARMONY_CAUSAL_CONTACT_MODE_CONFLICT",{i["code"] for i in result["issues"]})

    def test_light_touch_is_not_proof_of_holding_but_explicit_stabilizing_is(self):
        s=rooftop()
        s["production"]["blocking"]["actors"]["a"]={"phase":"hold","hands":{"right":"object:clip"},
            "contacts":[{"part":"left_hand","target":"object:jar","mode":"touch"}]}
        s["fields"]["scene"] = field({"controls":{"element_duties":declared_duties(),
            "causal_actions":[action("laundry","operate","完成收衣",kind="parallel_task",target="object:clip",hand="right"),
                              action("flowers","hold","稳住罐身",kind="parallel_task",target="object:jar",hand="left")]}})
        rc,result=cli(s,gate=False)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"needs_review")
        self.assertIn("HARMONY_CAUSAL_CONTACT_MODE_REVIEW",{i["code"] for i in result["issues"]})
        rc,result=cli(s)
        self.assertEqual(rc,2,result)
        self.assertFalse(result["prompt"])
        contact=s["production"]["blocking"]["actors"]["a"]["contacts"][0]
        for extra in ({"role":"stabilize"},{"grip":"fingertip_press"}):
            with self.subTest(extra=extra):
                contact.update(extra)
                rc,result=cli(s)
                self.assertEqual(rc,0,result)
                for key in extra:
                    del contact[key]
        s["fields"]["scene"]["value"]["controls"]["causal_actions"][1]["action"]="operate"
        rc,result=cli(s)
        self.assertEqual(rc,0,result)

    def test_explicit_visible_entity_cannot_be_offscreen_gaze_without_layout_anchor(self):
        for nested in (False, True):
            with self.subTest(nested=nested):
                s=wind_scene()
                look=s["fields"]["scene"]["value"]["controls"]["causal_actions"][3]
                s["production"]["blocking"]["objects"]["city"]={"kind":"prop","label":"远方标志"}
                s["production"]["blocking"]["actors"]["a"]["gaze"]["target"]="object:city"
                s["fields"]["subjects.a.gaze"]=field({"target":"object:city"})
                look.update(target="object:city",gaze_scope="offscreen")
                visible={"visible":["object:city"]}
                s["fields"]["framing"]=field({"shot":"中景",**({"controls":visible} if nested else visible)})
                rc,result=cli(s)
                self.assertEqual(rc,2,result)
                self.assertEqual(result["coordination_status"],"blocked")
                self.assertIn("HARMONY_CAUSAL_GAZE_SCOPE_CONFLICT",{i["code"] for i in result["issues"]})

    def test_core_alias_without_pose_shares_typed_face_and_head_facts(self):
        from test_prompt_ingress_audit import core_scene
        for namespace in ("character","subjects.main"):
            for axis,value,kind,expected,args in (
                ("mouth_expression",{"state":"parted"},"express","HARMONY_CAUSAL_MOUTH_CONFLICT",{"mouth":"closed"}),
                ("gaze",{"target":"camera:lens","head_direction":"left"},"turn_head","HARMONY_CAUSAL_HEAD_CONFLICT",{"head_direction":"right"}),
            ):
                with self.subTest(namespace=namespace,axis=axis):
                    s=core_scene()
                    s["fields"]={path.replace("subjects.a",namespace):v for path,v in s["fields"].items()}
                    s["fields"][f"{namespace}.{axis}"]=field(value)
                    s["fields"]["scene"]=field({"controls":{"causal_actions":[{
                        "id":"reaction","subject":"main","kind":"parallel_task","action":kind,
                        "motivation":"明确反应状态",**args}]}})
                    rc,result=cli(s)
                    self.assertEqual(rc,2,result)
                    self.assertIn(expected,{i["code"] for i in result["issues"]})

    def test_unique_named_cue_protected_in_compact_report_and_preflight(self):
        from ds.global_layout_controls import layout_for_global_prompt, global_layout_report
        from ds.render_preflight import preflight_render
        s=wind_scene()
        layout=s["fields"]["layout"]["value"]
        shirt=next(r for r in layout["anchors"] if r["id"]=="shirt")
        shirt.update(id="shirt-box",keep=False)
        layout["attention"].remove("shirt")
        for row in s["fields"]["scene"]["value"]["controls"]["element_duties"]:
            if row["anchor"]=="shirt":
                row["anchor"]="shirt-box"
        rc,result=cli(s)
        self.assertEqual(rc,0,result)
        self.assertIn("shirt-box",global_layout_report(s)["required_anchor_ids"])
        kept=next(r for r in layout_for_global_prompt(s)["anchors"] if r["id"]=="shirt-box")
        self.assertTrue(kept["keep"])
        s["production"]["delivery"]={"count":1,"independent":True,"width_px":1200,"height_px":800}
        backend={"name":"offline","evidence":"declared","sizes":[{"width_px":1200,"height_px":800}],
                 "layout_controls":{"evidence":"declared","features":{"regions":"conditioned"}}}
        report=preflight_render(s,backend,layout_policy={"regions":"required"})
        self.assertTrue(report["ok"],report)
        regions=report["layout_preflight"]["handoff"]["regions"]
        self.assertTrue(next(r for r in regions if r["id"]=="shirt-box")["keep"])

    def test_ambiguous_or_reflected_anchor_not_assumed_direct_cue(self):
        for reflection in (False,True):
            with self.subTest(reflection=reflection):
                s=wind_scene()
                layout=s["fields"]["layout"]["value"]
                shirt=next(r for r in layout["anchors"] if r["id"]=="shirt")
                shirt.update(id="shirt-box",keep=False)
                layout["attention"].remove("shirt")
                s["fields"]["scene"]["value"]["controls"]["element_duties"]=[
                    r for r in s["fields"]["scene"]["value"]["controls"]["element_duties"] if r["anchor"]!="shirt"]
                if reflection:
                    layout["controls"]={"bindings":{"shirt-box":"reflection:object:shirt"}}
                else:
                    layout["anchors"].append({**deepcopy(shirt),"id":"shirt-other","box":[.06,.71,.12,.12]})
                rc,result=cli(s,gate=False)
                self.assertEqual(rc,0,result)
                self.assertEqual(result["coordination_status"],"needs_review")
                self.assertIn("HARMONY_CAUSAL_BINDING_REVIEW",{i["code"] for i in result["issues"]})
                layout["controls"]={"bindings":{"shirt-box":"object:shirt"}}
                rc,result=cli(s)
                self.assertEqual(rc,0,result)

    def test_static_and_untyped_legacy_remain_compatible(self):
        for s in (make_scene("scene"), portrait()):
            rc,result=cli(s)
            self.assertEqual(rc,0,result)
            self.assertEqual(result["coordination_status"],"ready")
            self.assertFalse(any(i["code"].startswith("HARMONY_CAUSAL") for i in result["issues"]))
        # No asserted action stage, event or visible competing focus; legacy
        # free-form motive is not proven causality, but remains compatible.
        s=rooftop()
        del s["fields"]["layout"]
        s["fields"]["scene"] = field({"controls":{"element_duties":[
            {"object":"clip","role":"support","reason":"说明收衣"},
            {"object":"jar","role":"context","reason":"把花带回室内"}]}})
        rc,result=cli(s)
        self.assertEqual(rc,0,result)
        self.assertEqual(result["coordination_status"],"ready")
        self.assertIn("HARMONY_CAUSAL_UNASSESSED",{i["code"] for i in result["issues"]})
