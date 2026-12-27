"""Strict full-figure height evidence and bounded Chinese values."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.goal_claims import figure_height_claims
from ds.goal_semantics import goal_literal_issues


class RecoveryHeightEvidenceTests(unittest.TestCase):
    def test_chinese_magnitude_matches_percent(self):
        report=create_portraits("一位女生在车站，全身，人物占画高八成五")
        self.assertEqual(report["delivery_status"],"ready")
        self.assertAlmostEqual(report["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.85)
        self.assertEqual(figure_height_claims({"goal":"人物占画高八成五"})[0].height,.85)
        self.assertEqual(figure_height_claims({"goal":"人物画高八成五"})[0].height,.85)
        report=create_portraits("一位女生，海边，全身，人物画高八成五")
        self.assertEqual(report["delivery_status"],"ready")
        self.assertAlmostEqual(report["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.85)

    def test_range_question_never_becomes_first_exact_value(self):
        for phrase in ("人物占画高80%-85%","人物占画高六成至八成","人物占画高85%或90%"):
            claim=figure_height_claims({"goal":phrase})[0]
            self.assertIsNone(claim.height,phrase)
            self.assertIsNone(claim.excluded_height,phrase)

    def test_excluded_height_is_never_affirmed_and_replay_rejects_it(self):
        report=create_portraits("一位女生在车站，全身，人物占画高55%")
        scene=deepcopy(report["options"][0]["scene"])
        scene["goal"]="一位女生在车站，全身，人物不占画高55%"
        claim=figure_height_claims(scene)[0]
        self.assertIsNone(claim.height)
        self.assertEqual(claim.excluded_height,.55)
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and i.get("related_path")=="layout" for i in goal_literal_issues(scene)))

    def test_exact_height_requires_current_protected_full_figure(self):
        scene=create_portraits("一位女生在车站，全身，人物占画高55%")["options"][0]["scene"]
        self.assertFalse([i for i in goal_literal_issues(scene) if i["code"]=="GOAL_LITERAL_CONFLICT"])
        for status in (None,"unknown","not_applicable"):
            changed=deepcopy(scene)
            if status is None:
                changed["fields"].pop("layout")
            else:
                changed["fields"]["layout"]={"status":status,"value":None}
            self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and i.get("related_path")=="layout" for i in goal_literal_issues(changed)),status)
