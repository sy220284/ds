"""Head orientation and eye targets are independent, source-bound axes."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent


class OcularAxisScope(unittest.TestCase):
    def test_front_head_and_side_gaze_preserve_both_facts(self):
        for face, eyes in (("面对镜头", "视线向右"), ("脸部朝向镜头", "目光朝左侧"),
                           ("头部朝镜头", "眼睛向右看")):
            with self.subTest(face=face, eyes=eyes):
                brief = f"女生在公园，{face}但{eyes}，全身。"
                p = plan_intent(brief, _include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"], p["questions"])
                fields = p["candidates"][0]["scene"]["fields"]
                self.assertEqual(face, fields["subjects.a.head_pose"]["value"])
                self.assertEqual(eyes, fields["subjects.a.gaze"]["value"])
                rows = p["semantic_facts"]["facts"]
                self.assertTrue(any(r["axis"]=="head_pose" and r["owner"]=="a" and r["raw"]==face
                                    and r["canonical"]=="front_to_camera" for r in rows), rows)
                result = create_portraits(brief, count=1)
                self.assertEqual("ready", result["delivery_status"], result["questions"])
                option = result["options"][0]
                self.assertIn(face, option["prompt"])
                self.assertIn(eyes, option["prompt"])
                self.assertTrue(compile_scene(option["scene"], delivery=True)["ok"])
                for path, wrong in (("head_pose", "正侧脸"), ("gaze", "看向镜头")):
                    tampered = deepcopy(option["scene"])
                    tampered["fields"]["subjects.a."+path]["value"] = wrong
                    self.assertFalse(compile_scene(tampered, delivery=True)["ok"], path)

    def test_explicit_head_does_not_assert_eye_contact(self):
        p = plan_intent("女生在公园，脸部朝向镜头", _include_choices=False)
        fields = p["candidates"][0]["scene"]["fields"]
        self.assertEqual("脸部朝向镜头", fields["subjects.a.head_pose"]["value"])
        self.assertNotIn("subjects.a.gaze", fields)
        for part in ("海报写着‘面对镜头’", "如果下雨，脸部朝向镜头", "脸部朝向镜头？"):
            with self.subTest(part=part):
                q = plan_intent("女生在公园，"+part, _include_choices=False)
                self.assertFalse(any(r["axis"]=="head_pose" for r in q["semantic_facts"]["facts"]))

    def test_independently_negated_water_surface_targets(self):
        for target in ("湖面", "河面", "江面", "水面", "海面"):
            with self.subTest(target=target):
                brief = f"女生在湖边，既不看向镜头也不注视{target}，看向远方，全身。"
                p = plan_intent(brief, _include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"], p["questions"])
                facts = p["semantic_facts"]["facts"]
                self.assertTrue(any(r["axis"]=="gaze" and r["raw"]=="不注视"+target
                                    and r["canonical"]==target and r["polarity"]=="negative" for r in facts), facts)
                self.assertTrue(any(r["axis"]=="gaze" and r["canonical"]=="camera" and r["polarity"]=="negative" for r in facts), facts)
                result = create_portraits(brief, count=1)
                self.assertEqual("ready", result["delivery_status"], result["questions"])
                scene = result["options"][0]["scene"]
                bad = deepcopy(scene)
                bad["fields"].pop("negative", None)
                bad["fields"]["subjects.a.gaze"]["value"] = "注视"+target
                self.assertFalse(compile_scene(bad, delivery=True)["ok"])
        for target in ("湖面", "窗外", "海面"):
            result = create_portraits(f"女生在湖边，注视{target}，全身", count=1)
            self.assertEqual("ready",result["delivery_status"])
            scene = result["options"][0]["scene"]
            bad = deepcopy(scene)
            bad["fields"]["subjects.a.gaze"]["value"] = "看向远方"
            self.assertFalse(compile_scene(bad,delivery=True)["ok"])
        p = plan_intent("女生在湖边，既不看向镜头也不注视未知物，视线向右", _include_choices=False)
        self.assertTrue(p["questions"])
        self.assertFalse(any(r["axis"]=="gaze" and r["polarity"]=="negative" for r in p["semantic_facts"]["facts"]))

    def test_explicit_anonymous_gaze_target_is_not_another_actor(self):
        for target in ("左前方的人群", "右前方的游客", "远处的行人"):
            with self.subTest(target=target):
                brief = f"女生在湖边，既不看向镜头也不注视湖面，只望{target}，全身。"
                p = plan_intent(brief, _include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"], p["questions"])
                rows = p["semantic_facts"]["facts"]
                self.assertTrue(any(r["axis"]=="gaze" and r["canonical"]==target and r["raw"]=="只望"+target for r in rows), rows)
                self.assertEqual(2, sum(r["axis"]=="gaze" and r["polarity"]=="negative" for r in rows), rows)
                result = create_portraits(brief, count=1)
                self.assertEqual("ready", result["delivery_status"], result["questions"])
                scene = result["options"][0]["scene"]
                self.assertEqual({"a"}, {p.split(".")[1] for p in scene["fields"] if p.startswith("subjects.")})
                self.assertIn("只望"+target, result["options"][0]["prompt"])
                for wrong in ("看向镜头", "看向远方", "看向窗外"):
                    bad = deepcopy(scene)
                    bad["fields"]["subjects.a.gaze"]["value"] = wrong
                    self.assertFalse(compile_scene(bad, delivery=True)["ok"], wrong)
                same = deepcopy(scene)
                same["fields"]["subjects.a.gaze"]["value"] = "看向"+target
                self.assertTrue(compile_scene(same, delivery=True)["ok"])
        p = plan_intent("女生在湖边，既不看向镜头也不注视湖面，只望左前方的朋友", _include_choices=False)
        self.assertTrue(p["questions"])
        self.assertFalse(any(r["axis"]=="gaze" and r["polarity"]=="negative" for r in p["semantic_facts"]["facts"]))

    def test_structured_surface_or_population_target_reuses_description_guard(self):
        from ds.goal_claims import control_value
        from ds.semantic_vocabulary import gaze_description_conflict
        for target in ("湖面", "左前方的人群"):
            for raw in ("直视镜头", "不看向"+target):
                with self.subTest(target=target, raw=raw):
                    value = {"target":target,"description":"目光柔和，"+raw}
                    self.assertEqual(raw, gaze_description_conflict(target,value["description"]))
                    self.assertIsNone(control_value("subjects.a.gaze",{"status":"specified","value":value}))
            value = {"target":target,"description":"看向"+target}
            self.assertIsNone(gaze_description_conflict(target,value["description"]))
            self.assertEqual(target,control_value("subjects.a.gaze",{"status":"specified","value":value}))
        from ds.gaze_semantics import literal_gaze_fact
        self.assertIsNone(literal_gaze_fact("不只望左前方的人群"))
        p = plan_intent("女生在湖边，不看向左前方的人群，视线向右", _include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"], p["questions"])
        self.assertTrue(any(r["axis"]=="gaze" and r["canonical"]=="左前方的人群" and r["polarity"]=="negative"
                            for r in p["semantic_facts"]["facts"]))

    def test_gaze_past_lens_preserves_actual_endpoint_not_camera(self):
        for phrase, target in (("目光越过镜头看向远处海面","海面"),
                               ("视线越过相机注视远处的湖面","湖面")):
            with self.subTest(phrase=phrase):
                brief = "女生在海边，"+phrase+"，全身"
                p = plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                rows = p["semantic_facts"]["facts"]
                self.assertTrue(any(r["axis"]=="gaze" and r["canonical"]==target and r["raw"]==phrase for r in rows),rows)
                result = create_portraits(brief,count=1)
                self.assertEqual("ready",result["delivery_status"],result["questions"])
                self.assertIn(phrase,result["options"][0]["prompt"])
                bad = deepcopy(result["options"][0]["scene"])
                bad["fields"]["subjects.a.gaze"]["value"] = "看向镜头"
                self.assertFalse(compile_scene(bad,delivery=True)["ok"])
        from ds.gaze_semantics import literal_gaze_fact
        self.assertIsNone(literal_gaze_fact("目光越过镜头看向远处未知物"))
