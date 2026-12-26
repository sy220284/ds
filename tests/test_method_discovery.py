"""Curated discovery does not change source-catalog search or infer a diagnosis."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def find(query, *filters):
    env = dict(os.environ)
    env.pop("DS_CATALOG", None)
    cp = subprocess.run([sys.executable, "-m", "ds", "method", "list", "--query", query,
                         *filters, "--json"], cwd=ROOT, text=True, capture_output=True,
                        env=env, check=True)
    return json.loads(cp.stdout)


class MethodIntentTests(unittest.TestCase):
    def test_common_composition_alias_finds_the_existing_rule_not_a_duplicate(self):
        hits = find("三分法")
        self.assertTrue(hits, "the common Chinese alias must find a rule")
        hit = hits[0]
        self.assertEqual(hit["name"], "三分与视线空间")
        self.assertEqual(hit["match"]["kind"], "alias")
        self.assertEqual(hit["origin"], "atlas")
        self.assertEqual(hit["source_method_id"], hit["id"])

    def test_exact_identifiers_and_titles_rank_ahead_of_intent(self):
        name_hit = find("三角构图")[0]
        id_hit = find(name_hit["id"])[0]
        self.assertEqual(name_hit["id"], id_hit["id"])
        self.assertEqual((name_hit["match"]["kind"], id_hit["match"]["kind"]), ("exact_name", "id"))
        variant = find("　 三角构图　")[0]
        self.assertEqual(variant["id"], name_hit["id"])
        rule_only = find("半眨眼定格")[0]
        self.assertEqual(rule_only["origin"], "builtin")
        self.assertIsNone(rule_only["source_method_id"])
        self.assertNotIn("catalog_path", rule_only)

    def test_intent_lists_qualified_candidates_for_all_four_pilot_areas(self):
        for phrase, expected in (
            ("这张眼神太僵硬了", "贴镜旁视"),
            ("双人递伞", "交接临界点"),
            ("两个人站得像排队", "升降视位分开多主体落脚点"),
            ("阴影太硬", "正面柔光"),
        ):
            with self.subTest(phrase=phrase):
                rows = find(phrase)
                self.assertIn(expected, [r["name"] for r in rows[:3]])
                self.assertTrue(all(r["match"]["kind"] == "intent" for r in rows))
                self.assertTrue(all(r["match"]["candidate_only"] and r["match"]["reason"] for r in rows))

    def test_dimension_and_category_are_hard_filters(self):
        self.assertEqual(find("双人递伞", "--dimension", "笑容"), [])
        self.assertEqual(find("阴影太硬", "--category", "22"), [])
        self.assertEqual(find("眼神僵硬", "--dimension", "眼神"), [])
        rows = find("眼神僵硬", "--dimension", "视线")
        self.assertTrue(rows)
        self.assertTrue(all(r["dimension"] == "gaze" and r["matched_by"] == "primary" for r in rows))

    def test_preserves_title_substring_and_truthful_no_result(self):
        self.assertIn("大面积留白", [r["name"] for r in find("留白")])
        self.assertEqual(find("明明是外貌串了不是眼神僵硬"), [])
        self.assertEqual(find("香椿拌红豆的调料比例"), [])
        self.assertEqual(find("!!!"), [])

    def test_exact_hits_for_every_runnable_rule_and_frozen_atlas_origin(self):
        from ds.discovery import discover_methods, origin_for, validate_index
        from ds.methods import load_methods

        registry = load_methods()
        validate_index(registry)
        rows = [{k: v[k] for k in ("id", "name", "category")} for v in registry.values()]
        author = [r for r in rows if origin_for(r["id"])["origin"] == "atlas"]
        self.assertEqual(len(author), 148)
        for row in rows:
            with self.subTest(rule=row["id"]):
                self.assertEqual(discover_methods(rows, row["id"])[0]["id"], row["id"])
                self.assertEqual(discover_methods(rows, row["name"])[0]["id"], row["id"])


if __name__ == "__main__":
    unittest.main()
