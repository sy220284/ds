"""Opt-in finish controls remain local and retain physical reference ownership."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from test_method_cli import run

from ds.global_look_controls import (
    format_look_controls, global_look_controls_schema, split_look_controls, validate_global_look,
)


def f(value, status="specified"):
    return {"value": value, "status": status}


class GlobalLookControlTests(unittest.TestCase):
    def test_legacy_and_typed_light_base_are_unchanged(self):
        legacy = {"direction": "从左前来", "quality": "柔"}
        self.assertEqual(split_look_controls("light", legacy), (legacy, None))
        self.assertEqual(format_look_controls("light", legacy), [])
        typed = {"reference_light": "window", "lights": [{"id": "window", "label": "左侧窗"}]}
        typed_with = {**typed, "controls": {"zones": [
            {"region": "领口", "role": "lit", "source_light": "window"},
        ]}}
        snapshot = deepcopy(typed_with)
        self.assertEqual(split_look_controls("light", typed_with)[0], typed)
        self.assertEqual(validate_global_look({"light": f(typed_with)}), [])
        self.assertEqual(typed_with, snapshot)
        msg = " ".join(format_look_controls("light", typed_with))
        self.assertIn("领口", msg)
        self.assertIn("左侧窗", msg)
        self.assertNotIn("source_light", msg)
        without_label = deepcopy(typed_with)
        without_label["lights"] = [{"id": "window", "role": "key", "azimuth_deg": -35, "elevation_deg": 20}]
        readable = " ".join(format_look_controls("light", without_label))
        self.assertIn("主光（方位 -35°，仰角 20°）", readable)
        self.assertNotIn("window", readable)

    def test_shadow_reflection_and_same_region_multiple_lamps_are_independent(self):
        light = {"lights": [{"id": "window", "label": "左窗"}, {"id": "lamp", "label": "台灯"}], "controls": {
            "zones": [{"region": "白衬衣", "role": "lit", "source_light": "lamp"},
                      {"region": "白衬衣", "role": "shade", "source_light": "window"}],
            "shadows": [{"caster": "书脊", "receiver": "桌布", "source_light": "window", "edge": "soft"}],
            "reflections": [{"source": "铜灯罩", "receiver": "桌边", "kind": "colored_bounce", "color": "一点浅金"}],
        }}
        fields = {"light": f(light)}
        self.assertEqual(validate_global_look(fields), [])
        output = " ".join(format_look_controls("light", light))
        for term in ("左窗", "台灯", "桌布", "书脊", "铜灯罩", "浅金"):
            self.assertIn(term, output)
        conflicting = deepcopy(light)
        conflicting["controls"]["zones"][1]["source_light"] = "lamp"
        self.assertIn("GLOBAL_LOOK_CONFLICT", {i["code"] for i in validate_global_look({"light": f(conflicting)})})
        conflicting["controls"]["zones"][1]["source_light"] = "not-defined"
        self.assertIn("GLOBAL_LOOK_UNKNOWN_LIGHT", {i["code"] for i in validate_global_look({"light": f(conflicting)})})

    def test_color_origin_and_white_balance_share_space_without_overwriting(self):
        palette = {"scope": "whole_frame", "color_mode": "full_color", "controls": {
            "colors": [{"kind": "object", "region": "桌面", "color": "雾蓝"},
                       {"kind": "reflection", "region": "桌面", "color": "一抹淡橙"}],
            "white_balance": {"kelvin": 4200, "tint": "magenta"},
        }}
        self.assertEqual(split_look_controls("palette", palette)[0],
                         {"scope": "whole_frame", "color_mode": "full_color"})
        self.assertEqual(validate_global_look({"palette": f(palette)}), [])
        output = " ".join(format_look_controls("palette", palette))
        for token in ("固有色", "雾蓝", "反射色", "淡橙", "白平衡", "4200", "洋红"):
            self.assertIn(token, output)
        bad = deepcopy(palette)
        bad["controls"]["colors"][0]["source_light"] = "window"
        self.assertIn("GLOBAL_LOOK_INVALID", {i["code"] for i in validate_global_look({"palette": f(bad)})})

    def test_bound_texture_prints_surface_region_not_its_machine_identifier(self):
        material = {"controls": {"surfaces": [
            {"id": "wall-surface", "region": "右侧背景墙", "material": "石灰泥", "roughness": .65, "reflectivity": .1},
        ]}}
        texture = {"controls": {"surfaces": [
            {"surface_id": "wall-surface", "pattern": "细短抹刀纹", "scale": "局部细纹", "direction": "向下"},
        ]}}
        fields = {"material": f(material), "texture": f(texture)}
        self.assertEqual(validate_global_look(fields), [])
        self.assertIn("石灰泥", " ".join(format_look_controls("material", material)))
        out = " ".join(format_look_controls("texture", texture, fields))
        self.assertIn("右侧背景墙", out)
        self.assertIn("细短抹刀纹", out)
        self.assertNotIn("wall-surface", out)
        for bad in (
            {"controls": {"surfaces": [{"surface_id": "undefined", "pattern": "细纹"}]}},
            {"controls": {"surfaces": [{"surface_id": "wall-surface", "region": "左墙", "pattern": "细纹"}]}},
        ):
            self.assertTrue(validate_global_look({**fields, "texture": f(bad)}))
        invalid = deepcopy(material)
        invalid["controls"]["surfaces"][0]["roughness"] = True
        self.assertTrue(validate_global_look({**fields, "material": f(invalid)}))

    def test_local_mixed_media_and_post_are_separate_from_frame_medium(self):
        style = {"scope": "whole_frame", "render_medium": "photography", "description": "纪实照片", "controls": {
            "regions": [{"region": "玻璃标贴", "medium": "illustration", "linework": "短而疏的黑线"}],
        }}
        post = {"controls": {"regions": [
            {"region": "远处墙角", "adjustments": [{"kind": "grain", "strength": "subtle", "description": "颗粒只留在阴影"}]},
        ]}}
        self.assertFalse(validate_global_look({"style": f(style), "post": f(post)}))
        look = " ".join(format_look_controls("style", style))
        finish = " ".join(format_look_controls("post", post))
        self.assertIn("玻璃标贴", look)
        self.assertIn("插画", look)
        self.assertIn("远处墙角", finish)
        self.assertIn("颗粒只留在阴影", finish)
        post["controls"]["regions"][0]["region"] = "整幅"
        self.assertTrue(validate_global_look({"post": f(post)}))

    def test_schema_matches_existing_paths_and_inactive_controls_are_not_assumed(self):
        schema = global_look_controls_schema()
        self.assertEqual(set(schema["fields"]), {"light", "palette", "material", "texture", "style", "post"})
        self.assertIsNone(schema["defaults"])
        self.assertEqual(validate_global_look({"light": f({"controls": None}, "unknown")}), [])
        self.assertTrue(validate_global_look({"light": f({"controls": None})}))
        self.assertTrue(validate_global_look({"light": f({"controls": {"zones": []}})}))
        self.assertTrue(validate_global_look({"light": f({"controls": {"cinematic": True}})}))

    def test_all_six_controls_survive_full_compact_and_legacy_real_cli(self):
        seed = Path(__file__).resolve().parents[1] / "examples/01-portrait.json"
        scene = json.loads(seed.read_text(encoding="utf-8"))
        fields = scene["fields"]
        fields["light"] = f({"lights": [
            {"id": "ext-window", "label": "站棚外天光", "role": "key", "target": {"kind": "scene"},
             "azimuth_deg": -35, "elevation_deg": 25},
        ], "controls": {
            "zones": [{"region": "伞柄近端", "role": "lit", "source_light": "ext-window"}],
            "shadows": [{"caster": "站棚横梁", "receiver": "站台石板", "edge": "soft",
                         "source_light": "ext-window"}],
            "reflections": [{"source": "雨后湿石", "receiver": "伞柄", "kind": "diffuse"}],
        }})
        fields["palette"] = f({"description": "冷青灰为主", "controls": {
            "colors": [{"kind": "object", "region": "站台石板", "color": "铅灰"},
                       {"kind": "reflection", "region": "站台石板", "color": "一线淡橙"}],
            "white_balance": {"kelvin": 5100, "tint": "neutral"},
        }})
        fields["material"] = f({"controls": {"surfaces": [
            {"id": "platform-stone", "region": "站台石板", "material": "细砂页岩", "roughness": .55},
        ]}})
        fields["texture"] = f({"controls": {"surfaces": [
            {"surface_id": "platform-stone", "pattern": "细浅层理", "scale": "指宽可辨"},
        ]}})
        fields["style"] = f({"description": "自然纪实摄影", "scope": "whole_frame",
                             "render_medium": "photography", "controls": {"regions": [
                                 {"region": "无字标贴", "medium": "vector", "linework": "局部简线"},
                             ]}})
        fields["post"] = f({"controls": {"regions": [
            {"region": "棚下暗处", "adjustments": [{"kind": "grain", "strength": "subtle",
                                         "description": "克制但可见的颗粒"}]},
        ]}})
        for style in ("full", "compact", "legacy"):
            with self.subTest(style=style):
                code, output = run("compile", "-", "--prompt-style", style, "--json",
                                   data=json.dumps(scene, ensure_ascii=False))
                self.assertEqual(code, 0, output)
                prompt = output["prompt"]
                for phrase in ("伞柄近端", "站棚横梁", "雨后湿石", "局部简线", "白平衡", "细砂页岩",
                               "细浅层理", "固有色", "淡橙", "克制但可见的颗粒"):
                    self.assertIn(phrase, prompt)
                for token in ("platform-stone", "source_light", "white_balance",
                              "render_medium", "colored_bounce"):
                    self.assertNotIn(token, prompt)
