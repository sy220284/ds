import copy
import importlib.util
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.draft import build_draft


class ArtPlanTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("ds.art_plan"), "art-plan is not implemented")
        from ds.art_plan import ArtPlanError, build_art_plan

        self.error = ArtPlanError
        self.build = build_art_plan
        self.request = {"goal": "清新有意境的灯塔人像", "approach": "coastal-lighthouse"}

    def test_explicit_template_returns_distinct_editable_single_subject_routes(self):
        result = self.build(self.request)
        self.assertEqual(result["source"], "authored_templates")
        self.assertEqual(result["goal"], self.request["goal"])
        self.assertEqual(result["version"], 1)
        routes = result["routes"]
        self.assertEqual([r["id"] for r in routes], ["morning-distance", "wind-caught-letter", "first-glimpse"])
        for route in routes:
            self.assertEqual(route["brief"]["subjects"], ["a"])
            self.assertEqual(route["brief"]["goal"], self.request["goal"])
            self.assertGreaterEqual(len(route["focal_order"]), 2)
            for key in ("event", "negative_space", "visual_cue", "lighting", "color"):
                self.assertTrue(route[key])
        for key in ("focal_order", "negative_space", "visual_cue", "lighting", "color"):
            self.assertEqual(len({str(r[key]) for r in routes}), 3, key)
        self.assertEqual(len({r["event"]["name"] for r in routes}), 3)

    def test_selected_route_round_trips_via_strict_draft_and_compiler(self):
        result = self.build({**self.request, "subject": "traveller"})
        for route in result["routes"]:
            with self.subTest(route=route["id"]):
                draft = build_draft(route["brief"])
                self.assertTrue(draft["ready"], draft["next"])
                scene = draft["scene"]
                self.assertTrue(validate_scene(scene, strict=True)["ok"])
                self.assertIn("subjects.traveller.gaze", scene["fields"])
                self.assertNotIn("subjects.a.gaze", scene["fields"])
                prompt = compile_scene(scene)["prompt"]
                self.assertIn(route["event"]["name"], prompt)
                self.assertIn(route["visual_cue"], prompt)
                self.assertIn("灯塔", prompt)

    def test_rejects_invalid_and_inferred_approaches(self):
        for request, path in (
            (self.request["goal"], None),
            ({"goal": self.request["goal"]}, "approach"),
            ({**self.request, "approach": "studio"}, "approach"),
            ({**self.request, "goal": "　 "}, "goal"),
            ({**self.request, "goal": "x" * 501}, "goal"),
            ({**self.request, "goal": "\ud800"}, "goal"),
            ({**self.request, "subject": "not.a"}, "subject"),
            ({**self.request, "seed": 2}, "seed"),
        ):
            with self.subTest(path=path):
                with self.assertRaises(self.error) as ctx:
                    self.build(request)
                self.assertEqual(ctx.exception.path, path)

    def test_output_edit_does_not_modify_future_routes(self):
        original_request = copy.deepcopy(self.request)
        first = self.build(self.request)
        first["routes"][0]["brief"]["fields"]["light"]["value"] = "测试改灯"
        second = self.build(self.request)
        self.assertNotEqual(second["routes"][0]["brief"]["fields"]["light"]["value"], "测试改灯")
        self.assertEqual(self.request, original_request)
