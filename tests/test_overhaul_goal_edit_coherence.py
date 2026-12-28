"""An edit of goal is not authorization to deliver opposite stored facts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli


class GoalEditCoherenceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="ds-goal-edit-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def cli(self, *args, code=0):
        result = run_cli(*map(str, args), "--json")
        self.assertEqual(result.returncode, code, result.stdout[:1200] + result.stderr[:800])
        return json.loads(result.stdout)

    def source(self, text):
        return self.cli("create", text, "--scene-only")

    def strict(self, scene, code=0):
        return self.cli("compile", self.write("current.json", scene),
                        "--delivery", "--require-coordination", "--handoff", code=code)

    def assert_conflict(self, scene, path):
        result = self.strict(scene, code=2)
        self.assertIsNone(result["prompt"])
        self.assertEqual(result["prompt_scope"], "blocked")
        self.assertTrue(any(issue["code"] == "INTENT_HARD_CONFLICT" and issue["related_path"] == path
                            for issue in result["issues"]), result["issues"])

    def test_goal_only_round_revise_merge_block_until_actual_scene_replaced(self):
        source = self.source("女生在车站")
        path = self.write("source.json", source)
        goal = "女生在海边"
        for command, args in (
            ("round", ("--goal", goal)),
            ("revise", ("--changes", self.write("changes.json", {"goal": goal}))),
            ("merge", (self.write("overlay.json", {"fields": {}, "goal": goal}), "--replace-goal")),
        ):
            with self.subTest(command=command):
                draft = self.cli(command, path, *args)
                self.assertEqual(draft["fields"]["scene"]["value"], "在车站")
                self.assert_conflict(draft, "scene")
                # A second independent round must not launder the mismatch.
                again = self.cli("round", self.write("draft.json", draft), "--goal", goal)
                self.assert_conflict(again, "scene")
                repaired = self.cli("revise", self.write("draft.json", draft), "--changes",
                                    self.write("repair.json", {"scene": "在海边", "goal": goal}))
                accepted = self.strict(repaired)
                self.assertIn("海边", accepted["prompt"])
                self.assertNotIn("车站", accepted["prompt"])
                self.assertEqual(repaired["fields"]["aspect_ratio"]["value"], source["fields"]["aspect_ratio"]["value"])
                self.assertEqual(repaired["fields"]["framing"]["value"], source["fields"]["framing"]["value"])

    def test_accept_prose_does_not_waive_physical_mismatch(self):
        source = self.source("女生在车站，背靠立柱")
        self.assertEqual(source["provenance"]["intent_review"]["state"], "pending")
        draft = self.cli("round", self.write("source.json", source), "--goal", "女生在海边")
        blocked = self.cli("confirm-intent", self.write("draft.json", draft),
                           "--accept-prose", code=2)
        self.assertEqual(blocked["error"]["code"], "intent_delivery_blocked")
        self.assert_conflict(draft, "scene")

    def test_edited_style_and_geometric_claims_cannot_be_delivered_with_old_values(self):
        source = self.source("女生在车站，纪实摄影，竖幅9:16")
        path = self.write("source.json", source)
        for goal, field in (("女生在车站，风格：水彩插画", "style"),
                            ("女生在车站，竖幅4:5", "aspect_ratio")):
            with self.subTest(field=field):
                result = self.cli("revise", path, "--changes", self.write("change.json", {"goal": goal}))
                self.assert_conflict(result, field)
        # A direct, correctly authorized style edit needs no speculative crop.
        changes = {"goal": "女生在车站，风格：水彩插画", "style": "水彩插画"}
        repaired = self.cli("revise", path, "--changes", self.write("style.json", changes))
        self.assertEqual(repaired["fields"]["layout"]["value"], source["fields"]["layout"]["value"])
        self.assertEqual(repaired["fields"]["aspect_ratio"], source["fields"]["aspect_ratio"])
        self.assertIn("水彩插画", self.strict(repaired)["prompt"])
        source["fields"]["style"]["locked"] = True
        blocked = self.cli("revise", self.write("locked.json", source), "--changes",
                           self.write("style.json", changes), code=2)
        self.assertEqual(blocked["error"]["code"], "locked_field")

    def test_relocate_resolves_draft_without_unlocking_cast_or_changing_frame(self):
        source = self.source("女生在车站")
        source["fields"]["subjects.a.appearance"]["locked"] = True
        draft = self.cli("revise", self.write("source.json", source), "--changes",
                         self.write("goal.json", {"goal": "女生在海边"}))
        self.assert_conflict(draft, "scene")
        draft_path = self.write("draft.json", draft)
        required = self.cli("relocate", draft_path)["required"]
        plan = {"goal": "女生在海边", "scene": "在海边",
                "decisions": {row["path"]: "keep" for row in required}}
        # Explicitly replace the previous site's environmental decisions.
        plan["decisions"].update({"palette": {"replace": "海面蓝灰与自然肤色"},
                                  "light": {"replace": "海边现有的柔和侧光"},
                                  "depth": {"replace": "近处海岸与远处水面形成自然纵深"}})
        after = self.cli("relocate", draft_path, "--plan", self.write("relocation.json", plan))
        prompt = self.strict(after)["prompt"]
        self.assertIn("海边", prompt)
        self.assertNotIn("车站", prompt)
        self.assertEqual(after["fields"]["subjects.a.appearance"], source["fields"]["subjects.a.appearance"])
        self.assertEqual(after["fields"]["layout"], source["fields"]["layout"])
        # Changing back to the original prose still requires actual scene
        # reconciliation; equality with the first original_goal is no waiver.
        reverted = self.cli("revise", self.write("new-scene.json", after), "--changes",
                            self.write("revert.json", {"goal": "女生在车站"}))
        self.assert_conflict(reverted, "scene")

    def test_ratio_goal_edit_does_not_authorize_automatic_cropping(self):
        source = self.source("女生在车站，竖幅9:16")
        draft = self.cli("revise", self.write("source.json", source), "--changes",
                         self.write("ratio-goal.json", {"goal": "女生在车站，竖幅4:5"}))
        self.assert_conflict(draft, "aspect_ratio")
        scene_path = self.write("draft.json", draft)
        before = scene_path.read_bytes()
        blocked = self.cli("reframe", scene_path, "--ratio", "4:5", "--plan", code=2)
        self.assertEqual(blocked["error"]["code"], "REFRAME_NO_SAFE_CROP")
        self.assertEqual(scene_path.read_bytes(), before)
        self.assertNotIn("scene", blocked)
        self.assertEqual(draft["fields"]["layout"], source["fields"]["layout"])

    def test_registered_location_span_is_not_truncated_by_open_noun_fallback(self):
        from ds.scene_context import _goal_location_claims, _location_evidence
        from test_style_presets import candid_case
        source, _ = candid_case()
        goal = source["goal"]
        # The open noun morphology stops at 屋 but the planner already owns
        # the longer registered place 屋顶. Strict admission must use that
        # same literal boundary before declaring an incompatible scene.
        self.assertEqual(_goal_location_claims(goal), [("在雨后屋顶", {"屋顶"})])
        self.assertEqual(_location_evidence(goal), {"屋顶"})
        self.assertEqual(_goal_location_claims("女生在屋顶收衣服"), [("在屋顶", {"屋顶"})])
        source["provenance"] = {"original_goal": goal}
        self.assertTrue(self.strict(source)["ok"])
        # A real site mismatch is still a hard error, not a fuzzy exemption.
        source["fields"]["scene"]["value"] = "湿润车站，一条晾衣绳和一件白衬衫"
        blocked = self.strict(source, code=2)
        issue = next(i for i in blocked["issues"] if i["code"] == "INTENT_HARD_CONFLICT")
        self.assertEqual(issue["related_path"], "scene")
        self.assertEqual(issue["conflicts"][0]["values"][0], "在雨后屋顶")
        self.assertIsNone(blocked["prompt"])

    def test_scene_alias_enclosing_location_and_nonphysical_mentions_stay_valid(self):
        source = self.source("女生在海边")
        path = self.write("source.json", source)
        for goal in ("女生在海岸", "女生在海边的车站", "女生在海边，背景是车站的海报",
                     "女生在海边，书页上写着“在车站”", "女生在车站主题海报中",
                     "如果女生在车站", "女生想起车站"):
            with self.subTest(goal=goal):
                scene = self.cli("round", path, "--goal", goal)
                issues = self.cli("validate", self.write("draft.json", scene), "--delivery",
                                  code=2 if scene.get("provenance", {}).get("intent_review", {}).get("state") == "pending" else 0)["issues"]
                self.assertFalse(any(issue["code"] == "INTENT_HARD_CONFLICT" for issue in issues), issues)


if __name__ == "__main__":
    unittest.main()
