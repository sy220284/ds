"""Regional visual effect controls are optical/graded intentions, not rendering claims."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.directions import apply_direction, list_directions
from ds.methods import MethodError, render_method
from test_adaptive_parameters import cli, fixture
from test_atlas_recommendation import with_method
from test_compiler import field

LEAK = "ds-post-film-edge-leak"
MIST = "ds-post-local-colour-mist"
RETRO = "ds-post-retro-edge-falloff"
LATITUDE = "ds-aesthetic-contrast-latitude"
CG = "cinematic-realistic-cg"


class MatureVisualMethodsTests(unittest.TestCase):
    def test_typed_visual_effects_are_independent_bounded_and_not_backend_claims(self):
        for identity, target in ((LEAK, "post"), (MIST, "post"), (RETRO, "post"), (LATITUDE, "grading")):
            with self.subTest(identity=identity):
                rc, schema = cli("method", "schema", identity)
                self.assertEqual(rc, 0, schema)
                self.assertEqual(schema["target"], target)
                self.assertGreaterEqual(len(schema["params"]), 3)
                result = render_method(identity)
                self.assertNotIn("UE", result["instruction"])
                self.assertNotIn("HDR", result["instruction"])
                self.assertNotIn("LOMO", result["instruction"])
                self.assertTrue(result["checks"])
        self.assertIn("暗红", render_method(MIST, {"tint": "低饱和暗红"})["instruction"])
        self.assertIn("画面左边缘", render_method(LEAK, {"region": "画面左边缘"})["instruction"])
        self.assertEqual(render_method(LEAK, {"width_pct": 100})["parameters"]["width_pct"],100)
        with self.assertRaises(MethodError):
            render_method(LEAK, {"width_pct": 101})
        with self.assertRaises(MethodError):
            render_method(MIST, {"region": "整幅画面"})
        with self.assertRaises(MethodError):
            render_method(RETRO, {"color_shift": "随意换色"})
        self.assertIn("高反差", render_method(LATITUDE)["instruction"])

    def test_recommendation_requires_explicit_regions_and_preserves_chosen_values(self):
        scene = fixture("00-portrait-single.json")
        before = deepcopy(scene)
        rc, missing = with_method(scene, LEAK)
        self.assertEqual(rc, 0, missing)
        self.assertNotEqual(missing["status"], "ready", missing)
        rc, ready = with_method(scene, LEAK, {"region": "画面左边缘", "tint": "中性白", "width_pct": 6})
        self.assertEqual(rc, 0, ready)
        self.assertEqual(ready["status"], "ready", ready)
        self.assertEqual(ready["recommended"]["parameters"]["width_pct"], 6)
        rc, invalid = with_method(scene, LEAK, {"region": "没有声明的玻璃边框"})
        self.assertEqual(rc, 0, invalid)
        self.assertNotEqual(invalid["status"], "ready", invalid)
        self.assertEqual(scene, before)
        # A visual effect does not license invention of physical light fixtures.
        rc, unbound = with_method(scene, "atl-05-c808a8a8d8cf")
        self.assertEqual(rc, 0, unbound)
        self.assertNotEqual(unbound["status"], "ready", unbound)

    def test_direct_apply_compose_and_recommend_need_a_specific_region(self):
        scene = fixture("00-portrait-single.json")
        for identity, region in ((LEAK, "画面左边缘"), (MIST, "背景空隙")):
            with self.subTest(identity=identity):
                rc, blocked = cli("method", "apply", "-", identity, data=scene)
                self.assertEqual(rc, 2, blocked)
                self.assertEqual(blocked["error"]["code"], "method_region_required")
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / "params.json"
                    p.write_text(json.dumps({"region": region}, ensure_ascii=False))
                    rc, applied = cli("method", "apply", "-", identity, "--params", p, data=scene)
                    self.assertEqual(rc, 0, applied)
                    p.write_text(json.dumps({"selections": [{"id": identity}]}))
                    rc, blocked = cli("method", "compose", "-", "--selections", p, data=scene)
                    self.assertEqual(rc, 2, blocked)
                rc, strict = cli("compile", "-", "--delivery", "--require-coordination", data=applied)
                self.assertEqual(rc, 0, strict)
        rc, placeholder = with_method(scene, LEAK, {"region": "画边可见空隙"})
        self.assertEqual(rc, 0, placeholder)
        self.assertNotEqual(placeholder["status"], "ready", placeholder)
        # Hand-edited older scenes do not smuggle the generic default past compile.
        old = deepcopy(scene)
        old["fields"]["post"] = field(render_method(LEAK)["instruction"], source="method:" + LEAK)
        rc, refused = cli("compile", "-", "--delivery", "--require-coordination", data=old)
        self.assertEqual(rc, 2, refused)

    def test_regional_recipe_append_deduplicates_and_refuses_same_region_conflicts(self):
        scene = fixture("00-portrait-single.json")
        first = {"id": MIST, "params": {"region": "背景空隙", "tint": "中性灰"}}
        second = {"id": MIST, "params": {"region": "背景空隙", "tint": "低饱和暗红"}, "append": True}
        def compose(steps):
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "selections.json"
                p.write_text(json.dumps({"selections": steps}, ensure_ascii=False))
                return cli("method", "compose", "-", "--selections", p, data=scene)
        rc, blocked = compose([first, second])
        self.assertEqual(rc, 2, blocked)
        self.assertEqual(blocked["error"]["code"], "method_append_conflict")
        rc, same = compose([first, {**first, "append": True}])
        self.assertEqual(rc, 0, same)
        self.assertEqual(same["fields"]["post"]["value"].count("局部彩雾叠景："), 1)
        second["params"]["region"] = "画面左边缘"
        rc, two = compose([first, second])
        self.assertEqual(rc, 0, two)
        self.assertEqual(two["fields"]["post"]["value"].count("局部彩雾叠景："), 2)
        rc, same_again = compose([first, second, {**first, "append": True}])
        self.assertEqual(rc, 0, same_again)
        self.assertEqual(same_again, two)
        rc, strict = cli("compile", "-", "--delivery", "--require-coordination", data=two)
        self.assertEqual(rc, 0, strict)
        # Other two recipes obey the same rule in their regional/global owner.
        for identity, initial, conflict in (
            (LEAK, {"region": "画面左边缘", "tint": "中性白"}, {"region": "画面左边缘", "tint": "浅暖黄"}),
            (RETRO, {"falloff": "轻微"}, {"falloff": "明显但保留边缘关系"}),
        ):
            with self.subTest(identity=identity):
                rc, blocked = compose([{"id": identity, "params": initial},
                                       {"id": identity, "params": conflict, "append": True}])
                self.assertEqual(rc, 2, blocked)
        # Existing conflicting full registered recipe strings cannot compile.
        corrupt = deepcopy(scene)
        second["params"]["region"] = "背景空隙"
        corrupt["fields"]["post"] = field("；".join(render_method(s["id"], s["params"])["instruction"] for s in [first, second]),
                                          source=f"method:{MIST} + method:{MIST}")
        rc, report = cli("compile", "-", "--delivery", "--require-coordination", data=corrupt)
        self.assertEqual(rc, 2, report)

    def test_actual_compose_and_strict_compile_preserve_author_fields(self):
        scene = fixture("00-portrait-single.json")
        original = deepcopy(scene)
        selections = {"selections": [
            {"id": LEAK, "params": {"region": "画面左边缘", "tint": "中性白", "width_pct": 6}},
            {"id": MIST, "params": {"region": "背景空隙", "tint": "低饱和暗红"}, "append": True},
            {"id": LATITUDE},
        ]}
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "selections.json"
            p.write_text(json.dumps(selections, ensure_ascii=False), encoding="utf-8")
            rc, result = cli("method", "compose", "-", "--selections", p, data=scene)
        self.assertEqual(rc, 0, result)
        # compose returns scene plus receipt, or scene depending on API contract.
        after = result.get("scene", result)
        self.assertEqual(after["goal"], original["goal"])
        for path in original["fields"]:
            self.assertEqual(after["fields"][path], original["fields"][path], path)
        self.assertIn("局部成像漏光", after["fields"]["post"]["value"])
        self.assertIn("低饱和暗红", after["fields"]["post"]["value"])
        rc, comp = cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", data=after)
        self.assertEqual(rc, 0, comp)
        self.assertIn("局部成像漏光", comp["prompt"])
        self.assertIn("低饱和暗红", comp["prompt"])
        self.assertIn("高反差", comp["prompt"])
        # A post selection is not allowed to replace an author's locked finish.
        locked = deepcopy(original)
        locked["fields"]["post"] = field("保持已有的局部曝光", locked=True)
        rc, blocked = cli("method", "apply", "-", LEAK, data=locked)
        self.assertEqual(rc, 2, blocked)
        self.assertEqual(blocked["error"]["code"], "locked_field")

    def test_coloured_choices_do_not_override_explicit_black_white(self):
        scene = fixture("00-portrait-single.json")
        scene["fields"]["palette"] = field({"scope": "whole_frame", "color_mode": "grayscale", "description": "整幅纯黑白"})
        # Applying a colored post effect must fail; the neutral alternative still renders.
        for identity, params in (
            (MIST, {"region": "背景空隙", "tint": "低饱和暗红"}),
            (LEAK, {"region": "画面左边缘", "tint": "暖橙红"}),
            (RETRO, {"color_shift": "边缘偏冷青"}),
        ):
            with self.subTest(identity=identity):
                rc, report = with_method(scene, identity, params)
                self.assertEqual(rc, 0, report)
                self.assertNotEqual(report["status"], "ready", report)
        rc, report = with_method(scene, LEAK, {"region": "画面左边缘", "tint": "中性白"})
        self.assertEqual(rc, 0, report)
        self.assertEqual(report["status"], "ready", report)

    def test_explicit_post_exclusions_are_scoped_not_overridden(self):
        for identity, params, forbidden in (
            (MIST, {"region": "背景空隙", "tint": "低饱和暗红"}, "不要红雾"),
            (LEAK, {"region": "画面左边缘", "tint": "中性白"}, "禁止漏光"),
            (RETRO, {}, "不要暗角"),
        ):
            with self.subTest(identity=identity):
                scene = fixture("00-portrait-single.json")
                scene["fields"]["negative"] = field(forbidden)
                rc, report = with_method(scene, identity, params)
                self.assertEqual(rc, 0, report)
                self.assertNotEqual(report["status"], "ready", report)
        scene = fixture("00-portrait-single.json")
        scene["fields"]["negative"] = field("不要红雾，不渲染文字")
        rc, report = with_method(scene, MIST, {"region": "背景空隙", "tint": "中性灰"})
        self.assertEqual(rc, 0, report)
        self.assertEqual(report["status"], "ready", report)

    def test_exclusion_aliases_and_local_limit_not_confused(self):
        for negative, ready in (("不要出现红雾", False), ("不要红雾遮住眼睛", True),
                                ("不要出现漏光", True), ("不要出现彩雾", False)):
            scene = fixture("00-portrait-single.json")
            scene["fields"]["negative"] = field(negative)
            rc, result = with_method(scene, MIST, {"region": "背景空隙", "tint": "低饱和暗红"})
            self.assertEqual(rc, 0, result)
            self.assertEqual(result["status"] == "ready", ready, result)

    def test_typed_whole_frame_medium_honors_explicit_exclusions(self):
        scene = fixture("00-portrait-single.json")
        for path in ("style", "aesthetics"):
            scene["fields"].pop(path, None)
        scene["fields"]["camera.lens_mm"] = field(None, "not_applicable")
        chosen = apply_direction({"direction": CG, "fields": scene["fields"]})
        scene["fields"], scene["coherence"] = chosen["fields"], chosen["coherence"]
        for negative in ("不要三维渲染", "不要3D渲染", "不要出现三维渲染",
                         "禁止CG", "不要cg渲染", "不要出现Cg图像"):
            with self.subTest(negative=negative):
                scene["fields"]["negative"] = field(negative)
                rc, blocked = cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(rc, 2, blocked)
        for negative in ("不要三维渲染造成塑料肤质", "不要CG造成塑料肤质",
                         "不要CG图像遮住面部", "不要CGA文字"):
            with self.subTest(negative=negative):
                scene["fields"]["negative"] = field(negative)
                rc, allowed = cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(rc, 0, allowed)

    def test_discover_analogy_is_candidate_not_backend_claim(self):
        for query, identity in (("HDR效果", LATITUDE), ("LOMO效果", RETRO),
                                ("红朦雾感", MIST), ("轻度局部漏光", LEAK)):
            with self.subTest(query=query):
                rc, hits = cli("method", "list", "--query", query)
                self.assertEqual(rc, 0, hits)
                result = next(row for row in hits if row["id"] == identity)
                self.assertEqual(result["match"]["kind"], "intent")
                self.assertTrue(result["match"]["candidate_only"])
                self.assertTrue(result["match"]["reason"])

    def test_cinematic_cg_direction_is_explicit_typed_medium_not_rendered_claim(self):
        rows = {d["id"]: d for d in list_directions()}
        self.assertIn(CG, rows)
        style = rows[CG]["fields"]["style"]
        self.assertEqual(style["render_medium"], "3d")
        self.assertNotIn("UE", style["description"])
        brief = {"profile": "portrait", "goal": "虚构成年人肖像", "subjects": ["a"],
                 "direction": CG, "fields": {"light": field("作者已指定的左侧光"),
                                               "palette": field("作者指定冷灰暗红")}}
        selected = apply_direction(brief)
        self.assertEqual(selected["fields"]["light"], brief["fields"]["light"])
        self.assertEqual(selected["fields"]["palette"], brief["fields"]["palette"])
        self.assertNotIn("camera.lens_mm", selected["fields"])
        rc, drafted = cli("draft", "-", data=brief)
        self.assertEqual(rc, 0, drafted)
        self.assertEqual(drafted["scene"]["fields"]["style"]["value"]["render_medium"], "3d")
        self.assertEqual(apply_direction({"fields": {}}), {"fields": {}})
        scene = fixture("00-portrait-single.json")
        for path in ("style", "aesthetics"):
            scene["fields"].pop(path, None)
        # A CG direction does not invent actual focal length or optical capture.
        scene["fields"]["camera.lens_mm"] = field(None, "not_applicable")
        direction = apply_direction({"direction": CG, "fields": scene["fields"]})
        scene["fields"], scene["coherence"] = direction["fields"], direction["coherence"]
        rc, compiled = cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", data=scene)
        self.assertEqual(rc, 0, compiled)
        self.assertIn("整幅呈现为三维渲染", compiled["prompt"])
        self.assertNotIn("金属", compiled["prompt"])


if __name__ == "__main__":
    unittest.main()
