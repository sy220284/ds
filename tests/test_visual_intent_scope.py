"""R1 regression: bounded source-owned frame axes, predicates and local crop scope."""
import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent
from ds.workflow import WorkflowError


class VisualIntentScopeTests(unittest.TestCase):
    def test_full_figure_far_distance_is_compatible(self):
        for expression in ("全身远景", "远景全身", "全身，远景", "景别：全身远景", "全身远景横幅16:9"):
            with self.subTest(expression=expression):
                text = "女生在海边，" + expression + "，横幅16:9"
                report = create_portraits(text, count=2)
                self.assertEqual(report["delivery_status"], "ready")
                for option in report["options"]:
                    scene = option["scene"]
                    framing = scene["fields"]["framing"]["value"]
                    self.assertIn("全身", framing)
                    self.assertIn("远景", framing)
                    self.assertEqual(scene["fields"]["layout"]["value"]["anchors"][0]["role"], "人物全身")
                    self.assertLessEqual(scene["fields"]["layout"]["value"]["anchors"][0]["box"][3], .4)
                    self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_conflicting_body_scopes_are_still_rejected(self):
        for expression in ("全身半身", "全身，半身", "景别：全身，半身"):
            with self.subTest(expression=expression):
                self.assertTrue(plan_intent("女生在海边，" + expression)["conflicts"])

    def test_known_predicate_does_not_become_environment(self):
        text = "女生在朱红色鸟居长廊中漫步，斜射阳光，竖幅4:5"
        plan = plan_intent(text)
        fields = plan["candidates"][0]["scene"]["fields"]
        self.assertIn("朱红色鸟居长廊", fields["scene"]["value"])
        self.assertNotIn("漫步", fields["scene"]["value"])
        self.assertEqual(fields["subjects.a.action"]["value"], "漫步")
        fact = next(s for s in plan["fact_receipt"]["spans"] if "漫步" in s["text"])
        self.assertIn("subjects.a.action", fact["paths"])
        self.assertNotIn("scene", fact["paths"])
        self.assertFalse(any("漫步" in q.get("text", "") for q in plan["questions"]))

    def test_known_actor_predicate_punctuation_equivalence(self):
        for tail, axis in (
            ("手里拿着一本书", "hand_gesture"), ("手里拿着一部手机", "hand_gesture"),
            ("走路", "action"), ("行走", "action"), ("走过平台", "action"),
            ("侧脸", "head_pose"), ("望向窗外", "gaze"),
        ):
            for punct in ("", "，"):
                with self.subTest(tail=tail, punct=punct):
                    text = f"窗边，女生{punct}{tail}，4:5"
                    plan = plan_intent(text)
                    fields = plan["candidates"][0]["scene"]["fields"]
                    self.assertEqual(fields["subjects.a."+axis]["value"], tail)
                    self.assertFalse(plan["questions"], plan["questions"])

    def test_local_small_book_or_phone_half_body_support(self):
        for literal in ("手里拿着一本书", "手里拿着一部手机"):
            for punct in ("", "，"):
                with self.subTest(literal=literal, punct=punct):
                    report = create_portraits(f"旧公寓窗边，女生{punct}{literal}，半身，4:5", direction="hard-light-low-key")
                    scene = report["options"][0]["scene"]
                    self.assertEqual(scene["fields"]["subjects.a.hand_gesture"]["value"], literal)
                    self.assertEqual(report["delivery_status"], "ready")
                    self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                    self.assertIn("持物手与物件完整入画", report["options"][0]["prompt"])

    def test_disjoint_light_residual_does_not_disable_confirmable_local_crop(self):
        report = create_portraits("旧公寓窗边，女生，手里拿着一本书，斜射阳光，半身，4:5")
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        self.assertTrue(any(q["text"]=="斜射阳光" for q in report["questions"]))
        scene = report["options"][0]["scene"]
        self.assertIn("持物手与物件完整入画", report["options"][0]["prompt"])
        self.assertFalse(compile_scene(scene, delivery=True)["ok"])

    def test_local_reading_and_seated_hold(self):
        for text, axis, value in (
            ("女生，窗边，坐着，手里拿着一本书，半身，4:5", "hand_gesture", "手里拿着一本书"),
            ("女生，窗边，坐着，阅读书本，半身，4:5", "action", "阅读书本"),
        ):
            with self.subTest(text=text):
                r = create_portraits(text)
                self.assertEqual(r["delivery_status"],"ready")
                scene = r["options"][0]["scene"]
                self.assertEqual(scene["fields"]["subjects.a."+axis]["value"],value)
                self.assertEqual(scene["fields"]["subjects.a.pose"]["value"],"坐着")
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                prompt=r["options"][0]["prompt"]
                if axis=="action":
                    self.assertIn("书本与阅读关系完整入画",prompt)
                    self.assertNotIn("持物手",prompt)
                    self.assertNotIn("看向画外",prompt)
                else:
                    self.assertIn("持物手与物件完整入画",prompt)

    def test_local_crop_preserves_large_or_hidden_or_unknown_blockers(self):
        for text in (
            "窗边，女生，撑透明伞，半身",
            "窗边，女生，手里拿着一本书，双手出画，半身",
            "窗边，女生，手里拿着一本书，未知复杂手势，半身",
            "窗边，女生，手里拿着一本书，奔跑，半身",
        ):
            with self.subTest(text=text):
                with self.assertRaises(WorkflowError):
                    create_portraits(text)

    def test_unrelated_portrait_residual_stays_unconfirmed(self):
        p=plan_intent("女生，窗边，电影里那种难以言说的感受")
        self.assertTrue(p["questions"])
        self.assertIn("难以言说","".join(x.get("text","") for x in p["questions"]))

    def test_embedded_and_negated_predicates_never_become_affirmative(self):
        for text in ("窗边，女生不要望向窗外，4:5","窗边，女生不行走，4:5",
                     "窗边，女生，海报上写有“手里拿着一本书”，4:5"):
            with self.subTest(text=text):
                p=plan_intent(text)
                fields=p["candidates"][0]["scene"]["fields"]
                self.assertFalse(any(fields.get("subjects.a."+axis,{}).get("source")=="intent:literal"
                                     for axis in ("action","gaze","hand_gesture")))

    def test_unknown_compound_predicate_after_place_remains_residual(self):
        text="女生在朱红色鸟居长廊中看书又漫步，4:5"
        p=plan_intent(text)
        fields=p["candidates"][0]["scene"]["fields"]
        self.assertIn("朱红色鸟居长廊",fields["scene"]["value"])
        self.assertNotIn("看书又",fields["scene"]["value"])
        self.assertNotIn("subjects.a.action",fields)
        self.assertTrue(any("看书又漫步" in q.get("text", "") for q in p["questions"]))

    def test_local_seated_pose_is_not_an_unbounded_action_witness(self):
        from copy import deepcopy
        from ds.portrait_motion import local_object_capture
        scene=create_portraits("窗边，女生，手里拿着一本书，半身")["options"][0]["scene"]
        modified=deepcopy(scene)
        modified["fields"]["subjects.a.pose"]={"status":"specified","value":"坐在木椅上又站起来走路"}
        self.assertIsNone(local_object_capture(modified,"a"))

    def test_compound_distance_remains_author_intent_through_consumers(self):
        from copy import deepcopy
        from ds.composition_policy import classify_scene
        scene=create_portraits("女生在海边，横幅16:9，全身远景")["options"][0]["scene"]
        self.assertEqual(classify_scene(scene)["role"],"environment_establishing")
        contradictory=deepcopy(scene)
        contradictory["fields"]["framing"]["value"]="全身全景"
        result=compile_scene(contradictory,delivery=True)
        self.assertFalse(result["ok"],result)
        self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in result["issues"]})

    def test_saved_pending_plan_and_create_share_disjoint_capture_admission(self):
        from ds.intent_planner import apply_plan
        from ds.shot_options import shot_options
        p=plan_intent("窗边，女生，手里拿着一本书，斜射阳光，半身，4:5")
        brief=apply_plan(p,"literal")
        report=shot_options(brief,expand=True)
        self.assertTrue(report["options"])
        selected=shot_options(brief,expand=True,select=report["options"][0]["id"])
        self.assertFalse(compile_scene(selected,delivery=True)["ok"])

    def test_disjoint_residual_requires_exact_source_scope_not_light_keyword(self):
        from ds.author_facts import residual_blocks_local_capture
        p=plan_intent("窗边，女生，手里拿着一本书，斜射阳光，半身")
        q=p["questions"][0]
        self.assertFalse(residual_blocks_local_capture([q]))
        self.assertTrue(residual_blocks_local_capture([{"path":"request","text":"斜射阳光"}]))
        self.assertTrue(residual_blocks_local_capture([{**q,"clause":"斜射阳光中的不明手势"}]))
        self.assertTrue(residual_blocks_local_capture([{**q,"span":[1,4]}]))

    def test_epistemic_unknown_is_not_an_affirmative_exclusion(self):
        text="窗边，女生，手里拿着一本书，不明手势，半身"
        p=plan_intent(text)
        fields=p["candidates"][0]["scene"]["fields"]
        self.assertNotIn("不明手势",str(fields.get("negative","")))
        self.assertTrue(any(q.get("text")=="不明手势" for q in p["questions"]))
        with self.assertRaises(WorkflowError):
            create_portraits(text)
