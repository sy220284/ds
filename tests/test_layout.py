import copy
import unittest

from ds.layout import LayoutError, format_layout, reframe_plan, reframe_scene, validate_layout


def anchor(id, box, **attrs):
    return {"id": id, "label": "人物面部" if id == "face" else id,
            "role": "主视觉" if id == "face" else "环境", "box": box, **attrs}


def reserve(id, box):
    return {"id": id, "label": "字幕区", "box": box}


def scene(ratio, anchors, **layout_attrs):
    return {
        "schema_version": 1,
        "goal": "自然对话构图",
        "profile": "portrait",
        "fields": {
            "aspect_ratio": {"value": ratio, "status": "specified", "source": "初稿"},
            "layout": {"value": {"anchors": anchors, **layout_attrs}, "status": "specified", "source": "初稿"},
            "composition": {"value": "人物和后台空间形成层次", "status": "specified"},
            "subjects.a.appearance": {"value": "短眉长发", "status": "specified", "locked": True},
        },
        "refs": [{"id": "face", "role": "identity", "path": "opaque-reference"}],
    }


class LayoutValidationTests(unittest.TestCase):
    def test_validates_normalized_coordinates_and_links_known_subject(self):
        value = {"anchors": [anchor("face", [.1,.2,.3,.4], subject="a", layer="midground")],
                 "safe": {"left": .1, "right": 0}, "reserved": [reserve("cc", [0,.8,1,.2])]}
        self.assertEqual(validate_layout(value, {"a"}), [])
        text = format_layout(value)
        for expected in ("人物面部", "主视觉", "中景", "a", "10%", "字幕区"):
            self.assertIn(expected, text)
        self.assertNotIn("'box'", text)

    def test_addresses_invalid_boxes_margin_pairs_duplicate_ids_and_link(self):
        value = {
            "anchors": [anchor("face", [-.1,.2,.3,.4], subject="x"), anchor("face", [.3,.3,1,0])],
            "safe": {"left": .51, "right": .49, "bottom": True},
        }
        issues = validate_layout(value, {"a"})
        by_code = {i["code"] for i in issues}
        self.assertTrue({"LAYOUT_INVALID_BOX", "LAYOUT_DUPLICATE_ID", "LAYOUT_UNKNOWN_SUBJECT",
                         "LAYOUT_INVALID_SAFE"} <= by_code)
        self.assertTrue(all(i["severity"] == "error" and i["path"].startswith("fields.layout.value.")
                            for i in issues))

    def test_float_edge_epsilon_and_bad_unicode(self):
        near = {"anchors": [anchor("face", [.1,.2,.90000000001,.80000000001])]}
        self.assertEqual(validate_layout(near), [])
        invalid = {"anchors": [anchor("face", [.1,.2,.900001,.8]), {
            **anchor("mark", [.1,.2,.1,.2]), "label": "\ud800",
        }]}
        self.assertEqual({i["code"] for i in validate_layout(invalid)},
                         {"LAYOUT_INVALID_BOX", "LAYOUT_INVALID_TEXT"})


class CropTests(unittest.TestCase):
    def test_landscape_to_vertical_shifts_for_required_anchor_and_preserves_others(self):
        base = scene("3:2", [
            anchor("face", [.1,.35,.2,.25], subject="a"),
            anchor("edge", [.37,.2,.14,.2], keep=False),
            anchor("gone", [.72,.15,.1,.3], keep=False),
        ], safe={"left": .1})
        snapshot = copy.deepcopy(base)
        out = reframe_plan(base, "9:16")
        self.assertEqual(out["kind"], "crop")
        self.assertAlmostEqual(out["viewport"]["x"], .0625)
        self.assertAlmostEqual(out["viewport"]["w"], .375)
        self.assertEqual(out["viewport"]["h"], 1)
        self.assertEqual(out["dropped_anchor_ids"], ["gone"])
        self.assertEqual(out["clipped_anchor_ids"], ["edge"])
        changed = out["scene"]
        assert_face = changed["fields"]["layout"]["value"]["anchors"][0]
        self.assertAlmostEqual(assert_face["box"][0], .1)
        self.assertEqual(changed["fields"]["layout"]["value"]["safe"], {"left": .1})
        self.assertEqual(changed["fields"]["aspect_ratio"]["value"], "9:16")
        self.assertEqual(changed["fields"]["subjects.a.appearance"], base["fields"]["subjects.a.appearance"])
        self.assertEqual(changed["fields"]["composition"], base["fields"]["composition"])
        self.assertEqual(changed["refs"], base["refs"])
        self.assertEqual(base, snapshot)

    def test_portrait_to_horizontal_centers_the_crop_when_safe(self):
        base = scene("4:5", [anchor("face", [.25,.35,.5,.25])])
        out = reframe_plan(base, "16:9")
        self.assertAlmostEqual(out["viewport"]["y"], .275)
        self.assertAlmostEqual(out["viewport"]["h"], .45)
        self.assertEqual(out["viewport"]["w"], 1)
        self.assertAlmostEqual(out["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][1],
                               1/6)

    def test_conflicting_essentials_are_not_silently_clipped(self):
        base = scene("3:2", [anchor("face", [.02,.2,.15,.2]), anchor("hands", [.84,.4,.15,.2])])
        with self.assertRaises(LayoutError) as seen:
            reframe_scene(base,"9:16")
        self.assertEqual(seen.exception.code, "REFRAME_NO_SAFE_CROP")
        self.assertIn("face", seen.exception.details["required_anchor_ids"])
        self.assertIn("hands", seen.exception.details["required_anchor_ids"])

    def test_subtitle_space_can_shift_crop_with_a_boundary_touch(self):
        base = scene("3:2", [anchor("face", [.5,.2,.07,.3])],
                     reserved=[reserve("cc", [.5,0,.5,1])])
        out = reframe_plan(base,"9:16")
        self.assertAlmostEqual(out["viewport"]["x"], .3825)
        self.assertAlmostEqual(sum(out["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][i]
                                   for i in (0,2)), .5)
        self.assertEqual(out["scene"]["fields"]["layout"]["value"]["reserved"],
                         [reserve("cc", [.5,0,.5,1])])

    def test_impossible_subtitle_zone_on_fixed_crop_axis_is_rejected(self):
        base = scene("3:2", [anchor("face", [.45,.74,.1,.21])],
                     reserved=[reserve("cc", [0,.72,1,.28])])
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base,"9:16")
        self.assertEqual(seen.exception.code, "REFRAME_NO_SAFE_CROP")
        self.assertIn("cc", seen.exception.details["reserved_ids"])

    def test_refuses_change_of_locked_layout_or_aspect_and_identity_not_rewritten(self):
        for key in ("layout", "aspect_ratio"):
            with self.subTest(key=key):
                base = scene("3:2", [anchor("face", [.45,.35,.1,.2])])
                base["fields"][key]["locked"] = True
                with self.assertRaises(LayoutError) as seen:
                    reframe_scene(base, "9:16")
                self.assertEqual(seen.exception.code, "REFRAME_LOCKED_FIELD")
                self.assertEqual(seen.exception.path, f"fields.{key}")
                self.assertEqual(reframe_scene(base,"6:4"),base)

    def test_orientation_warning_keeps_locked_prose_and_shows_mismatch(self):
        base = scene("3:2", [anchor("face", [.45,.35,.1,.2])])
        base["fields"]["framing"] = {
            "value": "3:2 横幅，主体保持完整", "status": "specified", "locked": True,
        }
        out = reframe_plan(base, "9:16")
        self.assertEqual(out["scene"]["fields"]["framing"], base["fields"]["framing"])
        self.assertEqual([(i["code"], i["path"], i["severity"]) for i in out["warnings"]],
                         [("REFRAME_ORIENTATION_TEXT", "fields.framing", "warning")])

    def test_optional_subtitle_overlap_warns_without_claiming_pixel_changes(self):
        base = scene("3:2", [
            anchor("face", [.45,.25,.1,.2]),
            anchor("detail", [.4,.78,.2,.17], keep=False),
        ], reserved=[reserve("cc", [0,.72,1,.28])])
        out = reframe_plan(base, "9:16")
        self.assertEqual([item["id"] for item in out["scene"]["fields"]["layout"]["value"]["anchors"]],
                         ["face", "detail"])
        self.assertEqual([i["code"] for i in out["warnings"]], ["REFRAME_OPTIONAL_RESERVED"])

    def test_continuity_lock_holds_even_if_field_lock_absent(self):
        base = scene("3:2", [anchor("face", [.45,.35,.1,.2])])
        base["fields"]["continuity"] = {
            "value": {"locked_fields": ["layout.anchors"]}, "status": "specified",
        }
        with self.assertRaises(LayoutError) as seen:
            reframe_scene(base, "9:16")
        self.assertEqual((seen.exception.code, seen.exception.path),
                         ("REFRAME_LOCKED_FIELD", "fields.layout"))

    def test_source_layout_required_and_bad_ratio_gives_clear_errors(self):
        base = scene("3:2", [anchor("face", [.2,.2,.3,.3])])
        for invalid in ("9.0:16", "9:0", "9:16:2", True):
            with self.subTest(value=invalid), self.assertRaises(LayoutError) as seen:
                reframe_plan(base, invalid)
            self.assertEqual(seen.exception.code,"REFRAME_INVALID_RATIO")
        base["fields"].pop("layout")
        with self.assertRaises(LayoutError) as seen:
            reframe_plan(base, "9:16")
        self.assertEqual(seen.exception.code,"REFRAME_LAYOUT_REQUIRED")


if __name__ == "__main__":
    unittest.main()
