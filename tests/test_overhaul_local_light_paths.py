"""Explicit local shadow and transmission relations without invented light paths."""
from copy import deepcopy
import json
import unittest

from test_cli import run_cli
from ds.intent_planner import plan_intent
from ds.semantic_facts import candidate_value_matches

BASE = "女生在窗边，"
MIXED = BASE + "窗光柔和照亮脸部，墙上投下轮廓清晰的硬阴影"


def cli(*args, data=None):
    r = run_cli(*args, "--json", data=json.dumps(data, ensure_ascii=False) if data is not None else None)
    return r.returncode, json.loads(r.stdout)


def create(brief):
    code, result = cli("create", brief, "--count", "1")
    if code:
        raise AssertionError(result)
    return result


class LocalLightPaths(unittest.TestCase):
    def test_soft_face_light_and_unspecified_hard_shadow_on_wall_are_independent(self):
        output = create(MIXED)
        self.assertEqual(output["delivery_status"], "ready", output["questions"])
        option = output["options"][0]
        scene = option["scene"]
        field = scene["fields"]["light"]
        self.assertEqual(field["value"], "窗光柔和照亮脸部；墙上投下轮廓清晰的硬阴影")
        self.assertIn("光线："+field["value"], option["prompt"])
        self.assertNotIn("补充画面要求：墙上", option["prompt"])
        p = plan_intent(MIXED, _include_choices=False)
        facts = [r for r in p["semantic_facts"]["facts"] if r["axis"] in ("shadow","light.receiver")]
        self.assertEqual(len(facts), 2, facts)
        self.assertIn({"receiver":"wall","edge":"hard"}, [r["canonical"] for r in facts])
        self.assertIn({"receiver":"face","source_id":"window_light","quality":"soft"}, [r["canonical"] for r in facts])
        for fact in facts:
            self.assertEqual(MIXED[slice(*fact["span"])], fact["raw"])
            self.assertTrue(candidate_value_matches(fact,field))
        shadow = next(r for r in facts if r["axis"]=="shadow")
        forged = deepcopy(shadow)
        forged["canonical"]["source_id"] = "window_light"
        self.assertFalse(candidate_value_matches(forged,field))
        # Even a declared source may make two visual effects with different
        # local receiver/occluder geometry; do not guess a sole emitter.
        explicit=BASE+"主光柔和照亮脸部，主光在墙上投下硬阴影"
        self.assertEqual(create(explicit)["delivery_status"],"ready")
        self.assertFalse(plan_intent(explicit,_include_choices=False)["conflicts"])

    def test_declared_caster_or_light_source_remains_distinct(self):
        for raw, canonical in (
            ("窗框在墙上投下硬阴影", {"receiver":"wall","edge":"hard","occluder":"窗框"}),
            ("另一盏灯在墙上投下硬阴影", {"receiver":"wall","edge":"hard","source_id":"other_lamp"}),
            ("硬阴影落在墙上", {"receiver":"wall","edge":"hard"}),
        ):
            with self.subTest(raw=raw):
                brief = BASE+"窗光柔和照亮脸部，"+raw
                output = create(brief)
                self.assertEqual(output["delivery_status"],"ready")
                plan = plan_intent(brief, _include_choices=False)
                self.assertIn(canonical,[r["canonical"] for r in plan["semantic_facts"]["facts"] if r["axis"]=="shadow"])

    def test_transmitting_property_and_receiver_are_explicit_not_invented(self):
        for raw, opacity in (("阳光穿过半透明窗帘照亮脸部","translucent"),
                             ("阳光透过透明玻璃照亮脸部","transparent"),
                             ("阳光穿过窗帘照亮脸部",None)):
            brief=BASE+raw
            result=create(brief)
            self.assertEqual(result["delivery_status"],"ready",result["questions"])
            option=result["options"][0]
            self.assertEqual(option["scene"]["fields"]["light"]["value"],raw)
            p=plan_intent(brief,_include_choices=False)
            canonical=next(r["canonical"] for r in p["semantic_facts"]["facts"] if r["axis"]=="light.source")
            self.assertEqual(canonical.get("opacity"),opacity)
            self.assertEqual(canonical["kind"],"transmitted_path")
            self.assertEqual(canonical["receiver"],"face")
            self.assertEqual(canonical["source_id"],"sunlight")
            self.assertNotIn("窗光在窗面",option["prompt"])

    def test_inline_opaque_route_is_blocked_in_plan_and_strict_edit(self):
        brief=BASE+"阳光穿过不透明窗帘照亮脸部"
        p=plan_intent(brief,_include_choices=False)
        self.assertTrue(p["conflicts"],p)
        self.assertFalse(any(r["can_apply"] for r in p["candidates"]))
        code, _ = cli("create",brief,"--count","1")
        self.assertNotEqual(code,0)
        scene=create(BASE+"阳光穿过半透明窗帘照亮脸部")["options"][0]["scene"]
        from test_atlas_default_lifecycle import edits
        code, edited=edits(scene, changes={"light":"阳光穿过不透明窗帘照亮脸部"})
        self.assertEqual(code,0,edited)
        code, blocked=cli("compile","-","--delivery","--require-coordination","--handoff",data=edited)
        self.assertNotEqual(code,0,blocked)
        self.assertFalse(blocked["ok"])
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in blocked["issues"]))
        code,_=cli("confirm-intent","-","--accept-prose",data=edited)
        self.assertNotEqual(code,0)
        code, corrected=edits(edited, changes={"light":scene["fields"]["light"]["value"]})
        self.assertEqual(code,0,corrected)
        # Editing an authored literal changes its intent receipt even when
        # the value is corrected later. Confirm the corrected source before
        # asking for a new delivery receipt.
        code, corrected=cli("confirm-intent","-","--accept-prose",data=corrected)
        self.assertEqual(code,0,corrected)
        code, handoff=cli("compile","-","--delivery","--require-coordination","--handoff",data=corrected)
        self.assertEqual(code,0,handoff)
        from ds.frame_review import frame_review_plan
        self.assertTrue(frame_review_plan(corrected,handoff=handoff)["handoff_admission"]["prompt_replayed"])

    def test_unknown_other_surface_does_not_block_transmission_and_exact_opaque_does(self):
        scene=create(BASE+"阳光穿过窗帘照亮脸部")["options"][0]["scene"]
        for region, opacity, blocked in (("窗帘", .5, False),("另一扇窗帘",1,False),("窗帘",1,True)):
            with self.subTest(region=region,opacity=opacity):
                edited=deepcopy(scene)
                edited["fields"]["material"]={"status":"specified","value":{"controls":{"surfaces":[{
                    "id":"curtain","region":region,"material":"织物","opacity":opacity}]}}}
                code,result=cli("compile","-","--delivery","--require-coordination","--handoff",data=edited)
                self.assertEqual(bool(code),blocked,result)
                if blocked:
                    self.assertTrue(any(i["code"]=="GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT" for i in result["issues"]))
                else:
                    from ds.frame_review import frame_review_plan
                    self.assertTrue(frame_review_plan(edited,handoff=result)["handoff_admission"]["prompt_replayed"])

    def test_quoted_shadow_does_not_become_live_shadow_fact(self):
        p=plan_intent(BASE+"海报写着‘墙上投下轮廓清晰的硬阴影’。",_include_choices=False)
        self.assertFalse(any(r["axis"]=="shadow" for group in ("facts","unprojected_facts") for r in p["semantic_facts"][group]))
        p=plan_intent(BASE+"海报写着‘阳光穿过不透明窗帘照亮脸部’。",_include_choices=False)
        self.assertFalse(p["conflicts"])
        self.assertFalse(any(r["axis"]=="light.source" for group in ("facts","unprojected_facts") for r in p["semantic_facts"][group]))

    def test_ambiguous_bound_material_is_review_not_false_assertion(self):
        scene=create(BASE+"阳光穿过窗帘照亮脸部")["options"][0]["scene"]
        scene["fields"]["material"]={"status":"specified","value":{"controls":{"surfaces":[
            {"id":"front","region":"窗帘","material":"织物","opacity":1,"layer":"外层"},
            {"id":"rear","region":"窗帘","material":"织物","opacity":.5,"layer":"内层"}
        ]}}}
        code, result=cli("compile","-","--delivery","--require-coordination","--handoff",data=scene)
        self.assertNotEqual(code,0,result)
        self.assertTrue(any(i["code"]=="GLOBAL_LOOK_REGION_REVIEW_REQUIRED" for i in result["issues"]))
        self.assertFalse(any(i["code"]=="GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT" for i in result["issues"]))
