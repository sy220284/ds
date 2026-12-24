"""Authored hand-side literals must not become wardrobe or consume frame controls."""
import json
from pathlib import Path
import tempfile
import unittest

from ds.intent_planner import plan_intent
from test_method_cli import run

DENSE = ("一位20岁女生在天台穿砖红开衫右手托玻璃罐插三朵雏菊左手捏青绿衣夹，"
         "视线：看向左侧半身竖幅4:5，自然光")
HANDS = "右手托玻璃罐插三朵雏菊；左手捏青绿衣夹"


class DenseHandIntentTests(unittest.TestCase):
    def plan(self, text):
        rc, plan = run("plan", "--text", text, "--json")
        self.assertEqual(rc, 0, plan)
        self.assertFalse(plan["conflicts"], plan["conflicts"])
        self.assertTrue(plan["candidates"])
        scene = plan["candidates"][0]["scene"]
        self.assertEqual(scene["goal"], text)
        return plan, scene, {p: row["value"] for p, row in scene["fields"].items()}

    def test_exact_reported_dense_brief_routes_all_hand_and_camera_tokens(self):
        plan, scene, fields = self.plan(DENSE)
        self.assertEqual(fields["scene"], "在天台")
        self.assertEqual(fields["subjects.a.clothing"], "砖红开衫")
        self.assertEqual(fields["subjects.a.hand_gesture"], HANDS)
        self.assertEqual(fields["subjects.a.gaze"], "看向左侧")
        self.assertEqual(fields["framing"], "半身")
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertEqual(fields["light"], "自然光")
        self.assertIn("20岁", fields["subjects.a.appearance"])
        self.assertEqual(fields["subjects.a.hair"], "披肩散发")
        self.assertIsNone(fields.get("palette"))
        self.assertNotIn("production", scene)
        self.assertFalse(plan["questions"], plan["questions"])
        self.assertEqual({x["path"] for x in plan["candidates"][0]["next"]}, {"composition", "style"})
        self.assertIsNone(fields["composition"])
        self.assertIsNone(fields["style"])
        self.assertFalse(plan["candidates"][0]["ready"])
        self.assertTrue(plan["candidates"][0]["can_apply"])
        self.assertFalse(any(command.startswith("ds compile") for command in plan["next_commands"]))

    def test_variants_of_side_target_and_adjacent_subject_actions(self):
        for text, clothing, action, gaze in (
            ("女生穿砖红开衫右手托玻璃罐左手捏青绿衣夹看向右侧竖幅4:5半身",
             "砖红开衫", "右手托玻璃罐；左手捏青绿衣夹", "看向右侧"),
            ("女生；服装：砖红开衫，右手托着玻璃罐，左手捏住青绿衣夹；视线：看向左侧竖幅4:5半身",
             "砖红开衫", "右手托着玻璃罐；左手捏住青绿衣夹", "看向左侧"),
            ("女生；服装：砖红开衫右手托玻璃罐左手捏青绿衣夹；视线：看向右边半身竖幅4:5",
             "砖红开衫", "右手托玻璃罐；左手捏青绿衣夹", "看向右边"),
            ("女生；服装：砖红开衫，袖口：收紧右手托玻璃罐；看向左边半身竖幅4:5",
             "砖红开衫，袖口：收紧", "右手托玻璃罐", "看向左边"),
        ):
            with self.subTest(text=text):
                plan, scene, fields = self.plan(text)
                self.assertEqual(fields["subjects.a.clothing"], clothing)
                self.assertEqual(fields["subjects.a.hand_gesture"], action)
                self.assertEqual(fields["subjects.a.gaze"], gaze)
                self.assertEqual(fields["framing"], "半身")
                self.assertEqual(fields["aspect_ratio"], "4:5")
                self.assertFalse(plan["questions"], plan["questions"])
                self.assertNotIn("production", scene)

    def test_hands_scope_exact_owner_and_unbound_multiple_people(self):
        request = {"text": "右手托蓝色陶杯，左手握旧书，视线：看向右侧半身竖幅4:5",
                   "subjects": ["hero"], "profile": "portrait"}
        rc, plan = run("plan", "-", "--json", data=json.dumps(request, ensure_ascii=False))
        self.assertEqual(rc, 0, plan)
        fields = plan["candidates"][0]["scene"]["fields"]
        self.assertEqual(fields["subjects.hero.hand_gesture"]["value"], "右手托蓝色陶杯；左手握旧书")
        self.assertEqual(fields["subjects.hero.gaze"]["value"], "看向右侧")
        self.assertFalse(any(path.startswith("subjects.a.") for path in fields))
        self.assertFalse(plan["questions"], plan["questions"])
        request["subjects"] = ["a", "b"]
        rc, plan = run("plan", "-", "--json", data=json.dumps(request, ensure_ascii=False))
        self.assertEqual(rc, 0, plan)
        fields = plan["candidates"][0]["scene"]["fields"]
        for actor in ("a", "b"):
            self.assertIsNone(fields.get(f"subjects.{actor}.hand_gesture", {}).get("value"))
        self.assertTrue(any("唯一主体" in q["message"] for q in plan["questions"]))
        self.assertEqual(fields["aspect_ratio"]["value"], "4:5")

    def test_quoted_garment_and_negated_action_not_positive_gestures(self):
        for text, expected in (
            ('女生；服装：印有“右手托玻璃罐左手捏衣夹”的白衫，左手袖口银边；半身竖幅4:5',
             '印有“右手托玻璃罐左手捏衣夹”的白衫，左手袖口银边'),
            ('女生；服装：印有右手托玻璃罐图案的白衫；视线：看向左侧半身竖幅4:5',
             '印有右手托玻璃罐图案的白衫'),
        ):
            with self.subTest(text=text):
                _, scene, fields = self.plan(text)
                self.assertEqual(fields["subjects.a.clothing"], expected)
                self.assertIsNone(fields.get("subjects.a.hand_gesture"))
                self.assertEqual(fields["aspect_ratio"], "4:5")
                self.assertNotIn("production", scene)
        plan, _, fields = self.plan("女生；不要右手托玻璃罐；左手捏青绿衣夹")
        self.assertEqual(fields["subjects.a.hand_gesture"], "左手捏青绿衣夹")
        self.assertIn("不要右手托玻璃罐", fields["negative"])
        self.assertFalse(plan["questions"], plan["questions"])
        plan, _, fields = self.plan("女生右手不托玻璃罐左手捏青绿衣夹")
        self.assertIsNone(fields.get("subjects.a.hand_gesture"))
        self.assertTrue(plan["questions"])

    def test_incomplete_action_is_unresolved_instead_of_a_garment_or_invented_object(self):
        plan, _, fields = self.plan("女生穿砖红开衫右手托左手捏青绿衣夹，半身竖幅4:5")
        self.assertEqual(fields["subjects.a.clothing"], "砖红开衫")
        self.assertIsNone(fields.get("subjects.a.hand_gesture"))
        self.assertTrue(any("右手托" in q.get("text", "") for q in plan["questions"]))
        self.assertFalse(plan["candidates"][0]["ready"])

    def test_preview_suggestions_are_usable_and_do_not_fill_missing_axes(self):
        plan, scene, fields = self.plan(DENSE)
        for path in ("composition", "style"):
            with self.subTest(path=path):
                command = f"ds recommend scene.json --dimension {path} --limit 3 --json"
                self.assertIn(command, plan["next_commands"])
                rc, recommendation = run("recommend", "-", "--dimension", path, "--limit", "3", "--json",
                                         data=json.dumps(scene, ensure_ascii=False))
                self.assertEqual(rc, 0, recommendation)
                self.assertFalse(recommendation["applied"])
                self.assertTrue(any(row["status"] in ("ready", "conditional") for row in recommendation["results"]), recommendation)
                self.assertIsNone(fields[path])
        rc, drafted = run("apply-plan", "-", "--candidate", "literal", "--json",
                          data=json.dumps(plan, ensure_ascii=False))
        self.assertEqual(rc, 0, drafted)
        self.assertIsNone(drafted["fields"]["composition"]["value"])
        self.assertIsNone(drafted["fields"]["style"]["value"])
        # Only this test explicitly authors the remaining two decisions.
        with tempfile.TemporaryDirectory() as folder:
            patch = Path(folder) / "changes.json"
            patch.write_text(json.dumps({"composition":"人物偏右，左侧留白",
                                         "style":"自然纪实摄影"}, ensure_ascii=False), encoding="utf-8")
            rc, authored = run("revise", "-", "--changes", str(patch), "--json",
                              data=json.dumps(drafted, ensure_ascii=False))
        self.assertEqual(rc, 0, authored)
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                rc, compiled = run("compile", "-", "--prompt-style", style, "--json",
                                   data=json.dumps(authored, ensure_ascii=False))
                self.assertEqual(rc, 0, compiled)
                self.assertIn("右手托玻璃罐插三朵雏菊", compiled["prompt"])
                self.assertIn("左手捏青绿衣夹", compiled["prompt"])
                self.assertEqual(compiled["scene"]["fields"]["subjects.a.clothing"]["value"], "砖红开衫")
                self.assertEqual(compiled["scene"]["fields"]["subjects.a.hand_gesture"]["value"], HANDS)
                self.assertNotIn("production", compiled["scene"])

    def test_explicit_hand_gesture_lock_is_respected_on_existing_scene(self):
        scene = plan_intent({"text":"一位20岁女生；手势：右手握旧书",
                             "fields":{"subjects.a.hand_gesture":{"status":"specified",
                                                                  "value":"右手握旧书","locked":True}}})
        # The source's explicit exact field makes the prior action immutable.
        source = scene["candidates"][0]["scene"]
        result = plan_intent("右手托玻璃罐", scene=source)
        self.assertTrue(any(c["path"] == "subjects.a.hand_gesture" and c["code"] == "locked_field"
                            for c in result["conflicts"]), result["conflicts"])
        self.assertEqual(result["candidates"][0]["scene"]["fields"]["subjects.a.hand_gesture"],
                         source["fields"]["subjects.a.hand_gesture"])

    def test_bounded_up_down_direction_and_explicit_hand_label(self):
        for direction in ("上方", "下方", "左上方", "右下方"):
            with self.subTest(direction=direction):
                text = f"女生；手部动作：右手握不锈钢杯；视线：看向{direction}半身竖幅4:5"
                plan, _, fields = self.plan(text)
                self.assertEqual(fields["subjects.a.hand_gesture"], "右手握不锈钢杯")
                self.assertEqual(fields["subjects.a.gaze"], "看向" + direction)
                self.assertEqual(fields["framing"], "半身")
                self.assertEqual(fields["aspect_ratio"], "4:5")
                self.assertFalse(plan["questions"], plan["questions"])

    def test_unrecognized_hand_phase_is_not_silently_copied_into_global_light(self):
        plan, scene, fields = self.plan("女生穿砖红开衫右手托玻璃罐然后突然消失，半身竖幅4:5")
        self.assertEqual(fields["subjects.a.clothing"], "砖红开衫")
        self.assertIsNone(fields.get("subjects.a.hand_gesture"))
        self.assertTrue(any("然后突然消失" in q.get("text", "") for q in plan["questions"]))
        self.assertNotIn("production", scene)

    def test_explicit_action_label_keeps_user_axis_but_not_adjacent_frame(self):
        plan, _, fields = self.plan("女生；动作：右手托玻璃罐左手捏衣夹半身竖幅4:5")
        self.assertEqual(fields["subjects.a.action"], "右手托玻璃罐左手捏衣夹")
        self.assertIsNone(fields.get("subjects.a.hand_gesture"))
        self.assertEqual(fields["framing"], "半身")
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertFalse(plan["questions"], plan["questions"])
