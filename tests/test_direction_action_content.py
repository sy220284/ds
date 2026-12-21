"""Source-authored illustration surfaces and distinct umbrella action phases."""

import json
from pathlib import Path
import tempfile
import unittest

from ds.directions import apply_direction
from test_compiler import field
from test_method_cli import run
from test_visual_diversity import scene

ROOT = Path(__file__).resolve().parents[1]
MEDIA = {
    "graphic-high-chroma": ("不透明色块", "轮廓转折"),
    "eastern-ink-space": ("吸墨纸面", "干笔飞白"),
}
PAPER = {"material": "手工棉纸边饰带银箔，保留工艺细节", "texture": "棉纸压纹与银箔接缝可辨"}
PHASES = {
    "action-umbrella-close": ("collapse", "滑套", "伞面仍部分张开", "束带"),
    "action-umbrella-fasten-strap": ("fasten_strap", "拇指和食指", "束带尚未扣好", "滑套"),
}


def drawing_brief(direction):
    value = scene()
    for path in ("style", "aesthetics", "light", "palette", "material", "texture"):
        del value["fields"][path]
    value["fields"]["camera.lens_mm"] = field(None, "not_applicable")
    return {**value, "direction": direction}


class DirectionActionContentTests(unittest.TestCase):
    def test_opt_in_illustration_defaults_are_discoverable_and_reach_compiled_prompt(self):
        status, choices = run("directions", "--json")
        self.assertEqual(status, 0, choices)
        choices = {d["id"]: d for d in choices}
        for identity, (material, texture) in MEDIA.items():
            with self.subTest(direction=identity):
                self.assertIn(material, choices[identity]["fields"].get("material", ""))
                self.assertIn(texture, choices[identity]["fields"].get("texture", ""))
                status, authored = run("draft", "-", "--scene-only", "--json",
                                       data=json.dumps(drawing_brief(identity)))
                self.assertEqual(status, 0, authored)
                for path in ("material", "texture"):
                    self.assertEqual(authored["fields"][path]["source"], f"direction:{identity}")
                    self.assertNotIn(path, authored["coherence"]["fixed"])
                status, compiled = run("compile", "-", "--prompt-style", "compact", "--json",
                                        data=json.dumps(authored))
                self.assertEqual(status, 0, compiled)
                self.assertIn(material, compiled["prompt"])
                self.assertIn(texture, compiled["prompt"])
                for generic in ("表面层次", "真实皮肤", "专业单反", "画面中实际可见物体"):
                    self.assertNotIn(generic, compiled["prompt"])

    def test_selecting_a_direction_preserves_author_intent_and_explicit_nonapplicability(self):
        for identity in MEDIA:
            for material, texture in (
                (field(PAPER["material"], source="author:brief", locked=True), field(PAPER["texture"])),
                (field(None, "not_applicable"), field(None, "unknown")),
            ):
                with self.subTest(direction=identity, status=material["status"]):
                    brief = drawing_brief(identity)
                    brief["fields"].update(material=material, texture=texture)
                    status, actual = run("draft", "-", "--scene-only", "--json", data=json.dumps(brief))
                    self.assertEqual(status, 0, actual)
                    self.assertEqual(actual["fields"]["material"], material)
                    self.assertEqual(actual["fields"]["texture"], texture)

    def test_photography_and_blank_brief_keep_original_opt_in_boundary(self):
        for identity in ("natural-snapshot", "natural-raw", "controlled-editorial",
                         "hard-light-low-key", "documentary-monochrome", None):
            brief = drawing_brief(identity)
            if identity is None:
                del brief["direction"]
            result = apply_direction(brief)
            self.assertNotIn("material", result["fields"])
            self.assertNotIn("texture", result["fields"])
        brief = drawing_brief("natural-raw")
        brief["fields"]["texture"] = field("棉布纤维保留真实的侧光细纹")
        self.assertEqual(apply_direction(brief)["fields"]["texture"], brief["fields"]["texture"])

    def test_umbrella_options_are_discoverable_as_different_action_stages(self):
        status, hits = run("assets", "list", "--tag", "收伞", "--json")
        self.assertEqual(status, 0, hits)
        self.assertEqual({x["id"] for x in hits}, set(PHASES))
        for item in hits:
            phase, required, visible, incompatible = PHASES[item["id"]]
            self.assertEqual(item["value"]["action_stage"]["phase"], phase)
            self.assertIn(required, item["value"]["description"])
            self.assertNotIn(visible, item["value"]["description"])
            self.assertNotIn(incompatible, item["value"]["description"])
        self.assertNotEqual(hits[0]["name"], hits[1]["name"])

    def test_umbrella_binding_preserves_named_object_and_compiles_each_action(self):
        with tempfile.TemporaryDirectory() as folder:
            bindings = Path(folder) / "bindings.json"
            bindings.write_text(json.dumps({"prop": "item"}), encoding="utf-8")
            authored = scene()
            authored["production"]["blocking"]["objects"]["item"]["label"] = "雾灰直柄雨伞"
            for identity, (phase, required, visible, incompatible) in PHASES.items():
                with self.subTest(asset=identity):
                    status, selected = run("assets", "apply", "-", identity, "--subject", "a",
                                           "--bindings", str(bindings), "--json", data=json.dumps(authored))
                    self.assertEqual(status, 0, selected)
                    value = selected["fields"]["subjects.a.action"]["value"]
                    self.assertEqual(value["action_stage"],
                                     {"action": "umbrella_close", "phase": phase, "target": "object:item"})
                    self.assertNotIn("雾灰直柄雨伞", value["description"])
                    self.assertEqual(selected["production"], authored["production"])
                    status, compiled = run("compile", "-", "--prompt-style", "compact", "--json",
                                            data=json.dumps(selected))
                    self.assertEqual(status, 0, compiled)
                    self.assertIn(required, compiled["prompt"])
                    self.assertEqual(compiled["prompt"].count(visible), 1)
                    self.assertEqual(compiled["prompt"].count("雾灰直柄雨伞"), 1)
                    self.assertNotIn("{prop_label}", compiled["prompt"])
                    for machine_marker in ("action_stage", "umbrella_close", "object:item"):
                        self.assertNotIn(machine_marker, compiled["prompt"])

    def test_graphic_example_rejects_the_wrong_stage_before_compile(self):
        sample = str(ROOT / "examples/14-graphic-umbrella-brief.json")
        def draft(asset):
            choices = {"selections": [{"id": asset, "subject": "a", "bindings": {"prop": "umbrella"}}]}
            return run("draft", sample, "--assets", "-", "--scene-only", "--json", data=json.dumps(choices))
        status, good = draft("action-umbrella-close")
        self.assertEqual(status, 0, good)
        code, compiled = run("compile", "-", "--prompt-style", "compact", "--json", data=json.dumps(good))
        self.assertEqual(code, 0, compiled)
        self.assertEqual(compiled["prompt"].count("伞面仍部分张开"), 1)
        self.assertEqual(compiled["prompt"].count("雾灰直柄雨伞"), 1)
        self.assertIn("不透明色块", compiled["prompt"])
        status, bad = draft("action-umbrella-fasten-strap")
        self.assertEqual(status, 2, bad)
        self.assertIn("ACTION_STAGE_CONFLICT", json.dumps(bad))
        self.assertNotIn("scene", bad)

    def test_bound_action_uses_name_once_and_does_not_repeat_its_kind_as_another_noun(self):
        status, choice = run("assets", "show", "action-basket-lift", "--json")
        self.assertEqual(status, 0, choice)
        authored = choice["value"]
        self.assertEqual(authored.count("{prop_label}"), 1)
        self.assertIn("的提梁", authored)
        self.assertNotIn("篮底", authored)
        self.assertNotIn("悬空握持", authored)
