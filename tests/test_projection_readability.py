"""Readable prompt projection keeps SceneSpec and authored detail, including legacy."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt

ROOT = Path(__file__).resolve().parents[1]
PROJECTIONS = (layered_prompt, compact_prompt)


def base():
    return json.loads((ROOT / "examples/01-portrait.json").read_text(encoding="utf-8"))


def set_fields(scene, **values):
    scene["fields"].update({path: {"status": "specified", "value": value} for path, value in values.items()})


def framing_line(prompt):
    return next(line for line in prompt.splitlines() if line.startswith("景别与裁切："))


class ProjectionReadabilityTests(unittest.TestCase):
    def projections(self, scene):
        legacy = compile_scene(scene)
        self.assertTrue(legacy["ok"], legacy["issues"])
        before = deepcopy(legacy)
        for project in PROJECTIONS:
            display = project(legacy)
            for key in ("scene", "sections", "prompt_blocks", "coverage", "issues"):
                self.assertEqual(display[key], legacy[key], key)
            self.assertEqual(legacy, before)
            yield display["prompt"]

    def test_empty_optional_arrays_are_not_visual_requirements(self):
        scene = base()
        set_fields(scene, framing={"shot": "环境中景", "description": "保留前景的字样“需入画：（）”",
                  "visible": [], "excluded": []})
        set_fields(scene, continuity={"description": "窗边的位置仍旧", "locked_fields": [], "varied_fields": []})
        for text in self.projections(scene):
            row = framing_line(text)
            self.assertEqual(row.count("需入画：（）"), 1)  # authored signage remains literal
            self.assertNotIn("需出画：（）", row)
            self.assertIn("窗边的位置仍旧", text)
            self.assertNotIn("固定字段：（）", text)
            self.assertNotIn("变化字段：（）", text)
        baseline = compile_scene(scene)["prompt"]
        # Legacy model text also omits empty optional arrays; authored signage remains literal.
        self.assertEqual(baseline.count("需入画：（）"), 1)
        self.assertNotIn("需出画：（）", baseline)
        self.assertEqual(compile_scene(scene)["scene"]["fields"]["framing"]["value"]["visible"], [])
        self.assertEqual(compile_scene(scene)["scene"]["fields"]["framing"]["value"]["excluded"], [])

    def test_exact_visibility_vocabulary_translates_without_touching_original_prose(self):
        scene = base()
        set_fields(scene, framing={"shot": "近景", "description": "路牌写着“face / near-eye”。",
                                  "visible": ["face", "near-eye", "face-variant"],
                                  "excluded": ["capture-phone"]})
        for prompt in self.projections(scene):
            shown = framing_line(prompt)
            self.assertIn("需入画：（面部、近侧眼、face-variant）", shown)
            self.assertIn("需出画：（实际拍摄手机）", shown)
            self.assertIn("路牌写着“face / near-eye”。", shown)
        self.assertIn("需入画：（face、near-eye、face-variant）", compile_scene(scene)["prompt"])

    def test_explicit_label_unique_or_ambiguous_has_priority_over_fallback(self):
        scene = base()
        set_fields(scene, framing={"excluded": ["face","near-eye"], "visible": []})
        scene["production"] = {"blocking": {"actors": {}, "objects": {
            "face": {"kind":"prop", "label":"展台上的雕塑面部"},
        }}}
        for prompt in self.projections(scene):
            self.assertIn("需出画：（展台上的雕塑面部、近侧眼）", framing_line(prompt))
        set_fields(scene, layout={"anchors": [
            {"id":"face", "label":"人物面部", "role":"主要人物", "keep":False, "box":[.1, .1, .2, .2]},
        ]})
        for prompt in self.projections(scene):
            self.assertIn("需出画：（face、近侧眼）", framing_line(prompt))

    def test_remove_only_adjacent_repeat_in_unscoped_plain_visual_instruction(self):
        scene = base()
        set_fields(scene, composition="窗框靠右。窗框靠右；窗框靠右且不遮手。金边钩环。窗框靠右。",
                   negative="不加水印。不加水印。")
        scene["fields"]["subjects.a.pose"]["value"] = "双手托住伞柄"
        scene["fields"]["subjects.b.pose"]["value"] = "双手托住伞柄"
        for text in self.projections(scene):
            self.assertIn("构图：窗框靠右。窗框靠右且不遮手。金边钩环。窗框靠右。", text)
            self.assertIn("排除项：不加水印。不加水印。", text)
            self.assertEqual(text.count("双手托住伞柄"), 2)
        self.assertIn("窗框靠右。窗框靠右；", compile_scene(scene)["prompt"])

    def test_goal_overlap_exact_only_and_preserves_unmatched_priority(self):
        scene = base()
        scene["goal"] = "窗框靠右。先看伞柄，再看眉眼。窗框略偏右。"
        set_fields(scene, composition="窗框靠右；纵向留出空白")
        for text in self.projections(scene):
            self.assertTrue(text.startswith("视觉焦点：先看伞柄，再看眉眼。窗框略偏右。"))
            self.assertEqual(text.count("窗框靠右"), 1)
        self.assertIn("方向：窗框靠右。先看伞柄", compile_scene(scene)["prompt"])

    def test_deliberate_repetition_quotes_and_reference_like_strings_survive(self):
        scene = base()
        set_fields(scene, composition="先看窗框。先看窗框。石地偏湿吗？石地偏湿吗？"
                   "文字保留“再等一等。再等一等。”。不遮手。不遮手。铜扣只在左侧。铜扣只在左侧。",
                   framing={"shot":"中景", "excluded":["Face", "near-eye-extra"]})
        for text in self.projections(scene):
            self.assertIn("先看窗框。先看窗框。", text)
            self.assertIn("石地偏湿吗？石地偏湿吗？", text)
            self.assertIn("“再等一等。再等一等。”", text)
            self.assertIn("不遮手。不遮手。", text)
            self.assertIn("铜扣只在左侧。铜扣只在左侧。", text)
            self.assertIn("需出画：（Face、near-eye-extra）", framing_line(text))

    def test_only_exact_unattributed_placeholder_fields_are_omitted(self):
        scene = base()
        material = "根据画面中实际可见物体表现材质"
        texture = "保留人物衣物和关键道具的表面层次"
        set_fields(scene, material=material+"。", texture=texture)
        for prompt in self.projections(scene):
            self.assertNotIn(material, prompt)
            self.assertNotIn(texture, prompt)
        baseline = compile_scene(scene)
        for phrase in (material, texture):
            self.assertIn(phrase, baseline["prompt"])
        scene["fields"]["material"]["source"] = "创作者手填"
        scene["fields"]["texture"]["locked"] = True
        for prompt in self.projections(scene):
            self.assertIn(material, prompt)
            self.assertIn(texture, prompt)
        set_fields(scene, material=material+"，只凸显铜扣氧化边。", texture=texture+"；袖口加一点磨毛。")
        for prompt in self.projections(scene):
            self.assertIn("只凸显铜扣氧化边", prompt)
            self.assertIn("袖口加一点磨毛", prompt)
            self.assertIn(material, prompt)
            self.assertIn(texture, prompt)
        set_fields(scene, material={"description":material}, texture=material)
        for prompt in self.projections(scene):
            self.assertEqual(prompt.count(material), 2)

    def test_real_cli_full_compact_legacy_including_medium_specific_photography(self):
        scene = base()
        set_fields(scene, framing={"shot": "局部近景", "visible": [], "excluded": ["face", "near-eye"]},
                   material="黄铜包角的哑光氧化边。", texture="画出旧纸纤维和纸边绒毛。",
                   style="矿物颜料版画，特意借用 35mm 照片的颗粒与侧逆光。")
        raw = json.dumps(scene, ensure_ascii=False)
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                cp = subprocess.run([sys.executable, "-m", "ds", "compile", "-", "--prompt-style", style, "--json"],
                                    input=raw, cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(cp.returncode, 0, cp.stdout or cp.stderr)
                result = json.loads(cp.stdout)
                output = result["prompt"]
                for term in ("黄铜包角的哑光氧化边", "纸边绒毛", "特意借用 35mm 照片的颗粒与侧逆光"):
                    self.assertIn(term, output)
                self.assertNotIn("需入画：（）", output)
                self.assertIn("需出画：（面部、近侧眼）", output)
                self.assertEqual(result["scene"], scene)
                self.assertEqual(result["scene"]["fields"]["framing"]["value"]["visible"], [])
                self.assertEqual(result["scene"]["fields"]["framing"]["value"]["excluded"], ["face","near-eye"])
                if style == "full":
                    canonical = output
                else:
                    self.assertEqual(output, canonical)


if __name__ == "__main__":
    unittest.main()
