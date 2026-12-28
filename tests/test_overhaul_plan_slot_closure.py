"""Layered composition validates the same explicit line carrier as methods."""
from copy import deepcopy
import unittest

from test_adaptive_parameters import cli
from test_atlas_recommendation import argument
from test_visual_method_witness import LEADS, scene


def source():
    s=scene()
    s["fields"]["layout"]["value"]["attention"]=["figure"]
    s["fields"]["layout"]["value"]["anchors"][1]["box"]=[.86,.35,.1,.55]
    return s


def plan(edge, scope="frame", **changes):
    return {"layers":[{"id":"main","role":"skeleton","method":LEADS,
                       "scope":scope,"params":{"edge_start":edge},
                       "bindings":{"line_feature":"anchor:gate","destination":"anchor:figure"},
                       **changes}]}


def issue_codes(report):
    issues=report.get("issues",report.get("error",{}).get("details",{}).get("issues",[]))
    return {i["code"] for i in issues}


class PlanSlotClosure(unittest.TestCase):
    def test_preview_apply_and_stored_delivery_share_edge_witness(self):
        s=source()
        for action in ("preview","apply"):
            rc,report=argument(("composition-plan",action,"-"),s,"--plan",plan("左下边缘"))
            self.assertNotEqual(rc,0,report)
            self.assertIn("ATLAS_LEADING_EDGE_CONFLICT",issue_codes(report))
        rc,report=argument(("composition-plan","preview","-"),s,"--plan",plan("右下边缘"))
        self.assertEqual(rc,0,report)
        self.assertTrue(report["can_apply"])
        rc,after=argument(("composition-plan","apply","-"),s,"--plan",plan("右下边缘"))
        self.assertEqual(rc,0,after)
        self.assertEqual(after,report["scene"])
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(rc,0,compiled)
        self.assertIn("右下边缘",compiled["prompt"])
        self.assertNotIn("anchor:gate",compiled["prompt"])
        tampered=deepcopy(after)
        tampered["fields"]["composition"]["value"]["plan"]["layers"][0]["params"]["edge_start"]="左下边缘"
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=tampered)
        self.assertNotEqual(rc,0,compiled)
        self.assertIn("ATLAS_LEADING_EDGE_CONFLICT",{i["code"] for i in compiled["issues"]})

    def test_local_region_edge_is_relative_not_global(self):
        s=source()
        layout=s["fields"]["layout"]["value"]
        layout["anchors"][0]["box"]=[.73,.2,.2,.64]
        layout["anchors"][1]["box"]=[.52,.35,.1,.55]
        layout["anchors"].append({"id":"region","label":"右侧空间","role":"区域",
                                   "box":[.5,.1,.5,.85]})
        rc,after=argument(("composition-plan","apply","-"),s,"--plan",
                          plan("左下边缘","anchor:region"))
        self.assertEqual(rc,0,after)
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(rc,0,compiled)
        self.assertIn("左下边缘",compiled["prompt"])
        rc,rejected=argument(("composition-plan","apply","-"),s,"--plan",
                             plan("右下边缘","anchor:region"))
        self.assertNotEqual(rc,0,rejected)
        self.assertIn("ATLAS_LEADING_EDGE_CONFLICT",issue_codes(rejected))

    def test_plan_rejects_same_carrier_and_unbound_machine_reference(self):
        s=source()
        same=plan("右下边缘",bindings={"line_feature":"anchor:gate","destination":"anchor:gate"})
        rc,report=argument(("composition-plan","preview","-"),s,"--plan",same)
        self.assertNotEqual(rc,0,report)
        self.assertIn("ATLAS_BINDING_SELF_REFERENCE",issue_codes(report))
        raw=plan("右下边缘",bindings={},params={"edge_start":"右下边缘","line_feature":"anchor:gate","destination":"anchor:figure"})
        rc,report=argument(("composition-plan","apply","-"),s,"--plan",raw)
        self.assertNotEqual(rc,0,report)
        self.assertIn("PLAN_BINDING",issue_codes(report))

    def test_existing_author_read_order_not_silently_replaced(self):
        s=source()
        s["fields"]["visual_priority"]={"status":"specified","value":{"anchor":"figure"}}
        s["fields"]["layout"]["value"]["anchors"].append({"id":"wall","label":"墙面","role":"背景",
                                                          "box":[.6,.1,.2,.4]})
        request=plan("右下边缘",bindings={"line_feature":"anchor:gate","destination":"anchor:wall"})
        rc,report=argument(("composition-plan","apply","-"),s,"--plan",request)
        self.assertNotEqual(rc,0,report)
        self.assertIn("ATLAS_PRIORITY_TARGET_REVIEW",issue_codes(report))

    def test_authorized_move_validates_final_not_stale_geometry(self):
        s=source()
        original=deepcopy(s)
        request=plan("左下边缘",placements=[{"anchor":"gate","center":[.09,.625]}])
        rc,preview=argument(("composition-plan","preview","-"),s,"--plan",request)
        self.assertEqual(rc,0,preview)
        self.assertEqual(preview["required_moves"],["gate"])
        self.assertFalse(preview["can_apply"])
        self.assertEqual(s,original)
        rc,blocked=argument(("composition-plan","apply","-"),s,"--plan",request)
        self.assertEqual(rc,2,blocked)
        self.assertEqual(blocked["error"]["code"],"PLAN_MOVE_REQUIRED")
        rc,after=argument(("composition-plan","apply","-","--move","gate"),s,"--plan",request)
        self.assertEqual(rc,0,after)
        self.assertEqual(after,preview["scene"])
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(rc,0,compiled)
        self.assertIn("左下边缘",compiled["prompt"])
