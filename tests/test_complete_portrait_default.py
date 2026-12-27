"""An omitted shot size is not permission to truncate the person."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
import unittest

from ds.create import create_portraits
from test_cli import run_cli


def role(option):
    anchors = option["scene"]["fields"]["layout"]["value"]["anchors"]
    return next(a["role"] for a in anchors if a.get("subject"))


class CompletePortraitDefaultTests(unittest.TestCase):
    def test_unrequested_partial_shots_never_enter_ordinary_candidate_pool(self):
        for brief in (
            "女生在花园，4:5",
            "女生在海边，视线：看向左侧；4:5",
            "一位20岁女生，场景：古老石拱廊；光线：斑驳光；4:5",
        ):
            with self.subTest(brief=brief):
                report = create_portraits(brief, count=5)
                self.assertTrue(report["options"])
                self.assertTrue(all(role(row) == "人物全身" for row in report["options"]), [row["id"] for row in report["options"]])
                self.assertTrue(all("从头到脚" in row["prompt"] for row in report["options"]))

    def test_explicit_shot_is_a_photographic_boundary_not_permission_for_extra_cutoff(self):
        for shot, expected in (("半身", "人物上半身"), ("头肩近景", "人物头肩"), ("面部特写", "面部"), ("全身", "人物全身")):
            with self.subTest(shot=shot):
                result = create_portraits(f"女生在窗边，{shot}，4:5",count=1)
                self.assertEqual(role(result["options"][0]), expected)

    def test_full_person_walk_has_one_readable_support_instant(self):
        report = create_portraits(
            "一位20岁女生，场景：海边石阶；动作：迈步；光线：硬侧光；画幅：4:5；风格：真实摄影",
            count=1)
        option=report["options"][0]
        self.assertEqual(role(option), "人物全身")
        self.assertIn("前脚刚踏实", option["prompt"])
        self.assertIn("后脚脚跟抬起", option["prompt"])
        self.assertIn("重心", option["prompt"])
        self.assertIn("从头到脚", option["prompt"])
        self.assertNotIn("左脚刚踏实", option["prompt"])

    def test_default_portrait_canvas_is_nine_sixteen_and_matching_delivery(self):
        report = create_portraits("女生在天台", count=3)
        self.assertEqual(report["defaults"]["aspect_ratio"], "9:16")
        for row in report["options"]:
            scene=row["scene"]
            self.assertEqual(scene["fields"]["aspect_ratio"]["value"], "9:16")
            self.assertEqual(role(row), "人物全身")
            size=scene["production"]["delivery"]
            self.assertEqual((size["width_px"],size["height_px"]), (1080,1920))
            self.assertIn("9:16",row["prompt"])
        explicit=create_portraits("女生在天台，画幅：4:5；半身",count=1)["options"][0]["scene"]
        self.assertEqual(explicit["fields"]["aspect_ratio"]["value"], "4:5")
        self.assertEqual((explicit["production"]["delivery"]["width_px"],explicit["production"]["delivery"]["height_px"]),(1024,1280))
        horizontal=create_portraits("女生在天台，画幅：3:2",count=1)["options"][0]["scene"]
        self.assertEqual(horizontal["fields"]["aspect_ratio"]["value"], "3:2")

    def test_actual_cli_strict_delivery_defaults_to_complete_figure(self):
        with tempfile.TemporaryDirectory() as td:
            report, scene = Path(td)/"report.json", Path(td)/"scene.json"
            args=("create","一位女生，场景：山间石阶；画幅：4:5；光线：侧光","--count","1","--out",str(report),"--json")
            p=run_cli(*args)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            p=run_cli("choose",str(report),"--number","1","--out",str(scene),"--json")
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            p=run_cli("compile",str(scene),"--delivery","--require-coordination","--handoff","--json")
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            x=json.loads(p.stdout)
            self.assertIn("从头到脚",x["prompt"])
            self.assertNotIn("半身可见轮廓",x["prompt"])
