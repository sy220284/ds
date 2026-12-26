"""Five independent, sparse static facial structure axes."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.assets import apply_assets, list_assets, load_asset_catalog
from ds.compiler import compile_scene
from ds.methods import method_schema, render_method
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

AXES = {
    "face_shape": ("脸型", "脸型轮廓", "outline", "下巴末端", "chin"),
    "lip_shape": ("唇形", "上唇轮廓", "upper_outline", "唇缘横向宽度", "width"),
    "brow_shape": ("眉形", "眉线走向", "line", "眉尾形态", "tail"),
    "nose_shape": ("鼻型", "鼻背线条", "bridge", "鼻尖形态", "tip"),
    "eye_shape": ("基础眼型", "眼裂基础轮廓", "outline", "眼睑褶线结构", "lid_fold"),
}


def method(axis):
    return "ds-28-" + axis.replace("_", "-")


def scene():
    s = make_scene("portrait")
    for who in ("a", "b"):
        add_subject(s, who)
        s["fields"][f"subjects.{who}.appearance"] = field("虚构成年人，保留既定人物设定")
    s["fields"]["interaction"] = field({"participants":["a", "b"],"description":"在窗边并肩观察杯子"})
    s["fields"]["subjects.a.iris_color"] = field("雾棕虹膜")
    s["fields"]["subjects.a.mouth_expression"] = field("嘴角在这一刻微扬")
    return s


class FacialStructureTests(unittest.TestCase):
    def test_assets_are_discoverable_distinct_and_independently_composable(self):
        catalog = load_asset_catalog()
        picks = []
        for axis, (query, label, knob, alternate_label, alternate) in AXES.items():
            matches = list_assets(catalog, dimension=query)
            self.assertEqual(len(matches), 8, (axis, matches))
            self.assertEqual({row["target"] for row in matches}, {f"subjects.{{subject}}.{axis}"})
            self.assertEqual(len({row["value"][label] for row in matches}), 8)
            schema = method_schema(method(axis))
            for row in matches:
                self.assertFalse(row.get("patches"), row["id"])
                for key, spec in schema["params"].items():
                    self.assertIn(row["value"][spec["label"]], spec["choices"], (axis, key, row["id"]))
                rendered = compile_scene(apply_assets(scene(), [{"id": row["id"], "subject": "a"}], catalog))
                self.assertTrue(rendered["ok"], (row["id"], rendered["issues"]))
                self.assertIn(row["value"][label], rendered["prompt"])
            picks.append({"id": matches[0]["id"], "subject": "a"})
        before = scene()
        after = apply_assets(before, picks, catalog)
        changed = {key for key in set(before["fields"]) | set(after["fields"])
                   if before["fields"].get(key) != after["fields"].get(key)}
        self.assertEqual(changed, {f"subjects.a.{axis}" for axis in AXES})
        self.assertEqual(set(after["fields"]) - set(before["fields"]), changed)

    def test_no_parameters_make_noop_and_one_selected_knob_is_sparse(self):
        for axis, (_, label, knob, alternate_label, _) in AXES.items():
            identity = method(axis)
            blank = render_method(identity)
            self.assertEqual(blank["parameters"], {})
            self.assertEqual(blank["field_values"], {})
            options = method_schema(identity)["params"][knob]["choices"]
            one = render_method(identity, {knob: options[-1]})
            self.assertEqual(one["parameters"], {knob: options[-1]})
            self.assertEqual(one["field_values"], {label: options[-1]})
            self.assertNotIn(alternate_label, one["instruction"])
            bundled = render_method(identity, bundle=True)
            self.assertEqual(set(bundled["parameters"]), set(method_schema(identity)["params"]))
            self.assertEqual(bundled["parameter_mode"], "bundle")

    def test_single_knob_after_asset_preserves_sibling_features_and_actual_cli_output(self):
        catalog = load_asset_catalog()
        before = scene()
        picks = [{"id": list_assets(catalog, dimension=axis)[0]["id"], "subject": "a"} for axis in AXES]
        start = apply_assets(before, picks, catalog)
        with TemporaryDirectory() as folder:
            for axis, (_, _, _, sibling_label, knob) in AXES.items():
                with self.subTest(axis=axis):
                    path = f"subjects.a.{axis}"
                    old = start["fields"][path]["value"]
                    parameter = method_schema(method(axis))["params"][knob]
                    setting = next(value for value in parameter["choices"] if value != old[sibling_label])
                    params = Path(folder) / "params.json"
                    params.write_text(json.dumps({knob: setting},ensure_ascii=False), encoding="utf-8")
                    status, new = run("method","apply","-",method(axis),"--subject","a","--params",str(params),
                                      "--json",data=json.dumps(start,ensure_ascii=False))
                    self.assertEqual(status, 0, new)
                    self.assertEqual(new["fields"][path]["value"], {**old, sibling_label: setting})
                    self.assertTrue(new["fields"][path]["source"].startswith(f"method:{method(axis)};"))
                    self.assertEqual({k for k,v in new["fields"].items() if v != start["fields"][k]}, {path})
                    for style in ("full", "compact", "legacy"):
                        status, compiled = run("compile", "-", "--prompt-style", style, "--json",
                                               data=json.dumps(new,ensure_ascii=False))
                        self.assertEqual(status, 0, compiled)
                        self.assertIn(setting, compiled["prompt"])
                        self.assertNotIn(path, compiled["prompt"])
                        self.assertNotIn("parameter_sources", compiled["prompt"])

    def test_appearance_parent_and_cast_identity_preserve_actor_boundaries(self):
        catalog = load_asset_catalog()
        original = scene()
        for axis in AXES:
            asset = list_assets(catalog, dimension=axis)[0]["id"]
            for owner in ("appearance", "cast"):
                base = deepcopy(original)
                if owner == "appearance":
                    base["fields"]["subjects.a.appearance"]["locked"] = True
                else:
                    base["production"] = {"cast": {"a": {"id":"original-a","revision":1,
                                                           "face":"已有五官固定","fixed":["face"]}}}
                snapshot = deepcopy(base)
                with self.assertRaisesRegex(ValueError, "锁定") as denied:
                    apply_assets(base, [{"id":asset, "subject":"a"}], catalog)
                self.assertEqual(denied.exception.code, "asset_locked_field")
                self.assertEqual(base, snapshot)
                good = apply_assets(base, [{"id":asset, "subject":"b"}], catalog)
                self.assertIn(f"subjects.b.{axis}", good["fields"])
                self.assertNotIn(f"subjects.a.{axis}", good["fields"])

    def test_finer_lock_blocks_wide_face_override_but_leaves_other_static_axis_editable(self):
        catalog = load_asset_catalog()
        before = scene()
        before["fields"]["subjects.a.lip_shape"] = field({"上唇轮廓": "作者设定的自然唇峰"}, locked=True)
        snapshots = deepcopy(before)
        with self.assertRaises(ValueError) as denied:
            apply_assets(before, [{"id":"face-soft-oval", "subject":"a"}], catalog)
        self.assertEqual(denied.exception.code, "asset_locked_field")
        self.assertEqual(before, snapshots)
        nose = apply_assets(before, [{"id":"nose-shape-straight-rounded", "subject":"a"}], catalog)
        self.assertIn("subjects.a.nose_shape", nose["fields"])
        self.assertEqual(nose["fields"]["subjects.a.lip_shape"], snapshots["fields"]["subjects.a.lip_shape"])

    def test_empty_actual_cli_selection_and_bad_cross_axis_knob_do_not_write(self):
        before = scene()
        before["fields"]["subjects.a.appearance"]["locked"] = True
        raw = json.dumps(before, ensure_ascii=False)
        status, detached = run("method", "apply", "-", method("nose_shape"), "--subject", "a", "--json", data=raw)
        self.assertEqual(status, 0, detached)
        self.assertEqual(detached, before)
        status, incompatible = run("method", "render", method("eye_shape"), "--params", "-", "--json",
                                   data=json.dumps({"iris_color":"灰蓝"},ensure_ascii=False))
        self.assertEqual(status, 2, incompatible)
        self.assertEqual(incompatible["error"]["code"], "UNKNOWN_PARAMETER")
        self.assertNotIn("field_values", incompatible)
