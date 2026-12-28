"""One author atom may be pending or projected; missing scene isn't missing text."""
import unittest

from ds.intent_planner import plan_intent
from tools.quality_overhaul_baseline import legacy_observation


class SourceGraphTests(unittest.TestCase):
    def test_named_roster_has_independent_source_entities_without_scene_binding(self):
        text = "展厅里有一位女生和一位男人，两人一起看画。"
        p = plan_intent(text, _include_choices=False)
        graph = p["semantic_facts"]
        rows = [r for r in graph["unprojected_facts"] if r["axis"] == "identity.gender"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["canonical"] for r in rows], ["female", "male"])
        self.assertEqual(len({r["owner"] for r in rows}), 2)
        for r in rows:
            self.assertEqual(r["binding"], "unbound_source_entity")
            self.assertIsNone(r["path"])
            self.assertEqual(text[slice(*r["span"])], r["raw"])
            entity = r["entity"]
            self.assertEqual(text[slice(*entity["span"])], entity["raw"])
            self.assertTrue(entity["span"][0] <= r["span"][0] < r["span"][1] <= entity["span"][1])
        self.assertFalse(any(r["axis"] == "identity.gender" for r in graph["facts"]))
        self.assertTrue(any(q["path"] == "subjects" and q["blocking"] for q in p["questions"]))
        self.assertFalse(any(c["can_apply"] for c in p["candidates"]))
        obs = legacy_observation({"id":"roster", "brief":text},p,strict_admission="plan_only")
        self.assertEqual(len(obs["unprojected_source_facts"]),2)
        self.assertFalse(any(r["predicate"] == "identity.gender" for r in obs["facts"]))

    def test_conflicting_author_identities_remain_source_only(self):
        p = plan_intent("女生在展厅，男性", _include_choices=False)
        self.assertTrue(p["conflicts"])
        graph = p["semantic_facts"]
        self.assertFalse(graph["facts"])
        self.assertEqual({r["canonical"] for r in graph["unprojected_facts"]
                          if r["axis"] == "identity.gender"}, {"female", "male"})
        self.assertTrue(all(r["binding"] == "projection_unavailable"
                            for r in graph["unprojected_facts"]))

    def test_admitted_source_atom_not_duplicated_as_pending(self):
        graph = plan_intent("女生在展厅，望向画中男子", _include_choices=False)["semantic_facts"]
        self.assertEqual(graph["unprojected_facts"], [])
        self.assertEqual(len([r for r in graph["facts"] if r["axis"] == "identity.gender"]), 1)
        self.assertEqual(len([r for r in graph["facts"] if r["axis"] == "gaze.target"]), 1)

    def test_ambiguous_depicted_roster_is_not_a_live_source_roster(self):
        for text in ("照片里有一位女生和一位男人", "展厅里写着‘有一位女生和一位男人’"):
            with self.subTest(text=text):
                graph = plan_intent(text, _include_choices=False)["semantic_facts"]
                self.assertFalse(any(r["axis"] == "identity.gender" for r in graph["unprojected_facts"]))
