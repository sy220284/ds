"""Real entry regressions for adjacent frame controls and scoped local colors."""
import json
from pathlib import Path
import tempfile
import unittest

from ds.intent_planner import plan_intent
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


class CompoundIntentControlsTests(unittest.TestCase):
    def cli(self, text):
        code, plan = run("plan", "--text", text, "--json")
        self.assertEqual(code, 0, plan)
        self.assertFalse(plan["conflicts"], plan["conflicts"])
        self.assertTrue(plan["candidates"], plan)
        scene = plan["candidates"][0]["scene"]
        self.assertEqual(scene["goal"], text)
        return plan, {path: entry["value"] for path, entry in scene["fields"].items()}

    def test_user_dense_rooftop_gaze_and_frame_are_independent(self):
        text = "女生在天台，穿鹅黄色针织衫和白色裙子，视线：看向远方，半身竖幅4:5，自然光"
        plan, fields = self.cli(text)
        self.assertEqual(fields["scene"], "在天台")
        self.assertEqual(fields["subjects.a.clothing"], "鹅黄色针织衫和白色裙子")
        self.assertEqual(fields["subjects.a.gaze"], "看向远方")
        self.assertEqual(fields["framing"], "半身")
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertEqual(fields["light"], "自然光")
        self.assertIsNone(fields.get("palette"))
        self.assertIn("20岁", fields["subjects.a.appearance"])
        self.assertEqual(fields["subjects.a.hair"], "披肩散发")
        self.assertFalse(plan["questions"], plan["questions"])

    def test_no_punctuation_clothing_gaze_frame(self):
        for text in (
            "一位20岁的女生穿白色衬衫看向镜头半身竖幅4:5，柔和自然光",
            "一位20岁的女生穿白色衬衫看镜头竖幅4:5半身，柔和自然光",
            "一位20岁的女生穿白色衬衫看向镜头竖幅4:5半身，柔和自然光",
        ):
            with self.subTest(text=text):
                plan, fields = self.cli(text)
                self.assertEqual(fields["subjects.a.clothing"], "白色衬衫")
                self.assertEqual(fields["subjects.a.gaze"], {"target": "camera:lens"})
                self.assertEqual(fields["framing"], "半身")
                self.assertEqual(fields["aspect_ratio"], "4:5")
                self.assertEqual(fields["light"], "柔和自然光")
                self.assertFalse(plan["questions"], plan["questions"])

    def test_compound_orders_standalone_and_frame_labels(self):
        for fragment, shot, ratio in (
            ("半身竖幅4:5", "半身", "4:5"),
            ("竖幅4:5半身", "半身", "4:5"),
            ("中景横幅16:9", "中景", "16:9"),
            ("横幅16:9中景", "中景", "16:9"),
            ("全身 3：4", "全身", "3:4"),
            ("画幅4/5 半身", "半身", "4:5"),
            ("景别：半身竖幅4:5", "半身", "4:5"),
            ("画幅：4:5半身", "半身", "4:5"),
            ("景别：横幅16:9中景", "中景", "16:9"),
        ):
            with self.subTest(fragment=fragment):
                _, fields = self.cli(fragment)
                self.assertEqual(fields["framing"], shot)
                self.assertEqual(fields["aspect_ratio"], ratio)

    def test_compound_controls_end_garment_without_losing_details(self):
        for text, clothing, shot, ratio in (
            ("女生；服装：白色衬衫，蓝色刺绣，半身裙，竖幅4:5半身", "白色衬衫，蓝色刺绣，半身裙", "半身", "4:5"),
            ("女生；服装：白色衬衫半身竖幅4:5", "白色衬衫", "半身", "4:5"),
            ("女生穿白色半身裙中景横幅16:9", "白色半身裙", "中景", "16:9"),
            ("女生穿白色衬衫竖幅4:5", "白色衬衫", None, "4:5"),
            ("女生；视线：看向远方竖幅4:5半身，自然光", None, "半身", "4:5"),
        ):
            with self.subTest(text=text):
                plan, fields = self.cli(text)
                self.assertEqual(fields.get("subjects.a.clothing"), clothing)
                if "视线" in text:
                    self.assertEqual(fields["subjects.a.gaze"], "看向远方")
                self.assertEqual(fields["framing"], shot)
                self.assertEqual(fields["aspect_ratio"], ratio)
                self.assertFalse(plan["questions"], plan["questions"])

    def test_unknown_after_compound_is_visible_not_a_gaze_or_garment(self):
        for text, path, value in (
            ("女生；视线：看向远方，半身竖幅4:5梦幻的未明要求", "subjects.a.gaze", "看向远方"),
            ("女生穿白衬衫半身竖幅4:5奇妙尾词", "subjects.a.clothing", "白衬衫"),
        ):
            with self.subTest(text=text):
                plan, fields = self.cli(text)
                self.assertEqual(fields[path], value)
                self.assertTrue(any(q.get("text") and ("尾词" in q["text"] or "未明要求" in q["text"])
                                    for q in plan["questions"]), plan["questions"])
                self.assertFalse(plan["candidates"][0]["ready"])

    def test_quoted_and_object_bound_syntax_remains_literal(self):
        for text, path, value in (
            ("女生；服装：印有“半身竖幅4:5”的白衬衫，半身裙，袖口收紧",
             "subjects.a.clothing", "印有“半身竖幅4:5”的白衬衫，半身裙，袖口收紧"),
            ("女生；服装：白衬衫，半身竖幅4:5的图案",
             "subjects.a.clothing", "白衬衫，半身竖幅4:5的图案"),
            ("女生；视线：看向画中的半身竖幅4:5",
             "subjects.a.gaze", "看向画中的半身竖幅4:5"),
            ("女生；场景：墙上挂着“半身竖幅4:5”的画作",
             "scene", "墙上挂着“半身竖幅4:5”的画作"),
        ):
            with self.subTest(text=text):
                _, fields = self.cli(text)
                self.assertEqual(fields[path], value)
                self.assertIsNone(fields.get("framing"))
                self.assertIsNone(fields.get("aspect_ratio"))

    def test_explicit_conflicting_frame_values_do_not_hide_in_labels(self):
        plan = plan_intent("女生；景别：全身，半身竖幅4:5")
        self.assertTrue(any(c["path"] == "framing" for c in plan["conflicts"]), plan)
        self.assertFalse(plan["candidates"])

    def test_local_garment_colors_do_not_become_global_palette(self):
        for text in ("女生穿白色衬衫与红色裙子", "女生，白色衬衫和黑色裙子"):
            with self.subTest(text=text):
                _, fields = self.cli(text)
                self.assertIsNone(fields.get("palette"))
        for text, value in (
            ("女生；服装：蓝色衬衫，白色裙子；配色：蓝白", "蓝白"),
            ("无人山谷，青绿与浅蓝", "青绿与浅蓝"),
            ("女生，整体配色以鹅黄色和白色为主", "整体配色以鹅黄色和白色为主"),
        ):
            with self.subTest(text=text):
                _, fields = self.cli(text)
                self.assertEqual(fields["palette"], value)

    def test_explicit_multiple_subjects_do_not_acquire_unbound_gaze_or_clothes(self):
        request = {"text": "两位女生，服装：白衬衫，视线：看向远方，半身竖幅4:5",
                   "subjects": ["a", "b"]}
        code, plan = run("plan", "-", "--json", data=json.dumps(request, ensure_ascii=False))
        self.assertEqual(code, 0, plan)
        self.assertEqual(plan["constraints"]["subject_count"], 2)
        fields = plan["candidates"][0]["scene"]["fields"]
        self.assertEqual(fields["framing"]["value"], "半身")
        self.assertEqual(fields["aspect_ratio"]["value"], "4:5")
        self.assertTrue(any("唯一主体" in q["message"] for q in plan["questions"]))
        for subject in ("a", "b"):
            for axis in ("gaze", "clothing"):
                self.assertIsNone(fields.get(f"subjects.{subject}.{axis}", {}).get("value"))

    def test_compound_cannot_overwrite_locked_existing_frame(self):
        old = json.loads((ROOT / "examples/00-portrait-single.json").read_text(encoding="utf-8"))
        old["fields"]["framing"]["locked"] = True
        old["fields"]["aspect_ratio"]["locked"] = True
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "old.json"
            src.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            code, plan = run("plan", "--scene", str(src), "--text", "全景横幅16:9", "--json")
        self.assertEqual(code, 0, plan)
        self.assertEqual({c["path"] for c in plan["conflicts"]}, {"framing", "aspect_ratio"})
        self.assertEqual(plan["candidates"][0]["scene"]["fields"], old["fields"])
        self.assertFalse(plan["candidates"][0]["can_apply"])

    def test_multiple_exact_controls_after_a_gaze_and_trailing_marker(self):
        text = "女生；视线：看向远方半身竖幅4:5 50mm平视 柔和自然光，怪异尾词"
        plan, fields = self.cli(text)
        self.assertEqual(fields["subjects.a.gaze"], "看向远方")
        self.assertEqual(fields["framing"], "半身")
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertEqual(fields["camera.lens_mm"], 50)
        self.assertEqual(fields["camera.angle"], "平视")
        self.assertEqual(fields["light"], "柔和自然光")
        self.assertTrue(any(q.get("text") == "怪异尾词" for q in plan["questions"]))
        self.assertFalse(plan["candidates"][0]["ready"])

    def test_unready_plan_suggests_summary_not_full_schema(self):
        plan, _ = self.cli("女生在天台，半身竖幅4:5")
        self.assertFalse(plan["candidates"][0]["ready"])
        self.assertIn("ds schema --summary --json", plan["next_commands"])
        self.assertNotIn("ds schema --json", plan["next_commands"])
        self.assertFalse(any(cmd.startswith("ds compile") for cmd in plan["next_commands"]))
        blocked = plan_intent("女生；景别：全身，半身竖幅4:5")
        self.assertIn("ds schema --summary --json", blocked["next_commands"])

    def test_known_action_lens_and_light_suffixes_do_not_copy_whole_sentence(self):
        plan, fields = self.cli("一位20岁女性在书房阅读一本书50mm自然光")
        self.assertEqual(fields["scene"], "在书房")
        self.assertEqual(fields["subjects.a.action"], "阅读一本书")
        self.assertEqual(fields["camera.lens_mm"], 50)
        self.assertEqual(fields["light"], "自然光")
        self.assertFalse(plan["questions"], plan["questions"])

    def test_action_gaze_expression_and_clothing_gaze_are_distinct(self):
        for text, axis, value in (
            ("一位20岁女性，阅读一本书看向窗外微笑", "subjects.a.action", "阅读一本书"),
            ("一位20岁女性穿浅蓝衬衫看向窗外微笑", "subjects.a.clothing", "浅蓝衬衫"),
        ):
            with self.subTest(text=text):
                plan, fields = self.cli(text)
                self.assertEqual(fields[axis], value)
                self.assertEqual(fields["subjects.a.gaze"], "看向窗外")
                self.assertEqual(fields["subjects.a.expression"], "微笑")
                self.assertFalse(plan["questions"], plan["questions"])

    def test_scene_label_ends_at_natural_wear_clause(self):
        plan, fields = self.cli("一位20岁女性，场景：屋顶，穿黄色毛衣，半身，50mm")
        self.assertEqual(fields["scene"], "屋顶")
        self.assertEqual(fields["subjects.a.clothing"], "黄色毛衣")
        self.assertEqual(fields["framing"], "半身")
        self.assertEqual(fields["camera.lens_mm"], 50)
        self.assertFalse(plan["questions"], plan["questions"])

    def test_label_lens_angle_and_ratio_orientation_suffix(self):
        plan, fields = self.cli("一位20岁女性，焦距：50mm平视，画幅：4:5竖幅")
        self.assertEqual(fields["camera.lens_mm"], 50)
        self.assertEqual(fields["camera.angle"], "平视")
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertFalse(plan["questions"], plan["questions"])

    def test_full_brief_distinct_controls_and_unknown_key_do_not_false_ready(self):
        text = ("一位20岁女性，场景：屋顶，服装：浅蓝衬衫，半身，竖幅4:5，构图：人物偏左，"
                "光线：自然光，配色：米白暖灰，风格：纪实摄影，审美：自然，姿势：站立，"
                "表情：微笑，视线：看窗外，50mm平视自然光")
        plan, fields = self.cli(text)
        self.assertEqual(fields["subjects.a.gaze"], "看窗外")
        self.assertEqual(fields["camera.lens_mm"], 50)
        self.assertEqual(fields["camera.angle"], "平视")
        self.assertEqual(fields["light"], "自然光")
        self.assertFalse(plan["questions"], plan["questions"])
        self.assertTrue(plan["candidates"][0]["ready"])
        unknown_text = text.replace("服装：浅蓝衬衫，", "服装：浅蓝衬衫，未知字段：鸽子，")
        plan, fields = self.cli(unknown_text)
        self.assertEqual(fields["subjects.a.clothing"], "浅蓝衬衫")
        self.assertTrue(any("未知字段：鸽子" in q.get("text", "") for q in plan["questions"]), plan["questions"])
        self.assertFalse(plan["candidates"][0]["ready"])
        self.assertFalse(any(cmd.startswith("ds compile") for cmd in plan["next_commands"]))

    def test_unknown_tight_tail_after_multiple_controls_is_not_light_or_action(self):
        for text, path, value in (
            ("女生；视线：看向远方，半身竖幅4:5自然光奇妙尾词", "light", "自然光"),
            ("女生穿白衬衫半身竖幅4:5自然光奇妙尾词", "light", "自然光"),
            ("女生阅读一本书看向窗外微笑尾词", "subjects.a.action", "阅读一本书"),
        ):
            with self.subTest(text=text):
                plan, fields = self.cli(text)
                self.assertEqual(fields[path], value)
                self.assertTrue(any("尾词" in q.get("text", "") for q in plan["questions"]))
                self.assertFalse(plan["candidates"][0]["ready"])

    def test_gaze_target_expression_is_not_the_subjects_expression(self):
        plan, fields = self.cli("女生看向窗外微笑的人")
        self.assertIsNone(fields.get("subjects.a.expression"))
        self.assertTrue(plan["questions"], plan["questions"])

    def test_clothing_named_details_remain_local_not_unknown_top_level(self):
        plan, fields = self.cli("女生；服装：白衬衫，袖口：收紧，领口：圆领，半身竖幅4:5")
        self.assertEqual(fields["subjects.a.clothing"], "白衬衫，袖口：收紧，领口：圆领")
        self.assertFalse(plan["questions"], plan["questions"])

    def test_contradictory_orientation_does_not_disappear_during_ratio_normalization(self):
        for text in ("女生；画幅：竖幅4:5横幅", "女生；半身竖幅16:9"):
            with self.subTest(text=text):
                plan = plan_intent(text)
                self.assertTrue(any(c["path"] == "aspect_ratio" for c in plan["conflicts"]), plan)
                self.assertFalse(plan["candidates"])

    def test_unknown_ascii_identifiers_with_digits_or_hyphens_are_not_visual_values(self):
        brief = ("一位20岁女性，场景：屋顶，服装：浅蓝衬衫，半身竖幅4:5，构图：人物偏左，"
                 "光线：自然光，配色：米白暖灰，风格：纪实摄影，审美：自然，姿势：站立，"
                 "表情：微笑，视线：看窗外，50mm平视自然光")
        baseline, fields = self.cli(brief)
        self.assertTrue(baseline["candidates"][0]["ready"])
        self.assertEqual(fields["aspect_ratio"], "4:5")
        for key in ("foo-bar:自然光", "foo2:逆光", "_field-3:柔光"):
            with self.subTest(key=key):
                plan, fields = self.cli(brief + "," + key)
                self.assertEqual(fields["light"], "自然光")
                self.assertEqual(fields["aspect_ratio"], "4:5")
                self.assertTrue(any(q.get("text") == key for q in plan["questions"]))
                self.assertFalse(plan["candidates"][0]["ready"])
                self.assertFalse(any(cmd.startswith("ds compile") for cmd in plan["next_commands"]))
        plan, fields = self.cli('女生；场景：屋顶的牌子写着“foo-bar:自然光”；半身竖幅4:5')
        self.assertEqual(fields["scene"], '屋顶的牌子写着“foo-bar:自然光”')
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertEqual(fields["framing"], "半身")
        self.assertFalse(plan["questions"])
