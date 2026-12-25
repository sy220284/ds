"""Regression witnesses from synthetic CLI audit, not pixel-quality assessments."""
import json
import unittest
from pathlib import Path
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent
from ds.render.render_service import prepare_render_prompt
from ds.workflow import WorkflowError

FIXTURES = Path(__file__).parent / "fixtures" / "closed_loop"

def scene(name):
    return json.loads((FIXTURES / (name + ".json")).read_text())

class ClosedLoopAudit(unittest.TestCase):
    def test_exact_height_aliases(self):
        for percent in (5, 85):
            with self.subTest(percent=percent):
                result = create_portraits(f"女生在海边，全身，人物占画面高度{percent}%")
                box = result["options"][0]["policy"]["planned_geometry"]["box"]
                self.assertAlmostEqual(box[3], percent / 100)

    def test_full_feet_conflict(self):
        with self.assertRaises(WorkflowError):
            create_portraits("女生在天台，半身，双脚完整入画")

    def test_pose_questions_isolated(self):
        result = create_portraits("女生在天台，倒退着走，背景蓝色？")
        self.assertIn("前脚掌先触地", result["options"][0]["prompt"])

    def test_explicit_conflicts_cannot_compile(self):
        for name in ("numeric-prose", "camera-contradict-0", "camera-contradict-1",
                     "camera-contradict-2", "camera-contradict-3", "landing-airborne",
                     "eye-prose-typed", "mouth-prose-typed", "eye-inner-conflict",
                     "shot-conflicting-aliases-nolayout", "post-duplicate-region",
                     "timeline-null-holder", "gaze-body-origin", "motion-capture-conflict",
                     "button-both-hold-bag"):
            with self.subTest(name=name):
                self.assertFalse(compile_scene(scene(name), delivery=True)["ok"])

    def test_hidden_eye_projection(self):
        result = compile_scene(scene("part-excluded"), delivery=True)
        self.assertTrue(result["ok"])
        for style in ("compact", "full", "legacy"):
            with self.subTest(style=style):
                self.assertNotIn("深蓝虹膜", prepare_render_prompt(result, style, None)["prompt"])

    def test_removed_anchor_not_in_visible_layout(self):
        from ds.global_layout_controls import layout_for_global_prompt
        spec = scene("ref-remove-anchor")
        self.assertTrue(compile_scene(spec, delivery=True)["ok"])
        self.assertNotIn("cup", [r["id"] for r in layout_for_global_prompt(spec)["anchors"]])

    def test_same_target_name_and_id(self):
        self.assertTrue(compile_scene(scene("gaze-label-same-id"), delivery=True)["ok"])

class ClosedLoopCommandAudit(unittest.TestCase):
    def test_questions_are_not_selections(self):
        for q, path in (("50mm？", "camera.lens_mm"), ("半身？", "framing"), ("发型：马尾？", "subjects.a.hair"), ("侧逆光？", "light"), ("风格：油画？", "style")):
            with self.subTest(q=q):
                row = plan_intent({"text":"女生在天台，" + q})
                from ds.intent_planner import apply_plan
                fields = apply_plan(row, "literal")["fields"]
                self.assertNotIn(fields.get(path, {}).get("source"), ("intent:literal", "brief:hair"))
                self.assertTrue(row.get("questions"), row)

    def test_review_invalid_geometry(self):
        from ds.frame_review import frame_review_plan, review_frame
        spec = scene("create")
        measurements = {"anchors":{"figure":{"height_fraction":1,"center_y":1,"width_fraction":1,"center_x":1}}}
        plan = frame_review_plan(spec, measurements=measurements)
        data = {"plan_id":plan["plan_id"],"items":[{"id":r["id"],"state":"pass","note":"synthetic",
                **({"measured":{"height_fraction":0,"center_y":0,"width_fraction":.88,"center_x":.02}[r["expected"]["metric"]]}
                   if r["kind"]=="anchor_measurement" else {})} for r in plan["requirements"]]}
        result = review_frame(spec, data, measurements=measurements)
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("measurement_review"))

    def test_light_study_scope(self):
        from ds.light_study import build_light_study, LightStudyError
        for name in ("light-study-na", "light-study-far"):
            with self.subTest(name=name), self.assertRaises(LightStudyError):
                build_light_study(scene(name))

    def test_round_goal_cannot_be_shadowed(self):
        from ds.rounds import start_round
        with self.assertRaises(WorkflowError):
            start_round(scene("create"), goal="最新目标", changes={"goal":"另一个目标"})

    def test_watch_relocation(self):
        from ds.wardrobe_items import preview_wardrobe, WardrobeError
        with self.assertRaises(WardrobeError):
            preview_wardrobe(scene("watch-scene"), scene("watch-bypass"))

    def test_exact_negative_problem_search(self):
        import subprocess, sys
        result = subprocess.run([sys.executable,"-m","ds","method","list","--query","不想一直看镜头","--json"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(result.stdout))

    def test_edit_ratio_requires_reframe(self):
        from ds.workflow import revise_scene
        with self.assertRaises(WorkflowError):
            revise_scene(scene("explicit-landscape"), {"aspect_ratio":"9:16"})

    def test_series_prompt_binding(self):
        from ds.series_receipt import series_review_plan, SeriesReceiptError
        with self.assertRaises(SeriesReceiptError):
            series_review_plan(scene("series-altered-prompt"))

    def test_pose_phase_and_seated_frame(self):
        for phase, expected in (("准备跳起", "尚未离地"), ("落地", "脚掌已经接触地面"), ("哈欠打到一半，半闭眼", "双唇分开但未张到最大")):
            with self.subTest(phase=phase):
                row = create_portraits("女生在天台，" + phase)["options"][0]
                self.assertIn(expected, row["prompt"])
        row = create_portraits("女生在天台，半身，坐姿")["options"][0]
        self.assertIn("半身", row["prompt"])

    def test_head_count_and_night(self):
        result = create_portraits("女生在天台，全身，头身比7:1")["options"][0]
        self.assertIn("头身比7:1", result["prompt"])
        for place in ("天台", "海边", "窗边"):
            row = create_portraits("女生在"+place+"，夜晚")["options"][0]
            light = row["scene"]["fields"]["light"]["value"]
            self.assertNotIn("斜向开阔天光", light)
            self.assertIn("夜", light)

    def test_cast_defaults_and_duplicate_layout(self):
        out = compile_scene(scene("cast-default-conflict"), delivery=True)
        self.assertTrue(out["ok"])
        self.assertNotIn("20岁", out["prompt"])
        self.assertNotIn("披肩散发", out["prompt"])
        self.assertIn("40岁", out["prompt"])
        self.assertFalse(compile_scene(scene("duplicate-person"), delivery=True)["ok"])

    def test_small_figure_requires_separate_detail(self):
        row = create_portraits("女生在海边，全身，人物占画面高度5%，双眼清晰可见")["options"][0]
        self.assertAlmostEqual(row["policy"]["planned_geometry"]["box"][3], .05)
        self.assertTrue(row["policy"]["portrait_warnings"])

    def test_pose_assets_reflow_same_anchor(self):
        import subprocess, sys
        base = FIXTURES / "create.json"
        for asset in ("bms-pose-floor-cross-legged", "bms-pose-side-lie-stacked",
                      "bms-pose-deep-squat-heels", "bms-pose-supine-bent-knees"):
            with self.subTest(asset=asset):
                result = subprocess.run([sys.executable,"-m","ds","assets","apply",str(base),asset,"--subject","a","--json"],
                                        capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stdout)
                spec=json.loads(result.stdout)
                self.assertTrue(compile_scene(spec,delivery=True)["ok"])
                self.assertEqual(spec["fields"]["layout"]["value"]["anchors"][0]["id"], "figure")
                self.assertNotEqual(spec["fields"]["layout"]["value"]["anchors"][0]["box"],
                                    scene("create")["fields"]["layout"]["value"]["anchors"][0]["box"])

    def test_variants_strict_candidate_and_capability(self):
        import subprocess, sys
        args=[sys.executable,"-m","ds","variants",str(FIXTURES/"variable.json"),"--options",str(FIXTURES/"options.json"),"--count","1","--report","--json"]
        result=subprocess.run(args,capture_output=True,text=True)
        data=json.loads(result.stdout)
        self.assertEqual(result.returncode,2,data)
        self.assertFalse(data["ok"])
        self.assertFalse(data["variants"])
        from ds.compiler import validate_scene
        spec=scene("contradictory-variant")
        strict=validate_scene(spec, strict=True)
        self.assertFalse(strict["capabilities"]["prompt"]["ready"])
        self.assertTrue(strict["capabilities"]["layout-map"]["ready"])
        self.assertTrue(strict["capabilities"]["camera-report"]["ready"])

    def test_frame_review_plan_separates_spec_from_checklist(self):
        from ds.frame_review import frame_review_plan, review_frame
        spec=scene("contradictory-variant")
        plan=frame_review_plan(spec)
        self.assertFalse(plan["spec_ready"])
        observations={"plan_id":plan["plan_id"],"items":[{"id":r["id"],"state":"pass","note":"synthetic test"} for r in plan["requirements"]]}
        review=review_frame(spec,observations)
        self.assertFalse(review["production_ready"])

    def test_template_replaces_canonical_figure_only_with_permission(self):
        from ds.scene_templates import plan_scene_template
        spec=scene("template-existing-person")
        params=scene("template-existing-person-params")
        replace=["composition.description","framing.description"]
        with self.assertRaises(WorkflowError):
            plan_scene_template(spec,"off-center-corridor",params,replace)
        result=plan_scene_template(spec,"off-center-corridor",params,[*replace,"layout.anchors"])
        self.assertTrue(compile_scene(result["scene"],delivery=True)["ok"])
        from ds.figure_scale import full_figure
        self.assertEqual(sum(full_figure(a) for a in result["scene"]["fields"]["layout"]["value"]["anchors"]),1)

    def test_limit_conflict_and_count_shortfall(self):
        import subprocess, sys
        result=subprocess.run([sys.executable,"-m","ds","recommend",str(FIXTURES/"create.json"),
                               "--method","ds-aesthetic-tonal-scale","--limit","0","--json"],capture_output=True,text=True)
        self.assertEqual(result.returncode,2,result.stdout)
        self.assertEqual(json.loads(result.stdout)["error"]["code"],"invalid_recommend_options")
        result=create_portraits("女生在天台，全身，人物占画高85%，人物居中",count=8)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["requested_count"],8)
        self.assertEqual(result["shortfall"],8-len(result["options"]))

    def test_cast_explicit_conflict_and_cast_only_draft(self):
        from ds.draft import build_draft
        out=build_draft(scene("cast-default-brief-core"))
        self.assertTrue(compile_scene(out["scene"],delivery=True)["ok"])
        spec=scene("cast-default-conflict")
        spec["fields"]["subjects.a.appearance"]={"status":"specified","value":"明确20岁女性"}
        spec["fields"]["subjects.a.hair"]={"status":"specified","value":"披肩散发"}
        result=compile_scene(spec,delivery=True)
        self.assertFalse(result["ok"])
        self.assertIn("IDENTITY_FRAME_AGE_CONFLICT",{row["code"] for row in result["issues"]})
        self.assertIn("IDENTITY_FRAME_HAIR_CONFLICT",{row["code"] for row in result["issues"]})

    def test_owner_scoped_backward_step(self):
        row=create_portraits("女生在天台，女生在后退，双脚完整入画")["options"][0]
        self.assertIn("前脚掌先触地", row["prompt"])
        self.assertNotIn("/waist-",row["id"])
        self.assertGreater(row["policy"]["planned_geometry"]["box"][3], .4)
