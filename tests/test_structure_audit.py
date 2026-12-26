"""Integration checks for precision and for selections respecting other dimensions."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.cli import _apply_method
from ds.methods import render_method
from ds.series import audit_series
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def fixture(name="07-layout.json"):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def spec(value):
    return {"value": value, "status": "specified"}


class StructureAuditTests(unittest.TestCase):
    def test_edit_framing_cannot_drop_required_anchor(self):
        scene = fixture()
        scene["fields"]["framing"] = spec({"shot":"横幅双人中景", "visible":["side-sign"]})
        code, failure = run("reframe","-","--ratio","9:16","--framing","竖幅双人中景","--json",
                            data=json.dumps(scene))
        self.assertEqual(code,2,failure)
        self.assertEqual(failure["error"]["code"],"REFRAME_NO_SAFE_CROP")

    def test_presets_keep_typed_visibility_and_continuity(self):
        scene = fixture()
        scene["fields"]["framing"] = spec({"shot": "中景",
                 "visible": ["信纸"], "excluded": ["窗口倒影"]})
        changed = _apply_method(scene, render_method("atl-02-1da560802298"), subject=None, append=False)
        self.assertEqual(changed["fields"]["framing"]["value"]["visible"],["信纸"])
        self.assertEqual(changed["fields"]["framing"]["value"]["excluded"],["窗口倒影"])
        self.assertNotIn("shot", changed["fields"]["framing"]["value"])
        scene["fields"]["continuity"] = spec({"locked_fields": ["subjects.a.hair"],
                                             "varied_fields": ["composition"],
                                             "description": "原本要演的动作"})
        scene["fields"]["composition"]["status"] = "variable"
        changed = _apply_method(scene, render_method("atl-11-7f4dbf3d3f64"), subject=None, append=False)
        value = changed["fields"]["continuity"]["value"]
        self.assertEqual(value["locked_fields"],["subjects.a.hair"])
        self.assertEqual(value["varied_fields"],["composition"])
        self.assertNotEqual(value["description"],"原本要演的动作")

    def test_partial_current_action_does_not_prove_same_action(self):
        a = fixture()
        a["fields"]["subjects.a.action"] = spec("抬手")
        a["fields"]["subjects.b.action"] = spec("握柄")
        b = deepcopy(a)
        b["fields"]["subjects.b.action"] = spec({"phase":"握柄"})
        pair = audit_series([a,b])["pairs"][0]
        self.assertEqual(pair["kind"],"not_comparable")
        self.assertEqual(pair["reason"],"unmatched_subject_actions")

    def test_coverage_separates_solver_and_manual_scope(self):
        code, rows = run("method","coverage","--json")
        self.assertEqual(code,0)
        report = {r["dimension"]:r for r in rows}
        self.assertEqual(len(report), len(rows), "each axis must have exactly one coverage row")
        for axis in ("density_balance", "depth_organization", "edge_treatment", "secondary_read", "visual_priority"):
            with self.subTest(axis=axis):
                self.assertEqual(report[axis]["coverage"], "selectable")
                self.assertGreater(report[axis]["primary_rules"], 0)
        self.assertTrue(all(report[axis]["coverage"] == "selectable" for axis in
            ("iris_color", "skin_tone", "skin_finish", "skin_detail", "hair_style", "hair_color",
             "face_shape", "eye_shape", "brow_shape", "nose_shape", "lip_shape")))
        self.assertGreater(report["subject.interaction"]["primary_rules"],0)
        self.assertGreater(report["interaction"]["primary_rules"],0)
        self.assertFalse(report["camera.lens_mm"]["linked_options"])
        self.assertTrue(report["camera.equivalent_focal_mm"]["linked_options"])
        code, rows = run("method","list","--dimension","镜头","--json")
        self.assertEqual(code,0)
        self.assertTrue(all(x["matched_by"]=="linked" and "camera.equivalent_focal_mm" in x["matched_write_paths"]
                            for x in rows))
        self.assertEqual(run("method","list","--dimension","布光","--query","no-such-method","--json"),(0,[]))
        code, invalid = run("method","list","--dimension","unrecognized-axis","--json")
        self.assertEqual(code,2)
        self.assertEqual(invalid["error"]["code"],"unknown_dimension")
