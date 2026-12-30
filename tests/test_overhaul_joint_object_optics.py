"""Explicit local action, object gaze and light-origin facts share admission and replay."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent


class JointObjectOpticsTests(unittest.TestCase):
    def test_side_owned_page_turn_is_local_and_cannot_change_hand_at_delivery(self):
        for hand, other in (("右手", "左手"), ("左手", "右手")):
            phrase = hand + "翻动书页"
            brief = f"女生在图书馆，半身，{phrase}"
            with self.subTest(hand=hand):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
                row = create_portraits(brief, count=1)
                self.assertEqual("ready", row["delivery_status"], row["questions"])
                option = row["options"][0]
                self.assertIn(phrase, option["prompt"])
                self.assertIn("书本与阅读关系完整入画", option["prompt"])
                self.assertEqual(phrase, option["scene"]["fields"]["subjects.a.action"]["value"])
                self.assertTrue(compile_scene(option["scene"], delivery=True)["ok"])
                bad = deepcopy(option["scene"])
                bad["fields"]["subjects.a.action"]["value"] = other + "翻动书页"
                self.assertFalse(compile_scene(bad, delivery=True)["ok"])
                bad["fields"]["subjects.a.action"]["value"] = "翻动书页"
                self.assertFalse(compile_scene(bad, delivery=True)["ok"])

    def test_explicit_object_gaze_keeps_nominal_head_and_modifier_scope(self):
        for target in ("书页", "陶杯", "未完成的陶杯"):
            raw = "眼睛看向" + target
            brief = f"女生在陶艺工作室，半身，{raw}"
            with self.subTest(target=target):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
                facts = plan["semantic_facts"]["facts"]
                self.assertTrue(any(r["axis"] == "gaze" and r["owner"] == "a" and r["canonical"] == target
                                    and r["raw"] == raw and r["polarity"] == "affirmed" for r in facts), facts)
                result = create_portraits(brief, count=1)
                self.assertEqual("ready", result["delivery_status"], result["questions"])
                option = result["options"][0]
                self.assertIn(raw, option["prompt"])
                self.assertTrue(compile_scene(option["scene"], delivery=True)["ok"])
                tampered = deepcopy(option["scene"])
                tampered["fields"]["subjects.a.gaze"]["value"] = "看向远方"
                self.assertFalse(compile_scene(tampered, delivery=True)["ok"])

    def test_object_modifier_does_not_admit_unknown_or_negated_gaze_as_positive(self):
        for phrase in ("眼睛不看向陶杯", "眼睛看向未知物", "如果下雨，眼睛看向陶杯",
                       "海报写着‘眼睛看向陶杯’", "眼睛看向未完成的未知物"):
            with self.subTest(phrase=phrase):
                plan = plan_intent("女生在图书馆，" + phrase, _include_choices=False)
                self.assertFalse(any(row["axis"] == "gaze" and row["polarity"] == "affirmed"
                                     for row in plan["semantic_facts"]["facts"]))

    def test_named_source_origin_without_invented_receiver_and_conflict_rechecked(self):
        for source, direction, wrong in (("阳光", "左上方", "右上方"), ("窗光", "左侧", "右侧")):
            phrase = f"{source}从{direction}照来"
            brief = f"女生在图书馆，半身，翻书，{phrase}"
            with self.subTest(source=source):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
                facts=[r for r in plan["semantic_facts"]["facts"] if r["raw"]==phrase]
                expected={"kind":"sunlight" if source=="阳光" else "window_light",
                          "direction":"left_up" if direction=="左上方" else "left"}
                self.assertTrue(any(r["axis"]=="light.direction" and r["owner"]=="frame" and r["canonical"]==expected for r in facts),facts)
                self.assertFalse(any(r["axis"] in ("direct.receiver","indirect.receiver") for r in facts))
                row = create_portraits(brief, count=1)
                self.assertEqual("ready", row["delivery_status"], row["questions"])
                option = row["options"][0]
                self.assertIn(phrase, option["prompt"])
                self.assertIn("书本与阅读关系完整入画", option["prompt"])
                self.assertTrue(compile_scene(option["scene"], delivery=True)["ok"])
                bad = deepcopy(option["scene"])
                bad["fields"]["light"]["value"] = f"{source}从{wrong}照来"
                self.assertFalse(compile_scene(bad, delivery=True)["ok"])
                bad["fields"]["light"]["value"] = phrase + "，" + f"{source}从{wrong}照亮面部"
                self.assertFalse(compile_scene(bad, delivery=True)["ok"])

    def test_full_reading_scene_joint_admission_keeps_hard_endpoints(self):
        brief = "一位女生在图书馆靠窗阅读，半身，右手翻书，眼睛注视书页，窗光从左侧照来"
        plan = plan_intent(brief, _include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
        row = create_portraits(brief, count=1)
        self.assertEqual("ready", row["delivery_status"], row["questions"])
        option = row["options"][0]
        for phrase in ("右手翻书", "眼睛注视书页", "窗光从左侧照来", "书本与阅读关系完整入画"):
            self.assertIn(phrase, option["prompt"])
        self.assertTrue(compile_scene(option["scene"], delivery=True)["ok"])
        for suffix in ("，右手不入画", "，书本出画", "，正在跑步"):
            with self.subTest(suffix=suffix):
                try:
                    r = create_portraits(brief + suffix, count=1)
                except ValueError:
                    continue
                self.assertNotEqual("ready", r["delivery_status"])

    def test_turning_hand_cannot_simultaneously_be_empty_or_grip_another_object(self):
        base = "女生在图书馆，全身，右手翻书"
        for extra in ("右手拿着水杯", "右手空着"):
            with self.subTest(extra=extra):
                plan = plan_intent(base + "，" + extra, _include_choices=False)
                self.assertTrue(plan["conflicts"], plan["questions"])
        plan = plan_intent(base + "，左手拿着水杯", _include_choices=False)
        self.assertFalse(plan["conflicts"], plan["conflicts"])
        result = create_portraits(base, count=1)
        bad = deepcopy(result["options"][0]["scene"])
        bad["fields"]["subjects.a.hand_gesture"] = {"status": "specified", "value": "右手握着水杯"}
        self.assertFalse(compile_scene(bad, delivery=True)["ok"])

    def test_director_turns_source_origin_into_visible_light_relation_without_override(self):
        from ds.visual_director import build_visual_director
        for brief, expected in (("女生在海港石拱桥上，全身，人物为主，阳光从左上方照来", "受光侧"),
                                ("女生在图书馆，半身，右手翻书，眼睛注视书页，窗光从左侧照来", "书页")):
            with self.subTest(brief=brief):
                result = create_portraits(brief, count=1)
                self.assertEqual("ready", result["delivery_status"])
                option = result["options"][0]
                scene = option["scene"]
                relations = build_visual_director(scene)["relations"]
                matching = [row for row in relations if row["id"] == "light.source-origin"]
                self.assertEqual(1, len(matching), relations)
                self.assertEqual("ready", matching[0]["status"])
                self.assertIn(expected, matching[0]["cue"])
                self.assertIn(matching[0]["cue"], option["prompt"])
                self.assertEqual(1, option["prompt"].count(scene["fields"]["light"]["value"]))
        result = create_portraits("女生在图书馆，半身，窗光从左侧照亮面部", count=1)
        self.assertFalse(any(row["id"] == "light.source-origin"
                             for row in build_visual_director(result["options"][0]["scene"])["relations"]))

    def test_bare_read_or_use_is_not_reclassified_to_directed_gaze(self):
        plan = plan_intent("女生在车站，半身，看手机", _include_choices=False)
        fields = plan["candidates"][0]["scene"]["fields"]
        self.assertEqual("看手机", fields.get("subjects.a.action", {}).get("value"))
        self.assertNotIn("subjects.a.gaze", fields)

    def test_director_does_not_invent_book_contact_or_new_light_source(self):
        from ds.visual_director import build_visual_director
        result = create_portraits("女生在图书馆，半身，阅读书本，窗光从左侧照来", count=1)
        scene = result["options"][0]["scene"]
        relation = next(r for r in build_visual_director(scene)["relations"] if r["id"] == "light.source-origin")
        self.assertIn("书", relation["cue"])
        self.assertNotIn("操作书页的手", relation["cue"])
        self.assertNotIn("手部动作", relation["cue"])
        self.assertNotIn("补光", relation["cue"])

    def test_explicit_global_tone_has_palette_owner_not_garment_or_emitter(self):
        for tone in ("暖灰色调", "整体暖棕色调", "画面以冷灰色为色调"):
            brief="女生在陶艺工作室，半身，侧脸，眼睛看向未完成的陶杯，硬侧光，"+tone
            with self.subTest(tone=tone):
                plan=plan_intent(brief,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"],plan["questions"])
                fields=plan["candidates"][0]["scene"]["fields"]
                self.assertIn(tone,fields["palette"]["value"])
                row=create_portraits(brief,count=1)
                self.assertEqual("ready",row["delivery_status"])
                option=row["options"][0]
                self.assertIn(tone,option["prompt"])
                bad=deepcopy(option["scene"])
                bad["fields"]["palette"]["value"]="整体冷蓝色调"
                self.assertFalse(compile_scene(bad,delivery=True)["ok"])
        plan=plan_intent("女生在陶艺工作室，暖灰色",_include_choices=False)
        self.assertTrue(plan["questions"])
        self.assertNotIn("palette",plan["candidates"][0]["scene"]["fields"])

    def test_global_light_and_tone_replay_applies_to_non_portrait_profiles(self):
        import json
        from pathlib import Path
        for name in ("02-scene.json", "03-product.json"):
            with self.subTest(name=name):
                scene=json.loads((Path(__file__).resolve().parents[1]/"examples"/name).read_text(encoding="utf-8"))
                scene["goal"]+=" 暖灰色调，阳光从左上方照来。"
                scene["fields"]["palette"]["value"]="暖灰色调"
                scene["fields"]["light"]["value"]="阳光从左上方照来"
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                for path, value in (("light","阳光从右上方照来"),("palette","整体冷蓝色调"),
                                    ("light","阳光从左上方照来，日光从右侧照亮地面")):
                    bad=deepcopy(scene)
                    bad["fields"][path]["value"]=value
                    self.assertFalse(compile_scene(bad,delivery=True)["ok"],(path,value))
