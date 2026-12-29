"""Architecture and byte-exact behavioral characterization for B1.2.

Goldens in core_leaf_golden.json were captured on 91f031039cdccc284f775f9dc48c43a62b05079b
with Python 3.14.11 using the real CLI commands in this test, before extraction.
They cover public synthetic examples only. Intentional later contract changes must
update these expectations deliberately, not silently regenerate the goldens.
R19/R20: the eight saved scenes and handoff preserve semantic output except
the projection version. Schema intentionally changes the default aspect to 9:16
and documents the generated 1080×1920 delivery size.
R25: verified prior hashes against the pre-change checkout and compared full
JSON on each alias. Only projection version 7 -> 8 and the duplicate inner
pose caption in 00-portrait-single/16-layered-composition (and matching handoff)
change. Schema, scene facts, trace constraints, and blocked output are unchanged.
S6: verified all previous hashes and compared the corresponding JSON outputs.
Only projection version 8 -> 9 changes for these public examples; new create
regressions separately cover shadowing parser metadata and grouped prose.
Body-contact layout: compared the exact pre/post schema bytes; only the
body-contact scope description changes to explain explicitly bound disjoint
visible boxes. No other schema field or command behavior is regenerated.
"""

import ast
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]

LEAF_SYMBOLS = {
    "scene_contract": """
        _ACTIVE _STATUSES _PROFILES _REQUIRED_TOP_KEYS _TOP_KEYS _REF_ROLES _ENTRY_KEYS
        _SUBJECT_ATTRS _REQUIRED_SUBJECT_ATTRS _OPTIONAL_SUBJECT_ATTRS _EARLY _DIMENSIONS
        _BASE_REQUIRED _CORE_REQUIRED _COMMON_PATHS _VISUAL_SCENE_PATHS _VISUAL_DETAIL_PATHS
        _TYPED_CAMERA_PATHS _CAMERA_PATHS _CONSTRAINT_PATHS _BLOCK_LABELS _MODEL_LABELS
        _PROSE_KEYS _SUBJECT_PROMPT_LABELS _SUBJECT_ID _SUBJECT_RE _ALIAS_RE _ASPECT_RE
        _ASPECT_MAX_SIDE _ASPECT_MAX_RATIO _KEY_LABELS _active _known_path _field_label
        APPEARANCE_AXES BODY_MOTION_AXES WARDROBE_AXES SCENE_PRECISION_AXES
        VISUAL_REFERENCE_AXES FACE_MOTION_AXES
    """.split(),
    "json_values": "_is_text _sorted_keys _clone_json _meaningful".split(),
    "literal_text": """
        _PROSE_LITERALS _PROSE_BRACKETS _unquoted_characters _opening_clauses
        _remaining_goal _tidy_prose_boundaries _join_clauses
    """.split(),
}


class CoreLeafTests(unittest.TestCase):
    def test_fresh_leaf_imports_do_not_load_compiler_or_domains(self):
        result = subprocess.run(
            [sys.executable, "-c",
             "import sys; import ds.core.scene_contract, ds.core.json_values, ds.core.literal_text; "
             "print(sorted(name for name in sys.modules if name == 'ds' or name.startswith('ds.')))"],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(ast.literal_eval(result.stdout),
                         ["ds", "ds.core", "ds.core.json_values", "ds.core.literal_text", "ds.core.scene_contract", "ds.core.scene_types"])

    def test_no_upward_leaf_imports_including_delayed_ones(self):
        permitted = {"scene_contract": {"scene_types"}, "scene_types": {"json_values"}}
        for leaf in (*LEAF_SYMBOLS, "scene_types"):
            path = ROOT / "ds" / "core" / f"{leaf}.py"
            with self.subTest(leaf=leaf):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom):
                        if node.level or (node.module or "").split(".")[0] == "ds":
                            self.assertEqual(node.level, 1, ast.dump(node))
                            self.assertIn(node.module, permitted.get(leaf, set()), ast.dump(node))
                    elif isinstance(node, ast.Import):
                        self.assertFalse(any(alias.name.split(".")[0] == "ds" for alias in node.names), ast.dump(node))

    def test_compiler_compatibility_exports_are_same_objects(self):
        import ds.compiler as compiler

        self.assertEqual(compiler.__all__, ["compile_scene", "scene_schema", "validate_scene"])
        for module, names in LEAF_SYMBOLS.items():
            leaf = importlib.import_module(f"ds.{module}")
            for name in names:
                with self.subTest(module=module, name=name):
                    self.assertIs(getattr(compiler, name), getattr(leaf, name))

    def test_axis_tables_have_single_owner_and_compatible_domain_exports(self):
        from ds import scene_contract

        domain_axes = {
            "static_appearance": ("STATIC_APPEARANCE_AXES",),
            "appearance_controls": ("APPEARANCE_AXES",),
            "body_motion": ("BODY_MOTION_AXES",),
            "wardrobe_controls": ("WARDROBE_AXES",),
            "scene_precision": ("SCENE_PRECISION_AXES", "VISUAL_REFERENCE_AXES"),
            "facial_controls": ("FACE_MOTION_AXES",),
        }
        for module, axes in domain_axes.items():
            domain = importlib.import_module(f"ds.{module}")
            for axis in axes:
                with self.subTest(module=module, axis=axis):
                    self.assertIs(getattr(domain, axis), getattr(scene_contract, axis))

    def test_production_callers_take_primitives_from_leaves(self):
        moved = set().union(*map(set, LEAF_SYMBOLS.values()))
        for path in sorted((ROOT / "ds").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module in ("compiler", "ds.compiler"):
                    names = {alias.name for alias in node.names}
                    self.assertFalse(names & moved, f"{path.name}:{node.lineno}: {names & moved}")

    def test_json_cloning_bounds_and_exact_types(self):
        from ds.json_values import _clone_json, _is_text, _meaningful

        original = {"z": [False, 0, "", {"nested": "字"}], "a": None}
        cloned = _clone_json(original)
        self.assertEqual(cloned, original)
        self.assertEqual(list(cloned), ["a", "z"])
        cloned["z"][3]["nested"] = "改"
        self.assertEqual(original["z"][3]["nested"], "字")
        self.assertTrue(_is_text(""))
        self.assertFalse(_is_text("\ud800"))
        self.assertFalse(_is_text(1))
        self.assertTrue(_meaningful(False))
        self.assertTrue(_meaningful(0))
        self.assertFalse(_meaningful({"empty": [" ", None, {}]}))
        self.assertEqual(_clone_json(1 << 4095), 1 << 4095)

        class StrSubclass(str):
            pass

        for value in ("\ud800", {1: "x"}, {"\ud800": "x"}, float("inf"),
                      float("nan"), 1 << 4096, StrSubclass("x"), (1, 2)):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    _clone_json(value)
        nested = None
        for _ in range(32):
            nested = [nested]
        self.assertEqual(_clone_json(nested), nested)
        with self.assertRaisesRegex(ValueError, "32"):
            _clone_json([nested])
        cyclic = []
        cyclic.append(cyclic)
        with self.assertRaisesRegex(ValueError, "32"):
            _clone_json(cyclic)

    def test_path_grammar_labels_and_active_state(self):
        from ds.scene_contract import _active, _field_label, _known_path

        for path in ("subjects.0.hair", "subjects." + "a" * 48 + ".appearance",
                     "character.hair", "camera.lens_mm", "scene"):
            self.assertTrue(_known_path(path), path)
        for path in ("subjects." + "a" * 49 + ".appearance", "subjects.A.hair",
                     "subjects..hair", "character.age", "goal", "camera"):
            self.assertFalse(_known_path(path), path)
        self.assertEqual(_field_label("subjects.0.hair"), "0 的发型")
        self.assertEqual(_field_label("character.hair"), "主体的发型")
        self.assertEqual(_field_label("goal"), "画面目标")
        self.assertEqual(_field_label("future.path"), "future.path")
        for status in ("specified", "inherited", "variable"):
            self.assertTrue(_active({"status": status}))
        for status in ("unknown", "not_applicable"):
            self.assertFalse(_active({"status": status}))
        self.assertFalse(_active(None))

    def test_literal_scanning_offsets_and_guarded_clause_edits(self):
        from ds.literal_text import (
            _join_clauses, _opening_clauses, _remaining_goal, _tidy_prose_boundaries,
            _unquoted_characters,
        )

        for value, expected in (
            ("甲“题；字”乙（注，释）丙；", "甲乙丙；"),
            ("O'Neil", "ONeil"),
            ('甲"带\\"引号；"乙', "甲乙"),
            ("甲【乙（丙）丁】戊", "甲戊"),
            ("甲“未闭合；", "甲"),
        ):
            with self.subTest(value=value):
                visible = list(_unquoted_characters(value))
                self.assertEqual("".join(char for _, char in visible), expected)
                self.assertEqual([(i, value[i]) for i, _ in visible], visible)
        self.assertEqual([key for key, _ in _opening_clauses("甲；“乙；丙”。丁？")],
                         ["甲", "“乙；丙”", "丁？"])
        self.assertEqual(_remaining_goal("甲。乙？丙", "甲。乙！"), "乙？丙")
        self.assertEqual(_tidy_prose_boundaries("甲。；“乙。；”丙。; 丁"), "甲。“乙。；”丙。 丁")
        self.assertEqual(_join_clauses(["甲。", "乙", "丙"]), "甲。乙；丙")


class CoreLeafGoldenTests(unittest.TestCase):
    def test_public_cli_goldens_and_api_parity(self):
        from ds.compiler import compile_scene, scene_schema
        from ds.render.render_service import prepare_render_prompt

        golden = json.loads((ROOT / "tests" / "core_leaf_golden.json").read_text(encoding="utf-8"))
        env = os.environ.copy()
        env.pop("DS_CATALOG", None)
        env["PYTHONUTF8"] = "1"

        def run(args, expected, data=None):
            result = subprocess.run(
                [sys.executable, "-m", "ds", *args], cwd=ROOT, env=env,
                input=data, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, expected["exit"], result.stderr)
            self.assertEqual(result.stderr, b"")
            self.assertEqual(hashlib.sha256(result.stdout).hexdigest(), expected["sha256"])
            return json.loads(result.stdout)

        self.assertEqual(run(("schema", "--json"), golden["schema"]), scene_schema())
        for filename, styles in golden["scenes"].items():
            path = f"examples/{filename}"
            scene = json.loads((ROOT / path).read_text(encoding="utf-8"))
            for style, expected in styles.items():
                with self.subTest(scene=filename, style=style):
                    actual = run(("compile", path, "--delivery", "--prompt-style", style, "--json"), expected)
                    api = prepare_render_prompt(compile_scene(scene, delivery=True), style, None)
                    self.assertEqual(actual, api)
                    self.assertEqual(actual["prompt_style"], "unified")
        handoff = run(("compile", "examples/00-portrait-single.json", "--delivery", "--require-coordination",
                       "--prompt-style", "compact", "--handoff", "--json"), golden["handoff"])
        self.assertEqual(handoff["prompt_scope"], "delivery_admitted")
        self.assertFalse(handoff["backend_called"])
        run(("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--json"),
            golden["blocked"], '{"schema_version":1,"goal":"不完整的示例","profile":"portrait","fields":{}}'.encode())


if __name__ == "__main__":
    unittest.main()
