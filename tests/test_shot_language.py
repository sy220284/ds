"""End-to-end checks for named compositions and automatic light directions."""
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_coordination import require_coordination
from ds.render.render_service import prepare_render_prompt
from ds.workflow import WorkflowError


class ShotLanguageTests(unittest.TestCase):
    def test_spread_preserves_first_and_uses_admitted_lights(self):
        rows = create_portraits("女生在天台", count=5)["options"]
        self.assertEqual(rows[0], create_portraits("女生在天台")["options"][0])
        positions, lights = set(), set()
        for row in rows:
            fields = row["scene"]["fields"]
            x, _, width, _ = fields["layout"]["value"]["anchors"][0]["box"]
            positions.add(round(x + width/2, 3))
            self.assertEqual(fields["layout"]["value"]["anchors"][0]["role"], "人物全身")
            self.assertGreaterEqual(min(x,1-x-width), .06-1e-8)
            lights.add(row["policy"]["lighting_plan"])
            self.assertIn(fields["light"]["value"], row["prompt"])
            self.assertIsNone(row["ranking"]["axes"]["light_color"]["score"])
            self.assertEqual(row["ranking"]["axes"]["light_color"]["plan"],row["policy"]["lighting_plan"])
            self.assertNotIn("subjects.a.physiology", fields)
        self.assertTrue(any(p<.45 for p in positions))
        self.assertTrue(any(p>.55 for p in positions))
        self.assertIn(.5,positions)
        self.assertTrue(lights)  # one coherent full-frame daylight scheme is valid
        self.assertNotIn(None, lights)

    def test_open_vista_reserves_room_only_when_free(self):
        row = create_portraits("女生在海边")["options"][0]
        self.assertEqual(row["ranking"]["axes"]["context"]["reason"], "vista_negative_space")
        x, _, w, _ = row["policy"]["planned_geometry"]["box"]
        self.assertGreater(x+w/2,.54)
        self.assertGreaterEqual(1-x-w,.06-1e-8)
        self.assertTrue(any(token in row["prompt"] for token in ("画面偏右","右侧三分线")))
        self.assertIn("图书馆", create_portraits("女生在图书馆")["options"][0]["prompt"])

    def test_gaze_and_pinned_positions(self):
        for target, position in (("左侧", "右侧"), ("右侧", "左侧")):
            text = "女生在天台，看向" + target
            row = create_portraits(text)["options"][0]
            self.assertTrue(any(token in row["prompt"] for token in ("画面偏"+position[0],position+"三分线")))
            x, _, w, _ = row["policy"]["planned_geometry"]["box"]
            self.assertGreaterEqual(min(x,1-x-w),.06-1e-8)
            self.assertGreater(x if target == "左侧" else 1-x-w,1-x-w if target == "左侧" else x)
            for row in create_portraits(text+"，三分构图", count=3)["options"]:
                self.assertIn(position+"纵向三分线", row["prompt"])
                self.assertIn("看向"+target, row["prompt"])
        for row in create_portraits("女生在海边，人物居中", count=4)["options"]:
            x, _, w, _ = row["policy"]["planned_geometry"]["box"]
            self.assertAlmostEqual(x + w/2, .5)

    def test_named_methods_compile_and_preserve_author_light(self):
        for name, cue, place in (("三分法", "纵向三分线", "天台"), ("对角线构图", "斜线引向人物", "楼梯"), ("框中框构图", "内部画窗", "拱廊")):
            row = create_portraits("女生在"+place+"，强烈的侧逆光，"+name)["options"][0]
            self.assertEqual(row["scene"]["fields"]["light"]["value"], "强烈的侧逆光")
            self.assertIsNone(row["policy"]["lighting_plan"])
            self.assertIsNone(row["ranking"]["axes"]["light_color"]["score"])
            self.assertEqual(row["ranking"]["axes"]["light_color"]["reason"], "author_light_preserved_not_scored")
            method = row["policy"]["composition_method"]
            self.assertIn(cue, method["instruction"])
            self.assertIn(method["instruction"], row["prompt"])
            self.assertIn("窄亮边", row["prompt"])
            result = require_coordination(compile_scene(row["scene"], delivery=True))
            self.assertTrue(result["ok"])
            self.assertEqual(prepare_render_prompt(result, "compact", None)["prompt"], row["prompt"])

    def test_explicit_pixel_direction_and_exact_scale(self):
        row = create_portraits("女生在天台", direction="pixel-narrative")["options"][0]
        self.assertEqual(row["scene"]["fields"]["aspect_ratio"]["value"], "9:16")
        self.assertIsNone(row["policy"]["lighting_plan"])
        text = "女生在天台，人物只占画高5%"
        result = create_portraits(text)
        self.assertFalse(result["questions"])
        self.assertAlmostEqual(result["options"][0]["policy"]["planned_geometry"]["box"][3], .05)
        with self.assertRaises(WorkflowError):
            create_portraits(text+"，还是8%？")
