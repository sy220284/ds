"""R5a numerical acceptance tests use synthetic observations only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame


def scene(text):
    return create_portraits(text,count=1)["options"][0]["scene"]


def receipt(plan, measured):
    items=[]
    for row in plan["requirements"]:
        item={"id":row["id"],"state":"pass","note":"合成测试观察记录"}
        if row["kind"]=="anchor_measurement":
            expected=row["expected"]
            item["measured"]=measured.get(expected["metric"],expected["target"])
        items.append(item)
    return {"plan_id":plan["plan_id"],"items":items}


class MeasurementContractTests(unittest.TestCase):
    def check(self, s, values, *, tolerance=1):
        config={"anchors":{"figure":dict.fromkeys(values,tolerance)}}
        plan=frame_review_plan(s,measurements=config)
        return review_frame(s,receipt(plan,values),measurements=config)

    def test_partial_geometry_outside_physical_domain_fails(self):
        s=scene("女生在海边，人物占高98%，全身，4:5")
        for values in (
            {"width_fraction":.4965,"area_fraction":.52221},
            {"height_fraction":.5,"area_fraction":.6},
            {"width_fraction":.5,"area_fraction":.4,"center_y":.2},
            {"height_fraction":.5,"area_fraction":.4,"center_x":.2},
            {"area_fraction":.4,"center_x":.1,"center_y":.5},
            {"area_fraction":.25,"center_x":.2,"center_y":.2},
            {"width_fraction":.5,"height_fraction":.5,"area_fraction":.251},
            {"center_x":0.0},
        ):
            with self.subTest(values=values):
                result=self.check(s,values)
                self.assertFalse(result["production_ready"])
                self.assertEqual(result["status"],"failed")
                self.assertIn("figure",result["measurement_review"])
                self.assertNotIn("correction_prompt",result)
                self.assertTrue(all("correction" not in r.get("measurement",{}) for r in result["results"]))

    def test_feasible_partial_and_full_geometry_remains_valid(self):
        s=scene("女生在海边，人物占高98%，全身，4:5")
        for values in (
            {"width_fraction":.5,"area_fraction":.5},
            {"height_fraction":.5,"area_fraction":.5},
            {"width_fraction":.4,"area_fraction":.16,"center_y":.2},
            {"area_fraction":.16,"center_x":.2,"center_y":.2},
            {"width_fraction":.4,"height_fraction":.4,"area_fraction":.16,"center_x":.2,"center_y":.2},
            {"center_x":.01},
        ):
            with self.subTest(values=values):
                result=self.check(s,values)
                self.assertEqual(result["status"],"passed")
                self.assertNotIn("measurement_review",result)

    def test_figure_protected_height_blocks_width_only_scale(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        plan=frame_review_plan(s,measurements="figures")
        metrics={r["expected"]["metric"]:r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        result=review_frame(s,receipt(plan,{"width_fraction":metrics["width_fraction"]*.65}),measurements="figures")
        self.assertEqual(result["status"],"failed")
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)
        self.assertTrue(all("correction" not in r.get("measurement",{}) for r in result["results"]))

    def test_equal_proportional_scale_can_correct_both_axes(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        plan=frame_review_plan(s,measurements="figures")
        metrics={r["expected"]["metric"]:r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        result=review_frame(s,receipt(plan,{"width_fraction":metrics["width_fraction"]*.8,
                                            "height_fraction":metrics["height_fraction"]*.8}),measurements="figures")
        self.assertIn("125.0%",result["correction_prompt"])
        self.assertNotIn("measurement_review",result)

    def test_common_scale_can_use_both_tolerances_without_distortion(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        plan=frame_review_plan(s,measurements="figures")
        metrics={r["expected"]["metric"]:r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        result=review_frame(s,receipt(plan,{"width_fraction":metrics["width_fraction"]*.81,
                                            "height_fraction":metrics["height_fraction"]*.8}),measurements="figures")
        self.assertNotIn("measurement_review",result)
        self.assertEqual(result["correction_prompt"].count("按实测的125.0%"),2)
        self.assertIn(f"增大至{metrics['width_fraction']*.81*1.25:.2%}",result["correction_prompt"])
        width=next(r["measurement"] for r in result["results"]
                   if r["kind"]=="anchor_measurement" and r["expected"]["metric"]=="width_fraction")
        self.assertAlmostEqual(width["correction_target"],metrics["width_fraction"]*.81*1.25)
        self.assertAlmostEqual(width["correction_scale"],1.25)
        self.assertAlmostEqual(width["target"],metrics["width_fraction"])
        result=review_frame(s,receipt(plan,{"width_fraction":metrics["width_fraction"]*1.1,
                                            "height_fraction":metrics["height_fraction"]*.8}),measurements="figures")
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)

    def test_custom_full_figure_protected_dimension_cannot_be_stretched(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"height_fraction":.02,"width_fraction":.02}}}
        plan=frame_review_plan(s,measurements=cfg)
        targets={r["expected"]["metric"]:r["expected"]["target"] for r in plan["requirements"] if r["kind"]=="anchor_measurement"}
        values={"width_fraction":targets["width_fraction"]*.65}
        result=review_frame(s,receipt(plan,values),measurements=cfg)
        self.assertEqual(result["status"],"failed")
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)
        self.assertTrue(all("correction" not in r.get("measurement",{}) for r in result["results"]))
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/f"{key}.json" for key in ("scene","config","receipt")]
            paths[0].write_text(json.dumps(s));paths[1].write_text(json.dumps(cfg))
            cmd=[sys.executable,"-m","ds","frame-review",str(paths[0]),"--measure",str(paths[1]),"--json"]
            plan=subprocess.run(cmd,capture_output=True,text=True,check=True)
            paths[2].write_text(json.dumps(receipt(json.loads(plan.stdout),values)))
            response=subprocess.run(cmd+["--observed",str(paths[2])],capture_output=True,text=True)
            self.assertEqual(response.returncode,2,response.stdout)
            output=json.loads(response.stdout)
            self.assertIn("figure",output["measurement_review"])
            self.assertNotIn("correction_prompt",output)

    def test_custom_full_figure_uses_common_scale_and_only_observed_metrics(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"height_fraction":.02,"width_fraction":.02,"center_x":.03}}}
        p=frame_review_plan(s,measurements=cfg)
        targets={r["expected"]["metric"]:r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement"}
        values={"height_fraction":targets["height_fraction"]*.8,"width_fraction":targets["width_fraction"]*.81}
        result=review_frame(s,receipt(p,values),measurements=cfg)
        self.assertNotIn("measurement_review",result)
        self.assertIn("等比调整",result["correction_prompt"])
        self.assertEqual(result["correction_prompt"].count("按实测的125.0%"),2)
        width=next(r["measurement"] for r in result["results"] if r["kind"]=="anchor_measurement" and r["expected"]["metric"]=="width_fraction")
        self.assertAlmostEqual(width["correction_scale"],1.25)
        # The old plan and observation schema do not grow fabricated dimensions.
        cfg={"anchors":{"figure":{"width_fraction":.02}}}
        p=frame_review_plan(s,measurements=cfg)
        result=review_frame(s,receipt(p,{"width_fraction":values["width_fraction"]}),measurements=cfg)
        self.assertIn("等比调整",result["correction_prompt"])
        self.assertIn("复测",result["correction_prompt"])
        self.assertEqual([r["expected"]["metric"] for r in result["results"] if r["kind"]=="anchor_measurement"],["width_fraction"])
        self.assertNotIn("measurement_review",result)

    def test_custom_measured_manual_fail_still_limits_physical_scale(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"height_fraction":.02,"width_fraction":.02}}}
        p=frame_review_plan(s,measurements=cfg)
        targets={r["expected"]["metric"]:r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement"}
        r=receipt(p,{"width_fraction":targets["width_fraction"]*.65})
        next(item for item in r["items"] if item["id"].endswith(":height_fraction"))["state"]="fail"
        result=review_frame(s,r,measurements=cfg)
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)
        height=next(row for row in result["results"] if row["kind"]=="anchor_measurement" and row["expected"]["metric"]=="height_fraction")
        self.assertEqual(height["state"],"fail")
        self.assertTrue(height["measurement"]["within_tolerance"])

    def test_custom_area_scale_cannot_preserve_a_passing_full_figure_dimension(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"area_fraction":.02,"height_fraction":.02}}}
        p=frame_review_plan(s,measurements=cfg)
        area=next(r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement" and r["expected"]["metric"]=="area_fraction")
        result=review_frame(s,receipt(p,{"area_fraction":area*.8}),measurements=cfg)
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)

    def test_custom_area_and_height_share_scale_without_inventing_width(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"area_fraction":.02,"height_fraction":.02}}}
        p=frame_review_plan(s,measurements=cfg)
        targets={r["expected"]["metric"]:r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement"}
        result=review_frame(s,receipt(p,{"area_fraction":targets["area_fraction"]*.64,
                                       "height_fraction":targets["height_fraction"]*.8}),measurements=cfg)
        self.assertNotIn("measurement_review",result)
        rows={r["expected"]["metric"]:r["measurement"] for r in result["results"] if r["kind"]=="anchor_measurement"}
        self.assertEqual(set(rows),{"height_fraction","area_fraction"})
        self.assertIn("长宽按实测的125.0%等比调整",result["correction_prompt"])
        for row in rows.values():
            self.assertAlmostEqual(row["correction_scale"],1.25)
            self.assertAlmostEqual(row["correction_target"],row["target"])

    def test_custom_full_figure_scale_must_respect_protected_center(self):
        s=scene("女生在海边，侧躺，全身，16:9")
        cfg={"anchors":{"figure":{"width_fraction":.02,"height_fraction":.02,"center_x":.2}}}
        p=frame_review_plan(s,measurements=cfg)
        targets={r["expected"]["metric"]:r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement"}
        result=review_frame(s,receipt(p,{"width_fraction":targets["width_fraction"]*.6,
                                       "height_fraction":targets["height_fraction"]*.6,
                                       "center_x":.3}),measurements=cfg)
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)

    def test_custom_nonfigure_or_partial_anchor_does_not_force_equal_scale(self):
        cfg={"anchors":{"figure":{"height_fraction":.02,"width_fraction":.02}}}
        partial=scene("女生在海边，面部特写，4:5")
        prop=json.loads((Path(__file__).resolve().parents[1]/"examples/00-portrait-single.json").read_text())
        prop["fields"]["layout"]={"status":"specified","value":{"anchors":[{"id":"figure","label":"桌上花瓶","role":"道具","box":[.2,.2,.3,.4]}]}}
        for source in (partial,prop):
            p=frame_review_plan(source,measurements=cfg)
            width=next(r["expected"]["target"] for r in p["requirements"] if r["kind"]=="anchor_measurement" and r["expected"]["metric"]=="width_fraction")
            result=review_frame(source,receipt(p,{"width_fraction":width*.65}),measurements=cfg)
            self.assertIn("correction_prompt",result)
            self.assertNotIn("measurement_review",result)
            self.assertNotIn("等比调整",result["correction_prompt"])
            self.assertIn("保持不变",result["correction_prompt"])

    def test_custom_protected_area_and_dimension_conflict_pauses(self):
        s=scene("女生在海边，人物占高98%，全身，4:5")
        policy={"anchors":{"figure":{"width_fraction":0.02,"area_fraction":.3}}}
        p=frame_review_plan(s,measurements=policy)
        # Current box can exist, but setting width to target while preserving
        # area (greater than the target width) cannot fit.
        result=review_frame(s,receipt(p,{"width_fraction":.7,"area_fraction":.6}),measurements=policy)
        self.assertIn("figure",result["measurement_review"])
        self.assertNotIn("correction_prompt",result)

    def test_cli_partial_impossible_measurement_with_normal_tolerance(self):
        s=scene("女生在海边，人物占高98%，全身，4:5")
        cfg={"anchors":{"figure":{"width_fraction":.02,"area_fraction":.02}}}
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/f"{key}.json" for key in ("scene","config","receipt")]
            paths[0].write_text(json.dumps(s));paths[1].write_text(json.dumps(cfg))
            cmd=[sys.executable,"-m","ds","frame-review",str(paths[0]),"--measure",str(paths[1]),"--json"]
            plan=subprocess.run(cmd,capture_output=True,text=True,check=True)
            paths[2].write_text(json.dumps(receipt(json.loads(plan.stdout),{"width_fraction":.4965,"area_fraction":.52221})))
            result=subprocess.run(cmd+["--observed",str(paths[2])],capture_output=True,text=True)
            self.assertEqual(result.returncode,2,result.stdout)
            self.assertFalse(json.loads(result.stdout)["production_ready"])

from importlib.util import find_spec
from ds.series_receipt import review_series, series_review_plan
from test_series_receipt import make_series, observations


@unittest.skipUnless(find_spec("PIL"), "optional Pillow is required")
class OrientedMetadataTests(unittest.TestCase):
    def test_jpeg_display_size_is_used_for_delivery(self):
        from PIL import Image
        series=make_series()
        for s in series["scenes"]:
            s["production"]["delivery"]["format"]="jpeg"
        plan=series_review_plan(series)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries=[]
            for i, (orientation,size) in enumerate(((6,(5,4)),(1,(4,5)))):
                name=f"{i}.jpg"
                file=root/name
                exif=Image.Exif();exif[274]=orientation
                Image.new("RGB",size,(20+i,40,60)).save(file,exif=exif)
                shot=plan["shots"][i]
                entries.append({"shot_id":shot["shot_id"],"path":name,"observations":observations(shot,file.read_bytes())})
            report=review_series(series,{"series_plan_id":plan["series_plan_id"],"shots":entries},artifact_root=root)
            first=report["shots"][0]["artifact"]
            self.assertEqual((first["width_px"],first["height_px"]),(4,5))
            self.assertEqual((first["raw_width_px"],first["raw_height_px"]),(5,4))
            self.assertTrue(report["ready"],report)
            # Orientation 8 with an already portrait-coded raster shows as
            # landscape; metadata must reject it even though raw size matches.
            file=root/"0.jpg";exif=Image.Exif();exif[274]=8
            Image.new("RGB",(4,5)).save(file,exif=exif)
            entries[0]["observations"]=observations(plan["shots"][0],file.read_bytes())
            report=review_series(series,{"series_plan_id":plan["series_plan_id"],"shots":entries},artifact_root=root)
            self.assertFalse(report["ready"])
            self.assertEqual((report["shots"][0]["artifact"]["width_px"],report["shots"][0]["artifact"]["height_px"]),(5,4))
            self.assertIn("SERIES_REVIEW_SIZE_MISMATCH",{issue["code"] for issue in report["shots"][0]["issues"]})
