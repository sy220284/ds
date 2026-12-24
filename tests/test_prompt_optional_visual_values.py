"""Absent optional structured metadata is not a visible image instruction."""
import json
import unittest

from test_compiler import field
from test_method_cli import run
from test_prompt_assembly_language import example


class PromptOptionalVisualValuesTests(unittest.TestCase):
    def compile_all(self, scene):
        for style in ("full", "compact", "legacy"):
            code, out = run("compile", "-", "--delivery", "--require-coordination",
                            "--prompt-style", style, "--json", data=json.dumps(scene, ensure_ascii=False))
            self.assertEqual(code, 0, out)
            self.assertEqual(scene, out["scene"])
            yield style, out

    def test_nested_optional_values_do_not_leak_into_model_or_change_source_trace(self):
        scene = example()
        scene["fields"]["subjects.a.clothing_detail"] = field({
            "description": "蓝灰色衬衣，袖口整齐",
            "collar": "立领",
            "buttons": None,
            "details": [],
            "some_future_key": "保留未知字段提供的视觉事实",
            "vertical": "竖直缝线",
            "zero_count": 0,
            "reflective": False,
            "nested": {"notes": "", "blank": {"missing": None}},
            "quoted_text": "布标原文“未指定（）”",
        })
        for style, out in self.compile_all(scene):
            with self.subTest(style=style):
                prompt = out["prompt"]
                self.assertIn("领口：立领", prompt)
                self.assertIn("蓝灰色衬衣，袖口整齐", prompt)
                self.assertIn("some_future_key：保留未知字段提供的视觉事实", prompt)
                self.assertIn("vertical：竖直缝线", prompt)
                self.assertNotIn("垂直机位：竖直缝线", prompt)
                self.assertIn("zero_count：0", prompt)
                self.assertIn("reflective：否", prompt)
                self.assertIn("布标原文“未指定（）”", prompt)
                self.assertNotIn("buttons：未指定", prompt)
                self.assertNotIn("details：（）", prompt)
                self.assertNotIn("nested：", prompt)
                row = next(row for row in out["sections"] if row["path"] == "subjects.a.clothing_detail")
                self.assertIn("buttons：未指定", row["text"])
                self.assertIn("details：（）", row["text"])

    def test_scoped_visual_mode_optional_notes_omit_only_absence(self):
        scene = example()
        scene["fields"]["style"] = field({"scope":"whole_frame", "render_medium":"photography",
                                         "description":"自然纪实摄影", "notes":[]})
        for style, out in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("整幅呈现为摄影作品", out["prompt"])
                self.assertIn("自然纪实摄影", out["prompt"])
                self.assertNotIn("notes：（）", out["prompt"])

    def test_typed_gaze_without_optional_description_has_no_empty_clause(self):
        scene = example()
        scene["fields"]["subjects.a.gaze"] = field({"target":"camera:lens"})
        for style, out in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("看向镜头", out["prompt"])
                self.assertNotIn("看向镜头；\n", out["prompt"])
                self.assertNotIn("画面描述：；", out["prompt"])


if __name__ == "__main__":
    unittest.main()
