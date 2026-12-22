"""Executable templates preserve authored scope and compile across unrelated scenes."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import validate_scene

ROOT = Path(__file__).resolve().parents[1]
IDS = ("spiral-stair-scale", "remote-anchor-negative-space", "split-waterline-continuity")
RECIPES = (
    (IDS[0], "玻璃天文台", "clover", "云杉旋梯", {"stair": "architecture"}, "旋梯"),
    (IDS[0], "地下档案馆", "dune", "石刻旋梯", {"stair": "architecture", "actor_side": "right", "actor_height": .16}, "旋梯"),
    (IDS[1], "盐滩边缘", "elm", "细系绳", {"guide": "guide", "target": "object"}, "留白"),
    (IDS[1], "冬夜高地", "fern", "雪脊", {"guide": "guide", "target": "object", "side": "left", "target_height": .19, "target_y": .31, "guide_origin": "ground"}, "留白"),
    (IDS[2], "露天浅池", "gale", "浅池水面", {"water": "boundary", "limb": "left_forearm"}, "左前臂"),
    (IDS[2], "清澈泻湖", "heath", "泻湖水面", {"water": "boundary", "limb": "right_forearm", "waterline_y": .59, "refraction_shift": -.025}, "右前臂"),
)


def _specified(value):
    return {"status": "specified", "value": value}


def _example(index):
    identity, setting, actor, object_name, options, marker = RECIPES[index]
    objects = ({"architecture": {"kind": "support", "label": object_name}} if identity == IDS[0] else
               {"guide": {"kind": "prop", "label": object_name}, "object": {"kind": "prop", "label": setting + ("飘起的布制风筝" if index == 2 else "远端石柱")}} if identity == IDS[1] else
               {"boundary": {"kind": "prop", "label": object_name}})
    fields = {
        "scene": setting + "，环境物件均已声明",
        "aspect_ratio": "3:2" if index % 2 else "4:5",
        "palette": {"description": "绿色与暖石色", "controls": {
            "colors": [{"kind": "object", "region": "上衣", "color": "灰绿"}]}},
        "style": "素描水彩混合" if index % 2 else "轻盈的有色铅笔画",
        "aesthetics": "节制，轮廓可辨",
        "light": "漫射光；保留暗部层次",
        "material": "织物和当地材料",
        "texture": "略带颗粒",
        "camera.lens_mm": 38,
        "camera.angle": "位置取决于现有空间",
        f"subjects.{actor}.appearance": f"同一位虚构成年访客，面孔编号 {actor}",
        f"subjects.{actor}.hair": "既有发型",
        f"subjects.{actor}.clothing": "灰绿不透明长衣",
        f"subjects.{actor}.pose": "保留已指定站位和姿势",
        f"subjects.{actor}.expression": "自然放松",
        f"subjects.{actor}.gaze": {"target": "画内既有方向"},
    }
    scene = {
        "schema_version": 1, "goal": f"{setting}中的单人环境画面", "profile": "portrait",
        "fields": {key: _specified(value) for key, value in fields.items()},
        "production": {"cast": {actor: {"id": f"person-{actor}", "revision": 1}},
                       "blocking": {"objects": objects, "actors": {}}},
    }
    scene["fields"][f"subjects.{actor}.appearance"]["locked"] = True
    return identity, scene, {"actor": actor, **options}, marker


class SceneTemplateCliTests(unittest.TestCase):
    def command(self, *args):
        result = subprocess.run([sys.executable, "-m", "ds", "template", *args, "--json"],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        return result.returncode, json.loads(result.stdout)

    def operation(self, op, identity, scene, params, *flags):
        with tempfile.TemporaryDirectory() as folder:
            scene_file, params_file = [Path(folder) / name for name in ("scene.json", "params.json")]
            for path, data in ((scene_file, scene), (params_file, params)):
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return self.command(op, str(scene_file), identity, "--params", str(params_file), *flags)

    def test_list_and_show_keep_original_three_opt_in_recipes(self):
        code, recipes = self.command("list")
        self.assertEqual(code, 0, recipes)
        self.assertTrue(set(IDS) <= {item["id"] for item in recipes})
        for identity in IDS:
            with self.subTest(identity=identity):
                code, details = self.command("show", identity)
                self.assertEqual(code, 0, details)
                self.assertEqual(details["parameters"]["actor"]["type"], "subject_id")
                self.assertTrue(details["parameters"]["actor"]["required"])
                self.assertTrue(details["checks"])

    def test_each_recipe_accepts_two_casts_and_locations(self):
        for index in range(len(RECIPES)):
            with self.subTest(index=index):
                identity, scene, params, marker = _example(index)
                code, preview = self.operation("preview", identity, scene, params)
                self.assertEqual(code, 0, preview)
                code, result = self.operation("apply", identity, scene, params)
                self.assertEqual(code, 0, result)
                self.assertEqual(preview["scene"], result)
                self.assertTrue(preview["changes"])
                self.assertTrue(preview["checks"])
                self.assertEqual(result["goal"], scene["goal"])
                self.assertEqual(result["production"], scene["production"])
                self.assertEqual({k: result["fields"][k] for k in scene["fields"]}, scene["fields"])
                self.assertTrue(validate_scene(result, strict=True)["ok"])
                for style in ("full", "compact"):
                    process = subprocess.run(
                        [sys.executable, "-m", "ds", "compile", "-", "--delivery", "--prompt-style", style, "--json"],
                        cwd=ROOT, input=json.dumps(result), capture_output=True, text=True, check=False,
                    )
                    compiled = json.loads(process.stdout)
                    self.assertEqual(process.returncode, 0, compiled)
                    for text in (marker, RECIPES[index][1], RECIPES[index][3]):
                        self.assertIn(text, compiled["prompt"])
                    if identity == IDS[2]:
                        self.assertNotIn(f"subjects.{params['actor']}.", compiled["prompt"])
                layout = result["fields"]["layout"]["value"]
                self.assertTrue(all(x.get("subject") in {params["actor"], None} for x in layout["anchors"]))
                self.assertTrue(set(layout["attention"]) <= {x["id"] for x in layout["anchors"]})
                self.assertTrue(layout["controls"]["bindings"])
                if identity == IDS[0]:
                    self.assertTrue(layout["reserved"])
                if identity == IDS[1]:
                    self.assertEqual(len(layout["attention"]), 3)
                    self.assertTrue(layout["reserved"])
                if identity == IDS[2]:
                    self.assertTrue(any(r["kind"] == "touch" for r in layout["relations"]))

    def test_conflicting_description_needs_exact_replace_and_preserves_typed_siblings(self):
        identity, scene, params, _ = _example(0)
        scene["fields"]["framing"] = _specified({"description": "极近的人脸特写", "excluded": ["不相关装饰"]})
        scene["fields"]["composition"] = _specified("原画法")
        code, error = self.operation("preview", identity, scene, params)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "template_conflict")
        self.assertNotIn("scene", error)
        flags = ("--replace", "composition.description", "--replace", "framing.description")
        code, output = self.operation("apply", identity, scene, params, *flags)
        self.assertEqual(code, 0, output)
        self.assertEqual(output["fields"]["framing"]["value"]["excluded"], ["不相关装饰"])
        code, nothing = self.operation("preview", identity, output, params)
        self.assertEqual(code, 0, nothing)
        self.assertEqual(nothing["changes"], [])
        self.assertEqual(nothing["scene"], output)

    def test_compatible_layout_merge_keeps_existing_geometry_and_checks_exclusions(self):
        identity, scene, params, _ = _example(1)
        old = {"anchors": [{"id": "extra", "label": "原有选配墙灯", "role": "环境", "box": [.01, .01, .03, .03],
                            "keep": False}], "safe": {"left": .02},
               "controls": {"crop": {"max_scale": 2}}}
        scene["fields"]["layout"] = _specified(old)
        code, output = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 0, output)
        kept = output["fields"]["layout"]["value"]
        self.assertEqual(kept["anchors"][0], old["anchors"][0])
        self.assertEqual(kept["safe"], old["safe"])
        self.assertEqual(kept["controls"]["crop"], old["controls"]["crop"])
        mandatory = kept["attention"][0]
        scene["fields"]["framing"] = _specified({"excluded": ["anchor:" + mandatory]})
        code, error = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 2, error)
        self.assertNotIn("scene", error)

    def test_locks_and_explicit_not_applicable_cannot_be_overridden(self):
        identity, scene, params, _ = _example(0)
        for field, code_expected in (
            ({"value": "已固定构图", "status": "specified", "locked": True}, "template_locked"),
            ({"value": None, "status": "not_applicable"}, "template_not_applicable"),
        ):
            with self.subTest(field=field):
                scene["fields"]["composition"] = field
                code, error = self.operation("apply", identity, scene, params, "--replace", "composition.description")
                self.assertEqual(code, 2, error)
                self.assertEqual(error["error"]["code"], code_expected)
                self.assertNotIn("scene", error)

    def test_bounds_and_missing_bindings_reject_without_partial_output(self):
        identity, scene, params, _ = _example(4)
        for overrides, expected in (
            ({"waterline_y": True}, "template_parameter"),
            ({"waterline_y": .96}, "template_parameter"),
            ({"limb": ["right_forearm"]}, "template_parameter"),
            ({"water": "undeclared"}, "template_binding"),
            ({"actor": "undeclared"}, "template_binding"),
            ({"wardrobe": "unrelated"}, "template_parameter"),
        ):
            with self.subTest(overrides=overrides):
                code, error = self.operation("apply", identity, scene, {**params, **overrides})
                self.assertEqual(code, 2, error)
                self.assertEqual(error["error"]["code"], expected)
                self.assertNotIn("scene", error)

    def test_multiple_actors_cannot_be_quietly_dropped_or_added(self):
        identity, scene, params, _ = _example(0)
        scene["fields"]["subjects.other.appearance"] = _specified("明确第二位成年人")
        code, error = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "template_actor_count")
        self.assertNotIn("scene", error)

    def test_cannot_carry_old_recipe_anchors_into_a_different_template(self):
        identity, scene, params, _ = _example(0)
        code, spiral = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 0, spiral)
        spiral["production"]["blocking"]["objects"]["boundary"] = {"kind": "prop", "label": "现有水面"}
        code, error = self.operation(
            "apply", IDS[2], spiral, {"actor": params["actor"], "water": "boundary"},
            "--replace", "composition.description", "--replace", "framing.description",
            "--replace", "layout.attention",
        )
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["code"], "template_existing_recipe")
        self.assertNotIn("scene", error)

    def test_reapplying_an_unchanged_template_does_not_require_unlocking_merged_siblings(self):
        identity, scene, params, _ = _example(0)
        scene["fields"]["framing"] = _specified({"excluded": ["不相关装饰"]})
        code, output = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 0, output)
        output["fields"]["framing"]["locked"] = True
        output["coherence"] = {"fixed": {"layout": deepcopy(output["fields"]["layout"]["value"])}}
        code, preview = self.operation("preview", identity, output, params)
        self.assertEqual(code, 0, preview)
        self.assertEqual(preview["changes"], [])
        self.assertEqual(preview["scene"], output)

    def test_spiral_actor_width_uses_the_authored_image_aspect(self):
        identity, scene, params, _ = _example(0)
        ratios = {"4:5": .8, "3:2": 1.5}
        proportions = []
        for ratio, scale in ratios.items():
            scene["fields"]["aspect_ratio"]["value"] = ratio
            code, output = self.operation("apply", identity, scene, params)
            self.assertEqual(code, 0, output)
            figure = next(a for a in output["fields"]["layout"]["value"]["anchors"] if a.get("subject"))
            proportions.append(figure["box"][2] * scale / figure["box"][3])
        self.assertAlmostEqual(*proportions, places=4)


    def test_remote_visible_line_touches_anchor_centers_and_mirrors(self):
        for index in (2, 3):
            with self.subTest(index=index):
                identity, scene, params, _ = _example(index)
                code, output = self.operation("apply", identity, scene, params)
                self.assertEqual(code, 0, output)
                value = output["fields"]["layout"]["value"]
                anchors = {item["id"]: item for item in value["anchors"]}
                person, guide, target = [anchors[key] for key in value["attention"]]
                px, py, pw, ph = person["box"]
                tx, ty, tw, th = target["box"]
                self.assertLess(ty + th/2, .37)
                self.assertEqual(px > tx, index == 2)
                mapped = subprocess.run([sys.executable, "-m", "ds", "layout-map", "-", "--json"],
                                        cwd=ROOT, input=json.dumps(output), capture_output=True, text=True)
                receipt = json.loads(mapped.stdout)
                self.assertEqual(mapped.returncode, 0, receipt)
                path = next(item for item in receipt["authored_controls"]["geometry_guides"]
                            if item["id"] == guide["id"])
                actual = sorted(tuple(round(v, 5) for v in p) for p in path["paths"][0])
                is_hand = params.get("guide_origin", "hand") == "hand"
                origin = (px + pw/2 - pw*.33, py + ph*.34) if is_hand else (px + pw/2, py + ph)
                expected = sorted(((round(origin[0], 5), round(origin[1], 5)),
                                   (round(tx + tw/2, 5), round(ty + th/2, 5))))
                self.assertEqual(actual, expected)


    def test_waterline_does_not_force_an_excluded_forearm_or_hand_into_frame(self):
        identity, scene, params, _ = _example(4)
        for part in ("left_hand", "left_forearm"):
            with self.subTest(part=part):
                scene["fields"]["framing"] = _specified({"excluded": [f"subjects.{params['actor']}.{part}"]})
                code, failure = self.operation("apply", identity, scene, params)
                self.assertEqual(code, 2, failure)
                self.assertNotIn("scene", failure)

    def test_replacing_description_cannot_leave_a_conflicting_tight_shot(self):
        identity, scene, params, _ = _example(0)
        for field, shot in (("shot", "大特写"), ("shot_size", "大特写"), ("scale", "头肩近景"),
                            ("shot", "close_up"), ("景别", "半身"), ("shot", "中全景"),
                            ("distance_class", "MEDIUM FULL SHOT"), ("shot_scale", "中景"),
                            ("size", "CLOSE SHOT")):
            with self.subTest(field=field, shot=shot):
                scene["fields"]["framing"] = _specified({"description": "原有画面", field: shot})
                code, failure = self.operation("apply", identity, scene, params, "--replace", "framing.description")
                self.assertEqual(code, 2, failure)
                self.assertEqual(failure["error"]["path"], "framing." + field)
                self.assertNotIn("scene", failure)

    def test_hand_origin_respects_existing_hand_exclusions_but_ground_does_not_need_hands(self):
        identity, scene, params, _ = _example(2)
        actor = params["actor"]
        for excluded in (["hands"], ["左手", f"subjects.{actor}.right_hand"]):
            with self.subTest(excluded=excluded):
                scene["fields"]["framing"] = _specified({"excluded": excluded})
                code, error = self.operation("apply", identity, scene, params)
                self.assertEqual(code, 2, error)
                self.assertEqual(error["error"]["path"], "framing.excluded")
                self.assertNotIn("scene", error)
                code, result = self.operation("apply", identity, scene, {**params, "guide_origin": "ground"})
                self.assertEqual(code, 0, result)
                self.assertEqual(result["fields"]["framing"]["value"]["excluded"], excluded)

    def test_stair_geometry_is_a_spiral_not_golden_ratio(self):
        identity, scene, params, _ = _example(0)
        code, output = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 0, output)
        mapped = subprocess.run([sys.executable, "-m", "ds", "layout-map", "-", "--json"],
                                cwd=ROOT, input=json.dumps(output), capture_output=True, text=True)
        receipt = json.loads(mapped.stdout)
        self.assertEqual(mapped.returncode, 0, receipt)
        guide, = receipt["authored_controls"]["geometry_guides"]
        self.assertEqual(guide["kind"], "spiral_curve")
        points = guide["paths"][0]
        self.assertGreater(len(points), 25)
        self.assertGreater(max(p[0] for p in points) - min(p[0] for p in points), .5)
        self.assertTrue(all(0 <= coord <= 1 for point in points for coord in point))

    def test_stair_full_figure_requires_the_existing_persons_feet(self):
        identity, scene, params, _ = _example(0)
        scene["fields"]["framing"] = _specified({"excluded": [f"subjects.{params['actor']}.feet"]})
        code, error = self.operation("apply", identity, scene, params)
        self.assertEqual(code, 2, error)
        self.assertEqual(error["error"]["path"], "framing.excluded")
        self.assertNotIn("scene", error)
