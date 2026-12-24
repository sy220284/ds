"""The authored series orchestration can run without any CLI adapter."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.domain_errors import OperationError
from test_assets_engine import asset
from test_method_cli import run
from test_render_layout_preflight import scene, backend
from test_series_beats import load_base, beat

ROOT = Path(__file__).resolve().parents[1]
VERTICAL = "atl-03-948d90b1b3b0"


class SeriesPlanningBoundaryTests(unittest.TestCase):
    def cli(self, base, spec, *args):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "beats.json"
            p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            return run("series-plan", "-", "--beats", str(p), *map(str, args), "--json",
                       data=json.dumps(base, ensure_ascii=False))

    def test_series_service_executes_without_cli_import(self):
        script = """
import importlib.abc, json, sys
class NoCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "ds.cli":
            raise ImportError("domain attempted to import ds.cli")
sys.meta_path.insert(0, NoCLI())
from ds.series_planning import plan_series
s = json.load(open("examples/03-product.json", encoding="utf-8"))
result = plan_series(s, {"beats": [
    {"id":"one","purpose":"正面物件","selections":[{"id":"atl-04-82cdb3b49e65"}]},
    {"id":"two","purpose":"保留初始构图","selections":[]}]}, prompt_style="compact")
assert len(result["shots"]) == 2
assert result["scenes"][0]["fields"]["composition"]["source"] == "method:atl-04-82cdb3b49e65"
assert result["scenes"][1]["fields"] == s["fields"]
assert "ds.cli" not in sys.modules
"""
        proc = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_legacy_alias_is_canonical(self):
        from ds.cli import _series_plan
        from ds.series_planning import plan_series
        self.assertIs(_series_plan, plan_series)

    def test_independent_beats_and_disjoint_angle_repair_match_cli(self):
        from ds.series_planning import plan_series
        base = load_base()
        base["fields"]["camera.orientation"]["value"] = {"pitch_deg": -5}
        spec = {"beats": [
            beat("vertical", {"camera.orientation": {"pitch_deg": -90}}, [{"id": VERTICAL}]),
            beat("reset", {})]}
        before = deepcopy((base, spec))
        expected = plan_series(base, spec, prompt_style="compact")
        self.assertEqual(self.cli(base, spec, "--prompt-style", "compact"), (0, expected))
        first, second = expected["scenes"]
        self.assertEqual(first["fields"]["camera.orientation"]["value"], {"pitch_deg": -90})
        self.assertEqual(first["fields"]["camera.angle"]["source"], "method:" + VERTICAL)
        self.assertEqual(second["fields"], base["fields"])
        self.assertEqual((base, spec), before)

    def test_atomic_angle_conflict_and_write_overlap_preserve_diagnostics(self):
        from ds.series_planning import plan_series
        base = load_base()
        base["fields"]["camera.orientation"]["value"] = {"pitch_deg": -5}
        for changes, code in (
            ({"camera.orientation": {"pitch_deg": -40}}, "invalid_beat_output"),
            ({"camera.angle": "垂直俯拍", "camera.orientation": {"pitch_deg": -90}}, "beat_write_overlap"),
        ):
            with self.subTest(code=code):
                spec = {"beats": [beat("first", {}), beat("blocked", changes, [{"id": VERTICAL}])]}
                before = deepcopy((base, spec))
                with self.assertRaises(OperationError) as caught:
                    plan_series(base, spec)
                expected = caught.exception.data
                self.assertEqual(caught.exception.status, 2)
                self.assertEqual(expected["error"]["code"], code)
                self.assertEqual(expected["error"]["beat_index"], 2)
                self.assertNotIn("scenes", expected)
                self.assertNotIn("shots", expected)
                if code == "invalid_beat_output":
                    self.assertTrue(any(row["code"] == "OPTICS_ANGLE_INTENT_CONFLICT" for row in expected["issues"]))
                self.assertEqual(self.cli(base, spec), (2, expected))
                self.assertEqual((base, spec), before)

    def test_asset_catalog_lifecycle_and_forbidden_paths_match_cli(self):
        from ds.series_planning import plan_series
        base = load_base()
        selected = [{"id": "expression-one", "subject": "a"}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "assets.json"
            path.write_text(json.dumps({"schema_version": 1, "assets": [
                asset("expression-one", "subjects.{subject}.expression", "轻微笑意")]}), encoding="utf-8")
            spec = {"beats": [dict(id="first", purpose="第一镜", assets=selected), beat("reset", {})]}
            before = deepcopy((base, spec))
            expected = plan_series(base, spec, asset_catalog_path=str(path))
            self.assertEqual(self.cli(base, spec, "--asset-catalog", path), (0, expected))
            self.assertEqual(expected["shots"][0]["asset_changes"], ["subjects.a.expression"])
            self.assertEqual(expected["scenes"][1]["fields"], base["fields"])
            self.assertEqual((base, spec), before)
            spec["beats"][0]["changes"] = {"subjects.a.expression": "平静"}
            before = deepcopy((base, spec))
            with self.assertRaises(OperationError) as caught:
                plan_series(base, spec, asset_catalog_path=str(path))
            failure = caught.exception.data
            self.assertEqual(failure["error"]["code"], "beat_write_overlap")
            self.assertEqual(failure["error"]["beat_index"], 1)
            self.assertEqual(self.cli(base, spec, "--asset-catalog", path), (2, failure))
            self.assertEqual((base, spec), before)

    def test_later_beat_preflight_failure_never_emits_first_shot(self):
        from ds.series_planning import plan_series
        base = scene()
        base["production"]["delivery"]["count"] = 2
        spec = {"beats": [beat("one", {}), beat("two", {"aspect_ratio": "1:1"})]}
        profile = backend(features={"geometry": "conditioned"})
        before = deepcopy((base, spec, profile))
        with self.assertRaises(OperationError) as caught:
            plan_series(base, spec, prompt_style="legacy", backend=profile)
        failure = caught.exception.data
        self.assertEqual(failure["error"]["code"], "render_preflight_blocked")
        self.assertEqual(failure["error"]["beat_index"], 2)
        self.assertEqual(failure["preflight"]["status"], "declared_unavailable")
        self.assertNotIn("scenes", failure)
        self.assertNotIn("shots", failure)
        self.assertEqual((base, spec, profile), before)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "backend.json"
            path.write_text(json.dumps(profile), encoding="utf-8")
            self.assertEqual(self.cli(base, spec, "--prompt-style", "legacy", "--backend", path),
                             (2, failure))
