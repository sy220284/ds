import json
import subprocess
import sys
import unittest

from ds.atlas_coverage import atlas_coverage
from ds.methods import load_methods


class AtlasCoverageTest(unittest.TestCase):
    def test_source_bounds_and_chapter_totals(self):
        data = atlas_coverage()
        rows = data["entries"]
        ids = [row["id"] for row in rows]
        pages = [row["page"] for row in rows]
        counts = [9, 9, 9, 15, 10, 11, 11, 11, 11, 9, 11, 7, 11, 10, 10, 5, 13, 1]
        self.assertEqual(data["total"], 185)
        self.assertEqual(data["by_kind"], {"single": 173, "diagram": 6, "practice": 6})
        self.assertEqual(len(set(ids)), 185)
        self.assertEqual(pages, sorted(set(pages)))
        self.assertEqual(len({r["category"] for r in rows if r["kind"] == "single"}), 18)
        for chapter, count in enumerate(counts, 1):
            self.assertEqual(
                [row["id"].split("/")[-1] for row in rows if f"/{chapter:02}." in row["id"]],
                [f"{chapter:02}.{position:02}" for position in range(1, count + 1)],
            )
        self.assertEqual([r["page"] for r in rows if r["kind"] == "diagram"], list(range(196, 202)))
        self.assertEqual([r["page"] for r in rows if r["kind"] == "practice"], list(range(203, 209)))
        self.assertEqual(atlas_coverage(page=202)["matched"], 0)

    def test_different_evidence_levels(self):
        data = atlas_coverage()
        self.assertEqual(data["by_state"], {"indexed": 174, "related_rules": 6, "reusable_card": 5})
        cards = atlas_coverage(state="reusable_card")["entries"]
        self.assertEqual(
            {row["page"]: (row["heading"], row["card_id"]) for row in cards},
            {
                49: ("嵌套拱形与节奏", "nested-arches"),
                50: ("圆形内框与水平线", "circular-frame-horizon"),
                73: ("林间光束", "woodland-light-shafts"),
                85: ("暖色孤岛", "warm-light-island"),
                97: ("热气与透光", "side-backlit-steam"),
            },
        )
        for row in data["entries"]:
            self.assertTrue(row["heading"])
            if row["state"] == "related_rules":
                self.assertTrue(set(row["rule_ids"]) <= load_methods().keys())
                self.assertNotIn("card_id", row)
            elif row["state"] == "indexed":
                self.assertFalse({"card_id", "rule_ids", "review_basis"} & row.keys())

    def test_cli_filters_do_not_change_denominator(self):
        cmd = [sys.executable, "-m", "ds.atlas_coverage", "--page", "97", "--summary"]
        data = json.loads(subprocess.check_output(cmd))
        self.assertEqual(data["matched"], 1)
        self.assertEqual(data["total"], 185)
        self.assertNotIn("entries", data)
        with self.assertRaises(ValueError):
            atlas_coverage(page=209)
