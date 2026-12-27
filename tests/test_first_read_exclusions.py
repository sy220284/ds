"""First-read clauses do not declare scene entities or override visibility."""
import json
import unittest

from test_cli import run_cli
from test_visual_director_context import call, create, first, fields

BASE = "女生站在教堂和钟楼之间，远景，横幅16:9"
STRICT = ("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--handoff", "--json")


def strict(scene):
    return run_cli(*STRICT, data=json.dumps(scene, ensure_ascii=False))


class FirstReadExclusionTests(unittest.TestCase):
    def test_excluded_primary_unavailable_in_create(self):
        for phrase in ("不要钟楼入画，第一眼看钟楼", "钟楼不入画，第一眼看到钟楼",
                       "不出现钟楼，第一眼落在钟楼"):
            with self.subTest(phrase=phrase):
                result = run_cli("create", BASE + "，" + phrase, "--json")
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("HARMONY_PRIORITY_CONFLICT", result.stdout)

    def test_saved_goal_cannot_bypass_by_clearing_attention(self):
        scene = first(BASE + "，不要钟楼入画")["scene"]
        scene["goal"] += "，第一眼看钟楼"
        scene["fields"]["layout"]["value"]["attention"] = []
        result = strict(scene)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("HARMONY_PRIORITY_CONFLICT", result.stdout)
        result = run_cli("confirm-intent", "-", "--accept-prose", "--json",
                         data=json.dumps(scene, ensure_ascii=False))
        if result.returncode == 0:
            result = strict(json.loads(result.stdout))
        self.assertEqual(result.returncode, 2, result.stdout)

    def test_accepted_receipt_cannot_waive_excluded_focus(self):
        row = first(BASE + "，不要钟楼入画，第一眼看太阳")
        scene = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
        scene["goal"] = scene["goal"].replace("太阳", "钟楼")
        scene["provenance"]["intent_review"]["goal"] = scene["goal"]
        result = strict(scene)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("HARMONY_PRIORITY_CONFLICT", result.stdout)

    def test_negative_field_exclusion_in_saved_scene(self):
        scene = first(BASE + "，不要钟楼入画")["scene"]
        scene["goal"] = BASE + "，第一眼看钟楼"
        scene["fields"]["layout"]["value"]["attention"] = []
        result = strict(scene)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("HARMONY_PRIORITY_CONFLICT", result.stdout)

    def test_known_landmark_not_copied_to_scene_and_bound(self):
        for lead in ("第一眼看钟楼", "第一眼看到钟楼", "第一眼落在钟楼"):
            with self.subTest(lead=lead):
                row = first(BASE + "，" + lead)
                layout = fields(row)["layout"]["value"]
                self.assertEqual(fields(row)["scene"]["value"], "教堂和钟楼之间")
                self.assertIn("女生站在教堂和钟楼之间", row["scene"]["goal"])
                self.assertEqual(fields(row)["subjects.a.pose"]["value"], "站在教堂和钟楼之间")
                self.assertEqual(layout["attention"][0], "landmark-2")
                confirmed = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
                result = strict(confirmed)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn(lead, json.loads(result.stdout)["prompt"])

    def test_focus_only_landmark_not_enrolled(self):
        row = first("女生站在教堂旁，远景，横幅16:9，第一眼看钟楼")
        self.assertNotIn("钟楼", fields(row)["scene"]["value"])
        self.assertEqual({a["label"] for a in fields(row)["layout"]["value"]["anchors"]}, {"人物全身", "教堂"})
        self.assertFalse(fields(row)["layout"]["value"].get("attention"))

    def test_excluding_other_landmark_does_not_block(self):
        row = first(BASE + "，不要钟楼入画，第一眼看教堂")
        self.assertEqual(fields(row)["scene"]["value"], "教堂和钟楼之间")
        self.assertIn("女生站在教堂和钟楼之间", row["scene"]["goal"])
        self.assertEqual(fields(row)["subjects.a.pose"]["value"], "站在教堂和钟楼之间")
        scene = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
        result = strict(scene)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("第一眼看教堂", json.loads(result.stdout)["prompt"])

    def test_unknown_sun_remains_conditional_then_prose(self):
        report = create(BASE + "，第一眼看太阳")
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        row = report["options"][0]
        self.assertFalse(fields(row)["layout"]["value"].get("attention"))
        scene = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
        result = strict(scene)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("第一眼看太阳", json.loads(result.stdout)["prompt"])

    def test_question_and_quotation_do_not_become_positive_primary(self):
        for phrase in ("第一眼看钟楼？", "“第一眼看钟楼”"):
            with self.subTest(phrase=phrase):
                row = first(BASE + "，不要钟楼入画，" + phrase)
                self.assertNotIn(phrase, fields(row)["scene"]["value"])
                self.assertEqual(fields(row)["layout"]["value"]["attention"][0], "landmark")
