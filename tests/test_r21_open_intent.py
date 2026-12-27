"""Source-bound open locatives and shared manner/physical predicate tests."""
import json
from pathlib import Path
from copy import deepcopy
import unittest
from ds.assets import apply_assets, AssetError
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.portrait_motion import pose_kind


def parsed(text):
    plan = plan_intent({"text": text}, _include_choices=False)
    return plan, plan["candidates"][0]["scene"]["fields"]


class OpenLocatives(unittest.TestCase):
    def test_concrete_unlisted_locations_preserve_literal_and_actor(self):
        for place, action in (("演唱会现场", "微笑"), ("旧书店里","看书"),
                              ("早市","漫步"), ("古城石拱门旁","回头"),
                              ("音乐厅里","看向左侧"), ("船坞旁","迈步")):
            with self.subTest(place=place):
                text = "一位女生在" + place + action
                result = create_portraits(text)
                self.assertEqual(result["delivery_status"], "ready")
                fields = result["options"][0]["scene"]["fields"]
                self.assertEqual(fields["scene"]["value"], "在" + place)
                actor = str({k:v["value"] for k,v in fields.items() if k.startswith("subjects.a.")})
                self.assertIn(action, actor)
                self.assertIn(place, result["options"][0]["prompt"])
                self.assertNotIn(action, fields["scene"]["value"])

    def test_open_location_before_actor(self):
        result = create_portraits("在旧钟表铺门口，一位女生，微笑")
        self.assertEqual(result["delivery_status"], "ready")
        self.assertEqual(result["options"][0]["scene"]["fields"]["scene"]["value"], "在旧钟表铺门口")

    def test_open_location_preserves_owned_held_object_predicate(self):
        for place in ("海边", "旧书店里"):
            for tail in ("手里有一朵花", "手中握着咖啡"):
                with self.subTest(place=place, tail=tail):
                    text = "一位女生在" + place + tail
                    result = create_portraits(text)
                    self.assertEqual(result["delivery_status"], "ready")
                    fields = result["options"][0]["scene"]["fields"]
                    self.assertEqual(fields["scene"]["value"], "在" + place)
                    self.assertIn(tail, fields["subjects.a.hand_gesture"]["value"])

    def test_location_ending_remains_separate_from_gaze_destination(self):
        _, fields = parsed("一位女生在公园看向窗边")
        self.assertEqual(fields["scene"]["value"], "在公园")
        self.assertIn("窗边", str(fields["subjects.a.gaze"]["value"]))

    def test_quoted_and_negative_are_not_affirmative_place(self):
        for text in ('一位女生，照片中写着“在音乐厅里”', '一位女生，不在音乐厅里',
                     '一位女生在画作中的音乐厅里', '一位女生在不知道什么地方'):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertFalse(fields.get("scene", {}).get("value"), (text, fields, plan["questions"]))

    def test_unknown_action_must_not_disappear_into_scene(self):
        plan, fields = parsed("一位女生在旧书店里做某种未知动作")
        self.assertEqual(fields["scene"]["value"], "在旧书店里")
        self.assertTrue(plan["questions"])
        self.assertNotIn("未知动作", fields["scene"]["value"])
        self.assertFalse(fields.get("subjects.a.action", {}).get("value"))
        self.assertIn("未知动作", str(plan["questions"]))

    def test_location_boundary_does_not_eat_predicate_prefix(self):
        for place, action in (("旧钟表铺门口","站着"), ("陶艺市集","漫步")):
            with self.subTest(place=place):
                result = create_portraits("一位女生在" + place + action)
                self.assertEqual(result["delivery_status"], "ready")
                fields = result["options"][0]["scene"]["fields"]
                self.assertEqual(fields["scene"]["value"], "在" + place)
                self.assertTrue(any(action in str(v.get("value")) for k,v in fields.items()
                                    if k.startswith("subjects.a.") and k.endswith((".action", ".pose"))))

    def test_progressive_or_optical_relation_is_not_a_place(self):
        for text in ("一位女生在等待车站朋友", "一位女生在光线下微笑"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertFalse(fields.get("scene", {}).get("value"), (text, fields, plan["questions"]))

    def test_frame_and_weather_relations_are_not_physical_places(self):
        for text in ("一位女生在画外", "一位女生位于画面中央", "一位女生在构图中",
                     "一位女生在风中微笑", "一位女生在雨中漫步", "一位女生在光影中微笑"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertFalse(fields.get("scene", {}).get("value"), (text, fields, plan["questions"]))

    def test_unlisted_author_location_blocks_unrelated_catalog_replacement(self):
        source = json.loads((Path(__file__).resolve().parents[1] / "examples/00-portrait-single.json").read_text())
        source["goal"] = "一位女生在音乐厅里微笑"
        source["fields"]["scene"] = {"status":"unknown","value":None}
        before = deepcopy(source)
        with self.assertRaises(AssetError) as exc:
            apply_assets(source, [{"id":"scene-glass-greenhouse"}])
        self.assertEqual(exc.exception.code, "goal_context_review_required")
        self.assertEqual(source, before)

    def test_manner_is_preserved_and_seated_geometry_is_correct(self):
        for expression in ("安静坐着", "静静坐着", "自然坐着", "从容坐着"):
            with self.subTest(expression=expression):
                result = create_portraits("一位女生在天台，" + expression)
                self.assertEqual(result["delivery_status"], "ready")
                fields = result["options"][0]["scene"]["fields"]
                self.assertEqual(fields["subjects.a.pose"]["value"], expression)
                self.assertEqual(pose_kind(fields), "seated")
                self.assertEqual(fields["layout"]["value"]["anchors"][0]["label"], "坐姿全身")
                self.assertIn(expression, result["options"][0]["prompt"])

    def test_negative_manner_does_not_authorize_seat(self):
        _, fields = parsed("一位女生在公园，不要安静坐着")
        self.assertNotEqual(pose_kind(fields), "seated")
