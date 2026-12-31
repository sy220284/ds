import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.workflow import WorkflowError


class AestheticFreedomScale(unittest.TestCase):
    def test_exact_complete_figures_allow_subpercent_and_edge_to_edge(self):
        for pct in ("0.5", "100"):
            with self.subTest(pct=pct):
                brief = f"女生在公园，全身，人物占画面高度的{pct}%"
                result = create_portraits(brief, count=1)
                self.assertEqual(result["delivery_status"], "ready")
                scene = result["options"][0]["scene"]
                boxes = [a["box"] for a in scene["fields"]["layout"]["value"]["anchors"] if a["role"] == "人物全身"]
                self.assertEqual(len(boxes), 1)
                self.assertAlmostEqual(boxes[0][3], float(pct)/100, places=6)
                self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_safe_margin_is_a_preference_not_an_author_height_cap(self):
        for constraint in ("99%-100%", "0.3%-0.8%"):
            with self.subTest(constraint=constraint):
                result = create_portraits(f"女生在公园，全身，人物占画面高度的{constraint}", count=1)
                self.assertEqual(result["delivery_status"], "ready")
                self.assertTrue(compile_scene(result["options"][0]["scene"], delivery=True)["ok"])

    def test_impossible_full_figure_height_is_still_disallowed(self):
        for pct in ("0", "105"):
            with self.subTest(pct=pct), self.assertRaises(WorkflowError):
                create_portraits(f"女生在公园，全身，人物占画面高度的{pct}%", count=1)
