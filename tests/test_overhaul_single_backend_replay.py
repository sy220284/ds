"""Actual CLI closure for a single image handoff with required backend controls."""
import json
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli
from test_handoff_receipt import backend, digest
from test_frame_admission_policy import synthetic


class SingleBackendReplayTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="ds-backend-replay-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        # Use the public create -> choose -> revise flow, not a hand-built
        # source with incomplete visual acceptance criteria.
        candidates = self.root / "candidates.json"
        selected = self.root / "selected.json"
        self.source = self.root / "scene.json"
        for argv in (
            ("create", "雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16", "--out", str(candidates)),
            ("choose", str(candidates), "--number", "1", "--out", str(selected)),
        ):
            run = run_cli(*argv)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        delivery = self.write("delivery.json", {"delivery": {
            "count": 1, "independent": True, "width_px": 900, "height_px": 1600}})
        run = run_cli("revise", str(selected), "--production", str(delivery), "--json")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.source.write_text(run.stdout, encoding="utf-8")
        self.backend = backend()
        self.backend["sizes"] = [{"width_px": 900, "height_px": 1600}]
        self.profile = self.write("backend profile.json", self.backend)
        self.handoff = self.root / "handoff.json"

    def write(self, name, obj):
        file = self.root / name
        file.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return file

    def compile(self):
        run = run_cli("compile", str(self.source), "--backend", str(self.profile),
                      "--layout-control", "regions=required", "--out", str(self.handoff))
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads(run.stdout), json.loads(self.handoff.read_text(encoding="utf-8"))

    def review(self, *args, handoff=None):
        run = run_cli("frame-review", str(self.source), "--handoff", str(handoff or self.handoff),
                      *map(str, args), "--json")
        self.assertEqual(run.stderr, "", run.stderr)
        return run.returncode, json.loads(run.stdout)

    def test_saved_compile_summary_leads_to_replay_and_observation_admission(self):
        summary, handoff = self.compile()
        self.assertEqual(handoff["backend_profile_sha256"], digest(self.backend))
        command = shlex.split(summary["next_commands"][0])
        self.assertIn("--backend", command)
        self.assertEqual(command[command.index("--backend") + 1], str(self.profile))
        replay = run_cli(*command[1:])
        self.assertEqual(replay.returncode, 0, replay.stdout + replay.stderr)
        plan = json.loads(replay.stdout)
        self.assertTrue(plan["handoff_admission"]["preflight_replayed"])
        self.assertTrue(plan["spec_ready"], plan["spec_issues"])
        self.assertTrue(plan["handoff_admission"]["structured_replayed"])
        observations = self.write("obs.json", synthetic(plan))
        code, report = self.review("--backend", self.profile, "--observed", observations, "--strict-production")
        self.assertEqual(code, 0, report)
        self.assertTrue(report["production_ready"])
        self.assertFalse(report["backend_called"])
        self.assertFalse(report["media_read"])
        self.assertEqual(report["assessment"]["actual_image_quality"], "not_inspected")
        code, unverified = self.review("--observed", observations, "--strict-production")
        self.assertEqual(code, 2, unverified)
        self.assertFalse(unverified["production_ready"])
        self.assertTrue(unverified["ready"])
        code, pair = self.review("--backend", self.profile, "--observed", observations,
                                 "--previous", observations, "--strict-production")
        self.assertEqual(code, 0, pair)
        self.assertTrue(pair["production_ready"])
        self.assertTrue(pair["handoff_admission"]["preflight_replayed"])
        self.assertIn("qualitative_comparison", pair)

    def test_absent_profile_is_not_inferred_and_changed_profile_is_rejected(self):
        _, saved = self.compile()
        code, plan = self.review()
        self.assertEqual(code, 0, plan)
        self.assertFalse(plan["spec_ready"])
        self.assertFalse(plan["handoff_admission"]["preflight_replayed"])
        changed = {**self.backend, "sizes": [*self.backend["sizes"]]}
        # Extra size does not alter the admitted requested frame or its preflight.
        # Still must reject a different original capability snapshot.
        changed["sizes"].append({"width_px": 1080, "height_px": 1920})
        different = self.write("other.json", changed)
        code, error = self.review("--backend", different)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "FRAME_REVIEW_HANDOFF_BACKEND_MISMATCH")
        # Forged preflight, authentic profile: digest alone does not prove replay.
        saved["render_preflight"]["layout_preflight"]["handoff"]["regions"][0]["box"][0] += 0.01
        tampered = self.write("tampered.json", saved)
        code, error = self.review("--backend", self.profile, handoff=tampered)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "FRAME_REVIEW_HANDOFF_REPLAY_MISMATCH")

    def test_equivalent_json_order_and_unbound_legacy_profile(self):
        _, saved = self.compile()
        reordered = self.write("same.json", dict(reversed(list(self.backend.items()))))
        code, plan = self.review("--backend", reordered)
        self.assertEqual(code, 0, plan)
        self.assertTrue(plan["handoff_admission"]["preflight_replayed"])
        saved.pop("backend_profile_sha256")
        old = self.write("old.json", saved)
        code, error = self.review("--backend", self.profile, handoff=old)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "FRAME_REVIEW_HANDOFF_BACKEND_UNBOUND")
        # Never attach a backend retroactively to a handoff that did not use one.
        run = run_cli("frame-review", str(self.source), "--backend", str(self.profile), "--json")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["error"]["code"], "review_backend_requires_handoff")
        run = run_cli("frame-review", "-", "--handoff", str(self.handoff), "--backend", "-", "--json",
                      data=self.source.read_text(encoding="utf-8"))
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["error"]["code"], "stdin_conflict")


if __name__ == "__main__":
    unittest.main()
