"""Full CLI journey of an authored two-person still, no rendering backend."""
import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


class AtlasWorkflowJourneyTests(unittest.TestCase):
    def setUp(self):
        self.scene = json.loads((ROOT / "examples/07-layout.json").read_text(encoding="utf-8"))
        # A source layout includes a sign that must not become a conditioning region.
        self.scene["fields"]["layout"]["value"]["controls"] = {
            "crop": {"keep": ["umbrella-handoff"], "allow_crop": ["side-sign"]}
        }
        self.scene["fields"]["framing"]["value"] = {
            "shot": "双人中景", "visible": ["anchor:umbrella-handoff"],
            "excluded": ["anchor:side-sign"],
        }

    def call(self, *args, expected=0, scene=None):
        code, result = run(*args, "--json", data=json.dumps(self.scene if scene is None else scene, ensure_ascii=False))
        self.assertEqual(code, expected, result)
        return result

    def test_validated_prompt_layout_and_receipt_agree_about_whats_in_frame(self):
        self.assertTrue(self.call("validate", "-", "--strict")["ok"])
        for mode in ("full", "compact"):
            output = self.call("compile", "-", "--prompt-style", mode)
            self.assertIn("两手与伞柄交接处", output["prompt"])
        layout = self.call("layout-map", "-")
        self.assertNotIn("side-sign", {row["id"] for row in layout["regions"]})
        self.assertEqual(layout["excluded_region_ids"], ["side-sign"])
        self.assertEqual(layout["authored_controls"]["actual_image"], "not_inspected")
        review = self.call("frame-review", "-")
        self.assertIn("framing.excluded:anchor%3Aside-sign", {row["id"] for row in review["requirements"]})
        self.assertNotIn("layout.anchor:side-sign", {row["id"] for row in review["requirements"]})
        with tempfile.TemporaryDirectory() as folder:
            observed = Path(folder) / "review.json"
            observed.write_text(json.dumps({"plan_id": review["plan_id"], "items": [
                {"id": row["id"], "state": "pass"} for row in review["requirements"]
            ]}), encoding="utf-8")
            self.assertEqual(self.call("frame-review", "-", "--observed", str(observed))["status"], "passed")
            next_scene = self.call("round", "-", "--goal", "新的站台瞬间，只复用画面资料")
            self.assertFalse(any(row.get("locked") for row in next_scene["fields"].values()))
            failure = self.call("frame-review", "-", "--observed", str(observed), scene=next_scene, expected=2)
            self.assertEqual(failure["error"]["code"], "FRAME_REVIEW_STALE_PLAN")
