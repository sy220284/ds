"""Six separately specified single-frame portrait lighting prompts."""
import json
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.light_study import LightStudyError, build_light_study
from test_compiler import add_subject, field, make_scene

# Preserve the lighting comparison order.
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


class LightStudyTests(unittest.TestCase):
    def test_core_without_light_builds_six_frames_without_mutating_base(self):
        spec = portrait()
        spec['detail_level'] = 'core'
        del spec['fields']['light']
        original = deepcopy(spec)
        try:
            study = build_light_study(spec)
        except KeyError as exc:
            self.fail(f'valid core scene with optional light absent crashed: {exc}')
        self.assertEqual(spec, original)
        self.assertEqual(len(study['shots']), 6)
        for shot in study['shots']:
            comparable = deepcopy(shot['scene'])
            del comparable['fields']['light']
            self.assertEqual(comparable, original)
            self.assertTrue(compile_scene(shot['scene'], delivery=True)['ok'])

    def test_core_without_light_still_rejects_fixed_reference_and_multiple_images(self):
        spec = portrait()
        spec['detail_level'] = 'core'
        del spec['fields']['light']
        for mutation, expected in [
            (lambda s: s['refs'].append({'id': 'fixed-light', 'role': 'light'}),
             'LIGHT_STUDY_LIGHT_REFERENCE'),
            (lambda s: s['production']['delivery'].update(count=2), 'LIGHT_STUDY_DELIVERY'),
        ]:
            candidate = deepcopy(spec)
            mutation(candidate)
            try:
                build_light_study(candidate)
            except KeyError as exc:
                self.fail(f'optional light crashed before domain checks: {exc}')
            except LightStudyError as exc:
                self.assertEqual(exc.code, expected)
            else:
                self.fail('expected domain restriction')

    def test_real_cli_accepts_core_without_light(self):
        from test_cli import run_cli

        spec = portrait()
        spec['detail_level'] = 'core'
        del spec['fields']['light']
        run = run_cli('light-study', '-', '--json', data=json.dumps(spec))
        self.assertEqual(run.returncode, 0, run.stderr)
        study = json.loads(run.stdout)
        self.assertEqual(len(study['shots']), 6)
        self.assertEqual(study['budget']['actual_model_calls'], 0)
        for shot in study['shots']:
            compiled = run_cli('compile', '-', '--delivery', '--json', data=json.dumps(shot['scene']))
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            self.assertEqual(shot['prompt'], json.loads(compiled.stdout)['prompt'])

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
                from ds.render.render_service import prepare_render_prompt
                self.assertEqual(shot["prompt"], prepare_render_prompt(rebuilt, "unified", None)["prompt"])
                self.assertEqual(shot["prompt_style"], "unified")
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
                with self.assertRaises(LightStudyError) as raised:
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
                with self.assertRaises(LightStudyError) as raised:
                    build_light_study(spec)
                self.assertEqual(raised.exception.code, "LIGHT_STUDY_LIGHT_REFERENCE")

    def test_rejects_multisubject_or_non_independent_base_contract(self):
        spec = portrait()
        add_subject(spec, "b")
        spec["fields"]["interaction"] = field("两人并肩，肩膀留出少许空隙")
        with self.assertRaises(LightStudyError) as raised:
            build_light_study(spec)
        self.assertEqual(raised.exception.code, "LIGHT_STUDY_SUBJECTS")

        for count, independent in ((6, True), (1, False)):
            with self.subTest(count=count, independent=independent):
                spec = portrait()
                spec["production"]["delivery"].update(count=count, independent=independent)
                with self.assertRaises(LightStudyError) as raised:
                    build_light_study(spec)
                self.assertEqual(raised.exception.code, "LIGHT_STUDY_DELIVERY")

    def test_reports_strict_scene_errors_without_inventing_framing(self):
        spec = portrait()
        spec["fields"].pop("framing")
        with self.assertRaises(LightStudyError) as raised:
            build_light_study(spec)
        self.assertEqual(raised.exception.code, "LIGHT_STUDY_SCENE")
        self.assertTrue(any(issue["path"] == "framing" for issue in raised.exception.details["issues"]))
