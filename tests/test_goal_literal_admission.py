"""Final frame admission checks only exact goal claims against current facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene
from test_goal_bound_controls import fixture
from test_method_cli import run


def series_cli(scene, beats, *args):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "beats.json"
        path.write_text(json.dumps({"beats": beats}, ensure_ascii=False), encoding="utf-8")
        return run("series-plan", "-", "--beats", str(path), *args, "--json", data=json.dumps(scene))


class GoalLiteralAdmissionTests(unittest.TestCase):
    def test_exact_global_numeric_goal_and_orientation_conflicts_block_all_styles(self):
        for goal, path in (
            ("85mm镜头的环境肖像", "camera.lens_mm"),
            ("半身横幅16:9", "aspect_ratio"),
            ("半身横幅4:5", "aspect_ratio"),
            ("全身远景", "framing"),
            ("看向窗外", "subjects.a.gaze"),
        ):
            with self.subTest(goal=goal):
                source = fixture()
                source["goal"] = goal
                for style in ("legacy", "full", "compact"):
                    code, out = run("compile", "-", "--prompt-style", style, "--json", data=json.dumps(source))
                    self.assertEqual(code, 2, out)
                    self.assertIsNone(out["prompt"])
                    evidence = [i for i in out["issues"] if i["code"] == "GOAL_LITERAL_CONFLICT"]
                    self.assertTrue(any(i["path"] == "goal" and i.get("related_path") == path for i in evidence), evidence)

    def test_series_purpose_cannot_change_locked_hair_or_emit_conflicting_lens(self):
        source = fixture()
        source["fields"]["subjects.a.hair"]["locked"] = True
        before = deepcopy(source)
        for beat, related in (
            ({"id":"blocked","purpose":"同一位女性改成光头","changes":{}}, "subjects.a.hair"),
            ({"id":"blocked","purpose":"50mm镜头的环境肖像","changes":{"camera.lens_mm":85}}, "camera.lens_mm"),
            ({"id":"blocked","purpose":"全身远景，双脚和整件服装可见","changes":{"framing":"面部特写"}}, "framing"),
        ):
            with self.subTest(related=related):
                code, out = series_cli(source, [{"id":"first","purpose":"安静的肖像","changes":{}},beat])
                self.assertEqual(code, 2, out)
                self.assertEqual(out["error"]["code"], "invalid_beat_output")
                self.assertEqual(out["error"]["beat_index"], 2)
                self.assertNotIn("shots", out)
                self.assertNotIn("scenes", out)
                self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" and i["related_path"] == related
                                    for i in out["issues"]), out["issues"])
        self.assertEqual(source, before)

    def test_equal_purpose_and_method_changes_remain_admitted(self):
        source = fixture()
        beats = [
            {"id":"baseline","purpose":"安静的肖像","changes":{}},
            {"id":"new","purpose":"85mm镜头的环境肖像","changes":{"camera.lens_mm":85}},
            {"id":"method","purpose":"全画幅等效55mm镜头的环境肖像",
             "selections":[{"id":"atl-01-3ebfb6c88887","params":{"focal_mm":55,"background_clue":"屋顶"}}]},
        ]
        code, out = series_cli(source, beats)
        self.assertEqual(code, 0, out)
        self.assertTrue(out["audit"]["ok"])
        self.assertEqual([s["fields"]["camera.lens_mm"]["value"] for s in out["scenes"]], [50,85,50])
        self.assertEqual(out["scenes"][2]["fields"]["camera.equivalent_focal_mm"]["value"],55)

    def test_scope_conflict_detects_unique_actor_face_request_when_outside_frame(self):
        source = fixture()
        source["goal"] = "女性完整正脸和披肩散发出现"
        for scope in ({"mode":"offscreen"}, {"mode":"partial","parts":["hands"]}):
            with self.subTest(scope=scope):
                scene = deepcopy(source)
                scene["fields"]["framing"]["value"] = {"subject_visibility":{"a":scope}}
                code, out = run("compile", "-", "--delivery", "--prompt-style", "compact",
                                "--json", data=json.dumps(scene))
                self.assertEqual(code, 2, out)
                self.assertTrue(any(i["code"] == "GOAL_LITERAL_SCOPE_CONFLICT"
                                    and i["related_path"] == "framing" for i in out["issues"]))
                self.assertIsNone(out["prompt"])
        # Legal goal for only hands must remain admitted; no new actor inferred.
        scene["goal"] = "人物双手可见"
        code, out = run("compile", "-", "--delivery", "--json", data=json.dumps(scene))
        self.assertEqual(code, 0, out)

    def test_quoted_or_ambiguous_free_goal_is_not_a_canonical_conflict(self):
        source = fixture()
        for goal in ("标牌写着“85mm镜头，横幅16:9”", "回忆里一张使用85mm镜头的老照片",
                     "像一封迟来的信", "远处画着全身人物的海报",
                     "半身竖幅8:10"):
            with self.subTest(goal=goal):
                scene = deepcopy(source)
                scene["goal"] = goal
                out = compile_scene(scene)
                self.assertTrue(out["ok"], out["issues"])
                self.assertIn(goal, out["scene"]["goal"])

    def test_round_explicit_goal_does_not_grant_approval_for_stale_fields(self):
        source = fixture()
        rc, scene = run("round", "-", "--goal", "85mm镜头的环境肖像", "--json", data=json.dumps(source))
        # round can remain an editable source; admission must fail on compile.
        if rc == 0:
            rc, scene = run("compile", "-", "--json", data=json.dumps(scene))
        self.assertEqual(rc, 2, scene)
        self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" and i["related_path"] == "camera.lens_mm"
                            for i in scene.get("issues", [])), scene)

    def test_source_spans_are_exact_and_detailed_frame_prefix_is_not_ignored(self):
        scene = fixture()
        scene["goal"] = "85mm镜头的环境肖像"
        report = compile_scene(scene)
        issue = next(i for i in report["issues"] if i["code"] == "GOAL_LITERAL_CONFLICT")
        start, end = issue["source_span"]
        self.assertEqual(scene["goal"][start:end], issue["source_text"])
        scene["goal"] = "全身远景"
        scene["fields"]["framing"]["value"] = "竖幅单人半身，保留近侧眼和部分窗框"
        report = compile_scene(scene)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" and i["related_path"] == "framing"
                            for i in report["issues"]))

    def test_exact_hair_only_purpose_and_explicit_two_actor_visibility(self):
        scene = fixture()
        scene["fields"]["subjects.a.hair"]["locked"] = True
        for text in ("光头", "同一女性光头"):
            with self.subTest(text=text):
                code, out = series_cli(scene, [{"id":"one","purpose":text,"changes":{}}])
                self.assertEqual(code, 2, out)
                self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" and i["related_path"] == "subjects.a.hair"
                                    for i in out["issues"]))
        two = json.loads((Path(__file__).resolve().parents[1] / "examples/01-portrait.json").read_text())
        two["goal"] = "两个主体同时出镜"
        two["fields"]["framing"]["value"] = {"subject_visibility": {"b": {"mode": "offscreen"}}}
        report = compile_scene(two)
        self.assertFalse(report["ok"])
        self.assertTrue(any(i["code"] == "GOAL_LITERAL_SCOPE_CONFLICT" for i in report["issues"]))
        two["goal"] = "人物 a 看向画外的对方"
        self.assertTrue(compile_scene(two)["ok"])
