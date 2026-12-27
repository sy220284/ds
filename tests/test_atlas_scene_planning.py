"""Reference-derived, model-facing user journey tests; no pixel inference."""
import unittest

from ds.create import create_portraits
from ds.workflow import WorkflowError
from ds.frame_review import frame_review_plan


class AtlasScenePlanningTests(unittest.TestCase):
    def test_named_location_is_recognized(self):
        for place in ("灯塔旁", "教堂前", "雪地中", "花径上", "山野中"):
            with self.subTest(place=place):
                report = create_portraits("女生在" + place)
                self.assertEqual(report["delivery_status"], "ready")
                self.assertIn(place, report["options"][0]["scene"]["fields"]["scene"]["value"])

    def test_full_landmark_candidates_fit_canvas_and_are_distinct(self):
        primary_heights = []
        for ratio in ("4:5", "9:16", "16:9"):
            report = create_portraits("女生在灯塔海边，全身，画幅"+ratio, count=3)
            self.assertEqual(report["delivery_status"], "ready")
            self.assertEqual(len(report["options"]), 3)
            heights = []
            for row in report["options"]:
                fields = row["scene"]["fields"]
                anchors = fields["layout"]["value"]["anchors"]
                self.assertEqual(anchors[0]["role"], "人物全身")
                self.assertEqual(anchors[1]["label"], "灯塔")
                self.assertTrue(anchors[1]["keep"])
                self.assertIn("no_overlap", {r["kind"] for r in fields["layout"]["value"]["relations"]})
                self.assertIn("灯塔", row["prompt"])
                self.assertEqual(row["policy"]["actual_image"], "not_inspected")
                heights.append(anchors[0]["box"][3])
            self.assertGreaterEqual(len(set(heights)), 2)
            primary_heights.append(heights[0])
        self.assertEqual(len(set(primary_heights)), 3)

    def test_exact_author_scale_remains_exact(self):
        row = create_portraits("女生在灯塔海边，人物只占画高35%")["options"][0]
        self.assertAlmostEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3], .35)

    def test_unbound_structure_not_ready(self):
        with self.assertRaises(WorkflowError) as error:
            create_portraits("女生在海边，框中框")
        self.assertEqual(error.exception.code, "shot_structure_required")

    def test_bound_frame_is_qualitative_and_requires_observation(self):
        row = create_portraits("女生在拱廊，框中框")["options"][0]
        method = row["policy"]["composition_method"]
        self.assertEqual(method["id"], "atl-04-f67358ac8452")
        self.assertIn("拱廊", method["instruction"])
        self.assertNotIn("23%", row["prompt"])
        self.assertTrue(any(c["required"] and c["kind"]=="shot_method_evidence"
                            for c in frame_review_plan(row["scene"])["requirements"]))

    def test_explicit_symmetry_routes_named_method(self):
        row = create_portraits("女生在拱廊，中心对称")["options"][0]
        self.assertEqual(row["policy"]["composition_method"]["id"], "atl-04-82cdb3b49e65")
        self.assertEqual(row["prompt_scope"], "specification_ready")

    def test_actual_light_variants_and_evidence(self):
        report = create_portraits("女生在灯塔海边，全身", count=3)
        self.assertGreaterEqual(len({r["scene"]["fields"]["light"]["value"] for r in report["options"]}), 2)
        for row in report["options"]:
            self.assertTrue(any(c["required"] and c["kind"]=="shot_light_evidence"
                                for c in frame_review_plan(row["scene"])["requirements"]))
        row = create_portraits("女生在灯塔海边，全身，侧逆光")["options"][0]
        self.assertEqual(row["scene"]["fields"]["light"]["value"], "侧逆光")

    def test_landmark_reading_order_and_region_stay_truthful(self):
        rows = create_portraits("女生在灯塔海边，全身，竖幅9:16", count=3)["options"]
        for row in rows:
            layout = row["scene"]["fields"]["layout"]["value"]
            self.assertEqual(row["policy"]["landmark_plan"]["primary"], layout["attention"][0])
            self.assertEqual(row["ranking"]["decision"]["primary_read"],
                             "environment" if layout["attention"][0]=="landmark" else "subject")
            width, height = layout["anchors"][1]["box"][2:]
            self.assertGreater(height, 0)
            self.assertLess(width * (9/16) / height, .60)

    def test_changed_location_cannot_reuse_stale_landmark_layout(self):
        from ds.compiler import compile_scene
        scene = create_portraits("女生在灯塔海边，全身")["options"][0]["scene"]
        scene["fields"]["scene"]["value"] = "公园"
        result = compile_scene(scene, delivery=True)
        self.assertFalse(result["ok"])
        self.assertIn("SHOT_LANDMARK_CARRIER_CHANGED", {i["code"] for i in result["issues"]})

    def test_saved_frame_cannot_keep_unbound_structure_after_change(self):
        from ds.compiler import compile_scene
        scene = create_portraits("女生在拱廊，框中框")["options"][0]["scene"]
        scene["fields"]["scene"]["value"] = "海边"
        result = compile_scene(scene, delivery=True)
        self.assertFalse(result["ok"])
        self.assertIn("SHOT_STRUCTURE_REQUIRED", {i["code"] for i in result["issues"]})

    def test_specialized_review_unknown_and_failed_repair(self):
        from ds.frame_review import review_frame
        row = create_portraits("女生在拱廊，框中框")["options"][0]
        scene = row["scene"]
        plan = frame_review_plan(scene)
        checks = [c for c in plan["requirements"] if c["kind"]=="shot_method_evidence"]
        self.assertGreaterEqual(len(checks),2)
        items = [{"id":c["id"], "state":"pass","note":"人工观测，可见依据"} for c in plan["requirements"]]
        item = next(i for i in items if i["id"]==checks[0]["id"])
        item.pop("note")
        report = review_frame(scene, {"plan_id": plan["plan_id"],"items":items})
        self.assertFalse(report["production_ready"])
        self.assertEqual(next(r for r in report["results"] if r["id"]==item["id"])["state"],"unknown")
        item.update(state="fail",note="拱廊没有形成开口，边缘压住头发")
        report = review_frame(scene, {"plan_id": plan["plan_id"],"items":items})
        self.assertFalse(report["production_ready"])
        self.assertIn("拱廊没有形成开口",report["portrait_correction"]["prompt"])
        self.assertIn("内部画窗",report["portrait_correction"]["prompt"])

    def test_environment_portrait_does_not_need_prose_confirmation(self):
        report = create_portraits("女生在灯塔海边，环境人像，全身")
        self.assertEqual(report["delivery_status"], "ready")
        self.assertIn("环境人像",report["options"][0]["prompt"])

    def test_negated_and_quoted_landmarks_do_not_add_anchors(self):
        for goal in ("女生，场景：海边，不出现灯塔，全身",
                     "女生，场景：海边写有“灯塔”的牌子，全身"):
            with self.subTest(goal=goal):
                row = create_portraits(goal)["options"][0]
                self.assertFalse(any(a["id"]=="landmark" for a in row["scene"]["fields"]["layout"]["value"]["anchors"]))

    def test_reframe_preserves_specialized_review_or_refuses_crop(self):
        from ds.layout import reframe_scene
        from ds.compiler import compile_scene
        from ds.layout import LayoutError
        for goal, kind in (("女生在灯塔海边，全身","shot_light_evidence"),
                           ("女生在拱廊，框中框","shot_method_evidence")):
            with self.subTest(goal=goal):
                scene = create_portraits(goal)["options"][0]["scene"]
                # With the narrower default canvas, 3:5 is a feasible new
                # aspect retaining both protected anchors; 3:4 now cannot
                # retain the vertical extent for the lighthouse candidate.
                self.assertEqual(scene["fields"]["aspect_ratio"]["value"],"9:16")
                target = "3:5" if "灯塔" in goal else "3:4"
                reframed = reframe_scene(scene,target)
                self.assertEqual(reframed["fields"]["aspect_ratio"]["value"],target)
                self.assertTrue(compile_scene(reframed,delivery=True)["ok"])
                self.assertTrue(any(c["kind"]==kind and c["required"] for c in frame_review_plan(reframed)["requirements"]))
                if "灯塔" in goal:
                    self.assertEqual({a["id"] for a in reframed["fields"]["layout"]["value"]["anchors"]},{"figure","landmark"})
                    for blocked in ("9:21","3:4"):
                        with self.assertRaises(LayoutError):
                            reframe_scene(scene,blocked)

    def test_labelled_person_retains_scene_and_intent(self):
        row = create_portraits("人物：女生；场景：教堂前；景别：全身")
        self.assertEqual(row["delivery_status"],"ready")
        self.assertIn("教堂",row["options"][0]["prompt"])

    def test_specialized_checks_have_independent_repair_targets(self):
        row = create_portraits("女生在拱廊，框中框")["options"][0]
        req = frame_review_plan(row["scene"])["requirements"]
        for kind in ("shot_method_evidence","shot_light_evidence"):
            targets = [c["expected"]["declared"] for c in req if c["kind"]==kind]
            self.assertGreaterEqual(len(set(targets)),2)

    def test_scene_edit_retires_only_automatic_structure(self):
        from test_atlas_default_lifecycle import edits
        from ds.compiler import compile_scene
        auto = create_portraits("女生在拱廊，全身")["options"][0]["scene"]
        self.assertEqual(auto["fields"]["composition"]["value"],"中心对称")
        rc,out = edits(auto,changes={"scene":"公园","goal":"女生在公园，全身"})
        self.assertEqual(rc,0,out)
        self.assertNotEqual(out["fields"]["composition"]["value"],"中心对称")
        self.assertTrue(compile_scene(out,delivery=True)["ok"])
        authored = create_portraits("女生在拱廊，中心对称")["options"][0]["scene"]
        rc,out = edits(authored,changes={"scene":"公园","goal":"女生在公园，中心对称"})
        self.assertNotEqual(rc,0,out)

    def test_environment_first_keeps_landmark_as_actual_first_read(self):
        row = create_portraits("女生在灯塔海边，人物只占画高5%，环境为主")["options"][0]
        layout = row["scene"]["fields"]["layout"]["value"]
        self.assertEqual(layout["attention"][0],"landmark")
        self.assertEqual(row["ranking"]["decision"]["primary_read"],"environment")
        self.assertAlmostEqual(layout["anchors"][0]["box"][3],.05)

    def test_landmark_scale_is_model_readable_and_reviewable(self):
        report = create_portraits("女生在灯塔海边，全身，横幅16:9",count=3)
        options = report["options"]
        prompt=options[0]["prompt"]
        self.assertGreaterEqual(options[0]["policy"]["planned_geometry"]["box"][3], .8)
        self.assertIn("完整人物轮廓占据画面大部分高度，从头到脚入画", prompt)
        self.assertIn("灯塔：画面偏左，纵向中心偏上，地标完整轮廓中等尺度，保持可辨", prompt)
        balanced = next(row for row in options if "/envfull-" in row["id"])
        self.assertLess(balanced["policy"]["planned_geometry"]["box"][3], .7)
        self.assertIn("完整人物与周围空间同时可见，从头到脚入画", balanced["prompt"])
        self.assertIn("地标完整轮廓中等至较大尺度，保持可辨", balanced["prompt"])
        self.assertIn("人物全身和灯塔轮廓不重叠",prompt)
        self.assertNotRegex(prompt,r"画高\s*\d+%")
        self.assertNotIn("身体中线距左边",options[0]["prompt"])
        for row in options:
            config=row["policy"]["review_measurements"]
            review = frame_review_plan(row["scene"],measurements=config)
            anchors={a["id"]:a for a in row["scene"]["fields"]["layout"]["value"]["anchors"]}
            self.assertEqual(row["policy"]["planned_geometry"]["box"],anchors["figure"]["box"])
            self.assertEqual(anchors["figure"]["role"],"人物全身")
            self.assertEqual(anchors["landmark"]["role"],"地标完整可辨")
            measured=[r["expected"] for r in review["requirements"] if r["kind"]=="anchor_measurement"]
            self.assertEqual({r["anchor"] for r in measured},{"figure","landmark"})
            for expected in measured:
                self.assertEqual(expected["box"],anchors[expected["anchor"]]["box"])
                self.assertEqual(expected["tolerance"],config["anchors"][expected["anchor"]][expected["metric"]])
                if expected["metric"]=="height_fraction":
                    self.assertEqual(expected["target"],anchors[expected["anchor"]]["box"][3])
            criterion = next(c for c in review["requirements"] if c["kind"]=="shot_landmark_evidence")
            self.assertTrue(criterion["required"] and criterion["evidence_required"])
            self.assertEqual(criterion["expected"]["landmark"],"灯塔")
            self.assertIn("landmark",row["policy"]["review_measurements"]["anchors"])
        exact=create_portraits("女生在灯塔海边，人物只占画高5%")["options"][0]
        self.assertEqual(exact["prompt"].count("5%"),1)
        self.assertIn("人物只占画高5%",exact["scene"]["goal"])
        self.assertAlmostEqual(exact["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.05)
        self.assertTrue(any("5%" in span["text"] and "layout" in span["paths"]
                            and span["state"]=="literal_present" for span in exact["fact_projection"]["spans"]))
