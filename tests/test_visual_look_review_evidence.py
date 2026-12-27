"""Review every emitted visible wardrobe/appearance leaf, not merely colors."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame
from ds.render.render_service import prepare_render_prompt
from test_cli import run_cli
from test_frame_admission_policy import scene as rain_scene


def f(value):
    return {"status": "specified", "value": value}


def receipt(plan, *, no_note=(), fail=()):
    return {"plan_id": plan["plan_id"], "items": [
        {"id": row["id"], "state": "fail" if row["id"] in fail else "pass",
         **({} if row["id"] in no_note else {"note": "合成观测用于检验软件门禁。"})}
        for row in plan["requirements"]
    ]}


def look_scene():
    s = create_portraits("女生在海边，全身")["options"][0]["scene"]
    s["fields"].pop("subjects.a.ornament", None)
    s["production"] = {"look": {
        "environment": {"time": "傍晚", "weather": "晴天",
                        "wind": {"state": "present", "direction": "left_to_right", "strength": "light"}},
        "palette": {"blue": {"color": "蓝色", "role": "accent", "region": "袖口"}},
        "subjects": {"a": {
            "hair_wind_response": "发丝轻向画面右侧飘动",
            "garments": [{"id": "coat", "region": "上身", "cut": "宽松短上衣",
                          "material": "丝绸", "finish": "柔光表面", "colors": {"袖口": "blue"},
                          "construction": {"collar": "方领"}, "wind_response": "衣摆轻向右侧摆动"}],
            "accessories": [{"id": "watch", "location": "left_wrist", "state": "present",
                             "label": "腕表", "material": "金属", "count": 1,
                             "colors": {"表带": "blue"}},
                            {"id": "noearring", "location": "both_ears", "state": "absent"}],
        }},
    }}
    return s


def by_source(plan):
    return {row["source"]: row for row in plan["requirements"]}


class VisibleLookReviewTests(unittest.TestCase):
    def test_local_palette_scope_does_not_mask_whole_frame_color_edit(self):
        from copy import deepcopy
        from ds.composition_policy import classify_scene, palette_author_facts
        from ds.scene_visual_effects import stale_author_fact_effects

        # The natural scene palette and an authored, local color coexist.
        # This includes a custom region proven by the accessory's binding.
        original = look_scene()
        for region in ("袖口", "表带"):
            with self.subTest(local=region):
                s = deepcopy(original)
                s["production"]["look"]["palette"]["blue"]["region"] = region
                facts = palette_author_facts(s)
                self.assertFalse(facts["palette"])
                self.assertEqual(facts["palette"], classify_scene(s)["facts"]["palette"])
                self.assertTrue(compile_scene(s, delivery=True)["ok"])
        for region in (None, "背景", "整幅", "whole_frame", "全局"):
            with self.subTest(whole_frame=region):
                s = deepcopy(original)
                color = s["production"]["look"]["palette"]["blue"]
                if region is None:
                    color.pop("region")
                else:
                    color["region"] = region
                facts = palette_author_facts(s)
                self.assertTrue(facts["palette"])
                self.assertEqual(facts["palette"], classify_scene(s)["facts"]["palette"])
                self.assertTrue(any(i["path"] == "fields.palette" for i in stale_author_fact_effects(s)))
                self.assertFalse(compile_scene(s, delivery=True)["ok"])

    def test_all_visible_rendered_leaf_requirements_are_required_evidence(self):
        s = look_scene()
        self.assertTrue(compile_scene(s, delivery=True)["ok"])
        p = frame_review_plan(s)
        rows = by_source(p)
        expected = [
            "production.look.environment.time", "production.look.environment.weather",
            "production.look.environment.wind", "production.look.palette.blue",
            "production.look.subjects.a.hair_wind_response",
            *("production.look.subjects.a.garments.coat." + leaf for leaf in
              ("cut", "material", "finish", "colors.袖口", "construction.collar", "wind_response")),
            *("production.look.subjects.a.accessories.watch." + leaf for leaf in
              ("state", "label", "material", "count", "colors.表带")),
            "production.look.subjects.a.accessories.noearring.state",
        ]
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, rows)
                self.assertTrue(rows[source]["required"])
                self.assertTrue(rows[source]["evidence_required"])
        self.assertTrue(p["coverage"]["coverage_complete"], p["coverage"])
        material = rows["production.look.subjects.a.garments.coat.material"]
        passed = review_frame(s, receipt(p))
        self.assertTrue(passed["production_ready"])
        self.assertFalse(passed["media_read"])
        missing = review_frame(s, receipt(p, no_note={material["id"]}))
        self.assertFalse(missing["production_ready"])
        self.assertEqual(next(x for x in missing["results"] if x["id"] == material["id"])["state"], "unknown")

    def test_hidden_subregion_and_per_owner_accessory_do_not_leak_to_review_or_prompt(self):
        s = look_scene()
        s["fields"]["framing"] = f({"description": "全身", "excluded": [
            "subject:a.left_hand", "subject:a.cuffs", "subject:a.hair",
        ]})
        compiled = compile_scene(s, delivery=True)
        self.assertTrue(compiled["ok"], compiled["issues"])
        prompt = prepare_render_prompt(compiled, "compact", None)["prompt"]
        self.assertNotIn("袖口蓝色", prompt)
        self.assertNotIn("发丝轻向画面右侧飘动", prompt)
        self.assertNotIn("腕表", prompt)
        p = frame_review_plan(s)
        paths = by_source(p)
        self.assertFalse(any("accessories.watch" in path for path in paths))
        self.assertNotIn("production.look.subjects.a.garments.coat.colors.袖口", paths)
        self.assertNotIn("production.look.subjects.a.hair_wind_response", paths)
        self.assertIn("production.look.subjects.a.garments.coat.material", paths)
        self.assertEqual(s["production"]["look"]["subjects"]["a"]["garments"][0]["colors"]["袖口"], "blue")

    def test_projected_region_only_items_are_not_confused_with_items_losing_last_leaf(self):
        from ds.wardrobe_facts import visible_wardrobe
        scene = {"fields":{"framing":f({"description":"半身","shot":"half_body",
                                       "excluded":["subject:a.cuffs"]}),
                           "subjects.a.appearance":f("女生")},
                 "production":{"look":{"subjects":{"a":{"garments":[
                     {"id":"regional","region":"上身"},
                     {"id":"kindonly","region":"上身","kind":"garment"},
                     {"id":"hiddenleaf","region":"上身","colors":{"袖口":"blue"}},
                     {"id":"visibleleaf","region":"上身","colors":{"袖口":"blue"},"material":"棉"},
                     {"id":"hiddenitem","region":"脚部"}]}},
                     "palette":{"blue":{"color":"蓝色","region":"袖口","role":"accent"}}}}}
        before = json.dumps(scene, ensure_ascii=False, sort_keys=True)
        look, omitted = visible_wardrobe(scene)
        items = {item["id"]:item for item in look["subjects"]["a"]["garments"]}
        self.assertEqual(set(items), {"regional","kindonly","visibleleaf"})
        self.assertEqual(items["regional"], {"id":"regional","region":"上身"})
        self.assertEqual(items["kindonly"], {"id":"kindonly","region":"上身","kind":"garment"})
        self.assertEqual(items["visibleleaf"], {"id":"visibleleaf","region":"上身","material":"棉"})
        omitted_by_path = {row["path"]:row["reason"] for row in omitted}
        self.assertEqual(omitted_by_path["production.look.subjects.a.garments.hiddenleaf"], "no_visible_item_detail")
        self.assertEqual(omitted_by_path["production.look.subjects.a.garments.hiddenitem"], "outside_authored_shot")
        self.assertNotIn("palette",look)
        self.assertEqual(json.dumps(scene, ensure_ascii=False, sort_keys=True), before)

    def test_item_with_only_hidden_leaf_does_not_render_empty_contract(self):
        s = create_portraits("女生在海边，半身")["options"][0]["scene"]
        # Explicit limited scope may leave a torso item but none of its
        # independently authored cuff details.
        s["fields"]["framing"] = f({"description": "半身", "excluded": ["subject:a.cuffs"],
            "subject_visibility": {"a": {"mode": "partial", "parts": ["face", "torso"]}}})
        s["production"] = {"look": {"palette": {"blue": {"color": "蓝色", "region": "袖口", "role": "accent"}},
            "subjects": {"a": {"garments": [{"id": "coat", "kind": "garment", "region": "上身",
                                             "colors": {"袖口": "blue"}}]}}}}
        compiled = compile_scene(s, delivery=True)
        self.assertTrue(compiled["ok"], compiled["issues"])
        p = frame_review_plan(s)
        self.assertFalse(any("production.look.subjects.a.garments.coat" in row["source"] for row in p["requirements"]))
        self.assertNotIn("袖口蓝色", compiled["prompt"])
        self.assertNotIn("用于袖口", compiled["prompt"])
        self.assertNotIn("production.look.palette.blue", by_source(p))

    def test_shared_palette_retains_visible_accessory_but_not_hidden_color_region(self):
        s = look_scene()
        s["fields"]["framing"] = f({"description": "全身", "excluded": ["subject:a.cuffs"]})
        compiled = compile_scene(s, delivery=True)
        self.assertTrue(compiled["ok"], compiled["issues"])
        self.assertNotIn("用于袖口", compiled["prompt"])
        self.assertIn("表带蓝色", compiled["prompt"])
        p = frame_review_plan(s)
        paths = by_source(p)
        self.assertNotIn("袖口", paths["production.look.palette.blue"]["expected"]["declared"])
        self.assertIn("production.look.subjects.a.accessories.watch.colors.表带", paths)

    def test_character_alias_and_absent_ornament_have_their_own_note(self):
        s = look_scene()
        s["fields"] = {path.replace("subjects.a.", "character."): row for path, row in s["fields"].items()}
        s["fields"]["layout"]["value"]["anchors"][0]["subject"] = "main"
        s["production"]["look"]["subjects"]["main"] = s["production"]["look"]["subjects"].pop("a")
        p = frame_review_plan(s)
        rows = by_source(p)
        row = rows["production.look.subjects.main.accessories.noearring.state"]
        self.assertEqual(row["expected"]["subject"], "main")
        self.assertIn("不佩戴", row["label"])
        self.assertNotIn("production.look.subjects.a.accessories.noearring.state", rows)
        r = review_frame(s, receipt(p, no_note={row["id"]}))
        self.assertFalse(r["production_ready"])

    def test_no_observable_wind_effect_is_not_a_measured_fact(self):
        s = create_portraits("女生在海边，全身")["options"][0]["scene"]
        s["production"] = {"look": {"environment": {"wind": {"state": "still"}}}}
        p = frame_review_plan(s)
        self.assertIn("production.look.environment.wind", p["coverage"]["uncovered_authored_paths"])
        self.assertFalse(review_frame(s, receipt(p))["production_ready"])

    def test_simple_hand_contact_requires_visible_observation_note_by_cli(self):
        s = rain_scene()
        s["production"] = {"blocking": {"objects": {"umbrella": {"kind": "prop", "label": "透明伞"}},
                                        "actors": {"a": {"hands": {"right": "object:umbrella"}}}}}
        p = frame_review_plan(s)
        row = next(r for r in p["requirements"] if r["id"] == "blocking.hand:a:right")
        self.assertTrue(row["evidence_required"])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "observed.json"
            path.write_text(json.dumps(receipt(p, no_note={row["id"]})), encoding="utf-8")
            r = run_cli("frame-review", "-", "--observed", str(path), "--strict-production", "--json",
                        data=json.dumps(s))
            report = json.loads(r.stdout)
            self.assertEqual(r.returncode, 2, report)
            self.assertFalse(report["production_ready"])

    def test_attention_and_holistic_failed_observations_are_correctable(self):
        s = rain_scene()
        s["fields"]["layout"]["value"]["anchors"].append(
            {"id": "door", "label": "便利店门", "role": "地标", "box": [.1, .2, .05, .1], "keep": True})
        s["fields"]["layout"]["value"]["attention"] = ["door", "figure"]
        p = frame_review_plan(s)
        failed = {"layout.attention", "harmony.visual_unity"}
        r = review_frame(s, receipt(p, fail=failed))
        repair = r["portrait_correction"]
        self.assertTrue(failed.issubset({x["id"] for x in repair["failed"]}))
        self.assertIn("便利店门", repair["prompt"])
        self.assertIn("人物全身", repair["prompt"])
        self.assertFalse(r["production_ready"])
