"""The other ratio constructions share the exact anchor and admission contract."""
import unittest
from test_visual_method_witness import scene, codes
from test_adaptive_parameters import cli
from test_atlas_recommendation import argument
from test_overhaul_plan_slot_closure import issue_codes
import test_overhaul_ratio_grid_witness as grid

DYNAMIC="ratio-dynamic-symmetry"
RABATMENT="ratio-rabatment"
HARMONIOUS="ratio-harmonious-triangle"
ROOT="ratio-root-rectangle"
FAMILY=(DYNAMIC,RABATMENT,HARMONIOUS,ROOT)
PARAMS=grid.PARAMS


def positioned(method):
    s=scene()
    s["fields"]["aspect_ratio"]["value"]="3:2"
    # For the 3:2 main down diagonal, the perpendicular from top-right
    # ends at t = w²/(w²+h²) = 9/13, not the center or a thirds line.
    x,y=(9/13,9/13) if method==DYNAMIC else ((2/3,.5) if method==RABATMENT else (.6,.5))
    a=s["fields"]["layout"]["value"]["anchors"][0]
    a["box"]=[x-.1,y-.23,.2,.46]
    s["fields"]["layout"]["value"]["attention"]=["figure","gate"]
    return s


def plan(method, params=None, bindings=None, scope="frame"):
    return {"layers":[{"id":"ratio","role":"skeleton","method":method,"scope":scope,
                       "params":params or {},"bindings":PARAMS if bindings is None else bindings}]}


class RatioFamilyWitness(unittest.TestCase):
    rec=grid.RatioFocus.rec
    choose=grid.RatioFocus.choose
    apply=grid.RatioFocus.apply

    def test_every_family_requires_declared_distinct_visible_anchors(self):
        for method in FAMILY:
            with self.subTest(method=method):
                s=positioned(method)
                for params in ({"primary":"不存在物件","secondary":"anchor:gate"},
                               {"primary":"anchor:figure","secondary":"anchor:figure"}):
                    r=self.rec(s,method,params)
                    self.assertNotEqual("ready",r["status"],r)
                    self.assertNotEqual(0,self.apply(s,method,params)[0])
                rc,out=argument(("composition-plan","apply","-"),s,"--plan",plan(method,bindings={}))
                self.assertNotEqual(0,rc,out)
                self.assertIn("PLAN_BINDING",issue_codes(out))
                s["fields"]["layout"]["value"]["attention"]=["gate","figure"]
                self.assertNotEqual("ready",self.rec(s,method,PARAMS)["status"])

    def test_bound_family_projects_labels_without_inventing_layout(self):
        for method in FAMILY:
            with self.subTest(method=method):
                s=positioned(method)
                report=self.rec(s,method,PARAMS)
                self.assertEqual("ready",report["status"],report)
                rc,after=self.choose(s,report,method)
                self.assertEqual(0,rc,after)
                self.assertEqual(s["fields"]["layout"]["value"],after["fields"]["layout"]["value"])
                rc,compiled=cli("compile","-","--delivery","--require-coordination",data=after)
                self.assertEqual(0,rc,compiled)
                self.assertNotIn("anchor:figure",compiled["prompt"])
                self.assertNotIn("anchor:gate",compiled["prompt"])
                self.assertIn("人物全身",compiled["prompt"])
                after["fields"]["layout"]["value"]["anchors"][1]["keep"]=False
                self.assertNotEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])

    def test_dynamic_respects_physical_aspect_selected_diagonal_and_final_plan(self):
        s=positioned(DYNAMIC)
        bad=self.rec(s,DYNAMIC,{**PARAMS,"lead":"左下至右上"})
        self.assertNotEqual("ready",bad["status"],bad)
        self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED",codes(bad))
        rc,after=argument(("composition-plan","apply","-"),s,"--plan",plan(DYNAMIC))
        self.assertEqual(0,rc,after)
        self.assertEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])
        # Keep the authored normalized boxes but alter the actual metric.
        after["fields"]["aspect_ratio"]["value"]="1:1"
        rc,result=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertNotEqual(0,rc,result)

    def test_rabatment_rejects_square_and_wrong_internal_fold(self):
        s=positioned(RABATMENT)
        wrong=self.rec(s,RABATMENT,{**PARAMS,"edge":"从右侧或下侧短边折入"})
        self.assertNotEqual("ready",wrong["status"],wrong)
        self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED",codes(wrong))
        s["fields"]["aspect_ratio"]["value"]="1:1"
        report=self.rec(s,RABATMENT,PARAMS)
        self.assertNotEqual("ready",report["status"],report)
        self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED",codes(report))
        self.assertNotEqual(0,self.apply(s,RABATMENT,PARAMS)[0])

    def test_local_dynamic_uses_region_aspect_not_global_frame(self):
        s=positioned(DYNAMIC)
        anchors=s["fields"]["layout"]["value"]["anchors"]
        anchors[0]["box"]=[.67,.46,.14,.24] # center .74,.58 -> local t=.8 on both axes.
        anchors[1]["box"]=[.18,.2,.10,.18]
        anchors.append({"id":"region","label":"建筑局部空间","role":"区域","box":[.1,.1,.8,.6]})
        rc,after=argument(("composition-plan","apply","-"),s,"--plan",plan(DYNAMIC,scope="anchor:region"))
        self.assertEqual(0,rc,after)
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(0,rc,compiled)
        self.assertNotIn("anchor:figure",compiled["prompt"])
        # A different region aspect preserves the anchors but not the reciprocal foot.
        after["fields"]["layout"]["value"]["anchors"][-1]["box"]=[.1,.1,.75,.6]
        self.assertNotEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])
