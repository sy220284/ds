"""Real CLI regression witnesses for geometrically grounded ratio methods."""
import json
from pathlib import Path
import tempfile
import unittest
from test_visual_method_witness import scene, codes
import test_visual_method_witness as helper
from test_adaptive_parameters import cli

GOLD="ratio-golden-grid"
FIFTHS="ratio-fifths"
PARAMS={"primary":"anchor:figure","secondary":"anchor:gate"}

class RatioFocus(unittest.TestCase):
    rec=helper.VisualMethodWitness.rec
    choose=helper.VisualMethodWitness.choose

    def apply(self,s,method,params):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"params.json"
            path.write_text(json.dumps(params,ensure_ascii=False))
            return cli("method","apply","-",method,"--params",path,data=s)

    def test_wrong_existing_primary_rejected(self):
        for method in (GOLD,FIFTHS):
            with self.subTest(method=method):
                s=scene()
                report=self.rec(s,method,PARAMS)
                self.assertNotEqual("ready",report["status"])
                self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED",codes(report))
                self.assertNotEqual(0,self.choose(s,report,method)[0])
                rc,error=self.apply(s,method,PARAMS)
                self.assertNotEqual(0,rc,error)
                self.assertEqual("ATLAS_GEOMETRY_REFRAME_REQUIRED",error["error"]["code"])

    def test_width_focus_preserved_and_projected_then_revalidated(self):
        for method,center,slots in ((GOLD,.38196601125,{}),(FIFTHS,.6,{"slot":"第三条分割线"})):
            with self.subTest(method=method):
                s=scene()
                s["fields"]["layout"]["value"]["anchors"][0]["box"][0]=center-.1
                report=self.rec(s,method,{**PARAMS,**slots})
                self.assertEqual("ready",report["status"],report)
                rc,direct=self.apply(s,method,{**PARAMS,**slots})
                self.assertEqual(0,rc,direct)
                rc,after=self.choose(s,report,method)
                self.assertEqual(0,rc,after)
                self.assertEqual(s["fields"]["layout"]["value"],after["fields"]["layout"]["value"])
                rc,result=cli("compile","-","--delivery","--require-coordination",data=after)
                self.assertEqual(0,rc,result)
                self.assertIn("人物全身",result["prompt"])
                self.assertNotIn("anchor:figure",result["prompt"])
                self.assertNotIn("anchor:gate",result["prompt"])
                after["fields"]["layout"]["value"]["anchors"][0]["box"][0]=.4
                self.assertNotEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])

    def test_no_automatic_focus_binding(self):
        s=scene()
        s["fields"]["layout"]["value"]["anchors"][0]["box"][0]=.28196601125
        for params in ({"primary":"不存在物件","secondary":"anchor:gate"},
                       {"primary":"anchor:figure","secondary":"anchor:figure"}):
            self.assertNotEqual("ready",self.rec(s,GOLD,params)["status"])


    def test_independent_axes_priority_and_missing_source(self):
        s=scene()
        anchor=s["fields"]["layout"]["value"]["anchors"][0]
        anchor["box"]=[.5,.06,.2,.64]   # x=.6, y=.38, only y golden start.
        args={**PARAMS,"axis":"高度方向"}
        report=self.rec(s,GOLD,args)
        self.assertEqual("ready",report["status"],report)
        self.assertNotEqual("ready",self.rec(s,GOLD,{**args,"axis":"宽高两个方向"})["status"])
        anchor["box"][0]=.28196601125
        report=self.rec(s,GOLD,{**args,"axis":"宽高两个方向"})
        self.assertEqual("ready",report["status"],report)
        rc,after=self.choose(s,report,GOLD)
        self.assertEqual(0,rc,after)
        after["fields"]["composition"].pop("source",None)
        self.assertNotEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])
        s["fields"]["layout"]["value"]["attention"]=["opening","figure"]
        self.assertNotEqual("ready",self.rec(s,GOLD,args)["status"])
        s["fields"]["layout"]["value"].pop("attention")
        anchor["keep"]=False
        self.assertNotEqual("ready",self.rec(s,GOLD,args)["status"])

    def test_architectural_primary_is_a_valid_focal_region(self):
        s=scene()
        s["fields"]["layout"]["value"]["anchors"][2]["box"]=[.28196601125,.05,.2,.8]
        s["fields"]["layout"]["value"]["attention"]=["opening","figure"]
        args={"primary":"anchor:opening","secondary":"anchor:figure"}
        report=self.rec(s,GOLD,args)
        self.assertEqual("ready",report["status"],report)
        rc,after=self.choose(s,report,GOLD)
        self.assertEqual(0,rc,after)
        self.assertEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])

    def test_local_design_region_does_not_invent_outside_witness(self):
        from ds.adaptive_bindings import ratio_method_evidence
        s=scene()
        s["fields"]["layout"]["value"]["anchors"][0]["box"]=[.28196601125,.2,.2,.64]
        # secondary left line is outside this declared local design region.
        blockers,reviews=ratio_method_evidence(s,GOLD,PARAMS,frame_box=(.2,.1,.6,.8))
        self.assertTrue(any(r["code"]=="ATLAS_VISIBLE_BINDING_REQUIRED" for r in reviews))

    def test_layered_plan_uses_same_ratio_focus_and_binding_contract(self):
        from test_atlas_recommendation import argument
        from test_overhaul_plan_slot_closure import issue_codes
        s=scene()
        request={"layers":[{"id":"grid","role":"skeleton","method":GOLD,
                          "scope":"frame","params":{},"bindings":PARAMS}]}
        for action in ("preview","apply"):
            rc,out=argument(("composition-plan",action,"-"),s,"--plan",request)
            self.assertNotEqual(0,rc,out)
            self.assertIn("ATLAS_GEOMETRY_REFRAME_REQUIRED",issue_codes(out))
        s["fields"]["layout"]["value"]["anchors"][0]["box"][0]=.28196601125
        rc,after=argument(("composition-plan","apply","-"),s,"--plan",request)
        self.assertEqual(0,rc,after)
        self.assertEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])
        after["fields"]["layout"]["value"]["anchors"][0]["box"][0]=.4
        self.assertNotEqual(0,cli("compile","-","--delivery","--require-coordination",data=after)[0])
        request["layers"][0]["bindings"]={}
        rc,out=argument(("composition-plan","apply","-"),s,"--plan",request)
        self.assertNotEqual(0,rc,out)
