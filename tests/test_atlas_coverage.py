import json
import subprocess
import sys
import unittest

from ds.atlas_coverage import atlas_coverage
from ds.methods import load_methods
from ds.visual_cards import get_visual_card


class AtlasCoverageTest(unittest.TestCase):
    def test_source_bounds_and_chapter_totals(self):
        data = atlas_coverage()
        rows = data["entries"]
        ids = [row["id"] for row in rows]
        pages = [row["page"] for row in rows]
        self.assertEqual(data["source"]["pages"], 338)
        self.assertEqual(data["total"], 284)
        self.assertEqual(data["by_kind"], {"single": 276, "diagram": 2, "practice": 6})
        self.assertEqual(len(set(ids)), 284)
        self.assertEqual(pages, sorted(set(pages)))
        self.assertEqual(len({r["category"] for r in rows}), 47)
        covers = set()
        for chapter in range(1, 48):
            items = atlas_coverage(chapter=chapter)["entries"]
            cover = items[0]["overview_page"]
            covers.add(cover)
            for position, row in enumerate(items[:6], 1):
                self.assertEqual(row["id"], f"atlas-solo-refined-v1/{chapter:02}.{position:02}")
                self.assertEqual(row["page"], cover + position)
                self.assertEqual(row["overview_page"], cover)
        self.assertEqual(set(pages) | covers, set(range(6, 337)))
        self.assertEqual([r["page"] for r in rows if r["kind"] == "diagram"], [41, 56])
        self.assertEqual([r["page"] for r in rows if r["kind"] == "practice"], list(range(184, 190)))
        self.assertEqual(atlas_coverage(page=337)["matched"], 0)

    def test_different_evidence_levels(self):
        data = atlas_coverage()
        self.assertEqual(data["by_state"], {"indexed": 193, "related_rules": 71, "reusable_card": 20})
        cards = atlas_coverage(state="reusable_card")["entries"]
        self.assertEqual(atlas_coverage(query="硬光投影")["entries"][0]["card_id"], "cast-shadow-band")
        self.assertEqual(atlas_coverage(page=133)["entries"][0]["heading"], "暖色的跨层呼应")
        self.assertEqual(atlas_coverage(page=259)["entries"][0]["heading"], "角标与安全区")
        for row in cards:
            card = get_visual_card(row["card_id"])
            self.assertEqual(card["source"]["catalog"], "atlas-solo-refined-v1")
            self.assertEqual(card["source"]["page"], row["page"])
            self.assertEqual(card["layout"]["kind"], "single_frame")
            self.assertEqual(row["review_basis"], "source_page_image_and_card_match")
        self.assertEqual(atlas_coverage(page=336)["entries"][0]["state"], "indexed")
        methods = load_methods()
        for row in data["entries"]:
            self.assertTrue(row["heading"])
            if row["state"] == "related_rules":
                self.assertTrue(row["rule_ids"])
                for identity in row["rule_ids"]:
                    self.assertEqual(methods[identity]["name"], row["heading"])
                self.assertNotIn("card_id", row)
            elif row["state"] == "indexed":
                self.assertFalse({"card_id", "rule_ids", "review_basis"} & row.keys())

    def test_cli_filters_do_not_change_denominator(self):
        cmd = [sys.executable, "-m", "ds.atlas_coverage", "--page", "97", "--summary"]
        data = json.loads(subprocess.check_output(cmd))
        self.assertEqual(data["matched"], 1)
        self.assertEqual(data["total"], 284)
        self.assertNotIn("entries", data)
        with self.assertRaises(ValueError):
            atlas_coverage(page=339)

        for invalid in (0, 48, True):
            with self.assertRaises(ValueError):
                atlas_coverage(chapter=invalid)
        with self.assertRaises(ValueError):
            atlas_coverage(query="  ")
        self.assertEqual(atlas_coverage(chapter=3, query="VERTICAL-OVERHEAD")["matched"], 1)
