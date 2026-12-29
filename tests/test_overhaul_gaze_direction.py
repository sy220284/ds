"""Author eye direction is independent from body orientation and frame position."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.shot_language import gaze_column


class GazeDirection(unittest.TestCase):
    def test_exact_eye_direction_has_owned_source_and_affects_rank(self):
        for phrase, canonical, column in (
            ("视线向右", "right", 1/3),
            ("目光朝左侧", "left", 2/3),
            ("眼睛向右看", "right", 1/3),
            ("眼神朝左方", "left", 2/3),
            ("视线落向右侧", "right", 1/3),
        ):
            with self.subTest(phrase=phrase):
                text="女生在公园，"+phrase+"，全身。"
                plan=plan_intent(text,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"],plan["questions"])
                field=plan["candidates"][0]["scene"]["fields"]["subjects.a.gaze"]["value"]
                self.assertEqual(phrase,field)
                facts=plan["semantic_facts"]["facts"]
                self.assertTrue(any(r["owner"]=="a" and r["axis"]=="gaze" and r["raw"]==phrase
                                    and r["canonical"]==canonical and r["polarity"]=="affirmed" for r in facts),facts)
                self.assertAlmostEqual(column,gaze_column(field))
                result=create_portraits(text,count=1)
                self.assertEqual("ready",result["delivery_status"],result["questions"])
                option=result["options"][0]
                self.assertTrue(option["ranking"]["axes"]["geometry"]["gaze_side_known"])
                self.assertIn(phrase,option["prompt"])
                fields=option["scene"]["fields"]
                self.assertEqual("9:16",fields["aspect_ratio"]["value"])
                figure=next(a for a in fields["layout"]["value"]["anchors"] if a.get("subject")=="a")
                self.assertEqual("人物全身",figure["label"])
                self.assertGreaterEqual(figure["box"][3],.75)
                self.assertEqual(canonical=="right",figure["box"][0]+figure["box"][2]/2<.5)

    def test_author_direction_is_not_replaced_by_opposite_or_closed_eye(self):
        phrase="视线向右"
        plan=plan_intent("女生在公园，"+phrase+"，闭目",_include_choices=False)
        self.assertTrue(plan["conflicts"],plan)
        scene=create_portraits("女生在公园，"+phrase+"，全身",count=1)["options"][0]["scene"]
        bad=deepcopy(scene)
        bad["fields"]["subjects.a.gaze"]["value"]="看向左侧"
        out=compile_scene(bad,delivery=True)
        self.assertFalse(out["ok"],out)
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_uncertain_represented_and_non_gaze_owners_not_admitted(self):
        for clause in ("不要视线向右","视线向右？","海报写着“视线向右”","相机向右","身体朝右","如果下雨，眼睛向右看"):
            with self.subTest(clause=clause):
                plan=plan_intent("女生在公园，"+clause,_include_choices=False)
                self.assertFalse(any(r["axis"]=="gaze" and r["polarity"]=="affirmed" for r in plan["semantic_facts"]["facts"]))
                self.assertNotIn("subjects.a.gaze",plan["candidates"][0]["scene"]["fields"])

    def test_atomic_eye_direction_negation_remains_negative_and_conflicts(self):
        for phrase in ("不要视线向右", "眼睛不要向右看", "目光勿朝右边"):
            with self.subTest(phrase=phrase):
                text="女生在公园，"+phrase+"，看向左侧。"
                plan=plan_intent(text,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"],plan["questions"])
                self.assertTrue(any(r["axis"]=="gaze" and r["owner"]=="a" and r["raw"]==phrase
                                    and r["canonical"]=="right" and r["polarity"]=="negative"
                                    for r in plan["semantic_facts"]["facts"]),plan["semantic_facts"])
                conflict=plan_intent("女生在公园，"+phrase+"，视线向右",_include_choices=False)
                self.assertTrue(conflict["conflicts"],conflict)
