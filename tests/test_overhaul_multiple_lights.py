"""Independent role/source and receiver relations in the same visual plan."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.compiler import compile_scene
from ds.semantic_facts import candidate_value_matches
from copy import deepcopy


class MultipleLightTests(unittest.TestCase):
    def test_independent_role_and_receiver_order_is_ready(self):
        for brief, witnesses in (
            ("女生在窗边，窗光照亮她的脸，背景由一盏暖色灯照亮。", ("窗光照亮她的脸", "背景由一盏暖色灯照亮")),
            ("女生在室内，左侧窗光照脸，右侧灯光只照背景。", ("左侧窗光照脸", "右侧灯光只照背景")),
            ("女生在窗边，窗光照脸，另一盏灯从背后照亮发丝。", ("窗光照脸", "另一盏灯从背后照亮发丝")),
            ("女生在室内，主光从左侧照亮脸部，右侧柔和补光托起面部暗侧。", ("主光从左侧照亮脸部", "右侧柔和补光托起面部暗侧")),
        ):
            with self.subTest(brief=brief):
                plan=plan_intent(brief,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                report=create_portraits(brief)
                self.assertEqual(report["delivery_status"],"ready")
                scene=report["options"][0]["scene"]
                for witness in witnesses:
                    self.assertIn(witness,scene["fields"]["light"]["value"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_actual_role_binding_independent_and_delivered_field_verified(self):
        brief="女生在室内，主光从左侧照亮脸部，右侧柔和补光托起面部暗侧。"
        plan=plan_intent(brief,_include_choices=False)
        scene=create_portraits(brief)["options"][0]["scene"]
        facts=[row for row in plan["semantic_facts"]["facts"] if row["axis"]=="direct.receiver"]
        self.assertEqual({(r["owner"],r["canonical"]) for r in facts},
                         {("key_light","a.face"),("fill_light","a.shadow_face")})
        for row in facts:
            self.assertEqual(brief[slice(*row["span"])],row["raw"])
            self.assertTrue(candidate_value_matches(row,scene["fields"]["light"]))
            bad=deepcopy(row); bad["owner"]="other_lamp"
            self.assertFalse(candidate_value_matches(bad,scene["fields"]["light"]))
        changed=deepcopy(scene)
        changed["fields"]["light"]["value"]+="；主光从右侧照亮脸部"
        self.assertFalse(compile_scene(changed,delivery=True)["ok"])

    def test_same_main_role_direction_and_receiver_conflicts(self):
        for brief in (
            "女生在室内，主光从左侧照亮脸部，主光从右侧照亮脸部。",
            "女生在室内，主光只照背景，主光照亮脸部。",
        ):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertTrue(any(x["path"]=="light" for x in p["conflicts"]))
                with self.assertRaises(PlanError):
                    create_portraits(brief)

    def test_quoted_and_unbound_owner_do_not_project(self):
        for brief in ("女生在室内，海报写着‘主光从左侧照亮她的脸’。",
                      "两位女生在室内，主光从左侧照亮她的脸。"):
            p=plan_intent(brief,_include_choices=False)
            self.assertFalse(any(r["axis"]=="direct.receiver" and r["canonical"].endswith(".face")
                                 for group in ("facts","unprojected_facts") for r in p["semantic_facts"][group]))
