"""One open brief, independent camera choices and explicit observation feedback."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compact_prompt import compact_prompt
from ds.compiler import compile_scene, validate_scene
from ds.figure_scale import full_figure, literal_scale
from ds.frame_review import frame_review_plan, review_frame, FrameReviewError
from ds.shot_options import shot_options
from ds.workflow import WorkflowError
from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "docs/bridge-shot-brief.json"
WIDE = "graphic-high-chroma/wide-left"


class Shots(unittest.TestCase):
    def setUp(self):
        self.brief = json.loads(BRIEF.read_text(encoding="utf-8"))

    def test_preview_select_history_and_copy(self):
        before = deepcopy(self.brief)
        preview = shot_options(self.brief)
        ids = {item["id"] for item in preview["options"]}
        self.assertIn(WIDE, ids)
        self.assertIn("eastern-ink-space/center-low", ids)
        # The new unified admission policy does not invent required material
        # or texture for these candidates. Verify every admitted choice through
        # the actual delivery validator rather than just its presence.
        self.assertEqual(len(ids), 9)
        self.assertEqual(preview["excluded"], [])
        for choice in sorted(ids):
            candidate = shot_options(self.brief, select=choice)
            self.assertEqual(candidate["detail_level"], "unified")
            checked = validate_scene(candidate, delivery=True)
            self.assertTrue(checked["ok"], checked["issues"])
        # An existing versioned scene keeps the prior professional gate.
        historical = shot_options({**self.brief, "schema_version": 1})
        self.assertTrue(any(row["reason"] == "shot_incomplete" for row in historical["excluded"]))
        self.assertTrue(all(row["reason"] == "shot_incomplete" for row in historical["excluded"]))
        scene = shot_options(self.brief, select=WIDE, closed=True)
        self.assertEqual(self.brief, before)
        fields = scene["fields"]
        self.assertEqual(fields["subjects.a.hair"]["value"], "披肩散发")
        self.assertEqual(fields["subjects.a.appearance"]["value"], "20岁女性")
        self.assertEqual(fields["camera.lens_mm"]["status"], "not_applicable")
        self.assertIn("无文字", fields["negative"]["value"])
        self.assertIn("不额外添加", fields["negative"]["value"])
        subset = shot_options(self.brief, explore=["graphic-high-chroma"], avoid=[scene])
        self.assertEqual({r["id"] for r in subset["options"]},
                         {"graphic-high-chroma/center-low", "graphic-high-chroma/high-right"})
        self.assertEqual(subset["excluded"][0]["reason"], "similar_shot")
        with self.assertRaises(WorkflowError):
            shot_options(self.brief, select=WIDE, avoid=[scene])

    def test_pinned_style_camera_and_protected_fields(self):
        b = self.brief
        b["direction"] = "graphic-high-chroma"
        b["fields"]["camera.angle"] = {"status": "specified", "value": "平视", "locked": True}
        self.assertEqual(len(shot_options(b)["options"]), 3)
        self.assertEqual(shot_options(b, select=WIDE)["fields"]["camera.angle"], b["fields"]["camera.angle"])
        with self.assertRaises(WorkflowError):
            shot_options(b, explore=["noir-neon"])
        b["fields"]["negative"]["locked"] = True
        with self.assertRaises(WorkflowError):
            shot_options(b, closed=True)
        b["fields"]["layout"] = {"status": "unknown", "value": None}
        with self.assertRaises(WorkflowError):
            shot_options(b)

    def test_no_silent_fallback_on_invalid_input(self):
        for params in ({"select": "bad"}, {"avoid": [{}]}, {"explore": ["unknown"]}, {"select": ""}):
            with self.assertRaises(WorkflowError):
                shot_options(self.brief, **params)
        with self.assertRaises(WorkflowError):
            shot_options({**self.brief, "subjects": ["a","b"]})
        with self.assertRaises(WorkflowError):
            shot_options({**self.brief, "prepare": ["camera.lens_mm"]})

    def test_cli_roundtrip(self):
        p = run_cli("shot-options", str(BRIEF), "--select", WIDE, "--closed-set", "--json")
        self.assertEqual(p.returncode, 0, p.stdout)
        scene = json.loads(p.stdout)
        before = deepcopy(scene)
        prompt = compact_prompt(compile_scene(scene, delivery=True))["prompt"]
        self.assertEqual(scene, before)
        for fragment in ("12%", "33.33%", "60.67%", "72.67%", "8.3倍"):
            self.assertIn(fragment, prompt)
        p = run_cli("frame-review", "-", "--measure-figures", "--json", data=p.stdout)
        self.assertEqual(p.returncode, 0, p.stdout)
        plan = json.loads(p.stdout)
        self.assertEqual(sum(r["kind"] == "anchor_measurement" for r in plan["requirements"]), 3)
        self.assertFalse(plan["media_read"])

    def test_manual_feedback_and_missing_observations(self):
        s = shot_options(self.brief, select=WIDE)
        plan = frame_review_plan(s, measurements="figures")
        items = [{"id": "layout.measure:figure:" + key, "state": "pass", "measured": number}
                 for key, number in (("height_fraction", .22), ("center_x", .25), ("center_y", .67))]
        result = review_frame(s, {"plan_id": plan["plan_id"], "items": items}, measurements="figures")
        self.assertEqual(result["status"], "failed")
        self.assertIn("按实测的54.5%", result["correction_prompt"])
        self.assertIn("向右移", result["correction_prompt"])
        self.assertNotIn("correction_prompt", review_frame(
            s, {"plan_id": plan["plan_id"], "items": []}, measurements="figures"))
        self.assertGreater(result["counts"]["missing"], 0)
        checks = {r["expected"]["metric"]:r["measurement"] for r in result["results"] if "measurement" in r}
        self.assertIn("向右", checks["center_x"]["correction"])
        self.assertNotIn("correction", checks["center_y"])
        self.assertEqual(checks["height_fraction"]["delta_percentage_points"], 10)
        self.assertAlmostEqual(checks["height_fraction"]["target_to_observed_ratio"], .12/.22)
        items[-1]["measured"] = .585
        revised = review_frame(s, {"plan_id": plan["plan_id"], "items": items}, measurements="figures")
        self.assertIn("向下移8.17%画高", revised["correction_prompt"])
        self.assertIn("脚底距上边缘72.67%", revised["correction_prompt"])
        with self.assertRaises(FrameReviewError):
            review_frame(s, {"plan_id": plan["plan_id"], "items": items})

    def test_existing_template_and_no_part_inference(self):
        s = json.loads((ROOT/"examples/16-layered-composition-scene.json").read_text())
        result = compact_prompt(compile_scene(s))
        self.assertIn("身体中线距左边18%", result["prompt"])
        self.assertFalse(full_figure({"subject":"a","label":"眼睛","role":"面部"}))
        self.assertFalse(full_figure({"subject":"a","label":"人物全身","role":"人物全身","keep":False}))
        self.assertIsNone(literal_scale("不要人物全身占画高12%"))
        self.assertIsNone(literal_scale("人物全身占画高12%，人物全身占画高18%"))
        self.assertIn("8.3倍", literal_scale("大远景，人物从头到脚只占画高12%。"))
        with self.assertRaises(FrameReviewError):
            frame_review_plan(json.loads((ROOT/"examples/02-scene.json").read_text()), measurements="figures")
