"""Goal controls may be revised only through their proven source spans."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.intent_planner import plan_intent
from ds.workflow import revise_scene, variants
from test_method_cli import run

TEXT = ("一位20岁女性，场景：屋顶，服装：白色半身裙，半身竖幅4:5，构图：人物偏左，"
        "光线：自然光，配色：米白暖灰，风格：纪实摄影，审美：自然，姿势：站立，"
        "表情：微笑，看向镜头，50mm平视自然光")


def fixture():
    plan = plan_intent(TEXT)
    return plan["candidates"][0]["scene"]


def changes_cli(command, source, changes, *extra):
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "changes.json"
        p.write_text(json.dumps(changes, ensure_ascii=False), encoding="utf-8")
        args = ("revise", "-", "--changes", str(p)) if command == "revise" else ("merge", "-", str(p))
        return run(*args, *extra, "--json", data=json.dumps(source, ensure_ascii=False))


class GoalBoundControlTests(unittest.TestCase):
    def test_atomic_revision_updates_only_bound_lens_aspect_shot_and_gaze_spans(self):
        source = fixture()
        change = {"camera.lens_mm": 85, "aspect_ratio": "16:9", "framing": "全身",
                  "subjects.a.gaze": {"target": "窗外"}}
        before = deepcopy(source)
        expected = (TEXT.replace("半身竖幅4:5", "全身横幅16:9")
                    .replace("50mm平视", "85mm平视").replace("看向镜头", "看向窗外"))
        for changes in (change, dict(reversed(list(change.items())))):
            rc, scene = changes_cli("revise", source, changes)
            self.assertEqual(rc, 0, scene)
            self.assertEqual(scene["goal"], expected)
            self.assertEqual(scene["provenance"]["original_goal"], TEXT)
            self.assertEqual(scene["fields"]["subjects.a.clothing"], source["fields"]["subjects.a.clothing"])
            for style in ("legacy", "full", "compact"):
                rc, out = run("compile", "-", "--prompt-style", style, "--json", data=json.dumps(scene))
                self.assertEqual(rc, 0, out)
                self.assertNotIn("50mm", out["prompt"])
                self.assertNotIn("竖幅16:9", out["prompt"])
                self.assertNotIn("白色全身裙", out["prompt"])
                self.assertNotIn("看向镜头", out["prompt"])
        self.assertEqual(source, before)

    def test_merge_and_variants_match_bound_revision_across_controls(self):
        source = fixture()
        source["fields"]["camera.lens_mm"]["status"] = "variable"
        source["fields"]["aspect_ratio"]["status"] = "variable"
        source["fields"]["framing"]["status"] = "variable"
        change = {"camera.lens_mm": 85, "aspect_ratio": "16:9", "framing": "全身"}
        overlay = {"fields": {path: {"value": value, "status": "variable"} for path, value in change.items()}}
        rc, merged = changes_cli("merge", source, overlay)
        self.assertEqual(rc, 0, merged)
        direct = revise_scene(source, change)
        self.assertEqual(merged["goal"], direct["goal"])
        selections = {"camera.lens_mm": [50, 85, 105], "aspect_ratio": ["4:5", "16:9"], "framing": ["半身", "全身"]}
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "opts.json"
            p.write_text(json.dumps(selections), encoding="utf-8")
            rc, report = run("variants", "-", "--options", str(p), "--count", "10", "--seed", "7",
                             "--report", "--json", data=json.dumps(source))
        self.assertEqual(rc, 0, report)
        self.assertEqual(len(report["variants"]), 10)
        for scene in report["variants"]:
            values = {p: row["value"] for p, row in scene["fields"].items()}
            fmt = "竖幅" if values["aspect_ratio"] == "4:5" else "横幅"
            expected = TEXT.replace("半身竖幅4:5", values["framing"] + fmt + values["aspect_ratio"])
            expected = expected.replace("50mm", f"{values['camera.lens_mm']:g}mm")
            self.assertEqual(scene["goal"], expected)
            self.assertEqual(values["subjects.a.clothing"], "白色半身裙")
            self.assertTrue(compile_scene(scene)["ok"])
        self.assertEqual(variants(source, selections, 10, 7, validator=validate_scene), report["variants"])

    def test_quoted_numbers_garment_words_and_unclaimed_free_text_are_not_edited(self):
        source = fixture()
        source["goal"] += "；旧牌写着“50mm，半身竖幅4:5”；衣服吊牌标注4:5"
        updated = revise_scene(source, {"camera.lens_mm": 85, "aspect_ratio": "16:9", "framing": "全身"})
        self.assertIn("85mm平视", updated["goal"])
        self.assertIn("全身横幅16:9", updated["goal"])
        self.assertIn("旧牌写着“50mm，半身竖幅4:5”", updated["goal"])
        self.assertIn("衣服吊牌标注4:5", updated["goal"])
        self.assertIn("白色半身裙", updated["goal"])
        source["goal"] = "服装：白色半身裙；牌上写着“半身”；阅读旧信"
        unchanged = revise_scene(source, {"framing": "全身"})
        self.assertEqual(unchanged["goal"], source["goal"])
        self.assertTrue(compile_scene(unchanged)["ok"])

    def test_square_or_unrecognized_gaze_edit_requires_explicit_review_not_guess(self):
        for changes in ({"aspect_ratio": "1:1"}, {"subjects.a.gaze": {"target": "玻璃杯"}}):
            with self.subTest(changes=changes):
                source = fixture()
                rc, blocked = changes_cli("revise", source, changes)
                self.assertEqual(rc, 2, blocked)
                self.assertTrue(any(i["code"] == "GOAL_STALE_VALUE" for i in blocked.get("issues", []))
                                or blocked.get("error", {}).get("code") == "goal_context_review_required", blocked)
                fixed = revise_scene(source, {**changes, "goal": "安静的屋顶肖像"})
                self.assertTrue(compile_scene(fixed)["ok"])
                self.assertEqual(fixed["goal"], "安静的屋顶肖像")

    def test_catalog_linked_numeric_write_cannot_recommend_or_apply_stale_goal(self):
        source = plan_intent(TEXT.replace('50mm','全画幅等效50mm'))['candidates'][0]['scene']
        choices = {"focal_mm": 55, "background_clue": "屋顶"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "params.json"
            path.write_text(json.dumps(choices), encoding="utf-8")
            rc, blocked = run("method", "apply", "-", "atl-01-3ebfb6c88887", "--params", str(path),
                              "--json", data=json.dumps(source))
            self.assertEqual(rc, 2, blocked)
            self.assertEqual(blocked["error"]["code"], "goal_context_review_required")
            rc, report = run("recommend", "-", "--method", "atl-01-3ebfb6c88887", "--params", str(path),
                             "--json", data=json.dumps(source))
            self.assertEqual(rc, 0, report)
            self.assertNotEqual(report["status"], "ready", report)

    def test_plain_quoted_lens_phrase_or_unrelated_number_does_not_block_catalog_apply(self):
        for goal in ("阅读肖像，书页写着“50mm镜头”", "阅读肖像；门牌写着50号"):
            source = fixture()
            source["goal"] = goal
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "params.json"
                path.write_text(json.dumps({"focal_mm": 55, "background_clue": "屋顶"}))
                rc, scene = run("method", "apply", "-", "atl-01-3ebfb6c88887", "--params", str(path),
                                "--json", data=json.dumps(source))
            self.assertEqual(rc, 0, scene)
            self.assertEqual(scene["goal"], goal)

    def test_equivalent_aspect_representation_never_edits_unrelated_number(self):
        scene = fixture()
        scene["goal"] = TEXT + "；衣服吊牌标注4:5"
        # An equivalent proportion has no new visual direction or intent.
        revised = revise_scene(scene, {"aspect_ratio": "8:10"})
        self.assertEqual(revised["goal"], scene["goal"])
        self.assertEqual(revised["fields"]["aspect_ratio"]["value"], "8:10")
        self.assertTrue(compile_scene(revised)["ok"])
