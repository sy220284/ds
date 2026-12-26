"""Actual CLI scene selection: physical settings, not inferred carrier effects."""
import json
import unittest
from copy import deepcopy
from test_cli import run_cli

ROWS = (
    ("scene-covered-arcade", "有顶拱廊", "连续拱口"),
    ("scene-spiral-stair", "旋梯", "内侧弧形开口"),
    ("scene-glass-greenhouse", "玻璃温室", "玻璃顶面"),
    ("scene-canyon-floor", "峡谷", "两侧岩壁"),
    ("scene-lake-shore", "湖岸", "对岸"),
)


def cli(*args, data=None, success=True):
    result = run_cli(*args, "--json", data=json.dumps(data, ensure_ascii=False) if data is not None else None)
    assert result.returncode == (0 if success else 2), result.stdout + result.stderr
    return json.loads(result.stdout)


def base():
    return {"schema_version": 1, "goal": "场地研究", "profile": "scene",
            "detail_level": "core", "fields": {
                "composition": {"status": "specified", "value": "空间边界清楚"},
                "framing": {"status": "specified", "value": "远景"},
                "aspect_ratio": {"status": "specified", "value": "3:2"},
                "style": {"status": "specified", "value": "纪实摄影"}}}


class SceneAssets(unittest.TestCase):
    def test_catalog_choices_write_only_explicit_scene_and_compile(self):
        for identity, cue, effect in ROWS:
            with self.subTest(identity=identity):
                found = cli("discover", identity, "--kind", "asset", "--profile", "scene")
                self.assertEqual(found["results"][0]["id"], identity)
                self.assertTrue(found["candidate_only"])
                spec = base()
                selected = cli("assets", "apply", "-", identity, data=spec)
                self.assertEqual(selected["fields"]["scene"]["source"], "asset:" + identity)
                self.assertEqual({k: v for k, v in selected["fields"].items() if k != "scene"}, spec["fields"])
                self.assertEqual(selected["goal"], spec["goal"])
                report = cli("compile", "-", "--delivery", data=selected)
                self.assertIn(cue, report["prompt"])
                self.assertIn(effect, report["prompt"])

    def test_lock_relocation_and_explicit_exclusion_are_rejected(self):
        for identity, cue, _ in ROWS:
            with self.subTest(identity=identity):
                spec = base()
                spec["fields"]["scene"] = {"status": "specified", "value": "室内书房", "locked": True}
                original = deepcopy(spec)
                cli("assets", "apply", "-", identity, data=spec, success=False)
                self.assertEqual(spec, original)
                spec["fields"]["scene"].pop("locked")
                cli("assets", "apply", "-", identity, data=spec, success=False)
                spec = base()
                spec["goal"] = "场地研究，不要" + cue
                cli("assets", "apply", "-", identity, data=spec, success=False)

    def test_selected_structural_components_cannot_overrule_author_exclusions(self):
        for identity, term in (("scene-covered-arcade", "拱门"),
                               ("scene-spiral-stair", "栏杆"),
                               ("scene-glass-greenhouse", "玻璃"),
                               ("scene-canyon-floor", "岩壁"),
                               ("scene-lake-shore", "湖面")):
            with self.subTest(identity=identity):
                for path in ("goal", "negative"):
                    spec = base()
                    if path == "goal":
                        spec["goal"] = "不要" + term
                    else:
                        spec["fields"][path] = {"status": "specified", "value": "不要" + term}
                    cli("assets", "apply", "-", identity, data=spec, success=False)

    def test_unknown_scene_does_not_override_goal_location(self):
        spec = base()
        spec["goal"] = "图书馆"
        cli("assets", "apply", "-", "scene-canyon-floor", data=spec, success=False)
        spec["goal"] = "峡谷"
        chosen = cli("assets", "apply", "-", "scene-canyon-floor", data=spec)
        self.assertIn("峡谷", chosen["fields"]["scene"]["value"])

    def test_contextual_near_and_wide_selection_with_and_without_actual_location(self):
        for identity, cue, effect in ROWS:
            for crop, shot in (("半身", "/waist-"), ("环境全身", "/envfull-")):
                with self.subTest(identity=identity, crop=crop):
                    found = cli("discover", cue, "--kind", "asset", "--profile", "portrait")
                    self.assertIn(identity, [row["id"] for row in found["results"]])
                    row = cli("create", f"一位女生，{crop}，场景：{cue}", "--accept-prose")["options"][0]
                    self.assertIn(shot, row["id"])
                    scenic = row["policy"]["scene_effects"]
                    self.assertEqual(scenic["actual_image"], "not_inspected")
                    self.assertNotIn(effect, row["scene"]["fields"]["scene"]["value"])
                    chosen = cli("assets", "apply", "-", identity, data=row["scene"])
                    self.assertEqual(chosen["goal"], row["scene"]["goal"])
                    self.assertEqual(chosen["fields"]["framing"], row["scene"]["fields"]["framing"])
                    compiled = cli("compile", "-", "--delivery", "--require-coordination", data=chosen)
                    self.assertIn(effect, compiled["prompt"])
        # Plain room never proves any of these carriers, and a generic
        # greenhouse does not prove the selected glass shell.
        for crop in ("半身", "环境全身"):
            plain = cli("create", f"一位女生，{crop}，场景：空房间")["options"][0]
            self.assertNotIn("scene_effects", plain["policy"])
            for _, _, effect in ROWS:
                self.assertNotIn(effect, plain["prompt"])
            generic = cli("create", f"一位女生，{crop}，场景：温室")["options"][0]
            self.assertNotIn("玻璃顶面", generic["prompt"])

    def test_secondary_components_and_exact_scope(self):
        cases = (
            ("scene-lake-shore", "湖岸", "不要水面", "不要湖面反光"),
            ("scene-lake-shore", "湖岸", "水面不入画", "不要湖面反光"),
            ("scene-lake-shore", "湖岸", "不要水面、对岸", "不要湖面反光"),
            ("scene-covered-arcade", "有顶拱廊", "无拱口", "不要拱门上的雕花"),
            ("scene-lake-shore", "湖岸", "不要对岸", "不要对岸的灯"),
            ("scene-glass-greenhouse", "玻璃温室", "不要植物", "商品不要玻璃瓶"),
            ("scene-glass-greenhouse", "玻璃温室", "不要框架", "植物不要遮挡框架"),
            ("scene-covered-arcade", "有顶拱廊", "不要顶面", "不要拱门上的雕花"),
            ("scene-covered-arcade", "有顶拱廊", "不要拱廊", "不要顶面上的灯"),
            ("scene-spiral-stair", "旋梯", "不要阶面", "不要栏杆上的装饰"),
        )
        for identity, place, blocked, allowed in cases:
            for path in ("goal", "negative"):
                with self.subTest(identity=identity, path=path, blocked=blocked):
                    spec=base();spec["goal"]=place
                    if path=="goal":spec["goal"]+="，"+blocked
                    else:spec["fields"][path]={"status":"specified","value":blocked}
                    cli("assets","apply","-",identity,data=spec,success=False)
            spec=base();spec["goal"]=place+"，"+allowed
            selected=cli("assets","apply","-",identity,data=spec)
            cli("compile","-","--delivery",data=selected)

    def test_location_specialization_and_nested_author_location(self):
        for goal,identity in (
                ("楼梯", "scene-spiral-stair"),
                ("在植物园的玻璃温室", "scene-glass-greenhouse"),
                ("图书馆里的旋梯", "scene-spiral-stair"),
                ("城堡内的有顶拱廊", "scene-covered-arcade"),
                ("公园中的湖岸", "scene-lake-shore"),
                ("公园内的峡谷", "scene-canyon-floor"),
                ("玻璃花房", "scene-glass-greenhouse"),
                ("湖畔","scene-lake-shore")):
            spec=base();spec["goal"]=goal
            selected=cli("assets","apply","-",identity,data=spec)
            self.assertEqual(selected["goal"],goal)
            self.assertIn(goal,cli("compile","-","--delivery",data=selected)["prompt"])
        for goal,identity in (
                ("图书馆的玻璃温室","scene-canyon-floor"),
                ("植物园","scene-glass-greenhouse"),
                ("图书馆和玻璃温室","scene-glass-greenhouse"),
                ("图书馆","scene-spiral-stair"),
                ("图书馆的旋梯，博物馆的旋梯","scene-spiral-stair"),
                ("图书馆里的旋梯，公园","scene-spiral-stair"),
                ("图书馆和旋梯","scene-spiral-stair"),
                ("图书馆的旋梯","scene-covered-arcade")):
            spec=base();spec["goal"]=goal
            cli("assets","apply","-",identity,data=spec,success=False)
