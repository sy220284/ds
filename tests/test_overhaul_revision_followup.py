"""Explicit same-domain author edits retire old garment facts, not events."""
from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent, apply_plan, PlanError
from test_adaptive_parameters import cli, fixture


CASES=(
    ("女生在展厅，穿红衣，后来改为蓝衣","蓝衣",{"red"},"blue",("红衣",)),
    ("女生在展厅，穿红裙改为蓝裙","蓝裙",{"red"},"blue",("红裙",)),
    ("女生在展厅，衣服先写红色，改为蓝色","蓝色",{"red"},"blue",("红色",)),
    ("女生在展厅，穿红裙，改为蓝裙，最终改为白裙","白裙",{"red","blue"},"white",("红裙","蓝裙")),
    ("女生在展厅，穿红裙改为蓝裙，最终改为白裙","白裙",{"red","blue"},"white",("红裙","蓝裙")),
)


class RevisionFollowup(unittest.TestCase):
    def test_actual_plan_create_and_strict_compile_only_use_final_revision(self):
        for text,value,old_colors,new_color,old_words in CASES:
            with self.subTest(text=text):
                rc,p=cli("plan","-",data={"text":text})
                self.assertEqual(rc,0,p)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                field=p["candidates"][0]["scene"]["fields"]["subjects.a.clothing"]
                self.assertEqual(field["value"],value)
                g=p["semantic_facts"]
                prior=[r for r in g["unprojected_facts"] if r.get("modality")=="corrected"]
                self.assertEqual({r["canonical"] for r in prior if r["axis"]=="wardrobe.color"},old_colors)
                self.assertTrue(all(r["binding"]=="superseded" and r["owner"]=="a" for r in prior))
                current=[r for r in g["facts"] if r["axis"]=="wardrobe.color"]
                self.assertEqual({r["canonical"] for r in current},{new_color})
                if value in ("蓝衣","蓝色"):
                    self.assertFalse(any(r["axis"]=="wardrobe.garment" for r in prior+g["facts"]))
                self.assertFalse(p["fact_receipt"]["discarded"])
                for row in prior+current:
                    self.assertEqual(text[slice(*row["span"])],row["raw"])
                for row in p["fact_receipt"]["spans"]:
                    self.assertEqual(text[slice(*row["span"])],row["text"])
                rc,r=cli("create",text,"--count","1")
                self.assertEqual(rc,0,r)
                self.assertEqual(r["delivery_status"],"ready",r["questions"])
                option=r["options"][0]
                self.assertIn(value,option["prompt"])
                for old in old_words:
                    self.assertNotIn(old,option["prompt"])
                self.assertEqual(option["scene"]["goal"],text)
                rc,compiled=cli("compile","-","--delivery","--require-coordination",data=option["scene"])
                self.assertEqual(rc,0,compiled)
                for old in old_words:
                    self.assertNotIn(old,compiled["prompt"])
                self.assertNotEqual(option["scene"]["fields"].get("negative",{}).get("value"),"不要"+old_words[0])
                stale=deepcopy(option["scene"])
                stale["fields"]["subjects.a.clothing"]["value"]=old_words[0]
                rc,bad=cli("compile","-","--delivery",data=stale)
                self.assertNotEqual(rc,0,bad)

    def test_actual_scene_event_or_unresolved_choice_is_not_a_revision(self):
        for text in (
            "女生在展厅，先穿红裙，后来换上蓝裙",
            "女生在展厅，先穿红裙，后来改为蓝裙",
            "女生在展厅，穿红衣。后来改为蓝衣",
            "女生在展厅，穿红衣，后来改为蓝衣或白衣",
            "女生在展厅，标牌写着‘穿红衣，后来改为蓝衣’",
            "女生在展厅，穿红衣，后来她的朋友改为蓝衣",
        ):
            with self.subTest(text=text):
                p=plan_intent(text,_include_choices=False)
                g=p["semantic_facts"]
                self.assertFalse(any(r["modality"]=="corrected" for r in g["unprojected_facts"]))
                self.assertFalse(any(r["axis"]=="wardrobe.color" and r["canonical"]=="blue" for r in g["facts"]))
                self.assertTrue(p["questions"] or p["conflicts"] or "标牌" in text)
        rc,blocked=cli("create", "女生在展厅，穿红衣，后来改为蓝衣或白衣","--count","1","--accept-prose")
        self.assertNotEqual(rc,0,blocked)

    def test_existing_lock_and_source_graph_replay(self):
        text=CASES[0][0]
        p=plan_intent(text,_include_choices=False)
        tampered=deepcopy(p)
        next(r for r in tampered["semantic_facts"]["unprojected_facts"] if r["modality"]=="corrected")["canonical"]="blue"
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")
        base=fixture("00-portrait-single.json")
        base["fields"]["subjects.a.clothing"]={"status":"specified","value":"红衣","locked":True}
        original=deepcopy(base)
        planned=plan_intent({"text":text,"goal_mode":"replace"},scene=base,_include_choices=False)
        self.assertEqual(base,original)
        self.assertTrue(planned["conflicts"])
        self.assertFalse(any(c["ready"] for c in planned["candidates"]))

    def test_revision_does_not_erase_independent_same_color_background_or_exclusion(self):
        text="女生在展厅，穿红衣，后来改为蓝衣，背景保留红色石墙，衣服不要红色。"
        rc,r=cli("create",text,"--count","1")
        self.assertEqual(rc,0,r)
        self.assertEqual(r["delivery_status"],"ready")
        o=r["options"][0]
        self.assertEqual(o["scene"]["fields"]["subjects.a.clothing"]["value"],"蓝衣")
        self.assertIn("红色石墙",o["prompt"])
        self.assertNotIn("红衣",o["prompt"])
        self.assertEqual(o["scene"]["fields"]["negative"]["value"],"衣服不要红色")

    def test_revision_requires_the_same_declared_physical_owner_and_domain(self):
        for text in (
            "女生在展厅，穿红衣，后来改为蓝色", # color-only operand cannot silently drop garment scope
            "女生在展厅，衣服先写红色，改为蓝裙", # a color value is not authority to choose a new style
            "女生在展厅，海报里有一位女生，穿红衣，后来改为蓝衣",
            "两位女生在展厅，穿红衣，后来改为蓝衣",
        ):
            with self.subTest(text=text):
                p=plan_intent(text,_include_choices=False)
                self.assertFalse(any(r["modality"]=="corrected" for r in p["semantic_facts"]["unprojected_facts"]))
