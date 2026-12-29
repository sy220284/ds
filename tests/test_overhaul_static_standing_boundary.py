"""A place noun head must not swallow a current static-standing predicate."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.fact_closure import bounded_fact_conflicts


class StaticStandingBoundary(unittest.TestCase):
    def test_complete_standing_controls_share_location_and_pose_evidence(self):
        for place,predicate in (("田间小道","站定"),("林间栈道","站稳"),("火车站","站定"),
                                ("乡间小道","站住"),("旧车站","站立"),("海边","站着")):
            with self.subTest(place=place,predicate=predicate):
                brief=f"女生在{place}{predicate}，全身。"
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                scene=p["candidates"][0]["scene"]
                self.assertEqual("在"+place,scene["fields"]["scene"]["value"])
                self.assertEqual(predicate,scene["fields"]["subjects.a.pose"]["value"])
                rows=p["semantic_facts"]["facts"]
                self.assertTrue(any(a["axis"]=="scene" and a["raw"]==place for a in rows),rows)
                self.assertTrue(any(a["axis"]=="pose" and a["raw"]==predicate and a["canonical"]=="standing" for a in rows),rows)
                report=create_portraits(brief,count=1)
                self.assertEqual("ready",report["delivery_status"],report)
                self.assertTrue(compile_scene(report["options"][0]["scene"],delivery=True)["ok"])

    def test_unknown_temporal_tail_is_not_truncated_into_a_venue(self):
        brief="女生在空旷广场站定后抬头"
        p=plan_intent(brief,_include_choices=False)
        self.assertEqual("在空旷广场",p["candidates"][0]["scene"]["fields"]["scene"]["value"])
        self.assertTrue(any(q.get("text")=="站定后抬头" for q in p["questions"]),p["questions"])
        self.assertFalse(any(a["axis"]=="pose" for a in p["semantic_facts"]["facts"]))

    def test_genuine_station_names_and_quoted_or_negated_actions_not_overclassified(self):
        for brief,venue in (("女生在火车站","火车站"),("女生在公交站台","公交站台"),
                            ("女生在旧车站，墙上写着“站定”","旧车站")):
            p=plan_intent(brief,_include_choices=False)
            self.assertTrue(any(a["axis"]=="scene" and a["raw"]==venue for a in p["semantic_facts"]["facts"]),p)
            self.assertFalse(any(a["axis"]=="pose" for a in p["semantic_facts"]["facts"]))
        p=plan_intent("女生在广场，没站稳",_include_choices=False)
        self.assertFalse(any(a["axis"]=="pose" and a["polarity"]=="affirmed" for a in p["semantic_facts"]["facts"]))
        # Lack of achieved stability does not mean the body is not standing.
        fields={"subjects.a.pose":{"status":"specified","value":"站立"}}
        self.assertFalse(bounded_fact_conflicts(fields,"没站稳",["subjects.a."]))

    def test_strict_fact_replay_blocks_contradictory_pose_and_wrong_venue(self):
        brief="女生在田间小道站定，全身。"
        p=plan_intent(brief,_include_choices=False)
        self.assertFalse(p["questions"])
        scene=p["candidates"][0]["scene"]
        for path,value in (("subjects.a.pose","坐着"),("scene","天台"),("scene","田间小道站")):
            with self.subTest(path=path):
                changed=deepcopy(scene["fields"])
                changed[path]["value"]=value
                conflicts=bounded_fact_conflicts(changed,brief,["subjects.a."])
                self.assertTrue(any(x["path"]==path for x in conflicts),conflicts)

    def test_bound_bie_morpheme_is_not_a_prohibition(self):
        import re
        from ds.author_facts import scoped_matches
        for text,operand in (("两脚分别踩地","踩地"),("特别开心","开心"),("别人看向镜头","看向镜头")):
            with self.subTest(text=text):
                spans=scoped_matches(text,re.compile(operand))
                self.assertEqual(["affirmed"],[a.state for a in spans])
        for text,operand in (("双眼别闭上","闭上"),("别看镜头","看镜头"),("别离开","离开")):
            with self.subTest(text=text):
                spans=scoped_matches(text,re.compile(operand))
                self.assertEqual(["negated"],[a.state for a in spans])
        for tail in ("两脚分别踩在道路的左右两边","特别开心"):
            p=plan_intent("女生在田间小道站定，"+tail,_include_choices=False)
            self.assertFalse(any("否定范围" in q.get("message","") for q in p["questions"]),p["questions"])
        p=plan_intent("女生在公园，双眼别闭上",_include_choices=False)
        self.assertFalse(any(a["axis"]=="eyelids" and a["polarity"]=="affirmed" for a in p["semantic_facts"]["facts"]))
