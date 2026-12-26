"""The staged evidence/geometry/director/recommendation paths share real facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_adaptive_parameters import cli
from test_atlas_recommendation import with_method
from test_visual_method_witness import LEADS, FRAME, EMPTY_SHOT, LOW_LIGHT, BUTTERFLY, EYE_THIRDS


class CrossStageR4Tests(unittest.TestCase):
    def call(self,*args,data=None,ok=True):
        rc,result=cli(*args,data=data)
        self.assertEqual(rc==0,ok,(rc,result))
        return result

    def create(self,text):
        r=self.call("create",text,"--count","1")
        s=r["options"][0]["scene"]
        if r["delivery_status"]=="needs_confirmation":
            s=self.call("confirm-intent","-","--accept-prose",data=s)
        return r,s

    def test_shared_director_carrier_is_a_real_hint_not_an_invented_geometry_binding(self):
        _,s=self.create("旧公寓窗边，女生，手里拿着一本书，半身，4:5")
        self.assertEqual(s["fields"]["subjects.a.hand_gesture"]["value"],"手里拿着一本书")
        rc, report=with_method(s,FRAME)
        self.assertEqual(rc,0,report)
        self.assertEqual(report["status"],"conditional",report)
        row=report["parameters"]["frame_element"]
        candidates=row.get("scene_carrier_candidates",[])
        self.assertTrue(candidates,report)
        self.assertTrue(any(r["cue"]=="窗边" and r["state"]=="conditional" and r["source"]=="fields.scene.value" for r in candidates))
        self.assertFalse(any("reference" in r for r in candidates))
        _,bird=self.create("女生在朱红色鸟居长廊中漫步，竖幅4:5")
        rc,r=with_method(bird,LEADS)
        self.assertEqual(rc,0,r)
        self.assertEqual(r["status"],"conditional",r)
        self.assertTrue(any(h["cue"]=="长廊" and h["state"]=="conditional"
                            for h in r["parameters"]["line_feature"].get("scene_carrier_candidates",[])),r)
        for text in ("女生，场景：海边，不出现楼梯", "女生，场景：海边写有“楼梯”的牌子"):
            with self.subTest(text=text):
                _,s=self.create(text)
                rc,r=with_method(s,LEADS)
                self.assertEqual(rc,0,r)
                self.assertFalse(any(h["cue"]=="楼梯" for h in r["parameters"]["line_feature"].get("scene_carrier_candidates",[])))

    def test_summary_reports_static_budget_and_typed_scene_hints(self):
        _,s=self.create("旧公寓窗边，女生，手里拿着一本书，半身，4:5")
        r=self.call("recommend","-","--atlas","--query",FRAME,"--summary",data=s)
        hints=r["results"][0].get("scene_carrier_candidates",{})
        self.assertTrue(hints.get("frame_element"),r)
        search=r.get("search",{})
        self.assertEqual(search.get("static_evaluated"),r["total_matches"])
        self.assertIn("evaluated",search)
        self.assertIn("static_disabled",search)
        direct=self.call("recommend","-","--atlas","--method",FRAME,"--summary",data=s)
        self.assertTrue(direct["results"][0].get("scene_carrier_candidates",{}).get("frame_element"),direct)

    def test_landmark_first_read_cannot_be_replaced_by_unrelated_lead_destination(self):
        _,s=self.create("女生在海边灯塔旁的观景台，横幅16:9，远景，第一眼看灯塔")
        layout=s["fields"]["layout"]["value"]
        self.assertEqual(layout["attention"][0],"landmark")
        layout=deepcopy(layout)
        layout["anchors"].append({"id":"edge","label":"柱下地面边线","role":"引导线","box":[0.03,0.65,0.1,0.3],"keep":True})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            changes=p/"layout.json"
            changes.write_text(json.dumps({"layout":layout},ensure_ascii=False))
            # Author explicitly supplies the structural geometry, not scene
            # prose converted into a fabricated box.
            source=self.call("revise","-","--changes",changes,data=s)
            self.assertEqual(source["fields"]["layout"]["value"]["attention"][0],"landmark")
            rc,bad=with_method(source,LEADS,{"line_feature":"anchor:edge","destination":"subject:a"})
            self.assertEqual(rc,0,bad)
            self.assertNotEqual(bad["status"],"ready",bad)
            self.assertIn("ATLAS_PRIORITY_TARGET_REVIEW",{r["code"] for r in bad["reasons"]})
            from ds.methods import render_method
            conflicting=deepcopy(source)
            conflicting["fields"]["composition"]={"status":"specified","source":"method:"+LEADS,
                "value":render_method(LEADS,{"line_feature":"柱下地面边线","destination":"人物全身"})["instruction"]}
            result=self.call("compile","-","--delivery","--require-coordination",data=conflicting,ok=False)
            self.assertTrue(any(i["code"]=="ATLAS_PRIORITY_TARGET_REVIEW" for i in result["issues"]),result)
            rc,good=with_method(source,LEADS,{"line_feature":"anchor:edge","destination":"anchor:landmark"})
            self.assertEqual((rc,good["status"]),(0,"ready"),good)
            scene_file=p/"scene.json"; report_file=p/"report.json"; handoff_file=p/"handoff.json"
            scene_file.write_text(json.dumps(source,ensure_ascii=False));report_file.write_text(json.dumps(good,ensure_ascii=False))
            chosen=self.call("choose",report_file,"--id",LEADS,"--scene",scene_file)
            self.assertEqual(chosen["fields"]["layout"],source["fields"]["layout"])
            handoff=self.call("compile","-","--delivery","--require-coordination","--prompt-style","compact","--handoff",data=chosen)
            self.assertIn("观画顺序：灯塔",handoff["prompt"])
            self.assertIn("第一眼看灯塔",handoff["prompt"])
            self.assertNotIn("anchor:landmark",handoff["prompt"])
            handoff_file.write_text(json.dumps(handoff,ensure_ascii=False))
            review=self.call("frame-review","-","--handoff",handoff_file,data=chosen)
            self.assertIn("requirements",review)
            self.assertFalse(handoff.get("backend_called",False))

    def test_context_sources_and_invalid_geometry_still_block_admission(self):
        _,s=self.create("女生在朱红色鸟居长廊中漫步，斜射阳光穿过立柱，竖幅4:5")
        for identity in (LOW_LIGHT,BUTTERFLY):
            with self.subTest(identity=identity):
                rc,r=with_method(s,identity)
                self.assertEqual(rc,0,r)
                self.assertNotEqual(r["status"],"ready",r)
        _,s=self.create("女生在海边灯塔旁，横幅16:9，远景")
        rc,r=with_method(s,EMPTY_SHOT,{"place":"海边","trace":"已有灯塔"})
        self.assertEqual(rc,0,r);self.assertNotEqual(r["status"],"ready",r)
        r=self.call("create","老公寓窗边，女生侧脸，望向窗外，面部特写，竖幅4:5",
                    "--direction","hard-light-low-key","--count","5")
        s=next(row["scene"] for row in r["options"]
               if row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][0]>1/3-.01)
        if r["delivery_status"]=="needs_confirmation":
            s=self.call("confirm-intent","-","--accept-prose",data=s)
        box=s["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertGreater(box[0],1/3-.01)
        rc,bad=with_method(s,EYE_THIRDS,{"subject_line":"左侧纵向三分线","minor_clue":"窗框"})
        self.assertEqual(rc,0,bad);self.assertNotEqual(bad["status"],"ready",bad)
        rc,bad=with_method(s,LEADS,{"line_feature":"anchor:figure","destination":"subject:a"})
        self.assertEqual(rc,0,bad);self.assertNotEqual(bad["status"],"ready",bad)

if __name__=="__main__":unittest.main()
