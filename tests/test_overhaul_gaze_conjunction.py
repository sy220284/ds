"""Bounded conjunctive exclusions: both operands must be independently proved."""
from copy import deepcopy
import unittest
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent


class GazeConjunction(unittest.TestCase):
    def test_each_negated_operand_has_exact_source_and_keeps_positive_target(self):
        for pair in ("既不看镜头也不看窗外","既不看镜头，也不看窗外","不看镜头也不看窗外",
                     "既不要看镜头，也勿看窗外","不看镜头，也不看窗外",
                     "既不看镜头也不看窗外也不注视左侧"):
            with self.subTest(pair=pair):
                text="女生在公园，"+pair+"，注视远方，全身。"
                plan=plan_intent(text,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"],plan["questions"])
                facts=plan["semantic_facts"]["facts"]
                for expected in ("camera","窗外"):
                    fact=next(r for r in facts if r["axis"]=="gaze" and r["canonical"]==expected and r["polarity"]=="negative")
                    self.assertEqual(fact["raw"],text[slice(*fact["span"])])
                    self.assertTrue(fact["raw"].startswith(("不","不要","勿")))
                self.assertTrue(any(r["axis"]=="gaze" and r["canonical"]=="远方" and r["polarity"]=="affirmed" for r in facts))
                r=create_portraits(text,count=1)
                self.assertEqual("ready",r["delivery_status"],r["questions"])
                self.assertTrue(compile_scene(r["options"][0]["scene"],delivery=True)["ok"])
                self.assertIn("注视远方",r["options"][0]["prompt"])

    def test_no_new_positive_or_cross_scope_from_unresolved_group(self):
        for clause in ("海报写着“既不看镜头也不看窗外”",
                       "既不看镜头也不看窗外？","既不看镜头，也不看窗外？",
                       "如果下雨，既不看镜头也不看窗外",
                       "既不看镜头也看窗外",
                       "既不看镜头也不认识窗外的人"):
            with self.subTest(clause=clause):
                p=plan_intent("女生在公园，"+clause,_include_choices=False)
                self.assertFalse(any(f["axis"]=="gaze" and f["polarity"]=="negative"
                                     for f in p["semantic_facts"]["facts"]),p["semantic_facts"])
                self.assertFalse(any(f["axis"]=="gaze" and f["polarity"]=="affirmed"
                                     for f in p["semantic_facts"]["facts"]),p["semantic_facts"])

    def test_strict_replay_rejects_dropped_exclusions_and_opposite_target(self):
        for pair in ("既不看镜头也不看窗外","既不看镜头，也不看窗外"):
            with self.subTest(pair=pair):
                text="女生在公园，"+pair+"，全身"
                r=create_portraits(text,count=1)
                self.assertEqual("ready",r["delivery_status"],r["questions"])
                s=r["options"][0]["scene"]
                bad=deepcopy(s)
                bad["fields"].pop("negative",None)
                bad["fields"]["subjects.a.gaze"]={"status":"specified","value":"看镜头","source":"author"}
                result=compile_scene(bad,delivery=True)
                self.assertFalse(result["ok"],result)
                from ds.semantic_vocabulary import vocabulary_conflicts
                conflicts=vocabulary_conflicts(bad["fields"],text,["subjects.a."])
                self.assertTrue(any(x["path"]=="subjects.a.gaze" and "不看镜头" in x["values"]
                                    for x in conflicts),conflicts)

    def test_explicit_nominal_negative_atom_is_not_a_positive_gaze(self):
        for phrase in ("眼睛不要看向镜头","视线勿看窗外"):
            with self.subTest(phrase=phrase):
                p=plan_intent("女生在公园，"+phrase+"，注视远方",_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                self.assertTrue(any(f["axis"]=="gaze" and f["raw"]==phrase and f["polarity"]=="negative"
                                    for f in p["semantic_facts"]["facts"]),p["semantic_facts"])

    def test_group_not_attributed_to_other_person_or_represented_source(self):
        for brief in ("一位女生和一位男生在公园，既不看镜头也不看窗外",
                      "女生在公园，她的同伴既不看镜头也不看窗外",
                      "女生在公园，海报上的人物既不看镜头也不看窗外"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(any(f["axis"]=="gaze" and f["polarity"]=="negative"
                                     for f in p["semantic_facts"]["facts"]),p["semantic_facts"])
