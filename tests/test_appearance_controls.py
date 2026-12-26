from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from ds.cli import main
from ds.compiler import compile_scene, scene_schema
from ds.workflow import WorkflowError, merge_scenes, revise_scene, variants
from test_compiler import add_subject, field, make_scene


_CONTROLS = {
    "iris_color": ("ds-27-iris-color", {"base_color": "灰绿"}),
    "skin_finish": ("ds-27-skin-finish", {"roughness": "细密自然纹理，不磨平"}),
    "skin_tone": ("ds-27-skin-tone", {"depth": "中深", "undertone": "橄榄调"}),
    "hair_style": ("ds-27-hair-style", {"length": "及腰", "bangs": "无刘海"}),
    "hair_color": ("ds-27-hair-color", {"base_color": "深自然棕", "highlights": "无另加挑染"}),
}
_DETAIL = "atl-24-c3831e358467"


def scene():
    value = make_scene("portrait")
    add_subject(value, "a")
    add_subject(value, "b")
    for identity in ("a", "b"):
        value["fields"][f"subjects.{identity}.appearance"] = field("椭圆脸、鼻梁线条自然")
    value["fields"]["interaction"] = field("两人在桌边交换信封")
    return value


class AppearanceControlsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def document(self, name, obj):
        path = self.folder / (name + ".json")
        path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def run_cli(self, *args, status=0):
        stream = io.StringIO()
        with redirect_stdout(stream):
            exit_code = main(args)
        output = json.loads(stream.getvalue())
        self.assertEqual(exit_code, status, output if exit_code != status else None)
        return output

    def apply(self, value, identity, params=None, *, status=0):
        args = ["method", "apply", self.document("scene", value), identity, "--subject", "a"]
        if params is not None:
            args.extend(["--params", self.document("params", params)])
        return self.run_cli(*args, status=status)

    def test_new_knobs_are_selectable_through_schema_coverage_and_list(self):
        schema = scene_schema()
        coverage = {x["dimension"]: x for x in self.run_cli("method", "coverage")}
        for axis, (identity, values) in _CONTROLS.items():
            with self.subTest(axis=axis):
                self.assertIn(axis, schema["optional_subject_attributes"])
                self.assertEqual(coverage[axis]["coverage"], "selectable")
                self.assertIn(identity, [x["id"] for x in self.run_cli("method", "list", "--dimension", axis)])
                item = self.run_cli("method", "schema", identity)
                self.assertEqual(item["target"], f"subjects.{{subject}}.{axis}")
                for key, value in values.items():
                    self.assertIn(value, item["params"][key]["choices"])
        self.assertIn(_DETAIL, [x["id"] for x in self.run_cli("method", "list", "--dimension", "局部标记")])
        for query, field_name in (("虹膜", "iris_color"), ("肤质", "skin_finish"), ("发型细化", "hair_style")):
            rows = self.run_cli("method", "list", "--dimension", query)
            self.assertEqual([x["id"] for x in rows], [_CONTROLS[field_name][0]])
        self.assertEqual(len(self.run_cli("method", "list", "--dimension", "视线")), 10)
        self.assertEqual(self.run_cli("method", "list", "--dimension", "眼神"), [])

    def test_disjoint_compose_paths_all_project_and_leave_baseline_semantics_intact(self):
        original = scene()
        choices = [{"id": identity, "subject": "a", "params": opts} for identity, opts in _CONTROLS.values()]
        base = self.document("base", original)
        first = self.run_cli("method", "compose", base, "--selections", self.document("selection", {"selections": choices}))
        reverse = self.run_cli("method", "compose", base, "--selections", self.document("reverse", {"selections": choices[::-1]}))
        self.assertEqual(first, reverse)
        changed = set(first["fields"]) - original["fields"].keys()
        self.assertEqual(changed, {f"subjects.a.{axis}" for axis in _CONTROLS})
        for old, entry in original["fields"].items():
            self.assertEqual(first["fields"][old], entry)
        for style in ("full", "compact", "legacy"):
            compiled = self.run_cli("compile", self.document("composed", first), "--prompt-style", style, "--json")
            for cue in ("灰绿", "细密自然纹理", "中深", "及腰", "深自然棕"):
                self.assertIn(cue, compiled["prompt"])
            self.assertEqual({s["path"] for s in compiled["sections"]} & changed, changed)
            self.assertNotIn("雀斑", compiled["prompt"])
            if style != "legacy":
                labels = ("虹膜颜色", "肤色深浅与底调", "皮肤微质感", "发型结构", "发色")
                lines = compiled["prompt"].splitlines()
                self.assertTrue(all(any(line.startswith(f"{label} a：") for line in lines) for label in labels))
                self.assertFalse(any(line.startswith("外貌细节 a：") for line in lines))

    def test_freckles_default_none_does_not_erase_authored_marks_or_skin_texture(self):
        base = scene()
        first = self.apply(base, _DETAIL)
        path = "subjects.a.skin_detail"
        self.assertNotIn("稀疏细小雀斑", first["fields"][path]["value"])
        self.assertIn("不新增", first["fields"][path]["value"])
        schema = self.run_cli("method", "schema", _DETAIL)
        self.assertEqual(schema["params"]["pattern"]["default"], "无")
        neutral = self.run_cli("method", "render", _DETAIL)
        custom_off = self.run_cli("method", "render", _DETAIL, "--params", self.document("custom-off", {
            "pattern": "无", "placement": "不生效位置", "spread": 40, "contrast": 22,
        }), status=2)
        self.assertEqual(custom_off["error"]["code"],"INACTIVE_PARAMETER")
        for absent in ("%","不生效位置","鼻梁上缘","none"):
            self.assertNotIn(absent, neutral["instruction"])
        self.assertNotIn("稀疏细小雀斑", schema["params"]["pattern"]["choices"])
        rejected = self.apply(base, _DETAIL, {"pattern": "稀疏细小雀斑"}, status=2)
        self.assertIn("error", rejected)
        # Existing saved authoring data from the previous catalog can still be
        # reset by the original method's off switch, without affecting identity.
        explicit = scene()
        explicit["fields"][path] = field("在鼻梁呈现稀疏细小雀斑", source=f"method:{_DETAIL}")
        finish = self.apply(explicit, _CONTROLS["skin_finish"][0], {"finish":"自然半哑光"})
        off = self.apply(finish, _DETAIL, {"pattern": "无"})
        self.assertNotIn("稀疏细小雀斑", off["fields"][path]["value"])
        self.assertEqual(off["fields"]["subjects.a.skin_finish"], finish["fields"]["subjects.a.skin_finish"])
        base["fields"][path] = field("作者已定：右脸数粒小雀斑", source="manual")
        self.assertEqual(self.apply(base, _DETAIL)["fields"][path], base["fields"][path])

    def test_duplicate_appearance_selections_cannot_append_and_parent_locks_apply(self):
        base = scene()
        base["fields"]["subjects.a.appearance"]["locked"] = True
        failure = self.apply(base, _CONTROLS["iris_color"][0], {"base_color":"灰绿"}, status=2)
        self.assertEqual(failure["error"]["code"], "locked_field")
        self.assertEqual(failure["error"]["related_path"], "subjects.a.appearance")
        self.assertNotIn("subjects.a.skin_detail", self.apply(base, _DETAIL)["fields"])
        unlocked = scene()
        chosen = {"id":_CONTROLS["iris_color"][0], "subject":"a", "params":{"base_color":"灰绿"}}
        opts = {"selections": [chosen, {**chosen, "append": True}]}
        failure = self.run_cli("method", "compose", self.document("base", unlocked), "--selections", self.document("opts", opts), status=2)
        self.assertEqual(failure["error"]["code"], "method_compose_overlap")
        base = scene()
        base["production"] = {"cast": {"a": {"id": "hero-a", "revision": 1, "hair": "深棕长发", "fixed": ["hair"]}}}
        self.assertEqual(self.apply(base, _CONTROLS["hair_color"][0], {"base_color":"银灰"}, status=2)["error"]["code"], "locked_field")
        self.assertIn("subjects.a.iris_color", self.apply(base, _CONTROLS["iris_color"][0], {"base_color":"灰绿"})["fields"])

    def test_workflow_cannot_bypass_semantic_appearance_locks(self):
        base = scene()
        base["fields"]["subjects.a.hair"]["locked"] = True
        base["fields"]["subjects.a.hair_color"] = field("深棕", "variable")
        scoped = "subjects.a.hair_color"
        for action in (
            lambda: revise_scene(base, {scoped:"浅棕"}),
            lambda: merge_scenes(base, {"fields":{scoped:field("浅棕")}}),
            lambda: merge_scenes(base, {"fields":{scoped:field(None, "not_applicable")}}),
            lambda: variants(base, {scoped:["浅棕"]}, count=1, seed=1),
        ):
            with self.assertRaises(WorkflowError):
                action()
        self.assertEqual(base["fields"][scoped]["value"], "深棕")

    def test_series_plan_accepts_independent_appearance_methods_per_shot(self):
        base = scene()
        original = compile_scene(base)
        choices = [
            {"id":"ds-27-iris-color", "subject":"a", "params":{"base_color":"灰绿"}},
            {"id":"ds-27-hair-color", "subject":"b", "bundle":True},
        ]
        beats = {"beats":[{"id":"one","purpose":"两人交换信封","selections":choices}]}
        result = self.run_cli("series-plan", self.document("series", base),
                              "--beats", self.document("beats", beats), "--json")
        rendered = json.dumps(result, ensure_ascii=False)
        self.assertIn("灰绿", rendered)
        self.assertIn("深自然棕", rendered)
        self.assertNotIn("灰绿", original["prompt"])


if __name__ == "__main__":
    unittest.main()
