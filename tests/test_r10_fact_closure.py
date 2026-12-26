"""Owner-scoped facts: strict delivery must not waive exact contradictions."""
from copy import deepcopy
import unittest
from ds.intent_planner import plan_intent, apply_plan
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.flow_contract import confirm_intent, intent_review
from ds.core.domain_errors import OperationError
from ds.workflow import revise_scene


def planned(text):
    return plan_intent({"text":text},_include_choices=False)


def create(text):
    return create_portraits(text)["options"][0]["scene"]


def f(value):
    return {"status":"specified","value":value}


class FactClosure(unittest.TestCase):
    def test_exact_opposites_are_planning_conflicts(self):
        for tail in ("穿白衬衫，不穿白衬衫","短发，不要短发","夜晚，不要夜晚",
                     "右手拿着咖啡，右手空着","闭眼看向镜头","竖幅4:5，1920×1080"):
            with self.subTest(tail=tail):
                result=planned("女生在海边，"+tail)
                self.assertTrue(result["conflicts"], result["questions"])

    def test_compatible_clothing_and_different_hand_survive(self):
        for tail in ("穿白衬衫，不要黑衬衫","右手拿着咖啡，左手空着",
                     "朝镜头方向闭眼","竖幅4:5，1024×1280"):
            with self.subTest(tail=tail):
                self.assertFalse(planned("女生在海边，"+tail)["conflicts"])

    def test_stored_field_conflict_blocks_strict_compile(self):
        for axis,value,negative in (("clothing","白衬衫","不穿白衬衫"),("hair","短发","不要短发")):
            s=create("女生在海边")
            s["fields"]["subjects.a."+axis]=f(value)
            s["fields"]["negative"]=f(negative)
            with self.subTest(axis=axis):
                r=compile_scene(s,delivery=True)
                self.assertFalse(r["ok"],r.get("issues"))

    def test_face_unavailable_and_camera_gaze_cannot_coexist(self):
        s=create("雨后的街角，一个女生看向镜头")
        s["fields"]["subjects.a.pose"]=f("背对镜头，后脑勺朝向镜头，脸完全不可见")
        self.assertFalse(compile_scene(s,delivery=True)["ok"])
        s["fields"]["subjects.a.pose"]=f("身体背对镜头，回头看向镜头")
        self.assertTrue(compile_scene(s,delivery=True)["ok"])

    def test_dense_clothing_and_gaze_do_not_become_scene(self):
        s=create("女生在海边，穿蓝裙看向远处灯塔，半身竖幅4:5")
        self.assertNotIn("蓝裙",s["fields"]["scene"]["value"])
        self.assertNotIn("看向",s["fields"]["scene"]["value"])
        s=revise_scene(s, {"subjects.a.clothing":"白裙"})
        self.assertNotIn("蓝裙",compile_scene(s,delivery=True)["prompt"])

    def test_identity_suffix_action_and_expression_do_not_require_comma(self):
        for suffix,axis in (("倒退着走","action"),("打哈欠","expression")):
            with self.subTest(suffix=suffix):
                p=planned("雨后的街角，一个女生"+suffix)
                s=apply_plan(p,"literal")
                self.assertIn(suffix,str(s["fields"].get("subjects.a."+axis,{}).get("value")))
                self.assertFalse(p["questions"],p["questions"])

    def test_bun_no_default_loose_hair(self):
        s=create("女生在海边，头发扎成丸子头")
        self.assertEqual(s["fields"]["subjects.a.hair"]["value"],"丸子头")
        self.assertFalse(intent_review(s))

    def test_labelled_identity_completes_missing_age(self):
        s=create("场景：清晨花房；人物：女生；半身；画幅：4:5")
        self.assertIn("20岁",s["fields"]["subjects.a.appearance"]["value"])

    def test_goal_exclusion_label_is_not_an_affirmative_fact(self):
        result=planned("女生在海边，排除项：短发")
        self.assertFalse(result["conflicts"],result["conflicts"])

    def test_quoted_pixel_and_similar_clothes_are_not_conflicts(self):
        for text in ("女生在海边，竖幅4:5，写着『1920×1080』的牌子",
                     "女生在海边，穿白衬衫，不穿黑衬衫",
                     "女生在海边，照片里的人短发，不要短发"):
            with self.subTest(text=text):
                self.assertFalse(planned(text)["conflicts"])

    def test_alias_and_single_owner_stored_conflict(self):
        from ds.fact_closure import bounded_fact_conflicts
        fields={"character.hair":f("短发"),"negative":f("不要短发")}
        self.assertEqual(bounded_fact_conflicts(fields,"人在海边",["character."])[0]["path"],"character.hair")
        self.assertFalse(bounded_fact_conflicts(fields,"人物甲与人物乙",["character.","subjects.b."]))

    def test_confirm_or_tampered_accepted_receipt_cannot_waive_known_fact(self):
        s=create("女生在海边，嘴角凝住")
        s["goal"]="女生在海边，闭眼看向镜头"
        s["provenance"]["intent_review"]["goal"]=s["goal"]
        with self.assertRaises(OperationError):
            confirm_intent(s)
        s["provenance"]["intent_review"]["state"]="accepted"
        self.assertFalse(compile_scene(s,delivery=True)["ok"])

    def test_wardrobe_material_exclusion_filters_only_forbidden_candidates(self):
        from ds.wardrobe_recommendations import recommend_wardrobe
        s=create("女生在海边，不穿针织")
        r=recommend_wardrobe(s,subject="a",context={"location":"outdoor","weather":"cloudy"})
        self.assertIn("neutral-shirt",[c["id"] for c in r["candidates"] if c["status"]=="ready"])
        self.assertNotIn("neutral-knit",[c["id"] for c in r["candidates"] if c["status"]=="ready"])

    def test_direct_wardrobe_preview_and_final_spec_share_material_guard(self):
        from ds.wardrobe_items import preview_wardrobe,WardrobeError
        s=create("女生在海边，不穿针织")
        plan={"subject":"a","items":[{"id":"knit","kind":"garment","region":"上身","options":["pw-material-rib-knit-recovery"]}]}
        with self.assertRaises(WardrobeError):
            preview_wardrobe(s,plan)
        allowed=create("女生在海边")
        r=preview_wardrobe(allowed,plan)
        scene=r["scene"]
        scene["goal"]="女生在海边，不穿针织"
        scene["fields"]["negative"]=f("不穿针织")
        self.assertFalse(compile_scene(scene,delivery=True)["ok"])

    def test_material_negation_not_triggered_by_unrelated_scene_or_question(self):
        from ds.wardrobe_items import preview_wardrobe
        plan={"subject":"a","items":[{"id":"knit","kind":"garment","region":"上身","options":["pw-material-rib-knit-recovery"]}]}
        for text in ("女生在海边","女生在海边，背景不要针织品"):
            with self.subTest(text=text):
                s=create(text)
                self.assertIn("scene",preview_wardrobe(s,plan))
