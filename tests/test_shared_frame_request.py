"""A request shares actual visibility facts, not mutable process caches."""
import json
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch

from ds.compiler import compile_scene
from ds.frame_visibility import project_frame
from ds.render.unified_prompt import unified_prompt
from ds.validation import scene_validation
from test_cli import capture_main, run_cli

ROOT = Path(__file__).resolve().parents[1]


def scene():
    return json.loads((ROOT / "examples/00-portrait-single.json").read_text())


class SharedFrameRequestTests(unittest.TestCase):
    def test_compile_handoff_projects_once_and_matches_real_cli(self):
        source = scene()
        with patch("ds.frame_visibility.project_frame", wraps=project_frame) as project:
            rc, output = capture_main("compile", "-", "--delivery", "--handoff", "--json",
                                      stdin=json.dumps(source))
            self.assertEqual(rc, 0, output)
            self.assertEqual(project.call_count, 1)
        actual = run_cli("compile", "-", "--delivery", "--handoff", "--json", data=json.dumps(source))
        self.assertEqual(actual.returncode, 0, actual.stdout)
        self.assertEqual(json.loads(actual.stdout), json.loads(output))

    def test_conditioned_compile_shares_frame_but_checks_required_backend_control(self):
        from test_render_layout_preflight import scene as layout_scene, backend
        source = layout_scene()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backend.json"
            path.write_text(json.dumps(backend(features={"geometry": "conditioned"})), encoding="utf-8")
            args = ("compile", "-", "--backend", str(path), "--layout-control", "geometry=required", "--json")
            with patch("ds.frame_visibility.project_frame", wraps=project_frame) as project:
                rc, output = capture_main(*args, stdin=json.dumps(source))
                self.assertEqual(rc, 0, output)
                self.assertEqual(project.call_count, 1)
            self.assertTrue(json.loads(output)["render_preflight"]["layout_preflight"]["handoff"]["geometry"])
            path.write_text(json.dumps(backend(features={"geometry": "prompt_only"})), encoding="utf-8")
            rc, output = capture_main(*args, stdin=json.dumps(source))
            self.assertEqual(rc, 2, output)
            self.assertNotIn("prompt", json.loads(output))

    def test_adapter_projects_once_and_never_reuses_after_mutation(self):
        compiled = compile_scene(scene(), delivery=True)
        with patch("ds.frame_visibility.project_frame", wraps=project_frame) as project:
            first = unified_prompt(compiled)
            self.assertEqual(project.call_count, 1)
            compiled["scene"]["fields"]["light"]["value"] = "修改后的柔和窗光"
            next_result = unified_prompt(compiled)
            self.assertEqual(project.call_count, 2)
        self.assertNotEqual(first["prompt"], next_result["prompt"])
        self.assertIn("修改后的柔和窗光", next_result["prompt"])

    def test_strict_and_delivery_share_field_shape_checks(self):
        source = scene()
        for options in ({"strict": True}, {"delivery": True}):
            with self.subTest(options=options):
                with patch.object(scene_validation, "_field_entry", wraps=scene_validation._field_entry) as field_entry:
                    checked = scene_validation.validate_scene(source, **options)
                    self.assertTrue(checked["ok"], checked)
                    self.assertEqual(field_entry.call_count, len(source["fields"]))
                self.assertEqual(source, scene())


if __name__ == "__main__":
    unittest.main()
