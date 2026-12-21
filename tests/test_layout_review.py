"""Regression checks for v0.4 composition layout findings."""

import copy
import unittest

from ds.layout import LayoutError, format_layout, reframe_plan


def anchor(id, box, **flags):
    return {"id": id, "label": id, "role": "画面线索", "box": box, **flags}


def scene(anchors, **layout):
    return {
        "schema_version": 1,
        "goal": "人物与道具安排",
        "profile": "scene",
        "fields": {
            "aspect_ratio": {"status": "specified", "value": "3:2"},
            "layout": {"status": "specified", "value": {"anchors": anchors, **layout}},
        },
    }


class LayoutReviewTests(unittest.TestCase):
    def test_if_center_clip_is_empty_alternate_crop_keeps_authored_optional_anchor(self):
        base = scene([anchor("prop", [.86, .2, .10, .3], keep=False)])
        old = copy.deepcopy(base)
        plan = reframe_plan(base, "9:16")
        self.assertAlmostEqual(plan["viewport"]["x"], .585)
        self.assertAlmostEqual(plan["viewport"]["w"], .375)
        self.assertEqual(plan["clipped_anchor_ids"], [])
        self.assertEqual(plan["dropped_anchor_ids"], [])
        self.assertEqual([item["id"] for item in plan["scene"]["fields"]["layout"]["value"]["anchors"]], ["prop"])
        self.assertEqual(base, old)

    def test_must_keep_span_reports_exact_extremes_and_alternatives(self):
        base = scene([
            anchor("face", [.10, .28, .19, .25]),
            anchor("middle", [.42, .30, .12, .22]),
            anchor("bag", [.77, .38, .11, .27]),
        ], safe={"left": .08, "right": .12})
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        self.assertEqual(seen.exception.code, "REFRAME_NO_SAFE_CROP")
        advice = seen.exception.details["recommendation"]
        self.assertEqual(advice["action"], "reblock")
        self.assertEqual(advice["reason"], "required_span")
        self.assertEqual(advice["axis"], "x")
        self.assertEqual(advice["anchor_ids"], ["face", "bag"])
        self.assertAlmostEqual(advice["required_span"], .78)
        self.assertAlmostEqual(advice["available_span"], .30)
        self.assertIn("adjust_target_ratio", advice["alternatives"])
        self.assertNotIn("reduce_safe_margins", advice["alternatives"])

    def test_absolute_edge_conflict_is_not_mistaken_for_insufficient_width(self):
        base = scene([anchor("prop", [.02, .2, .1, .3])], safe={"left": .2})
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        advice = seen.exception.details["recommendation"]
        self.assertEqual(advice["reason"], "edge_margin")
        self.assertEqual(advice["sides"], ["left"])
        self.assertEqual(advice["anchor_ids"], ["prop"])
        self.assertIn("reduce_safe_margins", advice["alternatives"])

    def test_subtitle_conflict_recommends_reblock_and_names_zone(self):
        base = scene([anchor("prop", [.5, .75, .1, .20])],
                     reserved=[{"id":"subtitle", "label":"字幕区", "box":[0,.71,1,.29]}])
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        advice = seen.exception.details["recommendation"]
        self.assertEqual(advice["reason"], "reserved_conflict")
        self.assertEqual(advice["anchor_ids"], ["prop"])
        self.assertEqual(advice["reserved_ids"], ["subtitle"])
        self.assertIn("move_reserved_zone", advice["alternatives"])

    def test_framing_visible_exact_anchor_cannot_disappear_despite_optional_flag(self):
        base = scene([anchor("person", [.52,.25,.16,.3]), anchor("sign", [.04,.25,.12,.3], keep=False)])
        base["fields"]["framing"] = {"status": "specified", "value": {"visible":["sign"]}}
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        self.assertEqual(seen.exception.details["required_anchor_ids"], ["person", "sign"])
        self.assertEqual(seen.exception.details["recommendation"]["reason"], "required_span")

    def test_excluded_anchor_can_be_avoided_without_moving_items(self):
        base = scene([anchor("person", [.65,.25,.10,.3]), anchor("sign", [.34,.25,.12,.3], keep=False)])
        base["fields"]["framing"] = {"status":"specified", "value":{"excluded":["sign"]}}
        original = copy.deepcopy(base)
        plan = reframe_plan(base, "9:16")
        self.assertAlmostEqual(plan["viewport"]["x"], .46)
        self.assertEqual(plan["dropped_anchor_ids"], ["sign"])
        self.assertEqual(base, original)

    def test_optional_crop_fallback_respects_explicit_exclusion(self):
        base = scene([anchor("sign", [.40,.25,.20,.3], keep=False),
                      anchor("prop", [.87,.25,.10,.3], keep=False)])
        base["fields"]["framing"] = {"status":"specified", "value":{"excluded":["sign"]}}
        plan = reframe_plan(base, "9:16")
        self.assertAlmostEqual(plan["viewport"]["x"], .60)
        self.assertEqual(plan["dropped_anchor_ids"], ["sign"])
        self.assertEqual([a["id"] for a in plan["scene"]["fields"]["layout"]["value"]["anchors"]], ["prop"])

    def test_excluding_linked_anchor_is_an_explicit_layout_conflict(self):
        base = scene([anchor("sign", [.40,.25,.20,.3], keep=False)], attention=["sign"])
        base["fields"]["framing"] = {"status":"specified", "value":{"excluded":["sign"]}}
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        self.assertEqual(seen.exception.code, "REFRAME_VISIBILITY_CONFLICT")
        self.assertEqual(seen.exception.details["recommendation"]["anchor_ids"], ["sign"])

    def test_prompt_layout_treats_linked_optional_anchors_as_retain_in_frame(self):
        value = scene([
            anchor("hand", [.42, .30, .10, .10], keep=False),
            anchor("bag", [.52, .30, .15, .16], keep=False),
            anchor("plant", [.70, .30, .16, .10], keep=False),
            anchor("sign", [.20, .30, .10, .10], keep=False),
        ], relations=[{"kind":"touch","a":"hand","b":"bag"}],
           attention=["bag","plant"])["fields"]["layout"]["value"]
        text = format_layout(value)
        self.assertEqual(text.count("关系锚点，取景保留"), 3)
        self.assertEqual(text.count("可裁切"), 1)


if __name__ == "__main__":
    unittest.main()
