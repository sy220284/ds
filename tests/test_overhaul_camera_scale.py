"""Separate author geometry from actual candidate geometry."""
from copy import deepcopy
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.semantic_facts import project_layout_facts
from ds.shot_semantics import camera_axes
from tools.quality_overhaul_baseline import observe_case


class CameraScaleTests(unittest.TestCase):
    def test_body_relative_camera_height_and_pitch_are_independent(self):
        for phrase, direction in (("保持水平", "level"), ("俯拍", "down"), ("仰拍", "up")):
            brief = "女生在老街，镜头放在她腰部，"+phrase+"，全身。"
            with self.subTest(brief=brief):
                plan = plan_intent(brief, _include_choices=False)
                rows = plan["semantic_facts"]["facts"]
                self.assertIn(("camera.height", "waist", "镜头放在她腰部"),
                              [(r["axis"], r["canonical"], r["raw"]) for r in rows])
                self.assertIn(("camera.pitch", direction), [(r["axis"],r["canonical"]) for r in rows])
                report = create_portraits(brief)
                self.assertEqual(report["delivery_status"], "ready")
                a = camera_axes(report["options"][0]["scene"]["fields"]["camera.angle"]["value"])
                self.assertEqual((a.height,a.direction), ("腰", direction))

    def test_relative_camera_must_bind_a_real_actor(self):
        for brief in ("女生在老街，镜头放在他腰部，保持水平，全身。",
                      "两位女生在老街，镜头放在她腰部，保持水平，全身。",
                      "女生在展厅，画中男子看向窗外，镜头放在她腰部，保持水平，全身。"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertTrue(p["questions"] or p["conflicts"])
                self.assertFalse(any(r["axis"]=="camera.height" for r in p["semantic_facts"]["facts"]))

    def test_source_scale_is_pending_until_actual_full_figure_layout(self):
        for token in ("七成半", "75%"):
            brief = "女生在街边，人物占画面高度的"+token+"，全身。"
            with self.subTest(token=token):
                plan = plan_intent(brief,_include_choices=False)
                graph = plan["semantic_facts"]
                self.assertFalse(any(r["axis"]=="figure.frame_height" for r in graph["facts"]))
                row = next(r for r in graph["unprojected_facts"] if r["axis"]=="figure.frame_height")
                self.assertEqual((row["owner"],row["canonical"],row["raw"]),("a",.75,"人物占画面高度的"+token))
                self.assertEqual(brief[slice(*row["span"])],row["raw"])
                report = create_portraits(brief)
                self.assertEqual(report["delivery_status"],"ready")
                actual = report["options"][0]["layout_facts"]
                self.assertEqual([(r["owner"],r["axis"],r["canonical"]) for r in actual],
                                 [("a","figure.frame_height",.75)])
                self.assertTrue(any(r["predicate"]=="figure.frame_height" and r["value"]==.75
                                    for r in observe_case({"id":"scale","brief":brief})["facts"]))

    def test_layout_witness_rejects_wrong_scale_crop_missing_source(self):
        brief="女生在街边，人物占画面高度的75%，全身。"
        plan=plan_intent(brief,_include_choices=False)
        scene=create_portraits(brief)["options"][0]["scene"]
        graph=plan["semantic_facts"]; receipt=plan["fact_receipt"]
        self.assertTrue(project_layout_facts(graph,receipt,scene))
        for mutation in ("wrong_height","crop","wrong_owner","goal","source"):
            with self.subTest(mutation=mutation):
                s=deepcopy(scene); g=deepcopy(graph); r=deepcopy(receipt)
                a=s["fields"]["layout"]["value"]["anchors"][0]
                if mutation=="wrong_height": a["box"][3]=.12
                elif mutation=="crop": a.update(role="人物上半身",label="人物上半身")
                elif mutation=="wrong_owner": a["subject"]="b"
                elif mutation=="goal": s["goal"]="女生在街边，全身"
                elif mutation=="source": g["unprojected_facts"][0]["raw"]="人物占画面高度的12%"
                self.assertEqual(project_layout_facts(g,r,s),[])

    def test_quoted_ambiguous_and_conditional_numbers_not_asserted(self):
        for brief in ("女生在街边，海报写着“人物占画面高度的75%”",
                      "女生在街边，人物占画面高度的75%还是80%？",
                      "女生在街边，若下雨则人物占画面高度的75%",
                      "两位女生在街边，人物占画面高度的75%"):
            with self.subTest(brief=brief):
                graph=plan_intent(brief,_include_choices=False)["semantic_facts"]
                self.assertFalse(any(r["axis"]=="figure.frame_height"
                                     for k in ("facts","unprojected_facts") for r in graph[k]))
