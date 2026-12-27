"""Regression tests: typed numerics and manual rectangle evidence (no pixel analysis)."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame, FrameReviewError
from ds.optics import validate_camera, camera_report
from test_cli import run_cli
from test_joint_geometry import observations
from test_series_receipt import png

METRICS = ("center_x", "center_y", "width_fraction", "height_fraction")


def source():
    return create_portraits("女生在天台，全身，竖幅9:16")["options"][0]["scene"]


def occlusion(keep=True, attention=False):
    s = source()
    layout = s["fields"]["layout"]["value"]
    layout["anchors"] = [
        {"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.1,.1,.25,.7],"keep":True,"layer":"foreground"},
        {"id":"wall","label":"壁画","role":"建筑结构","box":[.2,.3,.3,.2],"keep":keep,"layer":"background"},
        {"id":"panel","label":"屏风","role":"道具","box":[.4,.2,.2,.4],"keep":True,"layer":"midground"},
    ]
    layout["relations"] = [{"kind":"occludes","a":a,"b":"wall"} for a in ("figure","panel")]
    layout["attention"] = ["figure","wall"] if attention else ["figure"]
    return s


class R12NumericGeometry(unittest.TestCase):
    def cli(self, s, *args):
        r = run_cli(*args, "--json", data=json.dumps(s))
        self.assertNotIn("Traceback", r.stderr+r.stdout)
        return r.returncode, json.loads(r.stdout)

    def test_huge_camera_cli_errors(self):
        for path, value in (
            ("camera.lens_mm",10**400), ("camera.aperture",10**400),
            ("camera.equivalent_focal_mm",10**400), ("camera.focus_distance_m",10**400),
            ("camera.circle_of_confusion_mm",10**400),
            ("camera.sensor",{"width_mm":10**400,"height_mm":24}),
        ):
            s=source()
            s["fields"][path]={"status":"specified","value":value}
            for args in (("validate","-"),("compile","-","--prompt-style","compact")):
                with self.subTest(path=path,args=args):
                    code, report=self.cli(s,*args)
                    self.assertNotEqual(code,0,report)
                    self.assertIn("OPTICS_INVALID_",json.dumps(report))
            self.assertFalse(camera_report(s["fields"])["ok"])

    def test_representable_camera_extremes_keep_exact_inputs_and_safe_optional_reports(self):
        fields = {"camera.lens_mm":{"status":"specified","value":10**260},
                  "camera.focus_distance_m":{"status":"specified","value":10**260},
                  "camera.aperture":{"status":"specified","value":4},
                  "camera.sensor":{"status":"specified","value":{"width_mm":36,"height_mm":24}}}
        self.assertFalse(validate_camera(fields))
        report=camera_report(fields)
        json.dumps(report,allow_nan=False)
        self.assertEqual(report["depth_of_field"]["reason"],"outside_numeric_range")

    def test_finite_sensor_with_unrepresentable_diagonal_preserves_literal(self):
        s=source()
        s["fields"]["camera.sensor"]={"status":"specified","value":{"width_mm":1.7e308,"height_mm":1.7e308}}
        report=camera_report(s["fields"])
        self.assertTrue(report["ok"])
        self.assertIsNone(report["sensor"])
        self.assertIsNone(report["fov_deg"])
        json.dumps(report,allow_nan=False)
        code, compiled=self.cli(s,"compile","-","--prompt-style","compact")
        self.assertEqual(code,0,compiled.get("issues"))
        self.assertIn("1.7e+308",compiled["prompt"])

    def test_subnormal_measured_size_cannot_publish_infinite_repair(self):
        s=source()
        p=frame_review_plan(s,measurements="figures")
        r=review_frame(s,observations(p,{"figure":{"height_fraction":5e-324}}),measurements="figures")
        json.dumps(r,allow_nan=False)
        self.assertFalse(r["production_ready"])
        self.assertIn("measurement_review",r)
        self.assertNotIn("correction_prompt",r)

    def test_huge_held_group_is_structured_error(self):
        s=create_portraits("雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16")["options"][0]["scene"]
        p=frame_review_plan(s,measurements="figures")
        receipt=observations(p,{})
        group=next(i for i in receipt["items"] if i["id"]=="layout.held_group:figure")
        group["group_box"]=[0,0,10**400,1]
        with self.assertRaises(FrameReviewError) as caught:
            review_frame(s,receipt,measurements="figures")
        self.assertEqual(caught.exception.code,"FRAME_REVIEW_INVALID_MEASUREMENT")
        with TemporaryDirectory() as tmp:
            obs=Path(tmp)/"obs.json";obs.write_text(json.dumps(receipt))
            code,report=self.cli(s,"frame-review","-","--measure-figures","--observed",str(obs))
            self.assertEqual(code,2)
            self.assertEqual(report["error"]["code"],"FRAME_REVIEW_INVALID_MEASUREMENT")

    def test_measured_union_cover_required_vs_optional_and_rounded(self):
        config={"anchors":{a:{m:.1 for m in METRICS} for a in ("figure","panel","wall")}}
        # Figure right edge .36; panel left edge .34; union covers wall [.2,.5].
        full={"figure":{"center_x":.235,"width_fraction":.27},
              "panel":{"center_x":.44,"width_fraction":.2}}
        partial={"figure":{"center_x":.235,"width_fraction":.23},
                 "panel":{"center_x":.46,"width_fraction":.2}}
        uncertain={"figure":{"center_x":(.235,.004),"width_fraction":(.25,.004)},
                   "panel":{"center_x":(.47,.004),"width_fraction":(.22,.004)}}
        rounded_full={key:{m:(v,.001) for m,v in row.items()} for key,row in full.items()}
        rounded_partial={key:{m:(v,.001) for m,v in row.items()} for key,row in partial.items()}
        cases=[(True,False,rounded_full,"fail"),(True,False,rounded_partial,"pass"),(True,False,full,"fail"),(False,True,full,"fail"),(False,False,full,"pass"),
               (True,False,partial,"pass"),(True,False,uncertain,"unknown")]
        for keep,attention,measured,expected in cases:
            with self.subTest(keep=keep,attention=attention,expected=expected):
                s=occlusion(keep,attention)
                p=frame_review_plan(s,measurements=config)
                r=review_frame(s,observations(p,measured),measurements=config)
                rels=[row for row in r["results"] if row["kind"]=="spatial_relation"]
                self.assertIn(expected,{row["state"] for row in rels},rels)
                if expected!="pass":
                    self.assertFalse(r["production_ready"])
                else:
                    self.assertTrue(all(row["state"]=="pass" for row in rels),rels)
                    self.assertTrue(r["production_ready"],r["issues"])

    def test_rounding_subset_of_measured_occluders_not_hidden_by_unmeasured_relation(self):
        # There are two authored occluders; only the figure and target wall
        # have complete measured boxes. The panel has no measurement policy.
        config={"anchors":{a:{m:.25 for m in METRICS} for a in ("figure","wall")}}
        for keep, attention, cx, width, expected in (
            (True,False,(.35,.01),(.30,.01),"unknown"),
            (False,True,(.35,.01),(.30,.01),"unknown"),
            (False,False,(.35,.01),(.30,.01),"pass"),
            (True,False,(.35,.001),(.34,.001),"fail"),
            (True,False,(.27,.001),(.23,.001),"pass"),
        ):
            with self.subTest(keep=keep,attention=attention,expected=expected):
                s=occlusion(keep,attention)
                p=frame_review_plan(s,measurements=config)
                receipt=observations(p,{"figure":{"center_x":cx,"width_fraction":width}})
                review=review_frame(s,receipt,measurements=config)
                self.assertEqual(review["production_ready"],expected=="pass")
                row=next(r for r in review["results"] if r["id"]=="layout.relation:occludes:figure:wall")
                self.assertEqual(row["state"],expected)
                if expected=="unknown":
                    self.assertIn("舍入",row["geometry_evidence"])
                    panel=next(r for r in review["results"] if r["id"]=="layout.relation:occludes:panel:wall")
                    self.assertEqual(panel["state"],"pass")
                    self.assertNotIn("geometry_evidence",panel)

        # A partially measured third box also cannot conceal the subset's
        # uncertainty and is never completed from planning geometry.
        s=occlusion()
        config["anchors"]["panel"]={"center_x":.25}
        p=frame_review_plan(s,measurements=config)
        receipt=observations(p,{"figure":{"center_x":(.35,.01),"width_fraction":(.30,.01)},
                                "panel":{"center_x":(.5,.01)}})
        review=review_frame(s,receipt,measurements=config)
        self.assertFalse(review["production_ready"])
        row=next(r for r in review["results"] if r["id"]=="layout.relation:occludes:figure:wall")
        self.assertEqual(row["state"],"unknown")

        # A partial measured occluder alone doesn't authorize guessing its
        # other axes, nor turn a different complete non-cover into uncertainty.
        receipt=observations(p,{"figure":{"center_x":.25,"width_fraction":.23},
                                "panel":{"center_x":(.5,.01)}})
        review=review_frame(s,receipt,measurements=config)
        self.assertTrue(review["production_ready"])

    def test_rounding_subset_cli_strict_blocks_without_unmeasured_box_inference(self):
        s=occlusion()
        config={"anchors":{a:{m:.25 for m in METRICS} for a in ("figure","wall")}}
        p=frame_review_plan(s,measurements=config)
        receipt=observations(p,{"figure":{"center_x":(.35,.01),"width_fraction":(.30,.01)}})
        with TemporaryDirectory() as tmp:
            root=Path(tmp); measure=root/"measure.json"; obs=root/"obs.json"
            measure.write_text(json.dumps(config));obs.write_text(json.dumps(receipt))
            code,review=self.cli(s,"frame-review","-","--measure",str(measure),
                                 "--observed",str(obs),"--strict-production")
            self.assertEqual(code,2,review.get("status"))
            self.assertFalse(review["production_ready"])
            self.assertFalse(review["media_read"])
            row=next(r for r in review["results"] if r["id"]=="layout.relation:occludes:figure:wall")
            self.assertEqual(row["state"],"unknown")

    def test_artifact_bound_cli_rejects_full_union_not_partial(self):
        s=occlusion()
        config={"anchors":{a:{m:.1 for m in METRICS} for a in ("figure","panel","wall")}}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            image=root/"frame.png"; image.write_bytes(png(size=(1080,1920)))
            measure=root/"measure.json"; measure.write_text(json.dumps(config))
            handoff=root/"handoff.json"
            code, receipt=self.cli(s,"compile","-","--delivery","--require-coordination","--handoff","--prompt-style","compact")
            self.assertEqual(code,0,receipt)
            handoff.write_text(json.dumps(receipt))
            flags=("frame-review","-","--handoff",str(handoff),"--artifact-image",str(image),"--measure",str(measure))
            code, plan=self.cli(s,*flags)
            self.assertEqual(code,0,plan)
            obs=root/"obs.json"
            for expected, measured in [(False,{"figure":{"center_x":.235,"width_fraction":.27},
                    "panel":{"center_x":.44,"width_fraction":.2}}),
                    (True,{})]:
                record=observations(plan,measured)
                record["artifact_sha256"]=plan["artifact"]["sha256"]
                obs.write_text(json.dumps(record))
                code, review=self.cli(s,*flags,"--observed",str(obs),"--strict-production")
                self.assertEqual(code,0 if expected else 2,review)
                self.assertEqual(review["artifact_delivery_ready"],expected)
                self.assertEqual(review["production_ready"],expected)
                self.assertFalse(review["pixel_analysis"])

if __name__=="__main__":
    unittest.main()
