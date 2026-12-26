"""Canonical v5 visual phrasing; direct projection tests retain historical fixtures."""
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.render.compact_prompt import _rows
from ds.render.model_visual_language import dedup_style

ROOT = Path(__file__).resolve().parents[1]

def example(name):
    return json.loads((ROOT / "examples" / name).read_text())

def projected(scene, professional=True):
    compiled = compile_scene(scene, delivery=True)
    assert compiled["ok"], compiled["issues"]
    rows, omissions = _rows(compiled, compact=True, semantic_trace=[], professional=professional)
    return "\n".join(rows), omissions

class R16VisualLanguage(unittest.TestCase):
    def test_unnamed_light_direction_once_in_typed_clause(self):
        s = example("09-camera-light.json")
        prompt, trace = projected(s)
        old, _ = projected(s, professional=False)
        for role, side in (("主光", "左前方"), ("补光", "右前方"), ("轮廓光", "左后方")):
            self.assertIn(role + " " + side + "高位：照向", prompt)
            self.assertNotIn("由画面" + side + "照入", prompt)
            self.assertIn("由画面" + side + "照入，光源高于受照目标", old)
        self.assertIn(s["fields"]["light"]["value"]["description"], prompt)
        for i, light in enumerate(s["fields"]["light"]["value"]["lights"]):
            self.assertIn(f"参考色温 {light['kelvin']} K", prompt)
            self.assertIn({"path": f"fields.light.value.lights.{i}.azimuth_deg", "value": light["azimuth_deg"],
                           "reason":"lighting_setup_metadata"}, trace)
        self.assertNotIn("光源高于受照目标", prompt)

    def test_authored_light_label_and_quote_are_not_coalesced(self):
        s = example("09-camera-light.json")
        rig = s["fields"]["light"]["value"]
        rig["lights"][0]["label"] = "左前方高位"
        rig["description"] += "灯牌原文“由画面左前方照入，光源高于受照目标”。"
        s["fields"]["light"]["locked"] = True
        prompt, _ = projected(s)
        self.assertIn(rig["description"], prompt)
        self.assertIn("保持光线：", prompt)
        self.assertIn("主光 左前方高位：照向女性、男性，由画面左前方照入，光源高于受照目标", prompt)
        self.assertNotIn("由画面右前方照入", prompt)

    def test_style_positive_not_removed_by_negated_list(self):
        for display in ("不采用电影摄影，轻后期", "仅作为对照，轻后期", "不要真实生活摄影、自然写实摄影，轻后期"):
            with self.subTest(display=display):
                self.assertEqual(dedup_style(display, "轻后期，保留衣物纹理", professional=True),
                                 ("轻后期，保留衣物纹理", []))
        self.assertEqual(dedup_style("自然纪实摄影，轻后期", "轻后期，衣物纹理清楚", professional=True),
                         ("衣物纹理清楚", ["轻后期"]))
        for second in ("轻后期，但保留浓烈黑位", "轻后期，因此压暗背景", "轻后期，否则失焦", "“轻后期”"):
            self.assertEqual(dedup_style("自然纪实摄影，轻后期", second, professional=True), (second, []))

    def test_single_owner_typed_body_parts(self):
        s = example("single-frame/body-contacts.json")
        prompt, _ = projected(s)
        self.assertIn("人物的左手", prompt)
        self.assertIn("人物的右手", prompt)
        self.assertIn("人物的左膝", prompt)
        self.assertNotIn("人物 a的", prompt)
        self.assertNotIn("主体 a的", prompt)

    def test_explicit_stable_owner_not_silently_renamed(self):
        s = example("single-frame/body-contacts.json")
        s["goal"] = "人物 a坐在窗边，左手稳定杯身，右手检查杯沿。"
        prompt, _ = projected(s)
        self.assertIn("人物 a", prompt)
        self.assertIn("主体 a的左膝", prompt)
        # A quoted sign isn't an instruction to bind a physical actor ID.
        s["goal"] = "招牌写着“人物 a”，左手稳定杯身，右手检查杯沿。"
        prompt, _ = projected(s)
        self.assertIn("“人物 a”", prompt)
        self.assertIn("人物的左膝", prompt)

    def test_false_goal_style_cover(self):
        from ds.render.model_visual_language import compact_goal
        goal = "轻后期"
        fields = {"style": {"value":"不要电影摄影，轻后期"}}
        model = {"style": fields["style"]["value"]}
        rendered = "风格与媒介：不要电影摄影，轻后期"
        self.assertEqual(compact_goal(goal, fields, model, rendered, {}, professional=True),
                         (goal, []))

    def test_cli_excluded_style_not_positive_cover(self):
        from test_cli import run_cli
        for style in ("排除以下摄影风格：电影摄影，轻后期", "杜绝电影摄影，轻后期"):
            s = example("09-camera-light.json")
            s["fields"]["style"]["value"] = style
            s["fields"]["aesthetics"]["value"] = "轻后期，衣物纹理清楚"
            s["goal"] += "轻后期"
            result = run_cli("compile", "-", "--delivery", "--handoff", "--json", data=json.dumps(s))
            self.assertEqual(result.returncode, 0, result.stdout)
            receipt = json.loads(result.stdout)
            self.assertIn(style + "；轻后期，衣物纹理清楚", receipt["prompt"])
            self.assertFalse(any(row["reason"] == "exact_style_already_rendered" for row in receipt["prompt_projection"]["omitted"]))
            s["fields"]["aesthetics"]["value"] = "衣物纹理清楚"
            result = run_cli("compile", "-", "--delivery", "--handoff", "--json", data=json.dumps(s))
            self.assertEqual(result.returncode, 0, result.stdout)
            receipt = json.loads(result.stdout)
            self.assertIn(s["goal"], receipt["prompt"])
            self.assertIn(style, receipt["prompt"])

    def test_cli_style_causal_premise_preserved(self):
        from test_cli import run_cli
        s = example("09-camera-light.json")
        s["fields"]["style"]["value"] = "自然纪实摄影，轻后期"
        for connector in ("因而", "由此", "从而", "以便"):
            with self.subTest(connector=connector):
                s["fields"]["aesthetics"]["value"] = "轻后期，" + connector + "压暗背景"
                result = run_cli("compile", "-", "--delivery", "--handoff", "--json", data=json.dumps(s))
                self.assertEqual(result.returncode, 0, result.stdout)
                receipt = json.loads(result.stdout)
                self.assertIn(s["fields"]["aesthetics"]["value"], receipt["prompt"])

    def test_professional_goal_excluded_list_not_positive_cover(self):
        from ds.render.model_visual_language import compact_goal
        for display in ("排除以下摄影风格：电影摄影，轻后期", "杜绝电影摄影，轻后期"):
            fields = {"style": {"value": display}}
            model = {"style": display}
            rendered = "风格与媒介：" + display
            self.assertEqual(compact_goal("轻后期", fields, model, rendered, {}, professional=True),
                             ("轻后期", []))
            # Historical projection remains byte-for-byte replayable.
            self.assertEqual(compact_goal("轻后期", fields, model, rendered, {})[0], "")
