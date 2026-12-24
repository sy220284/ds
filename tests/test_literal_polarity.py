"""Exact explicit polarity conflicts must not become ready prompts."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from test_goal_bound_controls import TEXT, fixture
from test_method_cli import run


class LiteralPolarityTests(unittest.TestCase):
    def test_typed_camera_target_and_same_owner_negative_description_block(self):
        scene = fixture()
        scene["goal"] = "安静的肖像"
        scene["fields"]["subjects.a.gaze"]["value"] = {
            "target": "camera:lens", "description": "绝不看镜头，注视窗外",
        }
        before = deepcopy(scene)
        for style in ("legacy", "full", "compact"):
            rc, result = run("compile", "-", "--delivery", "--prompt-style", style,
                             "--json", data=json.dumps(scene))
            self.assertEqual(rc, 2, result)
            self.assertIsNone(result["prompt"])
            self.assertTrue(any(i["code"] == "GAZE_DESCRIPTION_CONFLICT"
                                and i["path"] == "subjects.a.gaze"
                                and i["source_text"] == "绝不看镜头" for i in result["issues"]), result)
        self.assertEqual(scene, before)

    def test_typed_distinct_target_and_literal_description_are_not_conflicts(self):
        source = fixture()
        source["goal"] = "安静的肖像"
        for target, description in (
            ("窗外", "不要看镜头，看向窗外"),
            ("camera:lens", "胸牌写着“绝不看镜头”"),
            ("camera:lens", "远处的海报上写着绝不看镜头"),
            ("camera:lens", "主体 b 侧身，绝不看镜头"),
            ("camera:lens", "目光柔和，直视"),
        ):
            with self.subTest(target=target, description=description):
                scene = deepcopy(source)
                scene["fields"]["subjects.a.gaze"]["value"] = {"target": target, "description": description}
                rc, result = run("compile", "-", "--delivery", "--json", data=json.dumps(scene))
                self.assertEqual(rc, 0, result)
                self.assertIn(description, result["prompt"])
        # No global matching on a different actor's local description.
        two = json.loads((Path(__file__).resolve().parents[1] / "examples/01-portrait.json").read_text())
        two["goal"] = "安静的双人肖像"
        two["fields"]["subjects.a.gaze"]["value"] = {"target": "camera:lens"}
        two["fields"]["subjects.b.gaze"]["value"] = {"target": "窗外", "description": "绝不看镜头，注视窗外"}
        rc, result = run("compile", "-", "--delivery", "--json", data=json.dumps(two))
        self.assertEqual(rc, 0, result)

    def test_plan_rejects_same_literal_positive_and_negative_signals(self):
        for text, axis in (
            (TEXT + "；不要微笑", "expression"),
            (TEXT + "；不要看镜头", "gaze"),
            (TEXT.replace("看向镜头", "视线：看向镜头，不看镜头"), "gaze"),
            (TEXT.replace("表情：微笑", "表情：微笑，不微笑"), "expression"),
        ):
            with self.subTest(text=text):
                rc, result = run("plan", "--text", text, "--json")
                self.assertEqual(rc, 0, result)
                self.assertFalse(any(c["ready"] for c in result["candidates"]), result)
                self.assertTrue(any(i["code"] == "request_conflict"
                                    and i["path"] == f"subjects.a.{axis}" for i in result["conflicts"]), result)
                self.assertTrue(all(not c["can_apply"] for c in result["candidates"]), result)

    def test_plan_preserves_distinct_negative_and_positive_and_quoted_literals(self):
        compatible = TEXT.replace("看向镜头", "看向窗外") + "；不要看镜头；不要露齿"
        for text in (compatible, TEXT + "；场景：屋顶的牌子写着“不要看镜头，不微笑”"):
            with self.subTest(text=text):
                rc, result = run("plan", "--text", text, "--json")
                self.assertEqual(rc, 0, result)
                self.assertFalse(any(i["code"] == "request_conflict" and i["path"] in (
                    "subjects.a.gaze", "subjects.a.expression") for i in result["conflicts"]), result)
        rc, result = run("plan", "--text", compatible, "--json")
        self.assertEqual(rc, 0, result)
        self.assertTrue(result["candidates"][0]["ready"], result)
        self.assertEqual(result["candidates"][0]["scene"]["goal"], compatible)
