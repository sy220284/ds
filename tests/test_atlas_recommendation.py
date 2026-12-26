"""Actual CLI tests: atlas readiness is a complete witness, not applicability."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_adaptive_parameters import cli, fixture
from test_coherent_frame import rooftop, portrait
from test_style_presets import window_case, request_cli
from test_style_preset_expansions import ink_case

NEUTRAL = "ds-camera-look-neutral-baseline"
EYE_THIRDS = "atl-04-cf9e3946d821"
EMPTY = "atl-04-61232d8de576"
GRID = "atl-04-82cdb3b49e65"
MACRO = "atl-01-39129af7e1ef"
LEADS = "atl-04-05aa77ec19ba"


def argument(command, scene, flag, value):
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"input.json"
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return cli(*command,flag,path,data=scene)


def with_method(scene, identity, params=None, atlas=True):
    args=("recommend","-","--method",identity,*(("--atlas",) if atlas else ()))
    return argument(args,scene,"--params",params) if params is not None else cli(*args,data=scene)


class AtlasRecommendationTests(unittest.TestCase):
    def assert_not_admitted(self, report):
        self.assertNotEqual(report["status"],"ready",report)
        self.assertNotEqual(report.get("atlas",{}).get("status"),"ready",report)
        self.assertIsNone(report.get("recommended"))

    def test_legacy_applicability_is_not_atlas_strict_coordination(self):
        s=rooftop()
        before=deepcopy(s)
        rc,old=with_method(s,NEUTRAL,atlas=False)
        self.assertEqual((rc,old["status"]),(0,"ready"),old)
        rc,new=with_method(s,NEUTRAL)
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertIn("HARMONY_PROP_DUTY_REVIEW",{r["code"] for r in new["reasons"]})
        self.assertIn("COORDINATION_REVIEW_REQUIRED",{r["code"] for r in new["reasons"]})
        self.assertEqual(s,before)
        for opts in (("--query",NEUTRAL),):
            rc,listed=cli("recommend","-",*opts,"--atlas",data=s)
            self.assertEqual(rc,0,listed)
            self.assertIsNone(listed["preferred"])
            self.assertEqual(listed["alternatives"],[])
            self.assertNotEqual(listed["results"][0]["status"],"ready")
        witness={"selections":[{"id":NEUTRAL,"params":old["recommended"]["parameters"]}]}
        rc,scheme=argument(("recommend","-","--atlas"),s,"--selections",witness)
        self.assertEqual(rc,0,scheme)
        self.assert_not_admitted(scheme)
        self.assertIn("HARMONY_PROP_DUTY_REVIEW",{r["code"] for r in scheme["reasons"]})

    def test_missing_required_field_stays_honestly_conditional(self):
        s=fixture("02-scene.json")
        s["fields"].pop("style")
        rc,old=with_method(s,"ds-aesthetic-black-white-points",atlas=False)
        self.assertEqual((rc,old["status"]),(0,"ready"))
        rc,new=with_method(s,"ds-aesthetic-black-white-points")
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertTrue(any(r["code"]=="MISSING_REQUIRED" and r["path"]=="style" for r in new["reasons"]),new)

    def test_no_actor_and_hands_only_eye_template_never_promoted(self):
        for s in (fixture("02-scene.json"),fixture("03-product.json"),portrait()):
            with self.subTest(profile=s["profile"]):
                if s["profile"]=="portrait":
                    s["fields"]["framing"]={"status":"specified","value":{"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}}}
                s["fields"].pop("composition",None)
                if s["profile"] != "portrait":
                    # The actual registered method places an eye, so even the
                    # canonical (non-Atlas) parameter path now denies actorless use.
                    for atlas in (False,True):
                        for params in ({"minor_clue":"原场景边缘"},{}):
                            rc,report=with_method(s,EYE_THIRDS,params,atlas=atlas)
                            self.assertEqual((rc,report["status"]),(0,"disabled"),report)
                            self.assertIsNone(report["recommended"])
                            self.assertIn("method_actor_count",{x["code"] for x in report["reasons"]})
                    continue
                rc,old=with_method(s,EYE_THIRDS,{"minor_clue":"原场景边缘"},atlas=False)
                self.assertEqual((rc,old["status"]),(0,"ready"),old)
                rc,new=with_method(s,EYE_THIRDS,{"minor_clue":"原场景边缘"})
                self.assertEqual(rc,0,new)
                self.assert_not_admitted(new)
                self.assertIn("ATLAS_VISIBLE_EYES_REQUIRED",{r["code"] for r in new["reasons"]})
                rc,pending=with_method(s,EYE_THIRDS,atlas=False)
                self.assertEqual((rc,pending["status"]),(0,"conditional"),pending)
                rc,new=with_method(s,EYE_THIRDS)
                self.assertEqual((rc,new["status"]),(0,"disabled"),new)
                self.assertIsNone(new["recommended"])

    def test_angle_templates_require_visible_face_and_unambiguous_owner(self):
        front="atl-03-e12a8d997102"
        side="atl-03-608b10a61e06"
        for identity in (front,side):
            hands=fixture("00-portrait-single.json")
            hands["fields"].pop("camera.angle")
            hands["fields"]["framing"]={"status":"specified","value":{"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}}}
            rc,old=with_method(hands,identity,atlas=False)
            self.assertEqual((rc,old["status"]),(0,"ready"),old)
            rc,new=with_method(hands,identity)
            self.assertEqual((rc,new["status"]),(0,"disabled"),new)
            self.assertIn("ATLAS_VISIBLE_PARTS_REQUIRED",{r["code"] for r in new["reasons"]})
            self.assertIsNone(new["recommended"])
            rc,listed=cli("recommend","-","--query",identity,"--atlas",data=hands)
            self.assertEqual(rc,0,listed)
            self.assertIsNone(listed["preferred"])
            self.assertEqual(listed["disabled"][0]["id"],identity)
            actorless=fixture("02-scene.json")
            actorless["fields"].pop("camera.angle")
            rc,r=with_method(actorless,identity)
            self.assertEqual((rc,r["status"]),(0,"disabled"),r)
            multi=fixture("01-portrait.json")
            multi["fields"].pop("camera.angle")
            rc,r=with_method(multi,identity)
            self.assertEqual((rc,r["status"]),(0,"conditional"),r)
            self.assertIn("ATLAS_VISIBLE_PART_OWNER_REQUIRED",{i["code"] for i in r["reasons"]})
            self.assertIsNone(r["recommended"])
            for parts in (None,["face"]):
                positive=fixture("00-portrait-single.json")
                positive["fields"].pop("camera.angle")
                positive["fields"]["subjects.a.gaze"]={"status":"specified","value":{"target":"camera:lens"}}
                if parts:
                    positive["fields"]["framing"]={"status":"specified","value":{"subject_visibility":{"a":{"mode":"partial","parts":parts}}}}
                rc,r=with_method(positive,identity)
                self.assertEqual((rc,r["status"]),(0,"ready"),r)
                rc,after=argument(("method","compose","-"),positive,"--selections",r["atlas"]["selection"])
                self.assertEqual(rc,0,after)
                rc,gated=cli("compile","-","--delivery","--require-coordination",data=after)
                self.assertEqual(rc,0,gated)

    def test_angle_explicit_back_and_related_face_templates_never_add_missing_parts(self):
        from ds.methods import _get
        cases={
            "atl-03-0ed64c1f4d1f":"camera.angle",
            "atl-03-2797b6b61a18":"camera.angle",
            "atl-03-8690c920810d":"camera.angle",
            "atl-11-2efd18f84e4f":"composition",
        }
        for identity,path in cases.items():
            hands=fixture("00-portrait-single.json")
            hands["fields"].pop(path)
            hands["fields"]["framing"]={"status":"specified","value":{"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}}}
            params={k:v["default"] for k,v in _get(identity)["params"].items()}
            rc,old=with_method(hands,identity,params,atlas=False)
            self.assertEqual((rc,old["status"]),(0,"ready"),old)
            rc,new=with_method(hands,identity,params)
            self.assertEqual((rc,new["status"]),(0,"disabled"),new)
            self.assertIn("ATLAS_VISIBLE_PARTS_REQUIRED",{r["code"] for r in new["reasons"]})
        for identity in ("atl-03-e12a8d997102","atl-03-608b10a61e06"):
            s=fixture("00-portrait-single.json")
            s["goal"]="单人背影，人不露脸"
            s["fields"].pop("camera.angle")
            rc,r=with_method(s,identity)
            self.assertEqual(rc,0,r)
            self.assert_not_admitted(r)
            self.assertIn("ATLAS_VISIBLE_PARTS_REQUIRED",{i["code"] for i in r["reasons"]})

    def test_mirror_requires_actual_visible_reflected_owner_and_surface(self):
        identity="atl-03-67d11c1aeedb"
        original=fixture("00-portrait-single.json")
        original["fields"].pop("camera.angle")
        rc,old=with_method(original,identity,atlas=False)
        self.assertEqual((rc,old["status"]),(0,"ready"))
        rc,r=with_method(original,identity)
        self.assertEqual((rc,r["status"]),(0,"conditional"),r)
        self.assertIn("ATLAS_MIRROR_BINDING_REQUIRED",{i["code"] for i in r["reasons"]})
        self.assertIsNone(r["recommended"])
        hands=deepcopy(original)
        hands["fields"]["framing"]={"status":"specified","value":{"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}}}
        rc,r=with_method(hands,identity)
        self.assertEqual((rc,r["status"]),(0,"disabled"),r)
        self.assertIn("ATLAS_VISIBLE_PARTS_REQUIRED",{i["code"] for i in r["reasons"]})
        # Author supplied a mirror object + mirror box + selected, exact
        # reflected face bound to the very same actor with a separate back box.
        s=deepcopy(original)
        s["goal"]="人物背影，原有墙镜中保留倒影正脸及双眼"
        s["fields"]["scene"]={"status":"specified","value":"窗边原有墙镜与书桌，墙镜中可见人物倒影"}
        s["fields"]["framing"]={"status":"specified","value":{"description":"背影与镜中倒影","subject_visibility":{"a":{"mode":"partial","parts":["hair","torso","shoulders","clothing"]}}}}
        s["production"]={"blocking":{"objects":{"mirror":{"kind":"prop","label":"墙镜"}},"actors":{}}}
        s["fields"]["layout"]={"status":"specified","value":{"anchors":[
            {"id":"back","label":"人物肩背","role":"前景","box":[.04,.2,.35,.65],"subject":"a"},
            {"id":"mirror","label":"墙镜","role":"镜面","box":[.43,.08,.5,.8]},
            {"id":"reflection","label":"倒影正脸及双眼","role":"镜中正脸及双眼","box":[.56,.22,.2,.3]}],
            "controls":{"bindings":{"mirror":"object:mirror","reflection":"reflection:subject:a"}}}}
        rc,r=with_method(s,identity)
        self.assertEqual((rc,r["status"]),(0,"ready"),r)
        rc,after=argument(("method","compose","-"),s,"--selections",r["atlas"]["selection"])
        self.assertEqual(rc,0,after)
        rc,gated=cli("compile","-","--delivery","--require-coordination",data=after)
        self.assertEqual(rc,0,gated)
        self.assertIn("倒影正脸及双眼",gated["prompt"])
        self.assertIn("肩背",gated["prompt"])
        no_face=deepcopy(s)
        no_face["fields"]["layout"]["value"]["anchors"][2].update(label="人物倒影",role="倒影")
        rc,r=with_method(no_face,identity)
        self.assertEqual((rc,r["status"]),(0,"conditional"),r)
        self.assertIn("ATLAS_MIRROR_BINDING_REQUIRED",{i["code"] for i in r["reasons"]})

    def test_product_sky_and_symmetry_require_actual_structure(self):
        s=fixture("03-product.json")
        s["fields"].pop("composition")
        for identity in (EMPTY,GRID):
            with self.subTest(identity=identity):
                rc,old=with_method(s,identity,atlas=False)
                self.assertEqual((rc,old["status"]),(0,"ready"),old)
                rc,new=with_method(s,identity)
                self.assertEqual(rc,0,new)
                self.assert_not_admitted(new)
                self.assertIn("ATLAS_STRUCTURE_EVIDENCE_REQUIRED",{r["code"] for r in new["reasons"]})

    def test_default_diagonal_does_not_invent_edge_or_motion(self):
        identity="atl-04-7d2bebc94d76"
        for s in (fixture("02-scene.json"),fixture("03-product.json"),fixture("00-portrait-single.json")):
            s["fields"].pop("composition",None)
            rc,old=with_method(s,identity,atlas=False)
            self.assertEqual((rc,old["status"]),(0,"ready"),old)
            self.assertEqual(old["recommended"]["parameters"]["figure_relation"],"沿斜向前进")
            rc,new=with_method(s,identity)
            self.assertEqual(rc,0,new)
            self.assert_not_admitted(new)
            self.assertIn("ATLAS_ACTION_RELATION_REQUIRED",{r["code"] for r in new["reasons"]})
            self.assertIn("ATLAS_VISIBLE_BINDING_REQUIRED",{r["code"] for r in new["reasons"]})
            rc,listed=cli("recommend","-","--atlas","--query",identity,data=s)
            self.assertEqual(rc,0,listed)
            self.assertIsNone(listed["preferred"])

    def test_multi_eye_template_requires_attributed_owner(self):
        s=fixture("01-portrait.json")
        s["fields"].pop("composition")
        rc,new=with_method(s,EYE_THIRDS,{"minor_clue":"原场景边缘"})
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertIn("ATLAS_EYE_OWNER_REQUIRED",{r["code"] for r in new["reasons"]})

    def test_nonphoto_macro_is_not_visual_medium_only(self):
        s,_=ink_case()
        rc,old=with_method(s,MACRO,atlas=False)
        self.assertEqual((rc,old["status"]),(0,"ready"),old)
        rc,new=with_method(s,MACRO)
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertIn("ATLAS_PHOTOGRAPHY_REQUIRED",{r["code"] for r in new["reasons"]})

    def test_photo_of_art_does_not_become_nonphoto_optical_conflict(self):
        s=fixture("02-scene.json")
        s["goal"]="拍摄场景，其中有一幅油画"
        s["fields"]["style"]={"status":"specified","value":{"scope":"whole_frame","render_medium":"photography"}}
        rc,r=with_method(s,MACRO)
        self.assertEqual(rc,0,r)
        self.assertNotIn("ATLAS_PHOTOGRAPHY_REQUIRED",{i["code"] for i in r["reasons"]})

    def test_unlocked_author_fields_and_unknown_are_not_silently_replaced(self):
        s=fixture("03-product.json")
        rc,new=with_method(s,GRID)
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertIn("ATLAS_AUTHOR_FIELD_REVIEW",{r["code"] for r in new["reasons"]})
        s["fields"]["composition"]={"status":"unknown","value":None}
        rc,new=with_method(s,GRID)
        self.assertEqual(rc,0,new)
        self.assert_not_admitted(new)
        self.assertIn("ATLAS_AUTHOR_FIELD_REVIEW",{r["code"] for r in new["reasons"]})

    def test_only_exact_owned_and_unlocked_policy_default_can_be_re_evaluated(self):
        from ds.composition_policy import SOURCE, _DEFAULT_VALUES
        identity="atl-06-1ad1ee76b0d0"
        default={"status":"specified","source":SOURCE,"value":_DEFAULT_VALUES["palette"]}
        for entry,expected in (
            (default,"ready"),
            ({**default,"source":"author:selection"},"conditional"),
            ({**default,"value":"作者自选柔蓝和灰绿"},"conditional"),
            ({**default,"locked":True},"disabled"),
        ):
            s=fixture("00-portrait-single.json")
            s["fields"]["palette"]=deepcopy(entry)
            before=deepcopy(s)
            rc,r=with_method(s,identity)
            self.assertEqual((rc,r["status"]),(0,expected),r)
            self.assertEqual(s,before)
            if expected=="ready":
                self.assertEqual(r["atlas"]["preview"]["replaced_owned_defaults"],
                                 [{"path":"palette","source":SOURCE,"reason":"exact_unlocked_atlas_default_re_evaluated"}])
                self.assertTrue(r["atlas"]["validation"]["coordination"])
            else:
                self.assertIsNone(r["recommended"])

    def test_scene_and_product_explicit_anchor_leads_can_replay_strictly(self):
        for fixture_name, line, destination in (
            ("02-scene.json","石通道边线","玻璃窗"),
            ("03-product.json","拍摄台边线","杯身与杯把"),
        ):
            s=fixture(fixture_name)
            s["fields"].pop("composition")
            s["fields"]["layout"]={"status":"specified","value":{"anchors":[
                {"id":"edge","label":line,"role":"引导线","layer":"foreground","box":[.05,.6,.45,.2]},
                {"id":"target","label":destination,"role":"主体","layer":"midground","box":[.55,.3,.25,.35]}],
                "attention":["target"]}}
            rc,r=with_method(s,LEADS,{"line_feature":line,"destination":destination})
            self.assertEqual((rc,r["status"]),(0,"ready"),r)
            self.assertEqual(r["atlas"]["actual_image"],"not_inspected")
            selection={"selections":[{"id":LEADS,"params":r["recommended"]["parameters"]}]}
            rc,after=argument(("method","compose","-"),s,"--selections",selection)
            self.assertEqual(rc,0,after)
            rc,gated=cli("compile","-","--delivery","--require-coordination",data=after)
            self.assertEqual(rc,0,gated)
            self.assertEqual(gated["coordination_status"],"ready")

    def test_nonphoto_style_preset_remains_ready_and_strict(self):
        s,request=ink_case()
        rc,old=request_cli(s,"limited-ink-poster",request,alias=True)
        self.assertEqual((rc,old["status"]),(0,"ready"),old)
        rc,r=argument(("recommend","-","--preset","limited-ink-poster","--atlas"),s,"--bindings",request)
        self.assertEqual((rc,r["status"]),(0,"ready"),r)
        self.assertEqual(r["recommended"]["selection"],old["recommended"]["selection"])

    def test_legacy_preset_false_admission_is_fixed_for_all_entries(self):
        s,request=window_case()
        s["production"]={"blocking":{"objects":{"book":{"kind":"prop","label":"书"},"cup":{"kind":"prop","label":"杯子"}},
                                       "actors":{"a":{"hands":{"right":"object:book","left":"object:cup"}}}}}
        for mode in (("recommend","-","--preset","window-intimate"),
                     ("style-preset","recommend","-","--preset","window-intimate")):
            rc,r=argument(mode,s,"--bindings",request)
            self.assertEqual(rc,0,r)
            self.assert_not_admitted(r)
            self.assertIn("HARMONY_PROP_DUTY_REVIEW",{i["code"] for i in r["reasons"]})

    def test_bare_atlas_supports_complex_and_actorless_roles(self):
        for s in (fixture("02-scene.json"),fixture("03-product.json"),fixture("01-portrait.json"),ink_case()[0]):
            rc,r=cli("recommend","-","--atlas","--limit","2",data=s)
            self.assertEqual(rc,0,r)
            self.assertIn("atlas",r)
            self.assertLessEqual(len(r["results"]),2)
            self.assertFalse(r["applied"])
            self.assertEqual(r["actual_image"],"not_inspected")
            self.assertTrue(all(item["status"]!="ready" for item in r["disabled"]))
            if r["preferred"]:
                self.assertEqual(r["preferred"]["status"],"ready")


if __name__ == "__main__":
    unittest.main()
