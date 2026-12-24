"""Compact prompt projection retains authored meaning and full machine trace."""
import copy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene

try:
    from ds.compact_prompt import compact_prompt, layered_prompt
except ImportError:
    compact_prompt = None


ROOT = Path(__file__).resolve().parents[1]


def fixture(name="07-layout.json"):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def field(value):
    return {"status": "specified", "value": value}


class CompactPromptTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(compact_prompt, "compact prompt not yet implemented")

    def test_model_text_omits_numeric_boxes_but_keeps_priority_relations_and_safe_zone(self):
        scene = fixture()
        scene["fields"]["framing"] = field({
            "shot":"中景",
            "description":"双人中景，脸与两只手清楚可见；保留标牌文字“shot：原样”",
            "visible":["两只手","伞柄"],
        })
        scene["fields"]["negative"] = field("不加水印。")
        layout = scene["fields"]["layout"]["value"]
        layout["attention"] = ["umbrella-handoff", "giver-face", "receiver-face"]
        layout["relations"] = [{"kind":"left_of", "a":"receiver-face", "b":"giver-face"}]
        scene["production"] = {"capture":{"shutter_seconds":.004,"iso":200,"motion_intent":"freeze"}}
        full = compile_scene(scene)
        self.assertTrue(full["ok"], full["issues"])
        snapshot = copy.deepcopy(full)
        projected = compact_prompt(full)
        self.assertEqual(full, snapshot)
        for key in ("scene","sections","prompt_blocks","coverage","issues"):
            self.assertEqual(projected[key], full[key])
        text = projected["prompt"]
        self.assertEqual(projected["prompt_style"], "compact")
        self.assertNotIn("位置参数：", text)
        self.assertNotIn("以下框位为近似值", text)
        self.assertNotIn("36.6%", text)
        self.assertNotIn("shot：中景", text)
        self.assertIn("“shot：原样”", text)
        self.assertIn("景别", text)
        self.assertIn("两只手、伞柄", text)
        self.assertIn("参考快门 1/250 秒", text)
        self.assertIn("参考 ISO 200", text)
        self.assertIn("下方湿石地留白", text)
        self.assertIn("留边", text)
        self.assertIn("接伞者的脸整体位于递伞者的脸左侧", text)
        self.assertIn("观画顺序：两手与伞柄交接处 → 递伞者的脸 → 接伞者的脸", text)
        self.assertLess(text.index("第一眼读到"), text.index("玻璃门", 0) if "玻璃门" in text else text.index("无字站牌"))
        self.assertLess(len(text), len(full["prompt"]))
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("视觉焦点："))
        self.assertTrue(lines[1].startswith("观画顺序："))
        heads = {line.split("：", 1)[0] for line in lines}
        self.assertTrue({"场景", "构图", "景别与裁切", "人物（女性）", "人物（男性）",
                         "动作与接触（女性）", "视线（女性）", "光线", "配色", "材质与纹理",
                         "风格与审美", "拍摄参数", "排除项"} <= heads)
        layered = layered_prompt(full)
        self.assertEqual(layered["prompt_style"], "layered")
        self.assertTrue(layered["prompt"].startswith("视觉焦点："))
        self.assertIn("\n位置参数：", layered["prompt"])
        self.assertIn("36.6%", layered["prompt"])
        self.assertEqual(layered["prompt_projection"]["omitted"], [])
        omissions = projected["prompt_projection"]["omitted"]
        self.assertTrue(any(x["path"]=="fields.layout.value.anchors.0.box" for x in omissions))
        self.assertTrue(any(x["path"]=="fields.layout.value.safe" for x in omissions))

    def test_exact_print_text_and_human_phrase_survive_machine_artifact_removal(self):
        scene = fixture("03-product.json")
        scene["fields"]["framing"] = field({"shot":"近景","description":"陶杯外形完整。"})
        scene["production"] = {"delivery":{
            "count":1,"independent":True,"width_px":1000,"height_px":1250,
            "format":"png","alpha":False,"text":{"mode":"exact","content":"shot：近景\n位置参数：保留原文"},
        }}
        full = compile_scene(scene)
        self.assertTrue(full["ok"], full["issues"])
        projected = compact_prompt(full)
        self.assertEqual(projected["prompt"].count("shot：近景"), 1)
        self.assertIn("shot：近景\n位置参数：保留原文", projected["prompt"])
        self.assertIn("画布为 1000×1250 像素", projected["prompt"])
        self.assertIn("背景不透明", projected["prompt"])

    def test_exact_goal_duplication_suppressed_but_other_detail_not_fuzzily_collapsed(self):
        scene = fixture("03-product.json")
        scene["fields"]["scene"]["value"] = "石台略湿。杯口有水珠。"
        scene["goal"] = "石台略湿。先看杯沿，再看露足粗陶。"
        result = compact_prompt(compile_scene(scene))
        self.assertEqual(result["prompt"].count("石台略湿"), 1)
        self.assertIn("杯口有水珠。", result["prompt"])
        self.assertIn("先看杯沿，再看露足粗陶。", result["prompt"])
        self.assertEqual(result["scene"]["goal"], scene["goal"])

    def test_explicitly_locked_exclusion_keeps_its_own_constraint_and_lock(self):
        scene = fixture("03-product.json")
        scene["fields"]["negative"] = {**field("不添加水印"), "locked": True}
        projected = compact_prompt(compile_scene(scene))
        self.assertIn("保持排除项：不添加水印", projected["prompt"])
        self.assertNotIn("保持不变：", projected["prompt"])
        self.assertTrue(any(row["path"] == "fields.negative.locked" and row["value"] is True
                            for row in projected["prompt_projection"]["omitted"]))
        self.assertIn("保持不变：排除项", layered_prompt(compile_scene(scene))["prompt"])

    def test_draft_preserves_cast_and_blocking_even_when_legacy_fields_inactive(self):
        scene = {
            "schema_version":1, "goal":"停步剪影", "profile":"portrait",
            "fields":{
                "scene":field("街边的空窗"),
                "subjects.figure.appearance":{"status":"unknown","value":None},
            },
            "production":{
                "cast":{"figure":{"id":"fictional-figure","revision":1,"face":{"shape":"窄椭圆脸"}}},
                "blocking":{"actors":{"figure":{"phase":"rest"}}},
            },
        }
        full = compile_scene(scene,strict=False)
        self.assertTrue(full["ok"], full["issues"])
        projected = compact_prompt(full)
        self.assertIn("人物：", projected["prompt"])
        self.assertIn("窄椭圆脸", projected["prompt"])
        self.assertIn("动作与接触：保持静止姿态", projected["prompt"])

    def test_invalid_compile_does_not_generate_compact_prompt(self):
        bad = compile_scene({"profile":"scene"})
        self.assertFalse(bad["ok"])
        self.assertEqual(compact_prompt(bad), bad)


if __name__ == "__main__":
    unittest.main()
