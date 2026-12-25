"""Direction-owned default lifecycle and the actual registry write contract."""
from copy import deepcopy
import json
import unittest

from ds.assets import asset_coverage, load_asset_catalog
from ds.create import create_portraits
from ds.directions import apply_direction, list_directions, switch_direction
from ds.workflow import WorkflowError
from test_cli import run_cli


def cli(*args, scene=None):
    p = run_cli(*args, "--json", data=json.dumps(scene, ensure_ascii=False) if scene is not None else None)
    return p.returncode, json.loads(p.stdout)


class DirectionLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.iso = create_portraits("女生在海边", direction="isometric-diorama")["options"][0]["scene"]

    def test_switch_retires_exact_unlocked_direction_projection_in_actual_cli(self):
        scene = deepcopy(self.iso)
        before = deepcopy(scene)
        self.assertEqual(scene["fields"]["focus"]["source"], "direction:isometric-diorama")
        code, switched = cli("switch-direction", "-", "--direction", "natural-snapshot", scene=scene)
        self.assertEqual(code, 0, switched)
        self.assertEqual(scene, before)
        after = switched["scene"]
        self.assertIn("focus", switched["retired"])
        self.assertNotIn("focus", after["fields"])
        for path in ("layout", "scene", "subjects.a.appearance", "aspect_ratio"):
            self.assertEqual(after["fields"][path], scene["fields"][path])
        code, result = cli("compile", "-", "--delivery", "--require-coordination",
                           "--prompt-style", "compact", "--handoff", scene=after)
        self.assertEqual(code, 0, result)
        self.assertNotIn("正交投影", result["prompt"])
        self.assertIn("真实生活摄影", result["prompt"])

    def test_unknown_projection_ownership_does_not_destroy_authored_or_mixed_focus(self):
        for mode in ("author", "mixed", "locked", "fixed", "variable"):
            with self.subTest(mode=mode):
                scene = deepcopy(self.iso)
                row = scene["fields"]["focus"]
                if mode == "author":
                    row["source"] = "author:projection"
                elif mode == "mixed":
                    row["value"]["description"] = "远端人物轮廓清楚"
                elif mode == "locked":
                    row["locked"] = True
                elif mode == "fixed":
                    scene.setdefault("coherence", {}).setdefault("fixed", {})["focus"] = deepcopy(row["value"])
                else:
                    row["status"] = "variable"
                before = deepcopy(scene)
                report = switch_direction(scene, "natural-snapshot")
                self.assertEqual(scene, before)
                self.assertEqual(report["scene"]["fields"]["focus"], row)
                self.assertNotIn("focus", report["retired"])
                self.assertIn("focus", {r["path"] for r in report.get("review_required", [])})
                if mode == "fixed":
                    self.assertEqual(report["scene"]["coherence"]["fixed"]["focus"], row["value"])

    def test_author_focus_receives_projection_without_claiming_whole_row_ownership(self):
        brief = {"direction": "isometric-diorama", "fields": {
            "focus": {"status": "specified", "source": "author", "value": {"description": "主体轮廓清楚"}}}}
        before = deepcopy(brief)
        seeded = apply_direction(brief)
        self.assertEqual(brief, before)
        row = seeded["fields"]["focus"]
        self.assertEqual(row["source"], "author")
        self.assertEqual(row["value"]["description"], "主体轮廓清楚")
        self.assertEqual(row["value"]["controls"]["projection"]["model"], "orthographic")
        scene = deepcopy(self.iso)
        scene["fields"]["focus"] = row
        after = switch_direction(scene, "natural-snapshot")
        self.assertEqual(after["scene"]["fields"]["focus"], row)
        self.assertIn("focus", {r["path"] for r in after.get("review_required", [])})

    def test_user_fixed_nonfixed_direction_field_is_never_retired(self):
        scene = deepcopy(self.iso)
        light = deepcopy(scene["fields"]["light"])
        scene["coherence"]["fixed"]["light"] = deepcopy(light["value"])
        before = deepcopy(scene)
        after = switch_direction(scene, "natural-snapshot")
        self.assertEqual(scene, before)
        self.assertNotIn("light", after["retired"])
        self.assertEqual(after["scene"]["fields"]["light"], light)
        self.assertEqual(after["scene"]["coherence"]["fixed"]["light"], light["value"])

    def test_bare_or_stale_style_sources_do_not_activate_format_or_switch(self):
        scene = deepcopy(self.iso)
        for label in ("epic-widescreen", "direction:epic-widescreen"):
            with self.subTest(label=label):
                sample = deepcopy(scene)
                sample["fields"]["style"]["source"] = label
                code, report = cli("validate", "-", "--delivery", scene=sample)
                self.assertEqual(code, 0, report)
                with self.assertRaises(WorkflowError) as error:
                    switch_direction(sample, "natural-snapshot")
                self.assertEqual(error.exception.code, "direction_switch_source")
        sample = deepcopy(scene)
        sample["fields"]["style"]["source"] = "isometric-diorama"
        code, report = cli("switch-direction", "-", "--direction", "natural-snapshot", scene=sample)
        self.assertEqual(code, 2, report)
        self.assertEqual(report["error"]["code"], "direction_switch_source")

    def test_direction_owned_format_is_still_enforced(self):
        from ds.directions import direction_format_issues
        sample = apply_direction({"direction": "epic-widescreen", "fields": {}})
        sample["fields"]["aspect_ratio"]["value"] = "4:5"
        self.assertIn("DIRECTION_FORMAT_CONFLICT", {r["code"] for r in direction_format_issues(sample)})

    def test_all_directions_expose_actual_possible_writes_and_coverage_counts(self):
        extras = {"isometric-diorama": {"focus"}, "epic-widescreen": {"aspect_ratio"}}
        report = asset_coverage(load_asset_catalog())
        rows = {row["dimension"]: row for row in report["dimensions"]}
        self.assertEqual(rows["focus"]["direction_ids"], ["isometric-diorama"])
        self.assertEqual(rows["aspect_ratio"]["direction_ids"], ["epic-widescreen"])
        self.assertEqual(rows["focus"]["direction_write_modes"], {"isometric-diorama": "merge_projection"})
        self.assertEqual(rows["aspect_ratio"]["direction_write_modes"], {"epic-widescreen": "wide_ratio_default"})
        code, detailed = cli("directions", "--writes")
        self.assertEqual(code, 0, detailed)
        self.assertEqual(detailed, list_directions(include_writes=True))
        self.assertTrue(all("writes" not in row for row in list_directions()))
        for direction in detailed:
            with self.subTest(direction=direction["id"]):
                identity = direction["id"]
                expected = set(direction["fields"]) | extras.get(identity, set())
                seeded = apply_direction({"direction": identity, "fields": {}})
                self.assertEqual(set(seeded["fields"]), expected)
                self.assertEqual(set(direction["writes"]), expected)
                for path in expected:
                    self.assertIn(identity, rows[path]["direction_ids"])
        for axis, ident in (("focus", "isometric-diorama"), ("aspect_ratio", "epic-widescreen")):
            with self.subTest(axis=axis):
                code, actual = cli("assets", "coverage", "--dimension", axis)
                self.assertEqual(code, 0, actual)
                self.assertEqual(actual["coverage"]["direction_ids"], [ident])

    def test_switch_keeps_current_ratio_even_if_seeded_by_old_direction(self):
        scene = create_portraits("女生在海边", direction="epic-widescreen")["options"][0]["scene"]
        self.assertEqual(scene["fields"]["aspect_ratio"]["value"], "16:9")
        self.assertEqual(scene["fields"]["aspect_ratio"]["source"], "direction:epic-widescreen")
        before = deepcopy(scene)
        switched = switch_direction(scene, "natural-snapshot")
        self.assertEqual(scene, before)
        self.assertEqual(switched["scene"]["fields"]["aspect_ratio"], scene["fields"]["aspect_ratio"])
        self.assertEqual(switched["scene"]["fields"]["layout"], scene["fields"]["layout"])
        self.assertNotIn("aspect_ratio", switched["retired"])
