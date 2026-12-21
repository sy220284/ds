import unittest

from ds.series import audit_series
from test_series import change, pair, portrait


class OrientationAuditTests(unittest.TestCase):
    def test_typed_rotation_is_reported_without_inventing_final_geometry(self):
        old = change(portrait(), "camera.orientation", {"pitch_deg": -5, "roll_deg": 180})
        new = change(old, "camera.orientation", {"pitch_deg": -35, "roll_deg": -180})
        result = pair(audit_series([old, new]), 0, 1)
        self.assertEqual(result["kind"], "near")
        self.assertEqual(result["changed_dimensions"], ["orientation"])
        e = next(x for x in result["evidence"] if x["dimension"] == "orientation")
        self.assertEqual(e["delta_deg"], {"pitch_deg": 30.0, "roll_deg": 0.0})

    def test_missing_rotation_data_does_not_get_marked_exact(self):
        base = portrait()
        p = change(base, "camera.orientation", {"pitch_deg": -5})
        q = change(base, "camera.orientation", {"yaw_deg": 15})
        self.assertEqual(pair(audit_series([base, p]), 0, 1)["kind"], "not_comparable")
        self.assertEqual(pair(audit_series([q, p]), 0, 1)["reason"], "incomplete_camera_orientation")

    def test_equivalent_rotation_endpoints_and_absence_remain_exact(self):
        p = change(portrait(), "camera.orientation", {"yaw_deg": 180})
        q = change(p, "camera.orientation", {"yaw_deg": -180})
        self.assertEqual(pair(audit_series([p, q]), 0, 1)["kind"], "exact")
        self.assertEqual(pair(audit_series([portrait(), portrait()]), 0, 1)["kind"], "exact")
