"""Geometry must be preserved on aspect aliases, not just identical strings."""
import unittest
from copy import deepcopy

from ds.global_layout_controls import global_layout_report
from ds.layout import LayoutError, reframe_plan
from test_layout_geometry import scene


class ReframeGeometryAspectAliasTests(unittest.TestCase):
    def test_same_physical_aspect_ratio_keeps_existing_frame_and_guides(self):
        original = scene(angle_deg=27)
        original['fields']['layout']['locked'] = True
        original['fields']['aspect_ratio']['locked'] = True
        baseline = deepcopy(original)
        exact_text = reframe_plan(original, '3:2')
        for alias in ('6:4', '150:100', '999999:666666'):
            with self.subTest(alias=alias):
                plan = reframe_plan(original, alias)
                self.assertEqual(plan['kind'], 'identity')
                self.assertEqual(plan['viewport'], exact_text['viewport'])
                self.assertEqual(plan['scene'], original)
                self.assertEqual(global_layout_report(plan['scene'])['geometry_guides'],
                                 global_layout_report(original)['geometry_guides'])
        self.assertEqual(original, baseline)

    def test_malformed_ratio_remains_a_target_ratio_error(self):
        for malformed in ('3∶2', '03:02', '0:2', '3:0', '３:２', '3.0:2', None, True, {}):
            with self.subTest(malformed=malformed):
                with self.assertRaises(LayoutError) as caught:
                    reframe_plan(scene(), malformed)
                self.assertEqual(caught.exception.code, 'REFRAME_INVALID_RATIO')
                self.assertEqual(caught.exception.path, 'target_ratio')

    def test_real_aspect_change_is_not_silently_resolved(self):
        with self.assertRaises(LayoutError) as caught:
            reframe_plan(scene(), '302:200')
        self.assertEqual(caught.exception.code, 'REFRAME_GEOMETRY_REDESIGN_REQUIRED')
