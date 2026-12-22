"""Six separately specified frames, followed by an offline layout plan."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from ds.compiler import compile_scene
from ds.contact_sheet import ContactSheetError, build_light_study, plan_contact_sheet
from test_compiler import add_subject, field, make_scene

# Sheet order is a public binding, not the order of keys supplied by a caller.
SHOT_IDS = ["front-soft", "loop", "rembrandt", "split", "butterfly", "rim"]


def portrait():
    spec = make_scene("portrait")
    add_subject(spec, "a")
    spec["goal"] = "合成成年人，固定正面姿态和构图，观察面部影调。"
    spec["fields"]["scene"] = field("合成灰色室内，中性无反光背景")
    spec["fields"]["framing"] = field(
        {"shot": "肩上近景", "visible": ["nose", "eye", "cheeks"]}, locked=True
    )
    spec["fields"]["aspect_ratio"] = field("4:5", locked=True)
    spec["fields"]["subjects.a.appearance"]["locked"] = True
    spec["refs"] = [
        {"id": "synthetic-face", "role": "identity", "subject": "a"},
        {"id": "synthetic-crop", "role": "composition"},
    ]
    spec["production"] = {
        "capture": {"iso": 100}, "delivery": {
            "count": 1, "independent": True, "width_px": 800, "height_px": 1000,
            "format": "png", "text": {"mode": "none"},
        }
    }
    return spec


def sources():
    return {
        shot: {
            "id": f"fictional-file-{i}", "width_px": 1600, "height_px": 2000,
            "frame_count": 1, "independent": True,
        }
        for i, shot in enumerate(SHOT_IDS, start=1)
    }


class LightStudyTests(unittest.TestCase):
    def test_compiles_six_independent_frames_without_rewriting_shared_spec(self):
        spec = portrait()
        original = deepcopy(spec)
        study = build_light_study(spec)
        self.assertEqual(spec, original)
        self.assertEqual(study, build_light_study(spec))
        self.assertEqual(study, json.loads(json.dumps(study, ensure_ascii=False, allow_nan=False)))
        self.assertEqual(study["source_aspect_ratio"], "4:5")
        self.assertEqual(study["variation_field"], "fields.light")
        self.assertEqual(study["assessment"]["generator_compliance"], "not_tested")
        self.assertEqual(study["assessment"]["actual_image_quality"], "not_inspected")
        self.assertEqual(study["budget"]["planned_images"], 6)
        self.assertEqual(study["budget"]["actual_generated_images"], 0)
        self.assertEqual(study["budget"]["actual_model_calls"], 0)
        self.assertEqual([shot["shot_id"] for shot in study["shots"]], SHOT_IDS)

        prompts = set()
        light_positions = set()
        for shot in study["shots"]:
            with self.subTest(shot_id=shot["shot_id"]):
                authored = shot["scene"]
                rebuilt = compile_scene(authored, delivery=True)
                self.assertTrue(rebuilt["ok"], rebuilt["issues"])
                self.assertEqual(shot["prompt"], rebuilt["prompt"])
                self.assertIn("不拼图、不做多格排版", shot["prompt"])
                self.assertNotIn("两列三行", shot["prompt"])
                self.assertEqual(shot["manifest"]["delivery"], spec["production"]["delivery"])
                rig = authored["fields"]["light"]["value"]
                key = rig["lights"][0]
                self.assertEqual(key["target"], {"kind": "subject", "id": "a"})
                self.assertTrue(rig["checks"])
                light_positions.add((key["azimuth_deg"], key["elevation_deg"]))
                prompts.add(shot["prompt"])

                comparable = deepcopy(authored)
                comparable["fields"]["light"] = deepcopy(original["fields"]["light"])
                self.assertEqual(comparable, original)

        self.assertEqual(len(light_positions), 6)
        self.assertEqual(len(prompts), 6)
        study["shots"][0]["scene"]["fields"]["framing"]["value"]["visible"].clear()
        self.assertEqual(spec, original)
        self.assertEqual(study["shots"][1]["scene"]["fields"]["framing"], original["fields"]["framing"])

    def test_missing_delivery_is_added_per_shot_and_legacy_single_subject_works(self):
        spec = portrait()
        spec["fields"] = {
            path.replace("subjects.a.", "character."): entry
            for path, entry in spec["fields"].items()
        }
        spec.pop("refs")
        spec["production"].pop("delivery")
        original = deepcopy(spec)
        study = build_light_study(spec)
        for shot in study["shots"]:
            self.assertEqual(shot["scene"]["fields"]["light"]["value"]["lights"][0]["target"]["id"], "main")
            self.assertEqual(shot["manifest"]["delivery"], {"count": 1, "independent": True})
            self.assertEqual(shot["scene"]["production"]["capture"], {"iso": 100})
        self.assertEqual(spec, original)

    def test_rejects_hard_light_locks_in_fields_and_coherence(self):
        for location in ("locked", "coherence"):
            with self.subTest(location=location):
                spec = portrait()
                light = spec["fields"]["light"]
                if location == "locked":
                    light["locked"] = True
                else:
                    spec["coherence"] = {"fixed": {"light": deepcopy(light["value"])}}
                with self.assertRaises(ContactSheetError) as raised:
                    build_light_study(spec)
                self.assertEqual(raised.exception.code, "LIGHT_STUDY_LOCKED_LIGHT")

    def test_rejects_existing_light_reference_or_light_scope(self):
        for binding in (False, True):
            with self.subTest(binding=binding):
                spec = portrait()
                if binding:
                    spec["refs"].append({"id": "conflicting-light", "role": "other"})
                    spec["production"]["reference_bindings"] = [
                        {"ref_id": "conflicting-light", "parts": ["lighting"]}
                    ]
                else:
                    spec["refs"].append({"id": "conflicting-light", "role": "light"})
                with self.assertRaises(ContactSheetError) as raised:
                    build_light_study(spec)
                self.assertEqual(raised.exception.code, "LIGHT_STUDY_LIGHT_REFERENCE")

    def test_rejects_multisubject_or_non_independent_base_contract(self):
        spec = portrait()
        add_subject(spec, "b")
        spec["fields"]["interaction"] = field("两人并肩，肩膀留出少许空隙")
        with self.assertRaises(ContactSheetError) as raised:
            build_light_study(spec)
        self.assertEqual(raised.exception.code, "LIGHT_STUDY_SUBJECTS")

        for count, independent in ((6, True), (1, False)):
            with self.subTest(count=count, independent=independent):
                spec = portrait()
                spec["production"]["delivery"].update(count=count, independent=independent)
                with self.assertRaises(ContactSheetError) as raised:
                    build_light_study(spec)
                self.assertEqual(raised.exception.code, "LIGHT_STUDY_DELIVERY")

    def test_reports_strict_scene_errors_without_inventing_framing(self):
        spec = portrait()
        spec["fields"].pop("framing")
        with self.assertRaises(ContactSheetError) as raised:
            build_light_study(spec)
        self.assertEqual(raised.exception.code, "LIGHT_STUDY_SCENE")
        self.assertTrue(any(issue["path"] == "framing" for issue in raised.exception.details["issues"]))


class ContactSheetTests(unittest.TestCase):
    def test_positions_by_shot_id_without_crop_stretch_or_upscale(self):
        images = sources()
        images["butterfly"].update(width_px=800, height_px=1000)
        plan = plan_contact_sheet(images, aspect_ratio="4:5")
        reordered = dict(reversed(list(images.items())))
        self.assertEqual(plan, plan_contact_sheet(reordered, aspect_ratio="8:10"))
        self.assertEqual(plan["kind"], "ds-contact-sheet-plan")
        self.assertEqual(plan["scope"], "provided_metadata_only")
        self.assertEqual(plan["status"], "planned")
        self.assertIn("image_pixels", plan["unverified"])
        self.assertNotIn("prompt", plan)
        self.assertEqual(plan["layout"]["columns"], 2)
        self.assertEqual(plan["layout"]["rows"], 3)
        self.assertEqual(plan["layout"]["width_px"], 1680)
        self.assertEqual(plan["layout"]["height_px"], 3096)
        expected_positions = [
            (1, 1, [32, 32, 800, 1000]), (1, 2, [848, 32, 800, 1000]),
            (2, 1, [32, 1048, 800, 1000]), (2, 2, [848, 1048, 800, 1000]),
            (3, 1, [32, 2064, 800, 1000]), (3, 2, [848, 2064, 800, 1000]),
        ]
        actual_positions = [(p["row"], p["column"], p["box_px"]) for p in plan["slots"]]
        self.assertEqual(actual_positions, expected_positions)
        self.assertEqual([p["shot_id"] for p in plan["slots"]], SHOT_IDS)
        for slot in plan["slots"]:
            self.assertEqual(slot["source"], images[slot["shot_id"]])
        plan["slots"][0]["source"]["id"] = "test-mutation"
        self.assertEqual(images["front-soft"]["id"], "fictional-file-1")

    def test_zero_spacing_flows_six_square_tiles_edge_to_edge(self):
        images = sources()
        for item in images.values():
            item.update(width_px=10, height_px=10)
        sheet = plan_contact_sheet(images, aspect_ratio="1:1", margin_px=0, gap_px=0)
        layout = sheet["layout"]
        self.assertEqual((layout["width_px"], layout["height_px"]), (20, 30))
        self.assertEqual((layout["margin_px"], layout["gap_px"]), (0, 0))
        self.assertEqual([slot["box_px"] for slot in sheet["slots"]], [
            [0, 0, 10, 10], [10, 0, 10, 10], [0, 10, 10, 10],
            [10, 10, 10, 10], [0, 20, 10, 10], [10, 20, 10, 10],
        ])

    def test_spacing_requires_bounded_unsigned_exact_integers(self):
        for field in ("margin_px", "gap_px"):
            for invalid in (-1, True, 1.0, "0", 4097):
                with self.subTest(field=field, invalid=invalid):
                    with self.assertRaises(ContactSheetError) as raised:
                        plan_contact_sheet(sources(), aspect_ratio="4:5", **{field: invalid})
                    self.assertEqual(raised.exception.code, "CONTACT_SHEET_SPACING")
                    self.assertEqual(raised.exception.path, field)

    def test_rejects_wrong_keys_even_when_there_are_six_images(self):
        images = sources()
        images["unplanned"] = images.pop("rim")
        with self.assertRaises(ContactSheetError) as raised:
            plan_contact_sheet(images, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_SHOT_IDS")
        self.assertEqual(raised.exception.details, {"missing": ["rim"], "unknown": ["unplanned"]})

    def test_rejects_mixed_ratio_instead_of_silently_cropping(self):
        images = sources()
        images["loop"]["height_px"] = 1920
        with self.assertRaises(ContactSheetError) as raised:
            plan_contact_sheet(images, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_IMAGE_ASPECT")
        self.assertEqual(raised.exception.path, "images.loop")

    def test_rejects_reused_identity_or_declared_non_single_frame(self):
        for patch, code in (
            ({"id": "fictional-file-1"}, "CONTACT_SHEET_DUPLICATE_IMAGE"),
            ({"frame_count": 2}, "CONTACT_SHEET_NOT_INDEPENDENT"),
            ({"independent": False}, "CONTACT_SHEET_NOT_INDEPENDENT"),
            ({"frame_count": True}, "CONTACT_SHEET_IMAGE_METADATA"),
            ({"width_px": True}, "CONTACT_SHEET_IMAGE_METADATA"),
            ({"height_px": 0}, "CONTACT_SHEET_IMAGE_METADATA"),
        ):
            with self.subTest(patch=patch):
                images = sources()
                images["loop"].update(patch)
                with self.assertRaises(ContactSheetError) as raised:
                    plan_contact_sheet(images, aspect_ratio="4:5")
                self.assertEqual(raised.exception.code, code)

    def test_rejects_malformed_shape_before_any_geometry(self):
        cases = [
            (list(sources().values()), "4:5", "CONTACT_SHEET_IMAGES"),
            (sources(), "4:0", "CONTACT_SHEET_ASPECT_RATIO"),
            ({**sources(), "rim": {}}, "4:5", "CONTACT_SHEET_IMAGE_METADATA"),
            ({**sources(), "rim": "fictional-name.png"}, "4:5", "CONTACT_SHEET_IMAGE_METADATA"),
            ({**sources(), "rim": {**sources()["rim"], "path": "arbitrary"}}, "4:5",
             "CONTACT_SHEET_IMAGE_METADATA"),
        ]
        for images, aspect, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(ContactSheetError) as raised:
                    plan_contact_sheet(images, aspect_ratio=aspect)
                self.assertEqual(raised.exception.code, code)

    def test_custom_shot_order_is_opt_in_and_must_be_complete(self):
        # A deliberate move, not just a reorder of the metadata object's keys.
        images = sources()
        images["lantern-uplight"] = images.pop("butterfly")
        order = ["lantern-uplight", "loop", "rembrandt", "split", "front-soft", "rim"]
        plan = plan_contact_sheet(images, aspect_ratio="4:5", shot_order=order)
        self.assertIsNone(plan["recipe"])
        self.assertEqual([slot["shot_id"] for slot in plan["slots"]], order)
        self.assertEqual(plan["slots"][0]["source"]["id"], "fictional-file-5")
        self.assertEqual(plan["slots"][0]["box_px"], [32, 32, 1600, 2000])
        for malformed in (order[:-1], ["bad id", *order[1:]], [order[1], *order[1:]], "abcdef"):
            with self.subTest(shot_order=malformed):
                with self.assertRaises(ContactSheetError) as raised:
                    plan_contact_sheet(images, aspect_ratio="4:5", shot_order=malformed)
                self.assertEqual(raised.exception.code, "CONTACT_SHEET_ORDER")
        with self.assertRaises(ContactSheetError) as raised:
            plan_contact_sheet(images, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_SHOT_IDS")

    def test_lighthouse_beats_run_through_series_plan_with_real_explicit_order(self):
        repo = Path(__file__).resolve().parents[1]
        run = subprocess.run(
            [sys.executable, "-m", "ds", "series-plan", "docs/lighthouse-contact-sheet-base.json",
             "--beats", "docs/lighthouse-contact-sheet-beats.json", "--delivery", "--json"],
            cwd=repo, text=True, capture_output=True, check=False,
        )
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        series = json.loads(run.stdout)
        order = [shot["id"] for shot in series["shots"]]
        self.assertEqual(order, ["front-soft", "split", "rim", "right-profile-silhouette",
                                 "slatted-stripes", "lantern-uplight"])
        self.assertTrue(all("不拼图、不做多格排版" in shot["prompt"] for shot in series["shots"]))
        self.assertEqual(len({shot["prompt"] for shot in series["shots"]}), 6)
        fields = [spec["fields"] for spec in series["scenes"]]
        for locked in ("subjects.a.appearance", "subjects.a.hair", "subjects.a.clothing",
                       "framing", "composition", "aspect_ratio"):
            self.assertTrue(fields[0][locked]["locked"])
            self.assertTrue(all(item[locked] == fields[0][locked] for item in fields))
        for mutable in ("scene", "time_of_day", "subjects.a.pose", "light"):
            self.assertTrue(any(item[mutable] != fields[0][mutable] for item in fields[1:]))
        self.assertTrue(series["audit"]["variation"]["ok"])

        assets = {
            shot_id: {"id": f"synthetic-{shot_id}", "width_px": 800, "height_px": 800,
                      "independent": True, "frame_count": 1}
            for shot_id in reversed(order)
        }
        ratio = fields[0]["aspect_ratio"]["value"]
        self.assertEqual(ratio, "1:1")
        command = [sys.executable, "-m", "ds", "contact-sheet", "-", "--ratio", ratio,
                   "--order", *order, "--margin", "0", "--gap", "0", "--json"]
        planned = subprocess.run(command, cwd=repo, input=json.dumps(assets), text=True,
                                 capture_output=True, check=False)
        self.assertEqual(planned.returncode, 0, planned.stderr + planned.stdout)
        sheet = json.loads(planned.stdout)
        self.assertEqual(sheet["source_aspect_ratio"], "1:1")
        layout = sheet["layout"]
        self.assertEqual((layout["width_px"], layout["height_px"]), (1600, 2400))
        self.assertEqual((layout["margin_px"], layout["gap_px"]), (0, 0))
        self.assertEqual(layout["fit"], "whole_image_no_crop_or_upscale")
        self.assertEqual([slot["shot_id"] for slot in sheet["slots"]], order)
        self.assertEqual([slot["box_px"] for slot in sheet["slots"]], [
            [0, 0, 800, 800], [800, 0, 800, 800], [0, 800, 800, 800],
            [800, 800, 800, 800], [0, 1600, 800, 800], [800, 1600, 800, 800],
        ])

        assets["front-soft"]["height_px"] = 1000
        rejected = subprocess.run(command, cwd=repo, input=json.dumps(assets), text=True,
                                  capture_output=True, check=False)
        self.assertEqual(rejected.returncode, 2, rejected.stderr + rejected.stdout)
        error = json.loads(rejected.stdout)["error"]
        self.assertEqual((error["code"], error["path"]),
                         ("CONTACT_SHEET_IMAGE_ASPECT", "images.front-soft"))
