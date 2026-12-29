"""Existing exact body vocabulary drives actual pose geometry, not a standing fallback."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.portrait_motion import pose_kind


class StaticPoseGeometry(unittest.TestCase):
    def create(self, brief):
        result=create_portraits(brief,count=1)
        self.assertEqual("ready",result["delivery_status"],result)
        return result["options"][0]["scene"]

    def test_existing_low_seated_and_lying_terms_use_the_real_silhouette(self):
        for pose,kind,label,canonical in (
            ("单膝跪地","low","低姿全身","kneeling"),
            ("双膝跪地","low","低姿全身","kneeling"),
            ("深蹲","low","低姿全身","crouching"),
            ("侧坐","seated","坐姿全身","seated"),
            ("坐定","seated","坐姿全身","seated"),
            ("坐稳","seated","坐姿全身","seated"),
            ("躺姿","lying","卧姿全身","lying"),
        ):
            with self.subTest(pose=pose):
                brief=f"女生在公园，姿态：{pose}，全身。"
                scene=self.create(brief); fields=scene["fields"]
                self.assertEqual(pose,fields["subjects.a.pose"]["value"])
                self.assertEqual(kind,pose_kind(fields))
                figure=next(a for a in fields["layout"]["value"]["anchors"] if a.get("subject")=="a")
                self.assertEqual(label,figure["label"])
                self.assertEqual("9:16",fields["aspect_ratio"]["value"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                p=plan_intent(brief,_include_choices=False)
                self.assertTrue(any(a["axis"]=="pose" and a["raw"]==pose and a["canonical"]==canonical
                                    for a in p["semantic_facts"]["facts"]),p["semantic_facts"])

    def test_same_exact_predicate_after_an_actual_place_keeps_both_sources(self):
        for place,pose,canonical in (("田间小道","单膝跪地","kneeling"),("旧车站","坐定","seated"),
                                      ("公园","深蹲","crouching")):
            with self.subTest(place=place,pose=pose):
                brief=f"女生在{place}{pose}，全身。"
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                facts=p["semantic_facts"]["facts"]
                self.assertTrue(any(a["axis"]=="scene" and a["raw"]==place for a in facts))
                self.assertTrue(any(a["axis"]=="pose" and a["raw"]==pose and a["canonical"]==canonical for a in facts))
                s=self.create(brief)
                self.assertEqual("在"+place,s["fields"]["scene"]["value"])

    def test_wrong_stale_standing_envelope_is_rejected_not_silently_reframed(self):
        s=self.create("女生在公园，姿态：单膝跪地，全身。")
        changed=deepcopy(s)
        figure=next(a for a in changed["fields"]["layout"]["value"]["anchors"] if a.get("subject")=="a")
        figure.update(label="人物全身",role="人物全身",box=[.3,.06,.4,.84])
        result=compile_scene(changed,delivery=True)
        self.assertFalse(result["ok"],result)
        self.assertIn("PORTRAIT_POSE",{i["code"] for i in result["issues"]})

    def test_exact_authored_height_and_canvas_survive_low_pose(self):
        s=self.create("女生在公园，姿态：单膝跪地，全身，画幅1:1，人物占画面高度的75%。")
        self.assertEqual("1:1",s["fields"]["aspect_ratio"]["value"])
        figure=next(a for a in s["fields"]["layout"]["value"]["anchors"] if a.get("subject")=="a")
        self.assertEqual("低姿全身",figure["label"])
        self.assertAlmostEqual(.75,figure["box"][3])
        self.assertTrue(compile_scene(s,delivery=True)["ok"])

    def test_quoted_or_negated_pose_is_not_asserted(self):
        for brief in ("女生在公园，墙上写着“深蹲”","女生在公园，没有跪地"):
            p=plan_intent(brief,_include_choices=False)
            self.assertFalse(any(a["axis"]=="pose" and a["polarity"]=="affirmed"
                                 for a in p["semantic_facts"]["facts"]),p["semantic_facts"])


    def test_same_low_silhouette_does_not_erase_specific_knee_support(self):
        from ds.fact_closure import bounded_fact_conflicts
        brief="女生在公园单膝跪地，全身。"
        s=self.create(brief)
        bad=deepcopy(s)
        bad["fields"]["subjects.a.pose"]["value"]="双膝跪地"
        result=compile_scene(bad,delivery=True)
        self.assertFalse(result["ok"],result)
        self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in result["issues"]})
        same=deepcopy(s["fields"])
        same["subjects.a.pose"]["value"]="单膝跪姿"
        self.assertFalse(bounded_fact_conflicts(same,brief,["subjects.a."]))

    def test_seated_phase_is_not_the_negation_of_sitting(self):
        from ds.fact_closure import bounded_fact_conflicts
        sitting={"subjects.a.pose":{"status":"specified","value":"坐着"}}
        stable={"subjects.a.pose":{"status":"specified","value":"坐稳"}}
        self.assertFalse(bounded_fact_conflicts(sitting,"不要坐稳",["subjects.a."]))
        self.assertTrue(bounded_fact_conflicts(stable,"不要坐稳",["subjects.a."]))
        self.assertTrue(bounded_fact_conflicts(stable,"不要坐着",["subjects.a."]))

    def test_static_pose_question_is_not_a_locked_pose_or_a_delivery_conflict(self):
        for phrase in ("站稳？", "单膝跪地？", "侧躺？", "深蹲还是坐定？", "如果下雨，坐定"):
            with self.subTest(phrase=phrase):
                p=plan_intent("女生在天台，"+phrase,_include_choices=False)
                self.assertTrue(p["questions"],p)
                self.assertFalse(p["conflicts"],p["conflicts"])
                self.assertTrue(p["candidates"])
                self.assertFalse(p["candidates"][0]["scene"]["fields"].get("subjects.a.pose",{}).get("value"))
