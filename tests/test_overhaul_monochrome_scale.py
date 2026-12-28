"""Monochrome is a medium choice, not an authorization for a tiny subject."""
import unittest
from ds.create import create_portraits


def full_heights(report):
    return [a["box"][3] for option in report["options"] for a in option["scene"]["fields"]["layout"]["value"]["anchors"] if a.get("subject")]


class MonochromeGeometryTests(unittest.TestCase):
    def test_ordinary_monochrome_is_readable_at_all_default_candidates(self):
        for brief in ("女生在车站，黑白摄影。","女生在公园，风格：黑白","女生在老街，风格：黑白纪实摄影"):
            with self.subTest(brief=brief):
                report=create_portraits(brief,count=5)
                self.assertEqual(report["delivery_status"],"ready")
                self.assertTrue(full_heights(report))
                self.assertTrue(all(h>=.5 for h in full_heights(report)),full_heights(report))
                self.assertEqual(report["policy"]["role"],"special_portrait")
                self.assertNotIn("自然真实皮肤质感",report["options"][0]["prompt"])

    def test_explicit_small_environmental_figure_is_not_overridden(self):
        report=create_portraits("女生在海边，风格：黑白摄影，环境为主，人物占画面高度的12%",count=3)
        self.assertEqual(report["delivery_status"],"ready")
        self.assertTrue(all(abs(h-.12)<1e-6 for h in full_heights(report)))
        self.assertEqual(report["policy"]["role"],"environment_establishing")

    def test_explicit_close_view_is_not_replaced_by_full_portrait(self):
        report=create_portraits("女生在窗边，风格：黑白纪实摄影，半身",count=3)
        self.assertEqual(report["delivery_status"],"ready")
        self.assertTrue(all(o["scene"]["fields"]["framing"]["value"].startswith("半身") for o in report["options"]))
