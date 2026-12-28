import unittest

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene


class LocalSupportIntent(unittest.TestCase):
    def test_explicit_ground_contacts_preserve_actor_and_source(self):
        for phrase in ("双脚踩实地面", "左脚着地", "右脚稳稳踩在地面上", "前脚刚落地", "双脚踏实地板"):
            with self.subTest(phrase=phrase):
                text = "一位女生在公园，全身，" + phrase
                plan = plan_intent(text, _include_choices=False)
                self.assertFalse(plan["questions"], plan["questions"])
                self.assertFalse(plan["conflicts"], plan["conflicts"])
                self.assertTrue(any(r["text"] == phrase and "subjects.a.footwork" in r["paths"]
                                    for r in plan["fact_receipt"]["spans"]))
                result = create_portraits(text, count=1)
                scene = result["options"][0]["scene"]
                self.assertEqual(result["delivery_status"], "ready")
                self.assertIn(phrase, scene["fields"]["subjects.a.footwork"]["value"])
                self.assertTrue(compile_scene(scene, delivery=True)["ok"])

    def test_same_ground_contact_conflicts_with_airborne_phase(self):
        for phrase in ("双脚踩实地面", "左脚着地", "右脚稳稳踩在地面上", "前脚刚落地"):
            with self.subTest(phrase=phrase):
                plan = plan_intent("一位女生在公园，腾空，" + phrase, _include_choices=False)
                self.assertTrue(any("腾空" in c["values"] and phrase in c["values"]
                                    for c in plan["conflicts"]), plan["conflicts"])

    def test_body_local_contact_not_a_new_scene_or_ground_witness(self):
        for phrase, axis in (("双手叠放在膝上", "hand_gesture"), ("左手撑着左膝", "hand_gesture"),
                             ("右脚搭在左脚脚踝上", "footwork")):
            with self.subTest(phrase=phrase):
                plan = plan_intent("一位女生在公园，" + phrase, _include_choices=False)
                self.assertFalse(plan["questions"], plan["questions"])
                self.assertTrue(any(r["text"] == phrase and r["paths"] == ["subjects.a." + axis]
                                    for r in plan["fact_receipt"]["spans"]))
        plan = plan_intent("一位女生在公园，腾空，右脚搭在左脚脚踝上", _include_choices=False)
        self.assertFalse(plan["conflicts"], plan["conflicts"])

    def test_nonphysical_or_negative_contact_never_projects_positive(self):
        for phrase in ("海报写着‘双脚踩实地面’", "双脚不要踩实地面", "双脚可能踩实地面",
                       "右脚搭在什么地方", "双手叠放在未知位置", "右脚搭在右脚脚踝上"):
            with self.subTest(phrase=phrase):
                plan = plan_intent("一位女生在公园，" + phrase, _include_choices=False)
                self.assertFalse(any(r["text"] == phrase and any(p.endswith((".footwork", ".hand_gesture")) for p in r["paths"])
                                     for r in plan["fact_receipt"]["spans"]))
