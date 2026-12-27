"""Tests for the CLI boundary (including subprocess error and JSON behavior)."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import ModuleType


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args, data=None):
    env = os.environ.copy()
    env.pop("DS_CATALOG", None)
    return subprocess.run(
        [sys.executable, "-m", "ds", *args],
        cwd=ROOT, env=env, input=data, capture_output=True, text=True, check=False,
    )


def capture_main(*args, stdin="", env=None, expected_stderr=""):
    from ds.cli import main

    out = io.StringIO()
    err = io.StringIO()
    with patch.dict(os.environ, env or {}, clear=True), patch("sys.stdin", io.StringIO(stdin)):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
    if err.getvalue() != expected_stderr:
        raise AssertionError(f"unexpected stderr: {err.getvalue()!r}")
    return code, out.getvalue()


class ProcessTests(unittest.TestCase):
    def test_json_flag_before_and_after_command(self):
        lhs = run_cli("--json", "schema")
        rhs = run_cli("schema", "--json")
        self.assertEqual((lhs.returncode, rhs.returncode), (0, 0), (lhs.stderr, rhs.stderr))
        self.assertEqual(json.loads(lhs.stdout), json.loads(rhs.stdout))
        self.assertIn("schema_version", lhs.stdout)

    def test_invalid_cli_invocation_is_machine_error(self):
        result = run_cli("variants", "a.json", "--options", "b.json", "--count", "0")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "usage_error")

    def test_malformed_json_rejected_before_dispatch(self):
        for data in ("{broken", '{"n": NaN}', '{"duplicate":1,"duplicate":2}', "[]"):
            with self.subTest(data=data):
                result = run_cli("validate", "-", data=data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr, "")
                self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_json")

    def test_missing_scene_uses_io_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli("validate", str(Path(tmp) / "missing.json"))
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "io_error")

    def test_single_stdin_cannot_feed_two_documents(self):
        result = run_cli("diff", "-", "-", data="{}")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "stdin_conflict")

    def test_catalog_path_required_without_environment_default(self):
        result = run_cli("search", "引导线")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "catalog_required")


    def test_editing_rejects_invalid_scene_output_instead_of_emitting_partial_success(self):
        draft = {"schema_version": 1, "goal": "雨中路面", "profile": "scene",
                 "fields": {"aspect_ratio": {"value": "4:3", "status": "variable"}}}
        inputs = {
            "variants": ({"aspect_ratio": ["16:9", "3:0"]}, ("--options", "PATH", "--count", "2")),
            "revise": ({"aspect_ratio": "3:0"}, ("--changes", "PATH")),
            "merge": ({"fields": {"aspect_ratio": {"value": "3:0", "status": "specified"}}}, ("PATH",)),
        }
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "edit.json"
            for command, (payload, args) in inputs.items():
                with self.subTest(command=command):
                    spec.write_text(json.dumps(payload), encoding="utf-8")
                    result = run_cli(command, "-", *(str(spec) if arg == "PATH" else arg for arg in args),
                                     "--json", data=json.dumps(draft))
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertEqual(result.stderr, "")
                    response = json.loads(result.stdout)
                    self.assertNotIn("fields", response)
                    if command == "variants":
                        self.assertEqual(response["error"]["code"], "insufficient_valid_variants")
                        details = response["error"]["details"]
                        self.assertEqual((details["examined"], details["valid"]), (2, 1))
                        self.assertEqual(details["common_issues"][0]["path"], "aspect_ratio")
                    else:
                        self.assertEqual(response["error"]["code"], "invalid_scene_output")
                        self.assertTrue(any(i["path"] == "aspect_ratio" and i["severity"] == "error"
                                            for i in response["issues"]))

    def test_editing_can_preserve_incomplete_draft_and_repair_invalid_base(self):
        draft = {"schema_version": 1, "goal": "雨中路面", "profile": "scene",
                 "fields": {"aspect_ratio": {"value": "3:0", "status": "variable"}}}
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "edit.json"
            spec.write_text('{"aspect_ratio":"16:9"}', encoding="utf-8")
            result = run_cli("revise", "-", "--changes", str(spec), data=json.dumps(draft))
        self.assertEqual(result.returncode, 0, result.stdout)
        revised = json.loads(result.stdout)
        self.assertEqual(revised["fields"], {"aspect_ratio": {"value":"16:9","status":"variable"}})
        validation = run_cli("validate", "-", data=result.stdout)
        self.assertEqual(validation.returncode, 0, validation.stdout)
        self.assertTrue(any(i["severity"] == "warning" for i in json.loads(validation.stdout)["issues"]))


PREVIEW_NOTICE = "specification_preview：未启用完整投送与协调检查。正式投送请用 --out HANDOFF 或 --delivery --require-coordination。\n"


class DispatchTests(unittest.TestCase):
    def test_compile_is_strict_and_plain_by_default(self):
        core = ModuleType("ds.compiler")

        def compile_scene(scene, *, strict):
            if not strict or scene != {"goal": "雨中人物"}:
                raise AssertionError((scene, strict))
            return {"ok": True, "issues": [], "coverage": {}, "prompt": "雨中的人，侧光勾勒湿发。", "scene": scene, "sections": []}

        core.compile_scene = compile_scene
        core._compile_with_projection = lambda *args, **kwargs: (core.compile_scene(*args, **kwargs), None)
        with patch.dict(sys.modules, {"ds.compiler": core}):
            code, out = capture_main("compile", "-", stdin='{"goal":"雨中人物"}', expected_stderr=PREVIEW_NOTICE)
            self.assertEqual((code, out), (0, "雨中的人，侧光勾勒湿发。\n"))
            for args in (("compile", "-", "--json"), ("--json", "compile", "-")):
                code, out = capture_main(*args, stdin='{"goal":"雨中人物"}')
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out)["prompt"], "雨中的人，侧光勾勒湿发。")


    def test_compile_length_limit_counts_unicode_and_does_not_truncate(self):
        from ds.cli import main

        core = ModuleType("ds.compiler")
        core.compile_scene = lambda scene, *, strict: {"ok": True, "issues": [], "coverage": {}, "prompt": "雨🙂夜", "scene": scene, "sections": []}
        core._compile_with_projection = lambda *args, **kwargs: (core.compile_scene(*args, **kwargs), None)
        with patch.dict(sys.modules, {"ds.compiler": core}):
            code, out = capture_main("compile", "-", "--max-chars", "3", stdin="{}", expected_stderr=PREVIEW_NOTICE)
            self.assertEqual((code, out), (0, "雨🙂夜\n"))
            code, out = capture_main("compile", "-", "--max-chars", "2", "--json", stdin="{}")
            self.assertEqual(code, 2)
            error = json.loads(out)["error"]
            self.assertEqual((error["code"], error["actual"], error["limit"]), ("prompt_too_long", 3, 2))
            self.assertNotIn("prompt", json.loads(out))
            out = io.StringIO()
            err = io.StringIO()
            with patch("sys.stdin", io.StringIO("{}")), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(("compile", "-", "--max-chars", "2"))
            self.assertEqual((code, out.getvalue()), (2, ""))
            self.assertEqual(json.loads(err.getvalue())["error"]["actual"], 3)

    def test_failure_preserves_strict_diagnostics_no_partial_prompt(self):
        core = ModuleType("ds.compiler")

        def validate_scene(scene, *, strict):
            result = {"ok": not strict, "issues": [{"code": "missing", "path": "light.key", "message": "指定主光", "severity": "error"}] if strict else [], "coverage": {}}
            return result

        core.validate_scene = validate_scene
        core.compile_scene = lambda scene, strict: {**validate_scene(scene, strict=strict), "prompt": None, "scene": scene, "sections": []}
        core._compile_with_projection = lambda *args, **kwargs: (core.compile_scene(*args, **kwargs), None)
        with patch.dict(sys.modules, {"ds.compiler": core}):
            code, out = capture_main("validate", "-", stdin="{}")
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["ok"])
            for args in (("validate", "-", "--strict"), ("compile", "-", "--json")):
                code, out = capture_main(*args, stdin="{}")
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(out)["issues"][0]["path"], "light.key")
                self.assertIsNone(json.loads(out).get("prompt"))

    def test_catalog_path_uses_environment_and_explicit_override(self):
        catalog = ModuleType("ds.catalog")
        catalog.load_catalog = lambda path: {"file": Path(path).name}
        catalog.search_catalog = lambda data, query, *, limit: [data, {"query": query, "limit": limit}]
        with patch.dict(sys.modules, {"ds.catalog": catalog}):
            code, out = capture_main("search", "引导线", "--limit", "4", env={"DS_CATALOG": "environment.json"})
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), [{"file": "environment.json"}, {"query": "引导线", "limit": 4}])
            code, out = capture_main("search", "雨夜", "--catalog", "explicit.json", env={"DS_CATALOG": "environment.json"})
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)[0]["file"], "explicit.json")

    def test_catalog_unknown_id_and_bad_source_have_different_exit_statuses(self):
        catalog = ModuleType("ds.catalog")
        catalog.load_catalog = lambda path: {} if Path(path).name != "corrupt" else json.loads("!")
        catalog.show_entry = lambda data, id: data[id]
        with patch.dict(sys.modules, {"ds.catalog": catalog}):
            code, out = capture_main("show", "atl-999", "--catalog", "dummy")
            self.assertEqual((code, json.loads(out)["error"]["code"]), (2, "entry_not_found"))
            code, out = capture_main("show", "atl-999", "--catalog", "corrupt")
            self.assertEqual((code, json.loads(out)["error"]["code"]), (3, "source_error"))

    def test_revise_applies_only_repeated_explicit_unlocks_and_keeps_locks(self):
        draft = {"schema_version": 1, "goal": "雨中路面", "profile": "scene", "fields": {
            "aspect_ratio": {"value": "4:3", "status": "specified", "locked": True},
            "camera.lens_mm": {"value": 35, "status": "specified", "locked": True},
        }}
        with tempfile.TemporaryDirectory() as tmp:
            changes = Path(tmp) / "changes.json"
            changes.write_text('{"aspect_ratio":"16:9", "camera.lens_mm":50}', encoding="utf-8")
            args = ("revise", "-", "--changes", str(changes))
            code, out = capture_main(*args, stdin=json.dumps(draft))
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out)["error"]["path"], "aspect_ratio")
            code, out = capture_main(*args, "--unlock", "aspect_ratio", "--unlock", "camera.lens_mm",
                                     stdin=json.dumps(draft))
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["fields"], {
                "aspect_ratio": {"value": "16:9", "status": "specified", "locked": True},
                "camera.lens_mm": {"value": 50, "status": "specified", "locked": True},
            })

    def test_import_forwards_optional_pdfs(self):
        catalog = ModuleType("ds.catalog")
        catalog.import_skill = lambda path, out, *, original_pdf, supplement_pdf: {"zip":str(path),"out":str(out),"original":str(original_pdf),"supplement":str(supplement_pdf)}
        with patch.dict(sys.modules, {"ds.catalog": catalog}):
            code, out = capture_main("import-skill", "atlas.zip", "--out", "pack", "--original-pdf", "base.pdf", "--supplement-pdf", "next.pdf")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"zip":"atlas.zip","out":"pack","original":"base.pdf","supplement":"next.pdf"})


if __name__ == "__main__":
    unittest.main()
