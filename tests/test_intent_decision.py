"""User-facing intent decision regressions (synthetic briefs only)."""
import unittest

from ds.intent_planner import plan_intent, apply_plan
from ds.create import create_portraits


class IntentDecisionFactsTests(unittest.TestCase):
    def test_compound_hair_keeps_color_length_and_bangs(self):
        p = plan_intent({"text": "一位20岁女生，纯黑超长发空气刘海，场景：雨后街角，竖幅4:5"})
        s = apply_plan(p, "literal")
        self.assertEqual(s["fields"]["subjects.a.hair"]["value"], "纯黑超长发空气刘海")

    def test_scene_label_does_not_swallow_standalone_expression_and_gaze(self):
        p = plan_intent({"text": "一位20岁女生，场景：雨后街角，笑意刚起，视线看向路边店铺，竖幅4:5"})
        s = apply_plan(p, "literal")
        self.assertEqual(s["fields"]["scene"]["value"], "雨后街角")
        self.assertEqual(s["fields"]["subjects.a.mouth_expression"]["value"], "笑意刚起")
        self.assertNotIn("subjects.a.expression",s["fields"])
        self.assertEqual(s["fields"]["subjects.a.gaze"]["value"], "看向路边店铺")

    def test_prefixed_gaze_ends_scene_label_without_an_expression_boundary(self):
        p = plan_intent({"text": "一位女生，场景：雨后街角，视线看向路边店铺，竖幅4:5"})
        s = apply_plan(p, "literal")
        self.assertEqual(s["fields"]["scene"]["value"], "雨后街角")
        self.assertEqual(s["fields"]["subjects.a.gaze"]["value"], "看向路边店铺")

    def test_fact_receipt_keeps_original_and_residual_with_precise_offsets(self):
        text = "一位20岁女生，纯黑超长发空气刘海，场景：雨后街角，玻璃般梦境感"
        p = plan_intent({"text": text})
        receipt = p.get("fact_receipt", {})
        self.assertEqual(receipt.get("text"), text)
        spans = receipt.get("spans", [])
        self.assertTrue(any(r["text"] == "纯黑超长发空气刘海" and r["state"] == "structured"
                            and "subjects.a.hair" in r["paths"] for r in spans))
        for row in spans:
            a, b = row["span"]
            self.assertEqual(text[a:b], row["text"])
        self.assertFalse(receipt.get("discarded"))

    def test_create_exposes_fact_receipt(self):
        r = create_portraits("雨后的街角，一个女生回头微笑")
        self.assertIn("fact_receipt", r)
        self.assertEqual(r["fact_receipt"]["text"], "雨后的街角，一个女生回头微笑")
        self.assertTrue(r["options"])


class IntentDecisionRankingTests(unittest.TestCase):
    def test_emotion_and_head_turn_keep_face_as_reader_without_implicit_crop(self):
        row = create_portraits("雨后的街角，一个女生回头微笑")["options"][0]
        self.assertEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"], "人物全身")
        self.assertEqual(row["ranking"]["decision"]["primary_read"], "face")
        explicit = create_portraits("雨后的街角，一个女生回头微笑，半身，4:5")["options"][0]
        self.assertEqual(explicit["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"], "人物上半身")
        self.assertEqual(explicit["ranking"]["decision"]["primary_read"], "face")

    def test_explicit_directions_have_distinct_visual_strategies(self):
        brief = "一位女生，场景：雨后街角"
        ink = create_portraits(brief, direction="eastern-ink-space")["options"][0]
        sym = create_portraits(brief, direction="symmetrical-pastel")["options"][0]
        epic = create_portraits(brief, direction="epic-widescreen")["options"][0]
        self.assertIn(ink["id"].split("/")[-1].split("-")[0], {"environment", "wide", "envfull"})
        self.assertTrue(sym["id"].endswith("center") or sym["id"].endswith("center-low"))
        self.assertIn(epic["id"].split("/")[-1].split("-")[0], {"envfull", "environment", "wide", "portrait"})
        self.assertNotEqual(ink["id"].split("/")[-1], sym["id"].split("/")[-1])

    def test_exact_scale_overrides_direction_soft_preferences(self):
        r = create_portraits("一位女生，场景：海边，人物占画高5%", direction="polaroid-memento")
        row = r["options"][0]
        self.assertIn("/scale-", row["id"])
        self.assertAlmostEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3], .05)


class IntentDecisionProjectionTests(unittest.TestCase):
    def test_automatic_geometry_translates_layout_and_keeps_exact_box(self):
        row = create_portraits("一位女生，场景：雨后街角，全身，4:5")["options"][0]
        self.assertEqual(row["prompt"].count("完整人物轮廓占据画面大部分高度"),1)
        self.assertIn("从头到脚入画",row["prompt"])
        self.assertNotRegex(row["prompt"], r"画高\s*\d+%")
        box=row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertAlmostEqual(box[3],.84)
        self.assertAlmostEqual(box[0]+box[2]/2,1/3)
        self.assertEqual(row["policy"]["planned_geometry"]["box"],box)
        self.assertNotIn("身体中线距左边",row["prompt"])
        self.assertIn("完整", row["prompt"])
        self.assertEqual(len(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]), 4)
        self.assertIn("planned_geometry", row["policy"])

    def test_explicit_half_portrait_has_single_height_band_and_no_gaze_dup(self):
        row = create_portraits("一位女生，场景：雨后街角，半身，4:5")["options"][0]
        self.assertEqual(row["prompt"].count("半身可见轮廓占据画面大部分高度"),1)
        self.assertNotRegex(row["prompt"], r"画高\s*\d+%")
        anchor=row["scene"]["fields"]["layout"]["value"]["anchors"][0]
        self.assertEqual(anchor["role"],"人物上半身")
        self.assertAlmostEqual(anchor["box"][3],.80)
        x, _, w, _ = anchor["box"]
        self.assertLess(x+w/2,.45)
        self.assertGreaterEqual(x,.06-1e-8)
        self.assertNotIn("左侧三分线",row["prompt"])
        self.assertEqual(row["policy"]["planned_geometry"]["box"],anchor["box"])
        self.assertNotIn("身体中线距左边",row["prompt"])
        self.assertNotIn("视线自然落在画外明确方向", row["prompt"])
        self.assertEqual(row["prompt"].count("视线："),0)
        self.assertNotIn("subjects.a.gaze",row["scene"]["fields"])
        explicit=create_portraits("一位女生，场景：雨后街角，半身，4:5，直视镜头")["options"][0]
        self.assertEqual(explicit["prompt"].count("视线："),1)
        self.assertEqual(explicit["scene"]["fields"]["subjects.a.gaze"]["value"]["target"],"camera:lens")

    def test_explicit_scale_remains_only_explicit_numeric_instruction(self):
        row = create_portraits("一位女生，场景：海边，人物占画高5%")["options"][0]
        self.assertIn("5%", row["prompt"])
        self.assertEqual(row["prompt"].count("5%"), 1)
        self.assertNotIn("身体中线距左边", row["prompt"])

    def test_explicit_style_retains_scene_grounded_spatial_depth(self):
        row = create_portraits("一位女生，场景：雨后街角", direction="film-35mm")["options"][0]
        self.assertIn("若仍有地面反射", row["prompt"])
        self.assertIn("胶片", row["prompt"])
        self.assertEqual(row["scene"]["fields"]["light"]["source"], "direction:film-35mm")

    def test_bridge_context_binds_existing_structure_not_invented_objects(self):
        row = create_portraits("一位女生，场景：古镇石桥")["options"][0]
        self.assertIn("/envfull-", row["id"])
        self.assertIn("桥身", row["prompt"])
        self.assertNotIn("桥洞", row["prompt"])
        self.assertNotIn("水面", row["prompt"])


class IntentDecisionGeometryTests(unittest.TestCase):
    def test_three_quarter_is_actual_partial_crop_and_explicit(self):
        from ds.figure_scale import full_figure
        from ds.compiler import compile_scene
        row = create_portraits("一位女生，场景：雨后街角，七分身，竖幅4:5")["options"][0]
        self.assertIn("/threequarter-", row["id"])
        anchor = row["scene"]["fields"]["layout"]["value"]["anchors"][0]
        self.assertFalse(full_figure(anchor))
        self.assertIn("大腿", row["prompt"])
        self.assertTrue(compile_scene(row["scene"], delivery=True)["ok"])

    def test_three_quarter_cannot_cut_required_footwork(self):
        from ds.workflow import WorkflowError
        with self.assertRaises(WorkflowError):
            create_portraits("一位女生，场景：公园，倒退着走，七分身")
        row = create_portraits("一位女生，场景：公园，倒退着走")["options"][0]
        self.assertNotIn("/threequarter-", row["id"])
        self.assertIn("脚跟仍抬起", row["prompt"])

    def test_standing_anatomy_reference_is_not_a_rendered_measurement(self):
        row = create_portraits("一位女生，场景：公园，全身，7.5头身")["options"][0]
        anatomy = row["policy"].get("anatomy_plan", {})
        self.assertEqual(anatomy.get("actual_image"), "not_inspected")
        self.assertEqual(anatomy.get("head_count_range"), [7.5, 7.5])
        self.assertIn("头部", row["prompt"])
        self.assertIn("髋", row["prompt"])

    def test_stretch_has_asymmetric_pose_cue(self):
        row = create_portraits("一位女生，场景：窗边，伸懒腰")["options"][0]
        self.assertIn("肩线不完全对称", row["prompt"])
        self.assertIn("重心", row["prompt"])


class IntentDecisionStyleTests(unittest.TestCase):
    def test_widescreen_layout_defaults_to_wide_and_refuses_vertical(self):
        from ds.workflow import WorkflowError
        row = create_portraits("一位女生，场景：古镇石桥", direction="epic-widescreen")["options"][0]
        self.assertEqual(row["scene"]["fields"]["aspect_ratio"]["value"], "16:9")
        with self.assertRaises(WorkflowError):
            create_portraits("一位女生，场景：古镇石桥，竖幅4:5", direction="epic-widescreen")

    def test_symmetry_direction_admits_only_center_axis_candidates(self):
        r = create_portraits("一位女生，场景：雨后街角", direction="symmetrical-pastel", count=3)
        self.assertTrue(r["options"])
        for row in r["options"]:
            box = row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]
            self.assertAlmostEqual(box[0]+box[2]/2, .5)

    def test_polaroid_frame_and_look_are_distinct(self):
        a = create_portraits("一位女生，场景：雨后街角", direction="polaroid-memento")["options"][0]
        b = create_portraits("一位女生，场景：雨后街角", direction="polaroid-framed")["options"][0]
        self.assertIn("不添加日期文字和相框", a["prompt"])
        self.assertIn("白色相纸边", b["prompt"])
        self.assertNotIn("不添加日期文字和相框", b["prompt"])

    def test_visual_texture_and_explicit_no_carrier_are_scoped(self):
        text = "一位女生，场景：雨后街角，无文字载体，无手持道具，画面材质：细密胶片颗粒"
        s = apply_plan(plan_intent({"text":text}), "literal")
        self.assertEqual(s["fields"]["scene"]["value"], "雨后街角")
        self.assertIn("无文字载体", s["fields"]["negative"]["value"])
        self.assertIn("无手持道具", s["fields"]["negative"]["value"])
        self.assertEqual(s["fields"]["texture"]["value"], "细密胶片颗粒")

    def test_style_preset_apply_reuses_exact_common_witness(self):
        from test_style_presets import window_case
        from ds.style_presets import apply_style_preset
        from ds.compiler import compile_scene
        scene, request = window_case()
        result = apply_style_preset(scene, "window-intimate", request)
        self.assertEqual(result["status"], "applied_spec")
        self.assertEqual(result["scene"]["goal"], scene["goal"])
        self.assertTrue(compile_scene(result["scene"], delivery=True)["ok"])
        self.assertEqual(result["actual_image"], "not_inspected")

    def test_explicit_direction_switch_preserves_identity_and_layout(self):
        from copy import deepcopy
        from ds.directions import switch_direction
        from ds.workflow import WorkflowError
        scene = create_portraits("一位女生，场景：雨后街角", direction="film-35mm")["options"][0]["scene"]
        before = deepcopy(scene)
        result = switch_direction(scene, "natural-raw")
        self.assertEqual(scene, before)
        self.assertEqual(result["scene"]["fields"]["subjects.a.appearance"], scene["fields"]["subjects.a.appearance"])
        self.assertEqual(result["scene"]["fields"]["layout"], scene["fields"]["layout"])
        self.assertEqual(result["scene"]["fields"]["style"]["source"], "direction:natural-raw")
        scene["fields"]["style"]["locked"] = True
        with self.assertRaises(WorkflowError):
            switch_direction(scene, "natural-raw")

    def test_cli_preset_apply_and_direction_switch(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        from test_cli import run_cli
        from test_style_presets import window_case
        scene, request = window_case()
        with TemporaryDirectory() as folder:
            bindings = Path(folder)/"request.json"
            bindings.write_text(json.dumps(request,ensure_ascii=False))
            p = run_cli("style-preset","apply","-","--preset","window-intimate","--bindings",str(bindings),"--json",data=json.dumps(scene))
            self.assertEqual(p.returncode,0,p.stdout)
            self.assertEqual(json.loads(p.stdout)["status"],"applied_spec")
        base = create_portraits("一位女生，场景：雨后街角",direction="film-35mm")["options"][0]["scene"]
        p = run_cli("switch-direction","-","--direction","natural-raw","--json",data=json.dumps(base))
        self.assertEqual(p.returncode,0,p.stdout)
        self.assertEqual(json.loads(p.stdout)["to"],"natural-raw")

    def test_direction_switch_can_repair_old_format_without_overwriting_ratio(self):
        from ds.directions import list_directions,switch_direction
        scene = create_portraits("一位女生，场景：雨后街角，4:5",direction="film-35mm")["options"][0]["scene"]
        old = next(d for d in list_directions() if d["id"]=="epic-widescreen")
        for path,value in old["fields"].items():
            scene["fields"][path]={"status":"specified","value":value,"source":"direction:epic-widescreen"}
        scene["coherence"]["fixed"]={path:old["fields"][path] for path in old["fixed_paths"]}
        result=switch_direction(scene,"natural-raw")
        self.assertEqual(result["scene"]["fields"]["aspect_ratio"]["value"],"4:5")

    def test_background_budget_is_contextual_and_respects_declared_people(self):
        ordinary=create_portraits("一位女生，场景：雨后街角")["options"][0]
        self.assertIn("不额外添加背景行人",ordinary["prompt"])
        crowd=create_portraits("一位女生，场景：雨后街角，远处行人")["options"][0]
        self.assertIn("远处行人",crowd["prompt"])
        self.assertNotIn("不额外添加背景行人",crowd["prompt"])


class IntentDecisionFinalReviewTests(unittest.TestCase):
    def test_each_candidate_exposes_literal_fact_projection_trace(self):
        row = create_portraits("一位20岁女生，纯黑超长发空气刘海，场景：雨后街角")["options"][0]
        trace = row.get("fact_projection", {})
        self.assertEqual(trace.get("scope"), "prompt_text_not_image_verification")
        self.assertTrue(any(r["text"] == "纯黑超长发空气刘海" and r["state"] == "literal_present"
                            for r in trace.get("spans", [])))

    def test_head_count_from_typed_appearance_participates_in_geometry_guard(self):
        from ds.validation.scene_validation import validate_scene
        row = create_portraits("一位女生，场景：公园，全身，人物占画高85%")["options"][0]
        scene=row["scene"]
        scene["fields"]["subjects.a.appearance"]["value"] += "；7.5头身"
        scene["goal"] += "，面部占画高18%"
        issues=validate_scene(scene,strict=True)["issues"]
        self.assertTrue(any(i["code"]=="PORTRAIT_PROPORTION" for i in issues))

    def test_three_quarter_cannot_appear_in_full_body_candidate_set(self):
        from ds.validation.scene_validation import validate_scene
        r=create_portraits("女生在天台，人物从头到脚完整入画",count=8)
        self.assertTrue(all("/threequarter-" not in row["id"] for row in r["options"]))
        partial=create_portraits("女生在天台，七分身")["options"][0]["scene"]
        partial["goal"] += "，人物从头到脚完整入画"
        self.assertFalse(validate_scene(partial,strict=True)["ok"])

    def test_three_quarter_visibility_and_series_use_existing_knee_crop(self):
        from ds.wardrobe_facts import visible_wardrobe
        from ds.series import _coded_property
        for framing in ("七分身","七分身，从头顶取至大腿中下部，裁边避开膝关节"):
            s={"fields":{"framing":{"status":"specified","value":framing}},
               "production":{"look":{"subjects":{"a":{"garments":[{"id":"shoes","region":"脚部"},{"id":"coat","region":"上身"}]}}}}}
            look,trace=visible_wardrobe(s)
            self.assertEqual([r["id"] for r in look["subjects"]["a"]["garments"]],["coat"])
            self.assertTrue(any("shoes" in row["path"] for row in trace))
        self.assertEqual(_coded_property("shot","scale","七分身"),_coded_property("shot","scale","膝上景"))
        self.assertIsNotNone(_coded_property("shot","scale","七分身"))


if __name__ == "__main__":
    unittest.main()
