"""An internal draft preview must not authorize unresolved public delivery."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli


class PublicAlternativeAdmissionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="ds-alternative-ingress-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, *args, data=None, code=0):
        result = run_cli(*map(str, args), "--json", data=json.dumps(data, ensure_ascii=False) if data is not None else None)
        self.assertEqual(result.returncode, code, result.stdout[:1200] + result.stderr[:400])
        return json.loads(result.stdout)

    def file(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def manual_scene(self):
        # Ordinary hand-authored DSL fixture with complete scene geometry, not
        # a serialized create candidate or user-mutable plan receipt.
        scene = json.loads((Path(__file__).resolve().parents[1] / "examples/00-portrait-single.json").read_text())
        scene["goal"] = "一位女生，可撑伞或空手"
        return scene

    def test_handwritten_no_receipt_strict_validate_compile_and_export_block(self):
        scene = self.manual_scene()
        self.assertNotIn("provenance", scene)
        for command, flags in (
            ("validate", ("--delivery",)),
            ("compile", ("--delivery", "--require-coordination", "--handoff")),
            ("compile", ("--out", self.root / "handoff.json")),
        ):
            with self.subTest(command=command, flags=flags):
                result = self.cli(command, "-", *flags, data=scene, code=2)
                self.assertFalse(result["ok"])
                self.assertTrue(any(i["code"] == "INTENT_HARD_CONFLICT" and i.get("related_path") == "goal"
                                    for i in result["issues"]), result["issues"])
                self.assertFalse(result.get("prompt"))
        self.assertFalse((self.root / "handoff.json").exists())
        review = self.cli("frame-review", "-", data=scene)
        self.assertFalse(review["spec_ready"])
        self.assertTrue(any(i["code"] == "INTENT_HARD_CONFLICT" for i in review["spec_issues"]))

    def test_public_non_delivery_is_only_draft_and_no_json_bypass_exists(self):
        source = self.manual_scene()
        preview = self.cli("compile", "-", "--handoff", data=source)
        self.assertEqual(preview["prompt_scope"], "draft_preview")
        self.assertTrue(any(i["code"] == "INTENT_HARD_CONFLICT" and i["severity"] == "warning"
                            for i in preview["issues"]), preview["issues"])
        source["_draft_intent_preview"] = True
        blocked = self.cli("compile", "-", "--delivery", "--handoff", data=source, code=2)
        self.assertFalse(blocked["ok"])
        self.assertFalse(blocked.get("prompt"))

    def test_create_choose_and_shot_preview_keep_pending_but_stripping_or_forging_never_delivers(self):
        report_path = self.root / "report.json"
        scene_path = self.root / "selected.json"
        text = "女生在展厅，9:16，可撑伞或空手，不确定"
        report = self.cli("create", text, "--count", 1, "--out", report_path)
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        self.assertEqual(report["options"][0]["prompt_scope"], "draft_preview")
        scene = self.cli("choose", report_path, "--number", 1, "--out", scene_path)
        self.assertEqual(scene["provenance"]["intent_review"]["state"], "pending")
        # Public preview selection remains a draft only if it restores pending
        # provenance. Use the original planner's unplaced scene as shot brief.
        plan = self.cli("plan", "-", data={"text": text})
        pending_scene = plan["candidates"][0]["scene"]
        shots = self.cli("shot-options", "-", "--expand", data=pending_scene)
        self.assertEqual(shots["delivery_status"], "needs_confirmation")
        selected_shot = self.cli("shot-options", "-", "--expand", "--select",
                                 shots["options"][0]["id"], data=pending_scene)
        self.assertEqual(selected_shot["provenance"]["intent_review"]["state"], "pending")
        self.cli("compile", "-", "--delivery", "--handoff", data=selected_shot, code=2)
        unreceipted_shot = deepcopy(pending_scene)
        unreceipted_shot.pop("provenance")
        self.cli("shot-options", "-", "--expand", data=unreceipted_shot, code=2)

        # A mutable JSON digest is not itself proof of delivery admission.
        from ds.flow_contract import scene_digest
        report = json.loads(report_path.read_text(encoding="utf-8"))
        edited_report = deepcopy(report)
        option = edited_report["options"][0]
        option["scene"].pop("provenance")
        option["scene_sha256"] = scene_digest(option["scene"])
        rejected = self.cli("choose", self.file("edited-report.json", edited_report), "--number", 1, code=2)
        self.assertEqual(rejected["error"]["code"], "choose_invalid")
        self.assertTrue(any(i["code"] == "INTENT_HARD_CONFLICT" for i in rejected["error"]["details"]["issues"]))

        for mutation in ("remove_provenance", "remove_review", "forge_accept", "add_decided_field"):
            with self.subTest(mutation=mutation):
                forged = deepcopy(scene)
                if mutation == "remove_provenance":
                    forged.pop("provenance")
                elif mutation == "remove_review":
                    forged["provenance"].pop("intent_review")
                elif mutation == "forge_accept":
                    forged["provenance"]["intent_review"]["state"] = "accepted"
                else:
                    forged["fields"]["subjects.a.action"] = {"status": "specified", "value": "撑伞"}
                    forged.pop("provenance")
                result = self.cli("compile", "-", "--delivery", "--handoff", data=forged, code=2)
                self.assertIn("INTENT_HARD_CONFLICT", {i["code"] for i in result["issues"]})
                self.assertIsNone(result["prompt"])

    def test_explicit_decision_quoted_words_negation_and_valid_dsl_are_not_blocked(self):
        source = self.manual_scene()
        for goal in (
            "一位女生，撑伞",
            "一位女生，双手空着",
            "人物读到书页上的“撑伞或空手”",
            "人物阅读，不要出现人影或倒影中的人",
            "自然阅读肖像，光线还是刚才指定的侧光",
        ):
            with self.subTest(goal=goal):
                source["goal"] = goal
                result = self.cli("compile", "-", "--delivery", "--require-coordination", "--handoff", data=source)
                self.assertTrue(result["ok"])
                self.assertEqual(result["prompt_scope"], "delivery_admitted")

        pair_path = Path(__file__).resolve().parents[1] / "examples/01-portrait.json"
        pair = json.loads(pair_path.read_text(encoding="utf-8"))
        pair["goal"] = "人物分别为20岁女性或40岁男性"
        self.assertTrue(self.cli("compile", "-", "--delivery", "--handoff", data=pair)["ok"])
        # Distribution cannot excuse an explicitly modal, unresolved choice.
        pair["goal"] = "人物分别为20岁女性或40岁男性待定"
        self.cli("compile", "-", "--delivery", "--handoff", data=pair, code=2)


if __name__ == "__main__":
    unittest.main()
