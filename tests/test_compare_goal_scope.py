"""A/B must not remove a stated goal fact or mislabel preview handoffs."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compare import build_comparison, verify_comparison
from ds.compiler import compile_scene
from ds.flow_contract import attach_intent_review
from ds.goal_claims import control_value, equivalent
from ds.render.handoff_receipt import handoff_receipt
from ds.scene_context import goal_literal_review
from test_compare_admission import run

ROOT = Path(__file__).resolve().parents[1]
LEFT = "从画面左侧来的柔光"
RIGHT = "从画面右侧来的硬光"
FIXED_GOAL = "只用从画面左侧来的柔光拍摄阅读人像。"


def source(goal=FIXED_GOAL):
    s = json.loads((ROOT / "examples/00-portrait-single.json").read_text())
    s["goal"] = goal
    s["fields"]["light"]["value"] = LEFT
    return s


def historical_conflict_packet(version):
    """Reconstruct the exact old packet, not a mismatched prompt/digest."""
    packet = build_comparison(source("阅读人像。"), "light", RIGHT,
                              prompt_style="legacy", _historical_version=2)
    for name, row in packet["variants"].items():
        row["scene"]["goal"] = FIXED_GOAL
        compiled = compile_scene(row["scene"], delivery=True)
        assert compiled["ok"], compiled["issues"]
        receipt = handoff_receipt(compiled, row["scene"], prompt_style="legacy",
                                  delivery=True, require_coordination=False, historical=True)
        packet["variants"][name] = {"scene": row["scene"], **{key: receipt[key] for key in (
            "prompt", "issues", "prompt_style", "source_scene_sha256", "source_hash_basis", "coordination_status")}}
    if version == 1:
        packet["schema_version"] = 1
        packet.pop("policy")
        packet["variants"] = {name: {key: row[key] for key in ("scene", "prompt", "issues")}
                              for name, row in packet["variants"].items()}
    return packet


class ComparisonGoalScopeTests(unittest.TestCase):
    def test_explicit_author_goal_fragment_cannot_be_removed_by_comparison(self):
        scene = source()
        before = deepcopy(scene)
        proposed = deepcopy(scene)
        proposed["fields"]["light"]["value"] = RIGHT
        self.assertTrue(compile_scene(scene, delivery=True)["ok"])
        self.assertTrue(compile_scene(proposed, delivery=True)["ok"])
        self.assertEqual(goal_literal_review(scene, proposed)["related_path"], "light")
        rc, error = run("ds.compare", "create", "-", "--field", "light",
                        "--value", json.dumps(RIGHT), text=json.dumps(scene))
        self.assertEqual(rc, 2, error)
        for token in ("COMPARISON_GOAL_CONFLICT", "light", LEFT, "ds revise", "goal", "中性"):
            self.assertIn(token, str(error))
        self.assertNotIn("variants", error)
        self.assertNotIn("prompt", error)
        with self.assertRaisesRegex(ValueError, "COMPARISON_GOAL_CONFLICT"):
            build_comparison(scene, "light", RIGHT)
        self.assertEqual(scene, before)

    def test_exact_historical_v1_and_v2_conflicts_are_not_verified(self):
        for version in (1, 2):
            with self.subTest(version=version):
                packet = historical_conflict_packet(version)
                rc, checked = run("ds.compare", "verify", "-", text=json.dumps(packet))
                self.assertEqual(rc, 2, checked)
                self.assertIn("COMPARISON_GOAL_CONFLICT", str(checked))
                self.assertFalse(verify_comparison(packet)["ok"])
                self.assertNotIn("variants", checked)

    def test_neutral_and_quoted_goals_preserve_exact_same_brief_and_one_leaf(self):
        for goal in ("自然阅读人像。", "招牌上写着“从画面左侧来的柔光”，阅读人像。"):
            with self.subTest(goal=goal):
                s = source(goal)
                b = build_comparison(s, "light", RIGHT)
                self.assertTrue(verify_comparison(b)["ok"])
                self.assertEqual(b["variants"]["a"]["scene"], s)
                expected = deepcopy(s)
                expected["fields"]["light"]["value"] = RIGHT
                self.assertEqual(b["variants"]["b"]["scene"], expected)

    def test_equivalent_registered_literal_is_not_misclassified_as_removal(self):
        s = source("平视，阅读人像。")
        s["fields"]["camera.angle"]["value"] = "平视"
        b = build_comparison(s, "camera.angle", "机位平视")
        a, changed = [b["variants"][name]["scene"] for name in ("a", "b")]
        self.assertTrue(equivalent("camera.angle", control_value("camera.angle", a["fields"]["camera.angle"]),
                                   control_value("camera.angle", changed["fields"]["camera.angle"])))
        self.assertTrue(verify_comparison(b)["ok"])
        self.assertEqual(a["goal"], changed["goal"])

    def test_nested_light_leaf_preserves_other_fields_but_goal_is_still_protected(self):
        s = source("阅读人像，只用柔光。")
        s["fields"]["light"]["value"] = {"quality": "柔光", "direction": "左前方窗光"}
        with self.assertRaisesRegex(ValueError, "COMPARISON_GOAL_CONFLICT"):
            build_comparison(s, "light", "硬光", pointer="/quality")
        s["goal"] = "阅读人像，左前方窗光。"
        with self.assertRaisesRegex(ValueError, "COMPARISON_GOAL_CONFLICT"):
            build_comparison(s, "light", "右侧窗光", pointer="/direction")
        s["goal"] = "书页上写着“柔光”，阅读人像。"
        packet = build_comparison(s, "light", "硬光", pointer="/quality")
        self.assertTrue(verify_comparison(packet)["ok"])


    def test_shared_guard_protects_typed_visual_light_across_catalogs(self):
        s = source("阅读人像，只用柔光。")
        s["fields"]["light"]["value"] = {"quality": "柔光", "direction": "左前方窗光"}
        before = deepcopy(s)
        for args in (("method", "apply", "-", "atl-05-64180b8145da"),
                     ("assets", "apply", "-", "light-side-back-strand")):
            with self.subTest(args=args):
                rc, error = run("ds", *args, "--json", text=json.dumps(s))
                self.assertEqual(rc, 2, error)
                self.assertEqual(error["error"]["code"], "goal_context_review_required")
                self.assertIn("柔光", str(error))
        self.assertEqual(s, before)
        for goal in ("阅读人像。", "书页上写着“柔光”，阅读人像。"):
            s["goal"] = goal
            for args in (("method", "apply", "-", "atl-05-64180b8145da"),
                         ("assets", "apply", "-", "light-side-back-strand")):
                rc, updated = run("ds", *args, "--json", text=json.dumps(s))
                self.assertEqual(rc, 0, updated)
                self.assertEqual(updated["goal"], goal)
        # Unknown arbitrary metadata is not enrolled in the guard.
        opaque = deepcopy(before)
        opaque["goal"] = "阅读人像，内部标记测试甲。"
        opaque["fields"]["light"]["value"]["id"] = "测试甲"
        after = deepcopy(opaque)
        after["fields"]["light"]["value"]["id"] = "测试乙"
        self.assertIsNone(goal_literal_review(opaque, after))


class HandoffScopeTests(unittest.TestCase):
    def test_preview_and_delivery_are_distinguished_without_changing_old_status(self):
        s = source("阅读人像。")
        pending = attach_intent_review(s, [{"message": "核对原文"}])
        rc, accepted = run("ds", "confirm-intent", "-", "--accept-prose", "--json", text=json.dumps(pending))
        self.assertEqual(rc, 0, accepted)
        for scene, flags, expected_scope, code in (
            (pending, (), "draft_preview", 0),
            (s, (), "specification_preview", 0),
            (accepted, (), "specification_preview", 0),
            (pending, ("--delivery",), "blocked", 2),
            (accepted, ("--delivery",), "delivery_admitted", 0),
            (s, ("--delivery", "--max-chars", "1"), "blocked", 2),
        ):
            with self.subTest(expected=expected_scope):
                rc, receipt = run("ds", "compile", "-", "--handoff", "--json", *flags, text=json.dumps(scene))
                self.assertEqual(rc, code, receipt)
                self.assertEqual(receipt["handoff_version"], 2)
                self.assertEqual(receipt["prompt_scope"], expected_scope)
                self.assertEqual(receipt["status"], "admitted" if rc == 0 else "blocked")
                self.assertEqual(receipt["ok"], rc == 0)
                self.assertFalse(receipt["backend_called"])
                self.assertEqual(receipt["actual_image"], "not_inspected")
                if rc == 0:
                    full_code, full = run("ds", "compile", "-", "--json", *flags, text=json.dumps(scene))
                    self.assertEqual(full_code, 0)
                    self.assertEqual(receipt["prompt"], full["prompt"])
                    self.assertEqual(receipt["issues"], full["issues"])
                    self.assertNotIn("prompt_scope", full)
                else:
                    self.assertIsNone(receipt["prompt"])

    def test_bounded_failure_keeps_admission_scope(self):
        from ds.diagnostic_output import bound_failure
        large = {"ok": False, "handoff_version": 1, "status": "blocked", "prompt": None,
                 "prompt_scope": "blocked", "issues": [{"code": "TEST", "message": "x" * 100000}]}
        bounded = bound_failure(large)
        self.assertEqual(bounded["prompt_scope"], "blocked")
        self.assertIsNone(bounded["prompt"])
        self.assertTrue(bounded["diagnostic_projection"]["truncated"])
