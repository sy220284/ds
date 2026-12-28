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
