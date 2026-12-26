"""Actual CLI for the existing-carrier filtered patch method."""
from copy import deepcopy
import unittest
from test_adaptive_parameters import cli, fixture
from test_r14_actual_admission import field, argument

METHOD = "ds-light-filtered-patches"
PARAMS = {"source":"anchor:source-light", "filter":"anchor:leaf-screen", "receiver":"anchor:wall-plane"}


def scene():
    s = fixture("03-product.json")
    s["fields"].pop("light")
    s["fields"]["layout"] = field({"anchors":[
        {"id":"source-light", "label":"窗外定向入射光", "role":"定向光源", "box":[.02,.02,.15,.12]},
        {"id":"leaf-screen", "label":"窗前疏密不均的叶幕", "role":"疏孔遮光体", "box":[.2,.12,.2,.3]},
        {"id":"wall-plane", "label":"杯后原有灰墙", "role":"承影面", "box":[.5,.2,.45,.7]}
    ]})
    return s


class FilteredPatches(unittest.TestCase):
    def recommend(self,s,params=PARAMS):
        return argument(("recommend","-","--method",METHOD),s,"--params",params)
    def apply(self,s,params=PARAMS):
        return argument(("method","apply","-",METHOD),s,"--params",params)

    def test_actual_cli_ready_apply_delivery_and_revalidation(self):
        rc,discovery=cli("discover","斑驳投光","--kind","method","--dimension","light")
        self.assertEqual(rc,0,discovery)
        self.assertIn(METHOD,{r["id"] for r in discovery["results"]})
        s=scene()
        rc,advice=self.recommend(s)
        self.assertEqual((rc,advice["status"]),(0,"ready"),advice)
        rc,after=self.apply(s)
        self.assertEqual(rc,0,after)
        rc,out=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(rc,0,out)
        for label in ("窗外定向入射光","窗前疏密不均的叶幕","杯后原有灰墙","大小不一"):
            self.assertIn(label,out["prompt"])
        self.assertNotIn("anchor:leaf-screen",out["prompt"])
        self.assertEqual(after["fields"]["material"],s["fields"]["material"])
        rc,review=cli("frame-review","-",data=after)
        self.assertEqual(rc,0,review)
        checks=[r for r in review["requirements"] if r["id"].startswith("light.filtered_patches")]
        self.assertEqual(len(checks),2,review)
        self.assertTrue(all(r["evidence_required"] for r in checks))
        self.assertFalse(review["pixel_analysis"])
        after["fields"]["layout"]["value"]["anchors"][1]["role"]="背景"
        rc,out=cli("compile","-","--delivery",data=after)
        self.assertNotEqual(rc,0,out)

    def test_no_missing_or_incompatible_carriers_or_author_light_replacement(self):
        for mode in ("missing","wrongrole","hidden","ambiguous","author-light","same"):
            with self.subTest(mode=mode):
                s=scene(); params=deepcopy(PARAMS)
                if mode=="missing": s["fields"].pop("layout")
                elif mode=="wrongrole":s["fields"]["layout"]["value"]["anchors"][1]["role"]="前景"
                elif mode=="hidden":s["fields"]["framing"]=field({"excluded":["anchor:leaf-screen"]})
                elif mode=="ambiguous":
                    s["fields"]["layout"]["value"]["anchors"].append({"id":"duplicate","label":"窗前疏密不均的叶幕","role":"疏孔遮光体","box":[.3,.2,.2,.2]})
                elif mode=="author-light":s["fields"]["light"]=field("作者已有柔光")
                elif mode=="same":params["receiver"]=params["filter"]
                rc,report=self.recommend(s,params)
                self.assertEqual(rc,0,report)
                self.assertNotEqual(report["status"],"ready",report)
                rc,report=self.apply(s,params)
                self.assertNotEqual(rc,0,report)
        rc,report=cli("recommend","-","--method",METHOD,data=scene())
        self.assertEqual((rc,report["status"]),(0,"conditional"),report)
