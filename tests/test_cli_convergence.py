"""Default human journey and saved output do not change machine truth."""
import json
from pathlib import Path
import shlex
import tempfile
import unittest

from test_cli import run_cli


class CliConvergenceTests(unittest.TestCase):
    def test_four_steps_and_single_portrait_default(self):
        result = run_cli("start", "--json")
        guide = json.loads(result.stdout)
        steps = guide["steps"]
        self.assertEqual(len(steps), 4)
        self.assertIn("ds create ", steps[0]["commands"][0])
        self.assertIn("ds choose ", steps[1]["commands"][0])
        self.assertIn("--out handoff.json", steps[2]["commands"][0])
        self.assertIn("ds frame-review ", steps[3]["commands"][0])

    def test_help_groups_core_and_specialist_without_hiding_commands(self):
        help_text = run_cli("--help").stdout
        self.assertIn("核心流程", help_text)
        self.assertIn("高级命令", help_text)
        self.assertLess(len(help_text), 3500)
        for name in ("create", "choose", "compile", "frame-review", "plan", "wardrobe", "schema"):
            self.assertIn(name, help_text)
            self.assertEqual(run_cli(name, "--help").returncode, 0)

    def test_saved_selection_is_concise_but_json_preserves_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "候选 list.json"
            scene = root / "场景 one.json"
            raw_scene = root / "scene.json"
            created = run_cli("create", "雨后的街角，一个女生回头微笑", "--out", str(report))
            self.assertEqual(created.returncode, 0, created.stdout)
            selected = run_cli("choose", str(report), "--number", "1", "--out", str(scene))
            self.assertEqual(selected.returncode, 0, selected.stdout)
            summary = json.loads(selected.stdout)
            self.assertEqual(summary["saved_scene"], str(scene))
            self.assertNotIn("fields", summary)
            self.assertIn(str(scene), shlex.split(summary["next_commands"][0]))
            self.assertLess(len(selected.stdout), 3000)
            machine = run_cli("choose", str(report), "--number", "1", "--out", str(raw_scene), "--json")
            self.assertEqual(machine.returncode, 0, machine.stdout)
            self.assertEqual(json.loads(machine.stdout), json.loads(scene.read_text()))
            self.assertEqual(json.loads(raw_scene.read_text()), json.loads(scene.read_text()))

    def test_pending_saved_selection_never_suggests_delivery_before_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "report.json"
            scene = root / "scene.json"
            made = run_cli("create", "女生在海边，嘴角凝住", "--out", str(report))
            self.assertEqual(made.returncode, 0, made.stdout)
            chose = run_cli("choose", str(report), "--number", "1", "--out", str(scene))
            self.assertEqual(chose.returncode, 0, chose.stdout)
            summary = json.loads(chose.stdout)
            self.assertNotEqual(summary["intent_state"], "pending")
            # Explicit confirmation is a separate author-owned transaction.
            # Do not mutate a fingerprinted creation report.
            from ds.flow_contract import attach_intent_review
            pending = attach_intent_review(json.loads(scene.read_text()), [{"message":"作者要求先复核原文。"}])
            scene.write_text(json.dumps(pending,ensure_ascii=False))
            delivery = run_cli("compile", str(scene), "--delivery", "--require-coordination", "--json")
            self.assertEqual(delivery.returncode, 2, delivery.stdout)
            handoff = root / "pending-handoff.json"
            saved = run_cli("compile", str(scene), "--out", str(handoff))
            self.assertEqual(saved.returncode, 2, saved.stdout)
            self.assertFalse(handoff.exists())
            self.assertEqual(saved.stdout, "")
            self.assertIn("INTENT_CONFIRMATION_REQUIRED", saved.stderr)

    def test_saved_compile_is_strict_atomic_export_with_replayable_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "handoff.json"
            source = "examples/03-product.json"
            saved = run_cli("compile", source, "--out", str(target))
            self.assertEqual(saved.returncode, 0, saved.stderr + saved.stdout)
            summary = json.loads(saved.stdout)
            receipt = json.loads(target.read_text())
            self.assertEqual(summary["saved_handoff"], str(target))
            self.assertEqual(summary["prompt"], receipt["prompt"])
            self.assertEqual(receipt["prompt_scope"], "delivery_admitted")
            self.assertTrue(receipt["policy"]["delivery"])
            self.assertTrue(receipt["policy"]["require_coordination"])
            explicit = run_cli("compile", source, "--delivery", "--require-coordination", "--handoff", "--json")
            self.assertEqual(receipt, json.loads(explicit.stdout))
            blocked = run_cli("compile", source, "--out", str(target))
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(receipt, json.loads(target.read_text()))
            invalid = Path(tmp) / "invalid.json"
            invalid.write_text('{"schema_version":1,"goal":"测试","profile":"portrait","fields":{}}')
            bad = Path(tmp) / "bad.json"
            blocked = run_cli("compile", str(invalid), "--out", str(bad))
            self.assertEqual(blocked.returncode, 2)
            self.assertFalse(bad.exists())
            self.assertEqual(blocked.stdout, "")

    def test_coordination_review_blocks_saved_handoff_even_if_delivery_only_passes(self):
        from test_coherent_frame import rooftop

        with tempfile.TemporaryDirectory() as tmp:
            source = json.dumps(rooftop(), ensure_ascii=False)
            prospective = Path(tmp) / "handoff.json"
            ungated = run_cli("compile", "-", "--delivery", "--json", data=source)
            self.assertEqual(ungated.returncode, 0, ungated.stdout)
            self.assertEqual(json.loads(ungated.stdout)["coordination_status"], "needs_review")
            strict = run_cli("compile", "-", "--out", str(prospective), "--json", data=source)
            self.assertEqual(strict.returncode, 2, strict.stdout)
            self.assertFalse(prospective.exists())
            receipt = json.loads(strict.stdout)
            self.assertEqual(receipt["prompt_scope"], "blocked")
            self.assertIsNone(receipt["prompt"])
            self.assertIn("COORDINATION_REVIEW_REQUIRED", {row["code"] for row in receipt["issues"]})

    def test_empty_creation_report_cannot_select_or_claim_readiness(self):
        from copy import deepcopy
        from unittest.mock import patch
        from test_cli import capture_main

        excluded = [{"id": "synthetic/none", "reason": "shot_person_first_reader",
                     "status": "disabled", "message": "没有符合实际首读的布局"}]
        report = {"options": [], "questions": [], "delivery_status": "ready",
                  "requested_count": 1, "shortfall": 1, "status": "partial",
                  "excluded": excluded, "defaults": {}, "actual_image": "not_inspected"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for flags in (("--scene-only", "--json"), ("--json",), (),
                          ("--accept-prose", "--json"),
                          ("--out", str(root / "candidates.json"), "--json"),
                          ("--project", str(root / "history"), "--remember", "--json")):
                with self.subTest(flags=flags), patch("ds.create.create_brief", return_value=deepcopy(report)):
                    code, text = capture_main("create", "合成无解简报", *flags)
                    self.assertEqual(code, 2, text)
                    response = json.loads(text)
                    self.assertFalse(response["ok"])
                    self.assertEqual(response["error"]["code"], "shot_unavailable")
                    self.assertEqual(response["error"]["details"]["excluded"], excluded)
                    self.assertNotIn("scene", response)
                    self.assertNotIn("prompt", response)
                    self.assertEqual(list(root.iterdir()), [])

    def test_actual_unavailable_geometry_uses_same_error_protocol(self):
        result = run_cli("create", "女生在海边，1:3，全身，人物全身占画高85%",
                         "--scene-only", "--json")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        response = json.loads(result.stdout)
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["code"], "shot_unavailable")
        self.assertTrue(response["error"]["details"]["excluded"])
        self.assertNotIn("scene", response)
        self.assertNotIn("prompt", response)

    def test_empty_export_target_does_not_fall_back_to_preview(self):
        from test_coherent_frame import rooftop

        source = json.dumps(rooftop(), ensure_ascii=False)
        for flags in ((), ("--json",)):
            with self.subTest(flags=flags):
                result = run_cli("compile", "-", "--out", "", *flags, data=source)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                output = json.loads(result.stdout if flags else result.stderr)
                self.assertFalse(output["ok"])
                self.assertNotIn("prompt", output)
                self.assertEqual(output["error"]["code"], "compile_output_path")
                self.assertEqual(result.stderr if flags else result.stdout, "")

    def test_invalid_export_destination_withholds_admitted_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "missing" / "handoff.json"
            for destination, code in ((root, "plan_output_exists"), (missing, "plan_output_directory")):
                for flags in ((), ("--json",)):
                    with self.subTest(destination=destination, flags=flags):
                        result = run_cli("compile", "examples/03-product.json", "--out", str(destination), *flags)
                        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                        output = json.loads(result.stdout if flags else result.stderr)
                        self.assertFalse(output["ok"])
                        self.assertNotIn("prompt", output)
                        self.assertEqual(output["error"]["code"], code)
                        self.assertEqual(result.stderr if flags else result.stdout, "")
                        self.assertEqual(list(root.iterdir()), [])

    def test_saved_handoff_preserves_required_layout_and_refuses_backend_downgrade(self):
        from test_handoff_receipt import scene, backend

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, profile, handoff = (root / name for name in ("source.json", "backend.json", "handoff.json"))
            source.write_text(json.dumps(scene(), ensure_ascii=False))
            profile.write_text(json.dumps(backend("conditioned")))
            options = ("compile", str(source), "--backend", str(profile), "--layout-control", "regions=required")
            saved = run_cli(*options, "--out", str(handoff))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            summary, receipt = json.loads(saved.stdout), json.loads(handoff.read_text())
            self.assertEqual(summary["reference_count"], 1)
            self.assertEqual(summary["layout_control"], {"regions": "required"})
            self.assertEqual(receipt["policy"]["layout_control"], {"regions": "required"})
            self.assertTrue(receipt["render_preflight"]["layout_preflight"]["handoff"]["regions"])
            self.assertTrue(summary["preflight_present"])
            self.assertIn("PREFLIGHT_UNVERIFIED", summary["note"])
            plan = run_cli("frame-review", str(source), "--handoff", str(handoff), "--json")
            self.assertEqual(plan.returncode, 0, plan.stdout)
            review = json.loads(plan.stdout)
            self.assertFalse(review["spec_ready"])
            self.assertFalse(review["handoff_admission"]["preflight_replayed"])
            self.assertIn("FRAME_REVIEW_HANDOFF_PREFLIGHT_UNVERIFIED",
                          {item["code"] for item in review["spec_issues"]})
            profile.write_text(json.dumps(backend("prompt_only")))
            blocked_path = root / "blocked.json"
            blocked = run_cli(*options, "--out", str(blocked_path))
            self.assertEqual(blocked.returncode, 2)
            self.assertEqual(blocked.stdout, "")
            self.assertFalse(blocked_path.exists())
            self.assertEqual(json.loads(blocked.stderr)["error"]["code"], "render_preflight_blocked")

    def test_actual_saved_four_step_journey_replays_same_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report, scene, handoff = (root / name for name in ("candidates.json", "scene.json", "handoff.json"))
            created = run_cli("create", "雨后的街角，一个女生回头微笑", "--out", str(report))
            self.assertEqual(created.returncode, 0, created.stdout)
            selected = run_cli("choose", str(report), "--number", "1", "--out", str(scene))
            self.assertEqual(selected.returncode, 0, selected.stdout)
            saved = run_cli("compile", str(scene), "--out", str(handoff), "--json")
            self.assertEqual(saved.returncode, 0, saved.stdout)
            self.assertEqual(json.loads(saved.stdout), json.loads(handoff.read_text()))
            checked = run_cli("frame-review", str(scene), "--handoff", str(handoff), "--json")
            self.assertEqual(checked.returncode, 0, checked.stdout)
            plan = json.loads(checked.stdout)
            self.assertTrue(plan["spec_ready"])
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])

    def test_plain_compile_preview_is_marked_without_polluting_prompt(self):
        result = run_cli("compile", "examples/03-product.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("specification_preview", result.stderr)
        self.assertNotIn("specification_preview", result.stdout)
        delivery = run_cli("compile", "examples/03-product.json", "--delivery", "--require-coordination", "--handoff", "--json")
        self.assertEqual(delivery.returncode, 0, delivery.stdout)
        self.assertEqual(json.loads(delivery.stdout)["prompt_scope"], "delivery_admitted")


if __name__ == "__main__":
    unittest.main()
