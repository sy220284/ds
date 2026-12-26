"""Physical compound locatives survive independent first-read parsing."""
import json
import unittest

from test_visual_director_context import call, create, fields, first
from test_first_read_exclusions import strict


class CompoundLandmarkPlaceTests(unittest.TestCase):
    def test_existing_landmark_survives_known_first_read(self):
        for place in ("海边灯塔旁的观景台", "海岸灯塔附近的观景台", "古镇钟楼旁的广场"):
            with self.subTest(place=place):
                target = "钟楼" if "钟楼" in place else "灯塔"
                text = f"女生在{place}，横幅16:9，远景，第一眼看{target}"
                row = first(text, "--count", "1")
                self.assertEqual(fields(row)["scene"]["value"], "在" + place)
                layout = fields(row)["layout"]["value"]
                self.assertEqual(layout["attention"][0], "landmark")
                self.assertEqual([a["label"] for a in layout["anchors"] if a["id"]=="landmark"], [target])
                confirmed = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
                result = strict(confirmed)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("观画顺序：" + target, json.loads(result.stdout)["prompt"])

    def test_compound_locative_does_not_require_focus_to_preserve_landmark(self):
        row = first("女生在海边灯塔旁的观景台，横幅16:9，远景", "--count", "1")
        self.assertEqual(fields(row)["scene"]["value"], "在海边灯塔旁的观景台")
        self.assertEqual(fields(row)["layout"]["value"]["attention"][0], "landmark")

    def test_compound_locative_and_independent_action_are_retained(self):
        row = first("女生在海边灯塔旁的观景台漫步，横幅16:9，远景")
        self.assertEqual(fields(row)["scene"]["value"], "在海边灯塔旁的观景台")
        self.assertEqual(fields(row)["subjects.a.action"]["value"], "漫步")

    def test_unknown_focus_does_not_enroll_new_place(self):
        report = create("女生在海边灯塔旁的观景台，横幅16:9，远景，第一眼看太阳")
        row = report["options"][0]
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        self.assertEqual(fields(row)["scene"]["value"], "在海边灯塔旁的观景台")
        layout = fields(row)["layout"]["value"]
        self.assertEqual({a["label"] for a in layout["anchors"]}, {"人物全身", "灯塔"})
        self.assertFalse(layout.get("attention"))

    def test_nonphysical_location_remains_unresolved(self):
        # A known compound is preserved without annexing unknown literal tails.
        report = create("女生在海边灯塔旁的观景台上空飞着奇异的彩虹，横幅16:9，远景")
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        self.assertNotIn("奇异的彩虹", fields(report["options"][0])["scene"]["value"])
