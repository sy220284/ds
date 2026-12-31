import unittest

from ds.methods import MethodError, method_schema, render_method
from ds.adaptive_parameters import recommend_parameters


class AestheticFreedomMethodDomains(unittest.TestCase):
    def test_unusual_optics_are_accepted(self):
        for method, name, value in (
            ("atl-01-f2704a9ceb23", "focal_mm", 8),
            ("atl-01-61d1e85d673f", "focal_mm", 600),
            ("atl-09-0f28f84a423f", "aperture", 32),
            ("atl-09-c0cf259a2251", "aperture", .95),
            ("atl-10-8f93374b2b40", "shutter", 120),
        ):
            with self.subTest(method=method):
                self.assertEqual(render_method(method, {name: value})["parameters"][name], value)
                self.assertEqual(method_schema(method)["params"][name]["validation_domain"]["min"], 0)
                for bad in (0, -1):
                    with self.assertRaises(MethodError):
                        render_method(method, {name: bad})

    def test_zoom_order_not_catalog_cutoff_is_decisive(self):
        method = "atl-10-9e6897e37d8e"
        self.assertEqual(render_method(method, {"short": 200, "long": 201})["parameters"]["long"], 201)
        with self.assertRaises(MethodError) as ctx:
            render_method(method, {"short": 200, "long": 199})
        self.assertEqual(ctx.exception.code, "CONSTRAINT_FAILED")

    def test_recommender_finds_longer_lens_beyond_suggested_max(self):
        report = recommend_parameters("atl-10-9e6897e37d8e", {"short": 200})
        self.assertEqual(report["status"], "ready")
        params = report["recommended"]["parameters"]
        self.assertEqual(params["short"], 200)
        self.assertGreater(params["long"], 200)
        self.assertEqual(render_method("atl-10-9e6897e37d8e", params)["parameters"], params)

    def test_more_complex_patterns_have_a_technical_resource_budget(self):
        for mid, params in (
            ("pattern-grid", {"rows": 10,"columns": 10}),
            ("pattern-wave", {"cycles": 10}),
            ("pattern-dual-axis", {"axis_a_deg": 0,"axis_b_deg": 1}),
            ("pattern-off-axis", {"offset": 0,"tilt": .1}),
        ):
            with self.subTest(mid=mid):
                self.assertTrue(render_method(mid,params)["instruction"])
        for mid, params in (
            ("pattern-grid", {"rows": 100,"columns": 100}),
            ("pattern-dual-axis", {"axis_a_deg": 0,"axis_b_deg": 180}),
        ):
            with self.subTest(mid=mid), self.assertRaises(MethodError):
                render_method(mid,params)
