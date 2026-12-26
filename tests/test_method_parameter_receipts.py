"""Selection provenance follows actual CLI transactions, never inferred prose."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from tests.test_method_cli import ROOT, run
from ds.methods import render_method
from ds.method_parameter_receipts import trusted_method_parameter_sources
from ds.scene_context import provenance_issues

METHOD = "atl-05-c808a8a8d8cf"
PATH = "light"


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        self.rendered = render_method(METHOD)
        self.assertEqual(self.rendered["target"], PATH)

    def apply(self, scene=None, params=None, append=False):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["method", "apply", "-", METHOD, "--json"]
            if params is not None:
                file = Path(tmp) / "params.json"
                file.write_text(json.dumps(params))
                args += ["--params", str(file)]
            if append:
                args += ["--append"]
            code, result = run(*args, data=json.dumps(scene or self.scene))
            self.assertEqual(code, 0, result)
        return result

    def test_real_default_and_explicit_same_value(self):
        default = self.apply()
        key, value = next(iter(self.rendered["parameters"].items()))
        explicit = self.apply(params={key: value})
        self.assertEqual(default["fields"][PATH], explicit["fields"][PATH])
        self.assertEqual(trusted_method_parameter_sources(default, PATH)[key], "catalog_default")
        self.assertEqual(trusted_method_parameter_sources(explicit, PATH)[key], "explicit")
        self.assertEqual(provenance_issues(default), [])
        code, validation = run("validate", "-", "--strict", "--json", data=json.dumps(default))
        self.assertEqual(code, 0, validation)
        self.assertTrue(validation["ok"])
        returned = trusted_method_parameter_sources(default, PATH)
        returned[key] = "explicit"
        self.assertEqual(trusted_method_parameter_sources(default, PATH)[key], "catalog_default")

    def test_stale_author_locked_old_and_forged_source(self):
        applied = self.apply()
        for change in ("locked", "author", "stale", "old", "forged"):
            with self.subTest(change=change):
                changed = copy.deepcopy(applied)
                entry = changed["fields"][PATH]
                if change == "locked":
                    entry["locked"] = True
                elif change == "author":
                    entry["source"] = "user"
                elif change == "stale":
                    entry["value"] += "；其他说明"
                elif change == "old":
                    changed.pop("provenance")
                else:
                    changed["provenance"]["method_parameter_receipts"][PATH]["entry_digest"] = "0" * 64
                self.assertIsNone(trusted_method_parameter_sources(changed, PATH))
        forged = copy.deepcopy(applied)
        forged["provenance"]["method_parameter_receipts"][PATH]["parameter_sources"] = {"bogus": "default"}
        self.assertIsNone(trusted_method_parameter_sources(forged, PATH))
        self.assertTrue(provenance_issues(forged))

    def test_append_replay_preserves_current_receipt(self):
        applied = self.apply()
        self.assertEqual(self.apply(applied, append=True), applied)
        key, value = next(iter(self.rendered["parameters"].items()))
        replay = self.apply(applied, params={key: value}, append=True)
        self.assertEqual(replay["fields"], applied["fields"])
        self.assertEqual(trusted_method_parameter_sources(replay, PATH)[key], "explicit")
        self.assertEqual(self.apply(replay, append=True), replay)

    def test_real_compose_choose_and_goal_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "scene.json"
            source.write_text(json.dumps(self.scene))
            selection = Path(tmp) / "selection.json"
            selection.write_text(json.dumps({"selections": [{"id": METHOD}]}))
            code, composed = run("method", "compose", str(source), "--selections", str(selection), "--json")
            self.assertEqual(code, 0, composed)
            self.assertEqual(composed, self.apply())
            self.assertEqual(composed["goal"], self.scene["goal"])
            self.assertEqual(composed["provenance"]["original_goal"], self.scene["goal"])
            code, report = run("recommend", str(source), "--method", METHOD, "--json")
            self.assertEqual(code, 0, report)
            self.assertEqual(report["status"], "ready", report)
            saved = Path(tmp) / "report.json"
            saved.write_text(json.dumps(report))
            code, selected = run("choose", str(saved), "--id", METHOD, "--scene", str(source), "--json")
            self.assertEqual(code, 0, selected)
            self.assertIsNotNone(trusted_method_parameter_sources(selected, PATH))
            self.assertEqual(selected["goal"], self.scene["goal"])
            self.assertEqual(provenance_issues(selected), [])

    def test_appending_distinct_recipe_disables_projection(self):
        applied = self.apply()
        alternate = {"selections": [{"id": METHOD, "params": {"key_side": "画面右侧"}, "append": True}]}
        # Pick a registered enum alternate rather than relying on translated labels.
        from ds.methods import load_methods
        record = load_methods()[METHOD]
        key, spec = next((k, v) for k, v in record["params"].items() if v["type"] == "enum")
        alternate["selections"][0]["params"] = {key: next(v for v in spec["choices"] if v != spec["default"])}
        with tempfile.TemporaryDirectory() as tmp:
            selection = Path(tmp) / "selection.json"
            selection.write_text(json.dumps(alternate))
            code, appended = run("method", "compose", "-", "--selections", str(selection), "--json", data=json.dumps(applied))
            self.assertEqual(code, 0, appended)
            self.assertIn(" + ", appended["fields"][PATH]["source"])
            self.assertIsNone(trusted_method_parameter_sources(appended, PATH))

    def test_existing_goal_and_intent_receipts_are_unchanged(self):
        self.scene["provenance"] = {
            "original_goal": "先前的原始要求",
            "goal_review": [],
            "intent_review": {"goal": self.scene["goal"], "state": "accepted", "questions": ["已确认"]},
        }
        result = self.apply()
        self.assertEqual(result["goal"], self.scene["goal"])
        for key, value in self.scene["provenance"].items():
            self.assertEqual(result["provenance"][key], value)
        self.assertEqual(provenance_issues(result), [])
