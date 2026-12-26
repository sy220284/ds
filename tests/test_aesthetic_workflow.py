"""Opt-in mood, grading, impact discovery and aesthetic attainment review."""
from copy import deepcopy
import unittest

from ds.assets import apply_assets, list_assets, load_asset_catalog
from ds.compiler import compile_scene, scene_schema, validate_scene
from ds.directions import apply_direction, list_directions
from ds.frame_review import frame_review_plan, review_frame
from ds.light_study import build_light_study
from ds.methods import load_methods, render_method
from test_compiler import add_subject, field, make_scene
from test_light_study import portrait
from test_visual_diversity import AESTHETIC_DIRECTIONS


def complete_scene():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["subjects.a.appearance"] = field("已选虚构成年人，外貌按原设定")
    return scene


class AestheticWorkflowTests(unittest.TestCase):
    def test_new_dimensions_are_optional_and_compile_only_when_authored(self):
        schema = scene_schema()
        self.assertEqual(schema["dimensions"]["mood"], "情绪基调")
        self.assertEqual(schema["dimensions"]["grading"], "影调与调色")
        scene = complete_scene()
        original = compile_scene(scene)["prompt"]
        self.assertNotIn("情绪基调", original)
        self.assertNotIn("影调与调色", original)
        scene["fields"]["mood"] = field({"tone": "恢宏", "description": "以人物与建筑的尺度对照建立敬畏"})
        scene["fields"]["grading"] = field({"tonal_scale": "中长调", "colour_treatment": "中性物色与轻微胶片色偏"})
        self.assertTrue(validate_scene(scene, strict=True)["ok"])
        prompt = compile_scene(scene)["prompt"]
        self.assertIn("恢宏", prompt)
        self.assertIn("中长调", prompt)
        self.assertIn("轻微胶片色偏", prompt)

    def test_mood_and_aesthetics_assets_are_explicit_atomic_choices(self):
        catalog = load_asset_catalog()
        moods = list_assets(catalog, dimension="mood")
        aesthetics = list_assets(catalog, dimension="aesthetics")
        self.assertEqual(len(moods), 17)
        self.assertIn("mature-mood-melancholic-poised", {row["id"] for row in moods})
        self.assertEqual(len(aesthetics), 20)
        for record in moods + aesthetics:
            with self.subTest(asset=record["id"]):
                scene = apply_assets(complete_scene(), [{"id": record["id"]}], catalog)
                self.assertEqual(scene["fields"][record["target"]]["source"], "asset:" + record["id"])
                self.assertTrue(compile_scene(scene)["ok"])

    def test_expanded_directions_seed_mood_and_grading_without_replacing_authored_light(self):
        directions = {row["id"]: row for row in list_directions()}
        self.assertTrue(AESTHETIC_DIRECTIONS <= directions.keys())
        self.assertEqual(len(directions), 25)
        for identity in sorted(AESTHETIC_DIRECTIONS):
            with self.subTest(direction=identity):
                brief = {"direction": identity, "fields": {"light": field("保留作者指定的窗光")}}
                result = apply_direction(brief)
                self.assertEqual(result["fields"]["light"]["value"], "保留作者指定的窗光")
                self.assertEqual(result["fields"]["mood"]["source"], "direction:" + identity)
                self.assertEqual(result["fields"]["grading"]["source"], "direction:" + identity)
                self.assertEqual(directions[identity]["fixed_paths"],
                                 ["style", "aesthetics", "palette", "mood", "grading"])

    def test_all_methods_have_acceptance_checks_and_aesthetic_metadata_is_validated(self):
        methods = load_methods()
        self.assertTrue(all(record.get("checks") for record in methods.values()))
        # 合流后的技法总数：意图线与审美线并集（2026-12-24 新增 7 项相机观感后 362；2026-12-26 增补 4 项区域成像与双端层次）。
        self.assertEqual(len(methods), 365)
        for identity in ("ds-aesthetic-tonal-scale", "ds-impact-low-angle-colossus",
                         "ds-impact-volumetric-cathedral", "ds-impact-one-anomaly"):
            result = render_method(identity)
            self.assertTrue(result["aesthetic_effect"])
            self.assertTrue(result["moods"])
            self.assertIn(result["impact"], {"含蓄", "平衡", "强烈", "极致"})
            self.assertTrue(result["checks"])

    def test_mood_and_impact_filters_and_cross_catalog_discovery(self):
        from ds.discovery import discover_methods
        from ds.intent_search import discover_choices
        methods = load_methods()
        rows = [{"id": m["id"], "name": m["name"], "category": m["category"], "target": m["target"],
                 "aesthetic_effect": m.get("aesthetic_effect", ""), "moods": m.get("moods", []),
                 "impact": m.get("impact")} for m in methods.values()
                if m.get("impact") == "极致" and any("恢宏" in mood for mood in m.get("moods", []))]
        found = discover_methods(rows, "恢宏")
        self.assertIn("ds-impact-low-angle-colossus", {row["id"] for row in found})
        self.assertTrue(all(row["impact"] == "极致" for row in found))
        result = discover_choices("恢宏", limit=50)
        self.assertEqual(result["status"], "matches")
        self.assertIn("asset", {row["catalog_kind"] for row in result["results"]})
        self.assertIn("method", {row["catalog_kind"] for row in result["results"]})

    def test_tonality_study_changes_only_grading(self):
        scene = portrait()
        original = deepcopy(scene)
        result = build_light_study(scene, mode="tonality")
        self.assertEqual(scene, original)
        self.assertEqual(result["variation_field"], "fields.grading")
        self.assertEqual([shot["shot_id"] for shot in result["shots"]], ["high-long", "mid-long", "low-short"])
        for shot in result["shots"]:
            comparable = deepcopy(shot["scene"])
            comparable["fields"].pop("grading")
            self.assertEqual(comparable, original)
            self.assertTrue(compile_scene(shot["scene"], delivery=True)["ok"])

    def test_aesthetic_review_requires_explicit_human_observations(self):
        scene = complete_scene()
        scene["fields"].update({
            "mood": field("恢宏、庄严"),
            "grading": field("中长调，黑位保留暗部边界"),
            "secondary_read": field("第一眼读人物，第二眼读远处微小出口"),
        })
        plan = frame_review_plan(scene)
        rows = {row["id"]: row for row in plan["requirements"]}
        for key in ("aesthetic:mood", "aesthetic:grading", "aesthetic:secondary_read"):
            self.assertEqual(rows[key]["kind"], "aesthetic_attainment")
            self.assertTrue(rows[key]["evidence_required"])
        result = review_frame(scene, {"plan_id": plan["plan_id"], "items": []})
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["ready"])
        receipt = {"plan_id": plan["plan_id"], "items": [{"id": row["id"], "state": "pass"} for row in plan["requirements"]]}
        self.assertFalse(review_frame(scene, receipt)["ready"])
        for item in receipt["items"]:
            if item["id"].startswith("aesthetic:"):
                item["note"] = "合成测试手工记录：人物周围留白，暗部边界可辨，出口为次要亮点"
        self.assertTrue(review_frame(scene, receipt)["ready"])

    def test_story_relations_cover_authored_emotional_mechanisms(self):
        cases = {
            "isolation": "distance", "anticipation": "approach", "confrontation": "opposition",
            "nostalgia": "trace", "celebration": "gathering", "detachment": "turning_away",
            "resilience": "continuing", "serenity": "stillness", "mystery": "reveal", "tenderness": "sharing",
        }
        for effect, mechanism in cases.items():
            with self.subTest(effect=effect):
                scene = complete_scene()
                scene["fields"]["scene"] = field({
                    "description": "已声明的合成空间",
                    "controls": {"story_relations": [{
                        "effect": effect, "subject": "a", "cue_anchor": "exit", "mechanism": mechanism,
                        "evidence": "出口边缘与人物之间仍有可见距离", "reaction": "人物停在原地，手仍扶着已声明的物件",
                    }]},
                })
                scene["fields"]["layout"] = field({"anchors": [
                    {"id": "exit", "label": "出口边缘", "role": "场景线索", "box": [.7, .2, .1, .2]}
                ]})
                self.assertTrue(validate_scene(scene, strict=True)["ok"], validate_scene(scene, strict=True)["issues"])
                self.assertIn("可见反应", compile_scene(scene)["prompt"])

    def test_old_frame_review_plan_does_not_invent_aesthetic_requirements(self):
        plan = frame_review_plan(complete_scene())
        self.assertFalse(any(row["kind"] == "aesthetic_attainment" for row in plan["requirements"]))


if __name__ == "__main__":
    unittest.main()
