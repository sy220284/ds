"""Extraction boundaries: real entry points, same public facade objects."""
from pathlib import Path
import subprocess
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def isolated(code, data=None):
    guard = """
import importlib.abc
import sys
class NoFacade(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {"ds.compiler", "ds.cli"}:
            raise ImportError("domain attempted facade/CLI import: " + fullname)
sys.meta_path.insert(0, NoFacade())
"""
    return subprocess.run([sys.executable, "-c", guard + code], cwd=ROOT,
                          capture_output=True, text=True, input=data)


class CompilerBoundaries(unittest.TestCase):
    def test_schema_call_does_not_import_compiler_or_cli(self):
        proc = isolated("""
from ds.scene_schema import scene_schema
schema = scene_schema()
assert schema["schema_version"] == 1
assert schema["person_defaults"]["age"] is None
assert "causal_actions" in schema["global_controls"]["scene"]["paths"]["scene"]
assert "ds.compiler" not in sys.modules
assert "ds.cli" not in sys.modules
""")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_schema_facade_is_exact_function_and_returns_fresh_data(self):
        from ds.compiler import scene_schema as old
        from ds.scene_schema import scene_schema as canonical
        self.assertIs(old, canonical)
        a = old()
        b = canonical()
        self.assertEqual(a, b)
        a["dimensions"].clear()
        self.assertIn("scene", canonical()["dimensions"])


    def test_validator_and_checked_scene_execute_without_facade(self):
        proc = isolated("""
import copy
import json
from ds.scene_validation import validate_scene, checked_scene
from ds.domain_errors import OperationError
s = json.load(open("examples/00-portrait-single.json", encoding="utf-8"))
before = copy.deepcopy(s)
report = validate_scene(s, delivery=True)
assert report["ok"] and report["capabilities"]["prompt"]["ready"], report
assert checked_scene(s, "boundary") is s
assert s == before
s["fields"]["camera.lens_mm"]["value"] = False
try:
    checked_scene(s, "boundary", candidate_index=2)
except OperationError as e:
    assert e.data["error"]["candidate_index"] == 2
    assert any(i["code"] == "INVALID_VALUE" for i in e.data["issues"]), e.data
else:
    raise AssertionError("invalid field admitted")
assert "ds.compiler" not in sys.modules
assert "ds.cli" not in sys.modules
""")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_validator_and_helpers_keep_compatibility_identity(self):
        from ds import compiler, scene_validation, relations
        for symbol in ("validate_scene", "_assess", "_issue", "_reference_metadata",
                       "_field_entry", "_identifiers", "_check_relations", "_requirements"):
            with self.subTest(symbol=symbol):
                self.assertIs(getattr(compiler, symbol), getattr(scene_validation, symbol))
        self.assertIs(compiler._has_structured_gaze, relations.has_structured_gaze)


    def test_renderer_and_style_adapters_execute_without_facade(self):
        from ds.compiler import compile_scene
        from ds.compact_prompt import compact_prompt, layered_prompt
        from ds.intent_planner import plan_intent
        from test_compact_literal_goal import ELDER
        from test_causal_coordination import wind_scene

        sources = [
            plan_intent(ELDER + '。招牌写着“横幅16:9，35mm平视”；O\'Neil 的留言。')["candidates"][0]["scene"],
            wind_scene(),
        ]
        for source in sources:
            from ds.flow_contract import intent_review, confirm_intent
            if intent_review(source):
                blocked = compile_scene(source, delivery=True)
                self.assertIn("INTENT_CONFIRMATION_REQUIRED", [i["code"] for i in blocked["issues"]])
                source = confirm_intent(source)
            compiled = compile_scene(source, delivery=True)
            self.assertTrue(compiled["ok"], compiled["issues"])
            proc = isolated("""
import json
from ds.scene_render import _sections, _prompt_blocks
from ds.compact_prompt import compact_prompt, layered_prompt
from ds.frame_visibility import project_frame
entry = json.load(sys.stdin)
visible, _ = project_frame(entry["scene"])
sections, model = _sections(visible)
assert sections and _prompt_blocks(sections, model, visible["fields"], scene_spec=visible)
print(json.dumps([layered_prompt(entry), compact_prompt(entry)], ensure_ascii=False))
assert "ds.compiler" not in sys.modules
assert "ds.cli" not in sys.modules
""", data=json.dumps(compiled, ensure_ascii=False))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout), [layered_prompt(compiled), compact_prompt(compiled)])

    def test_renderer_keeps_exact_facade_helpers_and_constants(self):
        from ds import compiler, scene_render
        for symbol in ("_format_value", "_continuity_for_prompt", "_format_gaze_projection",
                       "_format_global_visual_modes", "_sections", "_layout_preview",
                       "_prompt_blocks", "_assembled_prompt", "_FRAME_COLOR_LANGUAGE",
                       "_FRAME_MEDIUM_LANGUAGE", "_PRODUCTION_BLOCKS"):
            with self.subTest(symbol=symbol):
                self.assertIs(getattr(compiler, symbol), getattr(scene_render, symbol))


if __name__ == "__main__":
    unittest.main()
