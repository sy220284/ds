"""Merged field overlays cannot silently replace the author's visual goal."""
import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from ds.workflow import WorkflowError, merge_scenes
from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]
CAFE = "咖啡馆窗畔安静阅读的人像。"
BEACH = "海边夕阳，海洋与浪花。"


def field(value, status="specified", **kwargs):
    return {"value": value, "status": status, **kwargs}


def cafe():
    scene = json.loads((ROOT / "examples/00-portrait-single.json").read_text(encoding="utf-8"))
    scene["goal"] = CAFE
    scene["fields"]["scene"] = field("咖啡馆的浅木桌与窗框，桌上一本打开的书")
    return scene


def merge_cli(scene, overlay, *flags):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "source.json")
        path.write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
        return run_cli("merge", str(path), "-", *flags, data=json.dumps(overlay, ensure_ascii=False))


class SafeMergeGoalTest(unittest.TestCase):
    def test_default_field_overlay_ignores_unrelated_goal_and_compiles_cafe(self):
        base = cafe()
        overlay = {"goal": BEACH, "fields": {"light": field("窗边柔和自然光")}}
        before, original_overlay = deepcopy(base), deepcopy(overlay)
        expected = merge_scenes(base, overlay)
        self.assertEqual(expected["goal"], CAFE)
        self.assertEqual(expected["fields"]["light"], overlay["fields"]["light"])
        for flags in ((), ("--json",)):
            with self.subTest(flags=flags):
                result = merge_cli(base, overlay, *flags)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(json.loads(result.stdout), expected)
                self.assertIn("overlay_goal_ignored", result.stderr)
                self.assertIn("--replace-goal", result.stderr)
                self.assertIn("--receipt", result.stderr)
                self.assertNotIn(BEACH, result.stderr)
                self.assertNotIn("goal_changed", result.stderr)
                compiled = run_cli("compile", "-", "--delivery", "--prompt-style", "compact", "--json",
                                   data=result.stdout)
                self.assertEqual(compiled.returncode, 0, compiled.stdout)
                prompt = json.loads(compiled.stdout)["prompt"]
                self.assertIn("咖啡馆", prompt)
                self.assertNotIn("海边", prompt)
                self.assertNotIn("海洋", prompt)
        self.assertEqual(base, before)
        self.assertEqual(overlay, original_overlay)
        receipt = merge_cli(base, overlay, "--receipt", "--json")
        self.assertEqual(receipt.returncode, 0, receipt.stdout)
        self.assertEqual(receipt.stderr, "")
        report = json.loads(receipt.stdout)
        self.assertEqual(report["scene"], expected)
        goal = report["receipt"]["goal"]
        self.assertEqual(goal["before"], CAFE)
        self.assertEqual(goal["after"], CAFE)
        self.assertFalse(goal["changed"])
        self.assertEqual(goal["authorization"], "preserved")
        self.assertTrue(goal["ignored_overlay_goal"])

    def test_explicit_replacement_and_strict_preservation_are_distinct(self):
        base = cafe()
        overlay = {"goal": BEACH, "fields": {}}
        result = merge_cli(base, overlay, "--replace-goal", "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout), merge_scenes(base, overlay, replace_goal=True))
        self.assertEqual(json.loads(result.stdout)["goal"], BEACH)
        self.assertIn("goal_changed", result.stderr)
        self.assertNotIn("overlay_goal_ignored", result.stderr)
        receipt = merge_cli(base, overlay, "--replace-goal", "--receipt", "--json")
        self.assertEqual(receipt.returncode, 0, receipt.stdout)
        self.assertEqual(receipt.stderr, "")
        goal = json.loads(receipt.stdout)["receipt"]["goal"]
        self.assertEqual(goal["authorization"], "explicit_overlay_goal")
        self.assertTrue(goal["changed"])
        self.assertFalse(goal.get("ignored_overlay_goal", False))
        strict = merge_cli(base, overlay, "--preserve-goal", "--json")
        self.assertEqual(strict.returncode, 2)
        self.assertEqual(json.loads(strict.stdout)["error"]["code"], "goal_change_not_allowed")
        self.assertEqual(strict.stderr, "")
        with self.assertRaises(WorkflowError):
            merge_scenes(base, overlay, preserve_goal=True)
        both = merge_cli(base, overlay, "--preserve-goal", "--replace-goal", "--json")
        self.assertEqual(both.returncode, 2)
        with self.assertRaises(WorkflowError):
            merge_scenes(base, overlay, preserve_goal=True, replace_goal=True)

    def test_unchanged_or_missing_goal_quiet_and_explicit_missing_rejected(self):
        base = cafe()
        for overlay in ({"fields": {}}, {"goal": CAFE, "fields": {}}):
            with self.subTest(overlay=overlay):
                result = merge_cli(base, overlay, "--json")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(result.stderr, "")
                self.assertEqual(json.loads(result.stdout)["goal"], CAFE)
                report = merge_cli(base, overlay, "--receipt", "--json")
                goal = json.loads(report.stdout)["receipt"]["goal"]
                self.assertEqual(goal["authorization"], "preserved")
                self.assertFalse(goal.get("ignored_overlay_goal", False))
        missing = merge_cli(base, {"fields": {}}, "--replace-goal", "--json")
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(json.loads(missing.stdout)["error"]["code"], "overlay_goal_required")

    def test_exact_field_synchronization_uses_field_not_ignored_overlay_goal(self):
        base = cafe()
        old = base["fields"]["scene"]["value"]
        base["goal"] = old + "。"
        current = "咖啡馆内的长椅与浅木桌，桌上一本打开的书"
        overlay = {"goal": BEACH, "fields": {"scene": field(current)}}
        receipt = merge_cli(base, overlay, "--receipt", "--json")
        self.assertEqual(receipt.returncode, 0, receipt.stdout)
        self.assertEqual(receipt.stderr, "")
        report = json.loads(receipt.stdout)
        self.assertEqual(report["scene"]["goal"], current + "。")
        self.assertEqual(report["scene"]["provenance"]["original_goal"], base["goal"])
        self.assertEqual(report["receipt"]["goal"]["authorization"], "literal_field_synchronization")
        self.assertTrue(report["receipt"]["goal"]["ignored_overlay_goal"])
        raw = merge_cli(base, overlay, "--json")
        self.assertEqual(json.loads(raw.stdout), report["scene"])
        self.assertIn("overlay_goal_ignored", raw.stderr)
        self.assertIn("goal_changed", raw.stderr)
        for strict_overlay in (overlay, {"fields": overlay["fields"]},
                               {"goal": base["goal"], "fields": overlay["fields"]}):
            strict = merge_cli(base, strict_overlay, "--preserve-goal", "--json")
            self.assertEqual(strict.returncode, 2, strict.stdout)
            self.assertEqual(json.loads(strict.stdout)["error"]["code"], "goal_change_not_allowed")

    def test_unproven_new_setting_requires_author_confirmation_not_overlay_goal(self):
        base = cafe()
        overlay = {"goal": BEACH, "fields": {"scene": field("海边礁石和浪花")}}
        result = merge_cli(base, overlay, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "goal_context_review_required")
        self.assertEqual(result.stderr, "")
        with self.assertRaises(WorkflowError) as err:
            merge_scenes(base, overlay)
        self.assertEqual(err.exception.code, "goal_context_review_required")
        self.assertEqual(merge_scenes(base, overlay, replace_goal=True)["goal"], BEACH)
        # A carried-through identical goal isn't a new authorization either.
        identical = deepcopy(overlay)
        identical["goal"] = base["goal"]
        result = merge_cli(base, identical, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "goal_context_review_required")
        confirmed = merge_cli(base, identical, "--replace-goal", "--json")
        self.assertEqual(confirmed.returncode, 0, confirmed.stdout)
        self.assertEqual(json.loads(confirmed.stdout)["goal"], base["goal"])

    def test_removed_literal_and_lock_guard_remain_atomic(self):
        base = cafe()
        base["fields"]["palette"] = field(["暖棕", "米白"])
        base["goal"] += "暖棕配色"
        damaged = {"goal": BEACH, "fields": {"palette": field(None, "not_applicable")}}
        before = deepcopy(base)
        with self.assertRaises(WorkflowError) as exc:
            merge_scenes(base, damaged)
        self.assertEqual(exc.exception.code, "goal_context_review_required")
        self.assertEqual(base, before)
        result = merge_cli(base, damaged, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("goal_context_review_required", result.stdout)
        self.assertEqual(result.stderr, "")
        base["fields"]["light"]["locked"] = True
        before = deepcopy(base)
        blocked = merge_cli(base, {"goal": BEACH, "fields": {"light": field("硬光")}}, "--json")
        self.assertEqual(blocked.returncode, 2)
        self.assertEqual(json.loads(blocked.stdout)["error"]["code"], "locked_field")
        self.assertEqual(blocked.stderr, "")
        self.assertEqual(base, before)

    def test_default_does_not_echo_long_goal_or_ignore_invalid_input(self):
        base = cafe()
        long_goal = "海边夕阳" * 40000
        result = merge_cli(base, {"goal": long_goal, "fields": {}}, "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["goal"], CAFE)
        self.assertNotIn("海边夕阳", result.stdout + result.stderr)
        self.assertLess(len(result.stderr.encode()), 1024)
        for invalid in (None, "", [], " "):
            with self.subTest(invalid=invalid):
                result = merge_cli(base, {"goal": invalid, "fields": {}}, "--json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr, "")
                with self.assertRaises(WorkflowError):
                    merge_scenes(base, {"goal": invalid, "fields": {}})
        with self.assertRaises(WorkflowError):
            merge_scenes(base, {"goal": "\ud800", "fields": {}})


if __name__ == "__main__":
    unittest.main()
