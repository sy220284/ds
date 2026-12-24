"""Exact global token runs can be omitted from model text only when emitted."""
from copy import deepcopy
import json
import unittest

from ds.intent_planner import plan_intent
from ds.prompt_goal import _literal_goal_projection
from test_method_cli import run

TEXT = ("一位20岁女性，场景：屋顶，服装：浅蓝衬衫，半身竖幅4:5，构图：人物偏左，"
        "光线：自然光，配色：米白暖灰，风格：纪实摄影，审美：自然，姿势：站立，"
        "表情：微笑，视线：看窗外，50mm平视自然光")


class CompoundGoalProjectionTests(unittest.TestCase):
    def test_complete_normalized_compounds_project_once_in_all_cli_styles(self):
        plan = plan_intent(TEXT)
        self.assertTrue(plan["candidates"][0]["ready"])
        source = plan["candidates"][0]["scene"]
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                rc, output = run("compile", "-", "--prompt-style", style, "--json",
                                 data=json.dumps(source, ensure_ascii=False))
                self.assertEqual(rc, 0, output)
                self.assertNotIn("半身竖幅4:5", output["prompt"])
                self.assertNotIn("50mm平视自然光", output["prompt"])
                self.assertEqual(output["prompt"].count("4:5"), 1)
                for phrase in ("半身", "平视", "自然光"):
                    self.assertIn(phrase, output["prompt"])
                self.assertEqual(output["scene"]["goal"], TEXT)
                self.assertEqual(output["scene"]["fields"], source["fields"])
                omitted = {row["value"]: row["represented_by"]
                           for row in output["goal_projection"]["omitted"]}
                self.assertEqual(set(omitted["半身竖幅4:5"]), {"framing", "aspect_ratio"})
                self.assertEqual(set(omitted["50mm平视自然光"]),
                                 {"camera.angle", "camera.lens_mm", "light"})

    def test_tail_or_quoted_control_keeps_entire_source_clause(self):
        text = TEXT.replace("50mm平视自然光", "50mm平视自然光奇妙尾词") + "；牌子写着“半身竖幅4:5”"
        plan = plan_intent(text)
        self.assertTrue(plan["questions"])
        source = plan["candidates"][0]["scene"]
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                code, output = run("compile", "-", "--prompt-style", style, "--json",
                                   data=json.dumps(source, ensure_ascii=False))
                self.assertEqual(code, 0, output)
                self.assertIn("50mm平视自然光奇妙尾词", output["prompt"])
                self.assertIn("“半身竖幅4:5”", output["prompt"])
                self.assertEqual(output["scene"]["goal"], text)

    def test_different_locked_value_manual_source_or_missing_render_never_omits(self):
        fields = {
            "framing": {"value": "半身", "status": "specified", "source": "intent:literal"},
            "aspect_ratio": {"value": "4:5", "status": "specified", "source": "intent:literal"},
        }
        model = {"framing": "半身", "aspect_ratio": "4:5"}
        goal = "半身竖幅4:5"
        reduced, proof = _literal_goal_projection(goal, fields, model, "半身\n4:5")
        self.assertEqual(reduced, "")
        self.assertEqual(set(proof[0]["represented_by"]), set(fields))
        for change, visible_model, emitted in (
            ({"framing": {"value": "中景", "status": "specified", "source": "intent:literal", "locked": True}},
             {"framing": "中景", "aspect_ratio": "4:5"}, "中景\n4:5"),
            ({"aspect_ratio": {"value": "4:5", "status": "specified", "source": "manual"}},
             model, "半身\n4:5"),
            ({}, {"framing": "半身"}, "半身"),
            ({}, model, "4:5"),
        ):
            with self.subTest(change=change, rendered=emitted):
                modified = deepcopy(fields) | change
                self.assertEqual(_literal_goal_projection(goal, modified, visible_model, emitted), (goal, []))

    def test_explicit_label_and_orientation_normalization_only_with_exact_semantics(self):
        fields = {path: {"value": value, "status": "specified", "source": "intent:literal"}
                  for path, value in (("framing", "半身"), ("aspect_ratio", "4:5"),
                                      ("camera.angle", "平视"), ("camera.lens_mm", 50.0))}
        model = {path: str(row["value"]) for path, row in fields.items()}
        rendered = "\n".join(model.values())
        for goal in ("景别：半身竖幅4:5", "画幅：4:5竖幅", "焦距：50mm平视"):
            with self.subTest(goal=goal):
                reduced, proof = _literal_goal_projection(goal, fields, model, rendered)
                self.assertEqual(reduced, "")
                self.assertTrue(proof)
        for goal in ("横幅4:5", "半身竖幅4:5未知后缀", "“半身竖幅4:5”"):
            with self.subTest(goal=goal):
                self.assertEqual(_literal_goal_projection(goal, fields, model, rendered), (goal, []))
