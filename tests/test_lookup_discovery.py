"""Discovering built-in methods with ordinary Chinese terms through the CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(*argv):
    env = dict(os.environ)
    env.pop("DS_CATALOG", None)
    result = subprocess.run([sys.executable, "-m", "ds", *argv, "--json"],
                            cwd=ROOT, capture_output=True, text=True, env=env, check=False)
    return result.returncode, json.loads(result.stdout)


def methods(dimension, *extra):
    return cli("method", "list", "--dimension", dimension, *extra)


class MethodDiscoveryTests(unittest.TestCase):
    def test_short_chinese_framing_label_finds_the_same_rules_as_framing(self):
        code, canonical = methods("framing")
        self.assertEqual(code, 0)
        self.assertGreater(len(canonical), 0)
        self.assertEqual(methods("景别"), (0, canonical))
        self.assertEqual(methods("裁切"), (0, canonical))
        self.assertEqual(methods("　景别　"), (0, canonical))
        self.assertEqual(methods("ＦＲＡＭＩＮＧ"), (0, canonical))

    def test_everyday_labels_map_to_expected_coverages(self):
        code, rows = cli("method", "coverage")
        self.assertEqual(code, 0)
        cover = {r["dimension"]: r for r in rows}
        for label, dimension in {
            "静态姿态": "pose", "动作阶段": "action", "神态": "expression", "笑容": "mouth_expression",
            "目光": "gaze", "长相": "appearance", "头发": "hair", "穿搭": "clothing",
            "人物互动": "interaction", "主体互动": "subject.interaction",
            "视觉动线": "composition", "画面布局": "layout",
            "空间层次": "depth", "遮挡关系": "occlusion", "灯光": "light", "色彩": "palette",
            "材料": "material", "表面质感": "texture", "场景": "scene", "风格": "style",
            "审美": "aesthetics", "后期": "post", "跨图连续性": "continuity",
            "运镜": "motion", "物件": "product", "排除项": "negative",
        }.items():
            with self.subTest(label=label, dimension=dimension):
                spec = cover[dimension]
                self.assertTrue(label == spec["label"] or label in spec["aliases"])
                code, results = methods(label)
                self.assertEqual(code, 0, results)
                self.assertEqual({r["id"] for r in results},
                                 set(spec["options"] + spec["linked_options"]))

    def test_numeric_camera_dimensions_are_not_conflated(self):
        for label, canonical in {
            "景深": "focus",
            "对焦": "focus",
            "对焦距离": "camera.focus_distance_m",
            "镜头": "camera.equivalent_focal_mm",
            "实际焦距": "camera.lens_mm",
            "机位角度": "camera.angle",
            "相机朝向": "camera.orientation",
            "感光面尺寸": "camera.sensor",
            "画幅比例": "aspect_ratio",
            "弥散圈": "camera.circle_of_confusion_mm",
        }.items():
            with self.subTest(label=label):
                code, expected = methods(canonical)
                self.assertEqual(code, 0)
                self.assertEqual(methods(label), (0, expected))
        _, focus = methods("景深")
        _, focus_distance = methods("对焦距离")
        self.assertTrue(focus and focus_distance)
        self.assertTrue(all(r["matched_by"] == "primary" for r in focus))
        self.assertTrue(all(r["matched_by"] == "linked" and
                            r["matched_write_paths"] == ["camera.focus_distance_m"]
                            for r in focus_distance))

    def test_unknown_dimensions_suggest_without_guessing(self):
        code, out = methods("景别裁")
        self.assertEqual((code, out["error"]["code"]), (2, "unknown_dimension"))
        self.assertEqual(out["error"]["dimension"], "景别裁")
        self.assertIn("framing", {row["dimension"] for row in out["error"]["suggestions"]})
        self.assertEqual(out["error"]["next_command"], ["ds", "method", "coverage", "--summary", "--json"])
        code, out = methods("质感")
        self.assertEqual((code, out["error"]["code"]), (2, "unknown_dimension"))
        self.assertEqual({row["dimension"] for row in out["error"]["suggestions"]}, {"material", "texture"})
        self.assertEqual(methods("景别", "--query", "没有这个手法"), (0, []))

    def test_source_catalog_is_not_needed_to_find_runnable_rules(self):
        code, out = cli("search", "半眨眼定格")
        self.assertEqual((code, out["error"]["code"]), (2, "catalog_required"))
        hint = out["error"]["next_command"]
        self.assertEqual(hint[0], "ds")
        code, hits = cli(*[arg for arg in hint[1:] if arg != "--json"])
        self.assertEqual(code, 0)
        self.assertEqual([r["name"] for r in hits], ["半眨眼定格"])
        code, out = cli("show", hits[0]["id"])
        self.assertEqual((code, out["error"]["code"]), (2, "catalog_required"))
        command = out["error"]["next_command"]
        self.assertEqual(command, ["ds", "method", "schema", hits[0]["id"], "--json"])
        code, record = cli(*command[1:-1])
        self.assertEqual(code, 0)
        self.assertEqual(record["name"], hits[0]["name"])


if __name__ == "__main__":
    unittest.main()
