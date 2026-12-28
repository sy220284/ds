"""A dependent qualifier must keep its antecedent through all prompt projections."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.intent_planner import plan_intent
from test_compound_goal_projection import TEXT
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
STYLES = ("compact", "full", "legacy")


def emitted(scene, style):
    code, result = run("compile", "-", "--delivery", "--require-coordination",
                       "--prompt-style", style, "--json", data=json.dumps(scene, ensure_ascii=False))
    if code != 0 or not result["ok"] or result["coordination_status"] != "ready":
        raise AssertionError((code, result))
    return result


def literal_omissions(result):
    core = result.get("goal_projection", {}).get("omitted", [])
    display = result.get("prompt_projection", {}).get("omitted", [])
    return {entry["value"] for entry in (*core, *display)
            if entry["reason"] == "exact_literal_already_rendered"}


class ConnectedGoalProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = plan_intent(TEXT)
        assert plan["candidates"][0]["ready"], plan
        cls.base = plan["candidates"][0]["scene"]

    def test_explicit_connectives_protect_the_chain_but_not_quotes_or_independent_text(self):
        from ds.literal_text import _connected_clause_indices
        self.assertEqual(_connected_clause_indices([
            "画幅4:5", "自然光", "但不压暗人物", "而是突出神情", "所以保留眼部光泽", "木牌在远处"
        ]), {1, 2, 3, 4})
        self.assertEqual(_connected_clause_indices(["甲", "", "然而乙", "同时丙"]), {0, 2, 3})
        self.assertEqual(_connected_clause_indices([
            "画幅4:5", "“但不要裁掉手部”", "木牌写着‘所以’", "不出现水印"
        ]), set())

    def test_normalized_runs_keep_dependent_clause_and_antecedent_all_styles(self):
        for antecedent, connector, continuation, separator in (
            ("半身竖幅4:5", "但", "不要裁掉手部，保留动作线索。", "。"),
            ("50mm平视自然光", "然而", "不要让背景光压过人物的神情。", "。"),
            ("半身竖幅4:5", "因此", "保留身后的窗边空间。", "；"),
            ("50mm平视自然光", "同时", "保留窗外的自然色彩。", "，"),
        ):
            for style in STYLES:
                with self.subTest(antecedent=antecedent, connector=connector, style=style):
                    scene = deepcopy(self.base)
                    scene["goal"] = antecedent + separator + connector + continuation
                    result = emitted(scene, style)
                    group = antecedent + separator + connector
                    self.assertIn(group, result["prompt"])
                    self.assertNotIn(antecedent, literal_omissions(result))
                    self.assertEqual(result["scene"]["goal"], scene["goal"])

    def test_old_exact_literal_and_consecutive_dependencies_remain_intact(self):
        # The light is an existing exact literal, not a normalized token run.
        scene = deepcopy(self.base)
        scene["goal"] = "自然光。但不要让背景光抢眼。因此保留脸部层次。否则人物会失去重点。"
        for style in STYLES:
            with self.subTest(style=style):
                result = emitted(scene, style)
                self.assertIn("自然光。但不要让背景光抢眼。因此保留脸部层次。否则", result["prompt"])
                self.assertNotIn("自然光", literal_omissions(result))

    def test_independent_runs_still_omit_and_quote_and_negation_stay(self):
        scene = deepcopy(self.base)
        scene["goal"] = "半身竖幅4:5；牌子写着“但不要裁掉手部”；不要改掉文字。"
        for style in STYLES:
            with self.subTest(style=style):
                result = emitted(scene, style)
                self.assertNotIn("半身竖幅4:5", result["prompt"])
                self.assertIn("半身竖幅4:5", literal_omissions(result))
                self.assertIn("“但不要裁掉手部”", result["prompt"])
                self.assertIn("不要改掉文字", result["prompt"])

    def test_exact_prefix_scene_and_composition_preserve_dependencies(self):
        base = json.loads((ROOT / "examples/00-portrait-single.json").read_text())
        for path, antecedent in (("scene", "素净的窗边"), ("composition", "人物位于画面右侧")):
            scene = deepcopy(base)
            scene["fields"][path]["value"] = antecedent
            if path == "composition":
                # Exact authored placement now has the same geometric
                # admission requirement as other qualitative side claims.
                # Supply its real visible half-body box; this still tests
                # that the dependent text is retained rather than omitted.
                scene["fields"]["layout"] = {"status":"specified", "value":{
                    "anchors":[{"id":"figure", "subject":"a", "label":"人物上半身", "role":"人物上半身",
                                "box":[.35,.08,.55,.85], "keep":True}], "attention":["figure"]}}
            scene["goal"] = antecedent + "。但不要裁掉近侧眼和手。"
            for style in STYLES:
                with self.subTest(path=path, style=style):
                    result = emitted(scene, style)
                    self.assertIn(antecedent + "。但不要裁掉近侧眼和手", result["prompt"])

    def test_product_scene_overlap_does_not_detach_restriction(self):
        scene = json.loads((ROOT / "examples/03-product.json").read_text())
        scene["fields"]["product"]["value"] = "一只松绿釉陶杯"
        scene["fields"]["scene"]["value"] = "一只松绿釉陶杯。但杯把后方不放置任何道具。"
        result = emitted(scene, "compact")
        self.assertIn("场景：一只松绿釉陶杯。但杯把后方不放置任何道具", result["prompt"])
        self.assertFalse(any(item["reason"] == "exact_product_already_rendered"
                             for item in result["prompt_projection"]["omitted"]))

    def test_connected_group_can_follow_independent_omission(self):
        scene = deepcopy(self.base)
        scene["goal"] = "画幅4:5。自然光。却不要让背景光抢眼。"
        for style in STYLES:
            with self.subTest(style=style):
                result = emitted(scene, style)
                self.assertIn("画幅4:5", literal_omissions(result))
                self.assertNotIn("自然光", literal_omissions(result))
                self.assertIn("自然光。却不要让背景光抢眼", result["prompt"])


if __name__ == "__main__":
    unittest.main()
