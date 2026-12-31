"""Camera intent preserves independent height, pitch, and focal axes."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.goal_claims import goal_claims
from ds.intent_planner import plan_intent
from ds.shot_semantics import camera_axes
from ds.goal_semantics import goal_literal_issues
from ds.optics import validate_camera
from ds.workflow import WorkflowError
from copy import deepcopy


class CameraControlTests(unittest.TestCase):
    def test_relative_waist_height_and_level_pitch_keep_independent_evidence(self):
        t = "女生在公园，相机比她的腰略低，镜头不仰也不俯，取全身，竖幅九比十六"
        p = plan_intent(t,_include_choices=False)
        scene = p["candidates"][0]["scene"]
        a = camera_axes(scene["fields"].get("camera.angle",{}).get("value"))
        self.assertIsNotNone(a)
        self.assertEqual((a.height,a.direction,a.degrees),("略低于腰","level",0))
        self.assertEqual(scene["fields"]["framing"]["value"],"全身")
        self.assertEqual(scene["fields"]["aspect_ratio"]["value"],"9:16")
        self.assertTrue(all(t[c.start:c.end]==c.token for c in goal_claims(scene)))
        self.assertEqual({c.token for c in goal_claims(scene) if c.path=="camera.angle"},{"相机比她的腰略低","镜头不仰也不俯"})
        r=create_portraits(t)
        self.assertEqual(r["delivery_status"],"ready")
        sc=r["options"][0]["scene"]
        compiled=compile_scene(sc,delivery=True)
        self.assertTrue(compiled["ok"])
        self.assertIn("略低于",compiled["prompt"])
        wrong=deepcopy(sc)
        wrong["fields"]["camera.angle"]["value"]="眼高机位，镜头水平"
        self.assertTrue(goal_literal_issues(wrong))

    def test_numerical_pitch_and_height_survive_strict_delivery(self):
        for phrase, expected_height, direction, degrees in (
            ("相机降低到腰部，镜头保持水平","腰","level",0),
            ("低机位，镜头向上十五度","低","up",15),
            ("高机位俯拍二十度","高","down",20),
            ("高机位俯拍２０度","高","down",20),
            ("高机位俯拍一百二度","高","down",120),
            ("高机位俯拍一百零二度","高","down",102),
            ("腰高机位，镜头向上15.1234567度","腰","up",15.1234567),
        ):
            with self.subTest(phrase=phrase):
                brief="女生在公园，全身，"+phrase
                result=create_portraits(brief)
                self.assertEqual(result["delivery_status"],"ready")
                scene=result["options"][0]["scene"]
                a=camera_axes(scene["fields"]["camera.angle"]["value"])
                self.assertEqual((a.height,a.direction,a.degrees),(expected_height,direction,degrees))
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                self.assertTrue(all(brief[c.start:c.end]==c.token for c in goal_claims(scene)))
                altered=deepcopy(scene)
                altered["fields"]["camera.orientation"]={"status":"specified","value":{"pitch_deg":-35 if direction!="down" else 35}}
                self.assertTrue(validate_camera(altered["fields"]))

    def test_explicit_physical_focal_keeps_scope_and_numeric_span(self):
        t="女生在公园，全身，相机焦距50mm"
        sc=create_portraits(t)["options"][0]["scene"]
        self.assertEqual(sc["fields"]["camera.lens_mm"]["value"],50)
        claim=next(c for c in goal_claims(sc) if c.path=="camera.lens_mm")
        self.assertEqual(t[claim.start:claim.end],"50")
        self.assertTrue(compile_scene(sc,delivery=True)["ok"])

    def test_actual_aspect_label_not_quoted_aspect(self):
        t="场景：墙上写着“画幅：4:5”的书店。人物：女生。实际画幅：9:16。"
        r=create_portraits(t)
        self.assertEqual(r["delivery_status"],"ready")
        sc=r["options"][0]["scene"]
        self.assertEqual(sc["fields"]["aspect_ratio"]["value"],"9:16")
        self.assertIn("画幅：4:5",sc["fields"]["scene"]["value"])
        claims=[c for c in goal_claims(sc) if c.path=="aspect_ratio"]
        self.assertEqual([(c.token,c.value) for c in claims],[("9:16","9:16")])
        self.assertTrue(compile_scene(sc,delivery=True)["ok"])

    def test_unresolved_or_invalid_relative_and_quantitative_controls_never_ready(self):
        for phrase in ("相机比她的腰低两厘米", "镜头向上约十五度"):
            with self.subTest(phrase=phrase):
                brief="女生在公园，全身，"+phrase
                plan=plan_intent(brief,_include_choices=False)
                self.assertTrue(plan["questions"] or plan["conflicts"])
                self.assertEqual(plan["request"]["text"],brief)
                self.assertTrue(any(x["text"]==phrase and x["state"]=="needs_review" for x in plan["fact_receipt"]["spans"]))
                try:
                    report=create_portraits(brief)
                except WorkflowError as exc:
                    self.assertEqual(exc.code,"shot_unavailable")
                else:
                    self.assertNotEqual(report["delivery_status"],"ready")
        scene=create_portraits("女生在公园，全身")["options"][0]["scene"]
        scene["goal"]="女生在公园，全身，镜头向上九十二度"
        self.assertTrue(goal_literal_issues(scene))
