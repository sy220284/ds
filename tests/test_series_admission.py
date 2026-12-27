"""Series delivery, replay, and local receipt readiness remain distinct."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.compiler import compile_scene
from ds.flow_contract import attach_intent_review, scene_digest
from ds.render.render_service import prepare_render_prompt
from ds.series_planning import plan_series
from ds.series_receipt import SeriesReceiptError, series_review_plan, review_series
from test_coherent_frame import rooftop
from test_method_cli import run
from test_series_receipt import make_series, png


def beats(base, *, n=1):
    return {"beats": [{"id": f"shot-{index}", "purpose": base["goal"], "changes": {}}
                      for index in range(n)]}


def cli_plan(base, spec, *flags):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "beats.json"
        path.write_text(json.dumps(spec))
        return run("series-plan", "-", "--beats", str(path), "--json", *flags, data=json.dumps(base))


def timeline_base():
    base = make_series()["scenes"][0]
    base["production"]["timeline"] = {"mode": "sequence", "step": 1}
    return base


class SeriesAdmissionTests(unittest.TestCase):
    def test_optional_coordination_matches_compile_and_any_failure_is_atomic(self):
        base = rooftop()
        code, plan = cli_plan(base, beats(base), "--delivery")
        self.assertEqual(code, 0, plan)
        self.assertEqual(plan["coordination_status"], "needs_review")
        self.assertEqual(plan["shots"][0]["coordination_status"], "needs_review")
        self.assertIn("HARMONY_PROP_DUTY_REVIEW", [row["code"] for row in plan["shots"][0]["issues"]])
        code, blocked = cli_plan(base, beats(base), "--delivery", "--require-coordination")
        self.assertEqual(code, 2, blocked)
        self.assertIn("COORDINATION_REVIEW_REQUIRED", str(blocked))
        self.assertNotIn("shots", blocked)
        self.assertNotIn("scenes", blocked)
        self.assertNotIn("prompt", blocked)
        self.assertEqual(blocked["coordination_status"], "needs_review")
        # A valid first shot must never escape a later coordination failure.
        first = deepcopy(base)
        first["production"]["blocking"]["actors"]["a"]["hands"].pop("left")
        spec = beats(first, n=2)
        spec["beats"][1]["production"] = deepcopy(base["production"])
        code, blocked = cli_plan(first, spec, "--delivery", "--require-coordination")
        self.assertEqual(code, 2, blocked)
        self.assertEqual(blocked["error"]["beat_index"], 2)
        self.assertNotIn("shots", blocked)
        self.assertNotIn("scenes", blocked)

    def test_new_packet_replays_actual_delivery_style_digest_and_policy(self):
        base = make_series()["scenes"][0]
        for style in ("full", "compact", "legacy"):
            code, plan = cli_plan(base, beats(base, n=2), "--delivery", "--prompt-style", style)
            self.assertEqual(code, 0, plan)
            self.assertEqual(plan["series_plan_version"], 4)
            self.assertEqual(plan["baseline_sha256"], scene_digest(base))
            self.assertTrue(plan["policy"]["delivery"])
            self.assertEqual(plan["policy"]["prompt_style"], "unified")
            for scene, shot in zip(plan["scenes"], plan["shots"]):
                code, handoff = run("compile", "-", "--delivery", "--handoff", "--json",
                                    "--prompt-style", style, data=json.dumps(scene))
                self.assertEqual(code, 0, handoff)
                for field in ("prompt", "source_scene_sha256", "source_hash_basis", "prompt_style", "coordination_status", "issues"):
                    self.assertEqual(shot[field], handoff[field], field)
            code, review = run("series-review", "-", "--json", data=json.dumps(plan))
            self.assertEqual(code, 0, review)
            self.assertEqual(review["admission_status"], "delivery_admitted")
            self.assertTrue(review["audit_replay"]["complete"])
            self.assertTrue(review["recomputed_audit"]["ok"])
            for mutation in ("prompt", "source_scene_sha256", "prompt_style", "policy", "baseline"):
                broken = deepcopy(plan)
                if mutation == "policy":
                    broken["policy"]["delivery"] = False
                elif mutation == "baseline":
                    broken["baseline"]["goal"] += " 新文本"
                else:
                    broken["shots"][0][mutation] = "wrong"
                with self.subTest(mutation=mutation), self.assertRaises(SeriesReceiptError):
                    series_review_plan(broken)

    def test_new_draft_pending_accepted_and_policy_unverified_legacy(self):
        base = attach_intent_review(make_series()["scenes"][0], [{"message": "核实"}])
        preview = plan_series(base, beats(base, n=2))
        self.assertEqual(preview["delivery_status"], "needs_confirmation")
        review = series_review_plan(preview)
        self.assertEqual(review["admission_status"], "draft_preview")
        spec = beats(base, n=2)
        for row in spec["beats"]:
            row["accept_prose"] = row["purpose"]
        admitted = plan_series(base, spec, delivery=True)
        self.assertEqual(series_review_plan(admitted)["admission_status"], "delivery_admitted")
        legacy = {key: preview[key] for key in ("scenes", "shots", "audit", "delivery_status", "prompt_scope")}
        for scene, shot in zip(legacy["scenes"], legacy["shots"], strict=True):
            historical = prepare_render_prompt(compile_scene(scene), "full", None, historical=True)
            shot.update(prompt=historical["prompt"], prompt_style=historical["prompt_style"])
            for key in ("source_scene_sha256", "source_hash_basis", "coordination_status", "issues"):
                shot.pop(key, None)
        old = series_review_plan(legacy)
        self.assertEqual(old["admission_status"], "legacy_unverified")
        self.assertFalse(old["audit_replay"]["complete"])
        self.assertEqual(legacy["shots"][0]["prompt_style"], "layered")
        legacy["shots"][0]["prompt"] = "完全不同的镜头"
        with self.assertRaises(SeriesReceiptError) as err:
            series_review_plan(legacy)
        self.assertEqual(err.exception.code, "SERIES_REVIEW_PROMPT_MISMATCH")

    def test_new_recomputed_timeline_ignores_saved_audit_and_rejects_actual_conflict(self):
        base = timeline_base()
        spec = beats(base, n=2)
        for index, beat in enumerate(spec["beats"], 2):
            beat["production"] = {"timeline": {"mode": "sequence", "step": index}}
        plan = plan_series(base, spec, delivery=True)
        self.assertTrue(plan["audit"]["production"]["timeline"]["shots"][0]["continued_from_baseline"])
        plan["audit"] = {"ok": False, "fabricated": True}
        result = series_review_plan(plan)
        self.assertTrue(result["recomputed_audit"]["ok"])
        self.assertTrue(result["recomputed_audit"]["production"]["timeline"]["shots"][0]["continued_from_baseline"])
        code, audited = run("audit-series", "-", "--json", data=json.dumps(plan))
        self.assertEqual(code, 0, audited)
        self.assertEqual(audited, result["recomputed_audit"])
        invalid = deepcopy(plan)
        invalid["scenes"][1]["production"]["timeline"]["step"] = 2
        shot = invalid["shots"][1]
        scene = invalid["scenes"][1]
        compiled = prepare_render_prompt(compile_scene(scene, delivery=True), invalid["policy"]["prompt_style"], None)
        shot.update(prompt=compiled["prompt"], source_scene_sha256=scene_digest(scene),
                    issues=compiled["issues"], coordination_status=compiled["coordination_status"])
        invalid["audit"] = {"ok": True}
        with self.assertRaises(SeriesReceiptError) as err:
            series_review_plan(invalid)
        self.assertEqual(err.exception.code, "SERIES_REVIEW_AUDIT_CONFLICT")
        self.assertIn("TIMELINE_CLOCK_NOT_FORWARD", str(err.exception.details))

    def test_legacy_missing_baseline_and_variation_is_not_replayed(self):
        legacy = make_series()
        legacy["audit"] = {"ok": True, "variation": {"ok": True}}
        legacy["variation"] = {"must_lock": ["style"], "allow": []}
        legacy["scenes"][0]["production"]["timeline"] = {"mode": "sequence", "step": 1}
        legacy["scenes"][1]["production"]["timeline"] = {"mode": "sequence", "step": 1}
        review = series_review_plan(legacy)
        self.assertEqual(review["admission_status"], "legacy_unverified")
        self.assertFalse(review["audit_replay"]["complete"])
        self.assertFalse(review["recomputed_audit"]["ok"])
        self.assertIn("TIMELINE_CLOCK_NOT_FORWARD", str(review["recomputed_audit"]))
        self.assertNotIn("variation", review["recomputed_audit"])

    def test_backend_profile_and_preflight_replayed_not_trusted(self):
        from test_render_layout_preflight import backend
        base = make_series()["scenes"][0]
        profile = backend(w=4, h=5)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "backend.json"
            path.write_text(json.dumps(profile))
            code, planned = cli_plan(base, beats(base, n=2), "--delivery", "--backend", str(path))
            self.assertEqual(code, 0, planned)
            code, handoff = run("compile", "-", "--delivery", "--handoff", "--backend", str(path),
                                "--json", data=json.dumps(planned["scenes"][0]))
        self.assertEqual(code, 0, handoff)
        self.assertEqual(planned["shots"][0]["render_preflight"], handoff["render_preflight"])
        self.assertEqual(planned["policy"]["backend"], profile)
        self.assertEqual(series_review_plan(planned)["admission_status"], "delivery_admitted")
        bad = deepcopy(planned)
        bad["policy"]["backend"]["sizes"][0] = {"width_px": 8, "height_px": 10}
        with self.assertRaises(SeriesReceiptError) as err:
            series_review_plan(bad)
        self.assertEqual(err.exception.code, "SERIES_REVIEW_ADMISSION_BLOCKED")
        bad = deepcopy(planned)
        bad["shots"][0]["render_preflight"] = {"ok": True}
        with self.assertRaises(SeriesReceiptError) as err:
            series_review_plan(bad)
        self.assertEqual(err.exception.code, "SERIES_REVIEW_REPLAY_MISMATCH")

    def test_continuity_recomputed_even_if_every_shot_recompiles(self):
        base = make_series()["scenes"][0]
        base["fields"]["style"]["locked"] = True
        plan = plan_series(base, beats(base, n=2), delivery=True)
        scene = plan["scenes"][1]
        scene["fields"]["style"]["value"] = "手工绘画"
        shot = plan["shots"][1]
        compiled = prepare_render_prompt(compile_scene(scene, delivery=True), plan["policy"]["prompt_style"], None)
        self.assertTrue(compiled["ok"], compiled["issues"])
        shot.update(prompt=compiled["prompt"], source_scene_sha256=scene_digest(scene),
                    issues=compiled["issues"], coordination_status=compiled["coordination_status"])
        plan["audit"] = {"ok": True, "continuity": {"ok": True}}
        with self.assertRaises(SeriesReceiptError) as err:
            series_review_plan(plan)
        self.assertEqual(err.exception.code, "SERIES_REVIEW_AUDIT_CONFLICT")
        self.assertIn("fixed_value_changed", str(err.exception.details))

    def test_production_aggregate_positive_is_only_authored_and_local_evidence(self):
        from hashlib import sha256
        from ds.create import create_portraits
        base = create_portraits("女生在海边，全身")["options"][0]["scene"]
        bundle = plan_series(base, beats(base), delivery=True)
        plan = series_review_plan(bundle)
        row = plan["shots"][0]
        self.assertTrue(row["frame_review"]["coverage"]["coverage_complete"])
        self.assertTrue(row["frame_review"]["spec_ready"])
        # The generated portrait contract now plans an exact 9:16 canvas.
        data = png(size=(1080, 1920))
        with TemporaryDirectory() as folder:
            Path(folder, "shot.png").write_bytes(data)
            receipt = {"series_plan_id": plan["series_plan_id"], "shots": [{
                "shot_id": row["shot_id"], "path": "shot.png", "observations": {
                    "plan_id": row["plan_id"], "artifact_sha256": sha256(data).hexdigest(),
                    "items": [{"id": req["id"], "state": "pass", "note": "synthetic test only"}
                              for req in row["frame_review"]["requirements"]],
                }}]}
            result = review_series(bundle, receipt, artifact_root=folder)
        self.assertTrue(result["ready"])
        self.assertTrue(result["production_ready"], result["production_missing_evidence"])
        self.assertTrue(result["shots"][0]["production_ready"])
        self.assertFalse(result["pixel_analysis"])
        self.assertIn("generation_provenance", result["unverified"])

    def test_production_aggregate_not_the_old_local_ready(self):
        base = make_series()["scenes"][0]
        for bundle in (make_series(), plan_series(base, beats(base, n=2)),
                       plan_series(base, beats(base, n=2), delivery=True)):
            plan = series_review_plan(bundle)
            with TemporaryDirectory() as folder:
                from hashlib import sha256
                rows = []
                for number, row in enumerate(plan["shots"]):
                    data = png((10, 20, 30 + number))
                    path = row["shot_id"] + ".png"
                    Path(folder, path).write_bytes(data)
                    rows.append({"shot_id": row["shot_id"], "path": path, "observations": {
                        "plan_id": row["plan_id"], "artifact_sha256": sha256(data).hexdigest(),
                        "items": [{"id": "delivery.text", "state": "pass"}],
                    }})
                result = review_series(bundle, {"series_plan_id": plan["series_plan_id"], "shots": rows},
                                       artifact_root=folder)
            self.assertTrue(result["ready"])
            self.assertEqual(result["ready_scope"], "local_container_metadata_and_configured_manual_checks_only")
            self.assertFalse(result["production_ready"])
            self.assertFalse(result["shots"][0]["review"]["production_ready"])
            self.assertIn("frame_review_production_not_ready", result["production_missing_evidence"])
            self.assertFalse(result["shots"][0]["production_ready"])
