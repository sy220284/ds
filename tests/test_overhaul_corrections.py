"""A bounded correction must scope the exclusion and admit the replacement."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent


class CorrectionTests(unittest.TestCase):
    def test_wardrobe_correction_pair_same_or_adjacent_clause(self):
        for text in ("女生在街边，不是红裙，是墨绿色大衣。",
                     "女生在街边，不是红裙而是墨绿色大衣。",
                     "女生在街边，并非蓝色衬衫，而是深绿色外套。"):
            with self.subTest(text=text):
                p = plan_intent(text, _include_choices=False)
                f = p["candidates"][0]["scene"]["fields"]
                expected = "深绿色外套" if "外套" in text else "墨绿色大衣"
                self.assertEqual(f["subjects.a.clothing"]["value"], expected)
                self.assertNotIn(expected, f["negative"]["value"])
                self.assertFalse(p["questions"], p["questions"])
                r = create_portraits(text, count=1)
                self.assertEqual(r["delivery_status"],"ready",r["questions"])
                for row in p["fact_receipt"]["spans"]:
                    self.assertEqual(text[slice(*row["span"])],row["text"])

    def test_correction_has_bound_affirmative_garment_and_color(self):
        text = "女生在街边，不是红裙，是墨绿色大衣。"
        p = plan_intent(text, _include_choices=False)
        rows = [r for r in p["semantic_facts"]["facts"] if r["axis"].startswith("wardrobe.")]
        by_axis = {r["axis"]:r for r in rows if r["polarity"] == "affirmed"}
        self.assertEqual(by_axis["wardrobe.color"]["canonical"],"dark_green")
        self.assertEqual(by_axis["wardrobe.garment"]["canonical"],"coat")
        for row in by_axis.values():
            self.assertEqual(row["owner"], "a")
            self.assertEqual(text[slice(*row["span"])],row["raw"])
            self.assertIn(row["raw"],"墨绿色大衣")
        self.assertFalse(any(r["canonical"] == "red" and r["polarity"] == "affirmed" for r in rows))

    def test_no_binding_across_sentence_or_quoted_content(self):
        for text in ("女生在街边，不是红裙。是墨绿色大衣。",
                     "女生在街边，牌子写着‘不是红裙而是墨绿色大衣’"):
            with self.subTest(text=text):
                p = plan_intent(text, _include_choices=False)
                fields = p["candidates"][0]["scene"]["fields"]
                self.assertNotEqual(fields.get("subjects.a.clothing",{}).get("value"),"墨绿色大衣")

    def test_same_operand_not_admitted_as_correction(self):
        p = plan_intent("女生在街边，不是红裙而是红裙。", _include_choices=False)
        self.assertFalse(any(c["ready"] for c in p["candidates"]))

    def test_revocation_replaces_only_the_superseded_author_fact(self):
        from ds.compiler import compile_scene
        from ds.intent_planner import apply_plan
        for text in ("女生在街边，穿红裙，改成墨绿色大衣。",
                     "女生在街边，身穿红裙改成墨绿色大衣。"):
            with self.subTest(text=text):
                p=plan_intent(text,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"])
                field=p["candidates"][0]["scene"]["fields"]["subjects.a.clothing"]
                self.assertEqual(field["value"],"墨绿色大衣")
                graph=p["semantic_facts"]
                old=[r for r in graph["unprojected_facts"] if r["modality"]=="corrected"]
                self.assertEqual({r["canonical"] for r in old},{"red","skirt"})
                self.assertTrue(all(r["binding"]=="superseded" and r["polarity"]=="affirmed" for r in old))
                self.assertFalse(any(r["canonical"]=="red" for r in graph["facts"]))
                self.assertEqual(apply_plan(p,"literal")["goal"],text)
                result=create_portraits(text)
                self.assertEqual(result["delivery_status"],"ready")
                option=result["options"][0]
                self.assertIn("墨绿色大衣",option["prompt"])
                self.assertNotIn("红裙",option["prompt"])
                full=compile_scene(option["scene"],delivery=True)
                self.assertTrue(full["ok"])
                self.assertNotIn("红裙",full["prompt"])
                self.assertEqual(option["scene"]["goal"],text)

    def test_correction_is_not_a_global_negative_or_a_conditional_assertion(self):
        text="女生在街边，穿红裙，改成墨绿色大衣，背景保留红色石墙。"
        result=create_portraits(text)
        self.assertEqual(result["delivery_status"],"ready")
        self.assertIn("红色石墙",result["options"][0]["prompt"])
        for q in ("女生在街边，穿红裙。改成墨绿色大衣。",
                  "女生在街边，穿红裙，改成墨绿色大衣？",
                  "女生在街边，若下雨则穿红裙，改成墨绿色大衣。",
                  "女生在街边，牌子写着‘穿红裙改成墨绿色大衣’"):
            with self.subTest(q=q):
                p=plan_intent(q,_include_choices=False)
                g=p["semantic_facts"]
                self.assertFalse(any(r["modality"]=="corrected" for r in g["unprojected_facts"]))
                self.assertFalse(any(r["canonical"]=="dark_green" for r in g["facts"]))

    def test_revocation_is_resolved_in_validation_and_edits_cannot_restore_old_fact(self):
        from copy import deepcopy
        from ds.compiler import compile_scene
        for neg in ("不要红裙","衣服不要红色"):
            text="女生在街边，穿红裙，改成墨绿色大衣，"+neg+"。"
            with self.subTest(text=text):
                self.assertEqual(create_portraits(text)["delivery_status"],"ready")
        scene=create_portraits("女生在街边，穿红裙，改成墨绿色大衣。")["options"][0]["scene"]
        p=plan_intent("女生在街边，穿红裙，改成墨绿色大衣，衣服不要绿色。",_include_choices=False)
        self.assertTrue(p["conflicts"])
        stale=deepcopy(scene)
        stale["fields"]["subjects.a.clothing"]["value"]="红裙"
        self.assertFalse(compile_scene(stale,delivery=True)["ok"])
