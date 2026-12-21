import copy
import unittest

from ds.spatial import format_spatial_relations, spatial_anchor_ids, validate_spatial_relations


def frame():
    return {
        "anchors": [
            {"id":"hand", "label":"伸出的手", "role":"动作", "layer":"foreground",
             "box":[.20,.25,.20,.15], "keep":False},
            {"id":"handle", "label":"纸袋把手", "role":"交接对象", "layer":"midground",
             "box":[.40,.25,.10,.10]},
            {"id":"actor", "label":"同伴", "role":"人物", "layer":"background",
             "box":[.45,.30,.25,.40]},
        ],
    }


def relation(kind,a,b,**kwargs):
    return {"kind":kind,"a":a,"b":b,**kwargs}


class SpatialTests(unittest.TestCase):
    def test_opt_in_does_not_add_old_scene_requirements(self):
        self.assertEqual(validate_spatial_relations(frame()), [])
        self.assertEqual(format_spatial_relations(frame()), "")
        self.assertEqual(spatial_anchor_ids(frame()), frozenset())

    def test_touch_left_no_overlap_depth_partial_cover_and_attention(self):
        value = frame()
        value["relations"] = [
            relation("touch","hand","handle"),
            relation("left_of","hand","handle"),
            relation("no_overlap","hand","actor"),
            relation("in_front_of","hand","actor"),
            relation("occludes","handle","actor"),
        ]
        value["attention"] = ["hand","handle","actor"]
        old = copy.deepcopy(value)
        self.assertEqual(validate_spatial_relations(value), [])
        self.assertEqual(spatial_anchor_ids(value), {"hand","handle","actor"})
        text = format_spatial_relations(value)
        for expected in ("伸出的手", "纸袋把手", "接触", "左侧", "不重叠", "前方", "遮住", "先看", "再看"):
            self.assertIn(expected,text)
        self.assertEqual(value, old)

    def test_touch_uses_box_edges_not_deep_overlap_or_diagonal_near_miss(self):
        value = frame()
        value["relations"] = [relation("touch","hand","handle",tolerance=.02)]
        value["anchors"][1]["box"] = [.416,.416,.1,.1]
        self.assertEqual([i["code"] for i in validate_spatial_relations(value)],
                         ["SPATIAL_RELATION_UNSATISFIED"])
        value["anchors"][1]["box"] = [.416,.38,.1,.1]
        self.assertEqual(validate_spatial_relations(value), [])
        value["anchors"][1]["box"] = [.28,.29,.17,.11]
        self.assertEqual([i["code"] for i in validate_spatial_relations(value)],
                         ["SPATIAL_RELATION_UNSATISFIED"])

    def test_orientation_is_whole_box_and_depth_is_authored_not_inferred(self):
        value = frame()
        value["anchors"][0]["box"] = [.20,.25,.23,.15]
        value["relations"] = [relation("left_of","hand","handle"),
                              relation("in_front_of","hand","handle")]
        value["anchors"][0].pop("layer")
        self.assertEqual([i["code"] for i in validate_spatial_relations(value)],
                         ["SPATIAL_RELATION_UNSATISFIED","SPATIAL_DEPTH_REQUIRED"])

    def test_occludes_needs_overlap_and_never_hides_required_whole_box(self):
        value = frame()
        value["relations"] = [relation("occludes","hand","actor")]
        self.assertEqual([i["code"] for i in validate_spatial_relations(value)],
                         ["SPATIAL_RELATION_UNSATISFIED"])
        value["anchors"][0]["box"] = [.40,.26,.33,.50]
        self.assertEqual([i["code"] for i in validate_spatial_relations(value)],
                         ["SPATIAL_REQUIRED_BOX_COVERED"])
        value["anchors"][2]["keep"] = False
        self.assertEqual(validate_spatial_relations(value), [])

    def test_rejects_wrong_endpoints_ambiguous_duplicates_and_invalid_tolerances(self):
        value = frame()
        value["relations"] = [
            relation("touch","hand","absent"),
            relation("left_of","actor","actor"),
            relation("no_overlap","hand","actor"),
            relation("no_overlap","actor","hand"),
            relation("touch","hand","handle",tolerance=True),
            relation("in_front_of","hand","handle",tolerance=0),
            relation("imagined","hand","handle"),
        ]
        value["attention"] = ["hand","hand","none"]
        issues = validate_spatial_relations(value)
        self.assertEqual({i["code"] for i in issues}, {
            "SPATIAL_UNKNOWN_ANCHOR","SPATIAL_SELF_RELATION","SPATIAL_DUPLICATE_RELATION",
            "SPATIAL_INVALID_TOLERANCE","SPATIAL_INVALID_KIND","SPATIAL_DUPLICATE_ATTENTION",
        })
        self.assertTrue(all(i["path"].startswith("fields.layout.value.") for i in issues))

    def test_tolerance_and_reframed_geometry_check_are_not_silent(self):
        value = frame()
        value["anchors"][1]["box"][0] = .41
        value["relations"] = [relation("touch","hand","handle",tolerance=.015)]
        self.assertEqual(validate_spatial_relations(value), [])
        # The relative gap doubles after the same horizontal crop, geometry must revalidate.
        out = copy.deepcopy(value)
        for item in out["anchors"]:
            item["box"][0] = (item["box"][0] - .20) * 2
            item["box"][2] *= 2
        self.assertEqual([i["code"] for i in validate_spatial_relations(out)],
                         ["SPATIAL_RELATION_UNSATISFIED"])

    def test_rejects_malformed_declarations_without_crashing(self):
        value = frame()
        value["relations"] = [{"kind":["touch"],"a":{}, "b":[]}, {"x":"surprise"}]
        value["attention"] = {"wrong":"container"}
        issues = validate_spatial_relations(value)
        self.assertTrue({"SPATIAL_INVALID_KIND","SPATIAL_UNKNOWN_ANCHOR",
                         "SPATIAL_UNKNOWN_KEY","SPATIAL_INVALID_ATTENTION"} <= {i["code"] for i in issues})
        self.assertEqual(spatial_anchor_ids(value), frozenset())


if __name__ == "__main__":
    unittest.main()
