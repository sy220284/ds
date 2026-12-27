"""Actual admitted prompts, truthful decision metadata and bounded diversity."""
import unittest

from ds.create import create_portraits


class RankQualityTests(unittest.TestCase):
    def test_diversity_cannot_spend_a_full_mechanism_penalty(self):
        rows = create_portraits("女生在天台", count=8)["options"]
        for i, row in enumerate(rows):
            best_remaining = max(r["ranking"]["score"] for r in rows[i:])
            self.assertLessEqual(best_remaining - row["ranking"]["score"], 5)
        self.assertEqual(rows[0]["id"], create_portraits("女生在天台")["options"][0]["id"])

    def test_person_first_uses_quality_order_within_same_mechanism(self):
        report = create_portraits("一个女生在海边灯塔旁，全身，人物为主", count=5)
        rows = report["options"]
        # A new centre column is not a new photographic mechanism.
        env = [r["ranking"]["score"] for r in rows if "/envfull-" in r["id"]]
        self.assertEqual(env, sorted(env, reverse=True))
        for row in rows:
            layout = row["scene"]["fields"]["layout"]["value"]
            self.assertEqual(layout["attention"][0], "figure")
            self.assertGreater(layout["anchors"][0]["box"][3], .50)

    def test_identical_delivery_prompts_are_not_filled_under_new_family_names(self):
        report = create_portraits("女生在公园，侧躺", count=8)
        rows = report["options"]
        self.assertEqual(len({r["prompt"] for r in rows}), len(rows))
        self.assertEqual(report["shortfall"], 8 - len(rows))
        self.assertTrue(any(e["reason"] == "shot_duplicate_prompt" for e in report["excluded"]))
        self.assertEqual(rows[0]["id"], create_portraits("女生在公园，侧躺")["options"][0]["id"])

    def test_unbound_reader_cannot_be_reported_as_realized(self):
        for brief in ("女生在海边，做某种未知动作", "女生在海边，环境为主"):
            with self.subTest(brief=brief):
                report = create_portraits(brief, count=2)
                self.assertEqual(report["delivery_status"], "needs_confirmation")
                for row in report["options"]:
                    self.assertFalse(row["scene"]["fields"]["layout"]["value"].get("attention"))
                    self.assertEqual(row["ranking"]["decision"]["primary_read"], "conditional")
                    self.assertEqual(row["ranking"]["axes"]["hierarchy"]["reason"], "no_bound_reader_evidence")

    def test_context_side_is_not_authored_gaze_and_exact_crop_is_not_penalized(self):
        row = create_portraits("女生在窗边，半身，4:5")["options"][0]
        rank = row["ranking"]
        self.assertFalse(rank["axes"]["geometry"]["gaze_side_known"])
        self.assertIsNone(rank["axes"]["intent"]["score"])
        self.assertIsNone(rank["axes"]["intent"]["max"])
        self.assertTrue(rank["decision"]["author_frame_preserved"])
        gaze = create_portraits("一位女生在天台看向左侧")["options"][0]
        self.assertTrue(gaze["ranking"]["axes"]["geometry"]["gaze_side_known"])

    def test_author_position_overrides_context_side_preference(self):
        # A centre constraint is not a failure to meet a window-side prior.
        rows = create_portraits("女生在窗边，人物居中", count=3)["options"]
        for row in rows:
            x, _, w, _ = row["policy"]["planned_geometry"]["box"]
            self.assertAlmostEqual(x+w/2, .5)
            self.assertEqual(row["ranking"]["axes"]["geometry"]["score"], 10)

    def test_person_first_without_any_actual_reader_is_not_admitted(self):
        from copy import deepcopy
        from ds.composition_policy import rank_candidates
        from ds.intent_planner import apply_plan, plan_intent
        from ds.shot_options import shot_options
        scene = apply_plan(plan_intent({"text":"女生在海边，人物为主"}),"literal")
        scene["fields"]["aspect_ratio"]={"status":"specified","value":"9:16"}
        options = shot_options(scene,expand=True,explore=["natural-snapshot"],
                               atlas_implicit_direction=True,defer_focal=True)["options"]
        row = deepcopy(options[0])
        row["policy"].pop("author_primary",None)
        row["policy"]["planned_geometry"].pop("primary_read",None)
        excluded = []
        self.assertEqual(rank_candidates([row],1,scene,contextual=True,excluded=excluded),[])
        self.assertEqual(excluded[0]["reason"],"shot_person_first_reader")
