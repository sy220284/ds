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

    def test_method_owned_light_requires_one_whole_canonical_value(self):
        rc, after = self.apply(scene())
        self.assertEqual(rc, 0, after)
        canonical = after["fields"]["light"]["value"]
        for name, value, source in (
            ("structured", {"description": "作者光线"}, "method:"+METHOD),
            ("structured canonical", {"description": canonical}, "method:"+METHOD),
            ("trailing", canonical+"；在上部增加光束和第二光源", "method:"+METHOD),
            ("leading", "室内另加一盏灯；"+canonical, "method:"+METHOD),
            ("forged chain", canonical, "author + method:"+METHOD),
            ("removed source", canonical, "author"),
            ("whitespace", canonical, "method:"+METHOD+" "),
        ):
            with self.subTest(name=name):
                invalid = deepcopy(after)
                invalid["fields"]["light"] = field(value, source=source)
                rc, result = cli("compile", "-", "--delivery", "--handoff", data=invalid)
                self.assertNotEqual(rc, 0, result)
                rc, result = cli("frame-review", "-", data=invalid)
                self.assertNotEqual(rc, 0, result)

    def test_explicit_frame_excluded_object_binding_not_ready(self):
        s = scene()
        s["production"] = {"blocking":{"objects":{"leaf":{"kind":"prop",
             "label":"窗前疏密不均的叶幕"}},"actors":{}}}
        s["fields"]["layout"]["value"]["controls"] = {"bindings":{"leaf-screen":"object:leaf"}}
        s["fields"]["framing"] = field({"visible":["object:leaf"]})
        rc, report = self.recommend(s)
        self.assertEqual((rc, report["status"]), (0, "ready"), report)
        rc, after = self.apply(s)
        self.assertEqual(rc, 0, after)
        after["fields"]["framing"] = field({"excluded":["object:leaf"]})
        rc, result = cli("compile", "-", "--delivery", data=after)
        self.assertNotEqual(rc, 0, result)

    def test_explicit_negative_carrier_or_effect_is_not_ready(self):
        for negative in ("不出现窗前疏密不均的叶幕", "不要斑驳投光",
                         "不出现局部亮斑与相连的暗块"):
            with self.subTest(negative=negative):
                s = scene()
                s["fields"]["negative"] = field(negative)
                rc, report = self.recommend(s)
                self.assertEqual(rc, 0, report)
                self.assertNotEqual(report["status"], "ready", report)
                rc, report = self.apply(s)
                self.assertNotEqual(rc, 0, report)
                rc, after = self.apply(scene())
                self.assertEqual(rc, 0, after)
                after["fields"]["negative"] = field(negative)
                rc, report = cli("compile", "-", "--delivery", data=after)
                self.assertNotEqual(rc, 0, report)

    def test_conditional_candidates_are_retained_selectable_anchor_references(self):
        s = scene()
        # An extra well-typed but non-retained occluder is not an admissible choice.
        s["fields"]["layout"]["value"]["anchors"].append({
            "id": "unused-filter", "label": "不保留的窗格", "role": "疏孔遮光体",
            "box": [.4,.2,.1,.1], "keep": False})
        rc, report = cli("recommend", "-", "--method", METHOD, data=s)
        self.assertEqual((rc, report["status"]), (0, "conditional"), report)
        # The method report exposes its adaptive selector parameters.
        parameters = report["parameters"]
        selected = {}
        for key, reference in PARAMS.items():
            options = parameters[key]["binding_options"]
            self.assertEqual([row["value"] for row in options], [reference], options)
            self.assertEqual(options[0]["reference"], reference)
            selected[key] = options[0]["value"]
        rc, report = self.recommend(s, selected)
        self.assertEqual((rc, report["status"]), (0, "ready"), report)
        rc, after = self.apply(s, selected)
        self.assertEqual(rc, 0, after)
