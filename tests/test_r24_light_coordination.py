"""Light mechanisms, receiver ownership and material-transport closure."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_coordination import require_coordination
from ds.intent_planner import plan_intent
from test_light_prompt_ownership import scene as typed_scene, field
from test_visual_director_flow import fixture

BASE = "一位女生在窗边，半身，4:5，光线："


class LightCoordination(unittest.TestCase):
    def test_unbound_conflicting_key_directions_do_not_compose_two_main_patterns(self):
        for light in ("左侧光+右侧光", "蝴蝶光+左侧光", "正面柔光+右侧光", "蝴蝶光+侧光", "正面柔光+硬侧光"):
            with self.subTest(light=light):
                plan = plan_intent({"text":BASE+light}, _include_choices=False)
                self.assertTrue(plan["conflicts"])
                with self.assertRaises(ValueError):
                    create_portraits(BASE+light)
                result = require_coordination(compile_scene(fixture(light=light),delivery=True))
                self.assertFalse(result["ok"])
                self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and i["path"]=="fields.light"
                                    for i in result["issues"]))

    def test_compatible_side_refinement_is_one_shaping_recipe_with_auxiliary(self):
        for main, marker in (("伦勃朗光","三角亮面"), ("侧光分割","明暗交界")):
            with self.subTest(main=main):
                value = main+"+左侧光+负补光"
                row = create_portraits(BASE+value)["options"][0]
                self.assertEqual(row["scene"]["fields"]["light"]["value"], value)
                self.assertIn(marker,row["prompt"])
                self.assertIn("左侧",row["prompt"])
                self.assertIn("减少暗侧环境反光",row["prompt"])
                self.assertNotIn("迎光侧颧部较亮",row["prompt"])
                self.assertEqual(row["prompt"].count(marker),1)
                # The actual shaped-light recipe names the narrower direction,
                # not only the untouched user phrase.
                light_line = next(line for line in row["prompt"].splitlines() if line.startswith("光线："))
                self.assertIn("主光从画面左侧",light_line)

    def test_negative_fill_does_not_reassert_equal_face_brightness(self):
        row = create_portraits(BASE+"正面柔光+负补光")["options"][0]
        self.assertIn("减少暗侧环境反光",row["prompt"])
        self.assertIn("正面柔光+负补光",row["prompt"])
        self.assertNotIn("两颊受光接近",row["prompt"])

    def test_named_face_key_cannot_be_explicitly_excluded_from_its_receiver(self):
        for constraint in ("主光只照背景","光线不照到面部","伦勃朗光只照背景"):
            with self.subTest(constraint=constraint):
                text = BASE+"伦勃朗光；"+constraint
                self.assertTrue(plan_intent({"text":text}, _include_choices=False)["conflicts"])
                spec = fixture(light="伦勃朗光", framing="半身")
                spec["goal"] = "清冷肖像；"+constraint
                result = require_coordination(compile_scene(spec,delivery=True))
                self.assertFalse(result["ok"],result)
                self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" and i["path"]=="fields.light"
                                    for i in result["issues"]))

    def test_separate_background_receiver_or_unrestricted_pattern_is_not_a_key_conflict(self):
        for clause in ("背景光只照背景","光斑只落在地面","光线只照到面部","招牌写着“主光只照背景”"):
            with self.subTest(clause=clause):
                report = create_portraits(BASE+"伦勃朗光；"+clause)
                self.assertTrue(report["options"])
                self.assertIn(clause,report["options"][0]["scene"]["goal"])

    def _caustic(self, opacity):
        spec = typed_scene()
        spec["fields"]["scene"]["value"]["controls"]["light_interactions"] = [{
            "effect":"projected_caustic","source_light":"l07","medium":"glass",
            "medium_region":"波纹玻璃杯壁","receiver":"桌面",
            "visible_pattern":"窄亮弧落在桌上","light_relation":"side_back"}]
        spec["fields"]["material"] = field({"controls":{"surfaces":[{
            "id":"glass","region":"波纹玻璃杯壁","material":"玻璃","opacity":opacity}]}})
        return spec

    def test_opaque_medium_cannot_transmit_declared_caustic(self):
        valid = self._caustic(.2)
        snapshot = deepcopy(valid)
        admitted = require_coordination(compile_scene(valid,delivery=True))
        self.assertTrue(admitted["ok"],admitted["issues"])
        self.assertIn("窄亮弧落在桌上",admitted["prompt"])
        self.assertEqual(valid,snapshot)
        blocked = require_coordination(compile_scene(self._caustic(1),delivery=True))
        self.assertFalse(blocked["ok"])
        self.assertTrue(any(i["code"]=="GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT" for i in blocked["issues"]))

    def test_nonreflecting_surface_cannot_be_same_declared_reflection_source(self):
        spec = typed_scene()
        spec["fields"]["light"]["value"]["controls"]["reflections"]=[{
            "source":"球面亮区","receiver":"台面","kind":"specular","source_light":"l07"}]
        surface={"id":"ball","region":"球面亮区","material":"陶瓷","reflectivity":0}
        spec["fields"]["material"]=field({"controls":{"surfaces":[surface]}})
        result=require_coordination(compile_scene(spec,delivery=True))
        self.assertFalse(result["ok"])
        self.assertTrue(any(i["code"]=="GLOBAL_LOOK_LIGHT_REFLECTION_CONFLICT" for i in result["issues"]))
        surface["region"]="另一个球面"
        self.assertTrue(require_coordination(compile_scene(spec,delivery=True))["ok"])

    def test_ambiguous_opaque_layer_is_review_not_false_physical_identity(self):
        spec=self._caustic(1)
        rows=spec["fields"]["material"]["value"]["controls"]["surfaces"]
        rows[0]["layer"]="涂层"
        rows.append({"id":"other","region":"波纹玻璃杯壁","material":"玻璃","opacity":.2,"layer":"基底"})
        result=compile_scene(spec,delivery=True)
        self.assertTrue(any(i["code"]=="GLOBAL_LOOK_REGION_REVIEW_REQUIRED" for i in result["issues"]))
        self.assertFalse(any(i["code"]=="GLOBAL_LOOK_LIGHT_TRANSMISSION_CONFLICT" for i in result["issues"]))
        self.assertFalse(require_coordination(result)["ok"])

    def test_revise_preserves_authored_light_and_rechecks_current_transport(self):
        from ds.workflow import revise_scene
        start = fixture(light="伦勃朗光", framing="半身")
        snapshot = deepcopy(start)
        changed = revise_scene(start, {"light":"蝴蝶光+左侧光"})
        self.assertEqual(start,snapshot)
        self.assertEqual(changed["fields"]["light"]["value"],"蝴蝶光+左侧光")
        self.assertFalse(require_coordination(compile_scene(changed,delivery=True))["ok"])
        corrected = revise_scene(changed, {"light":"蝴蝶光"})
        self.assertTrue(require_coordination(compile_scene(corrected,delivery=True))["ok"])

        start = self._caustic(.2)
        opaque = deepcopy(start["fields"]["material"]["value"])
        opaque["controls"]["surfaces"][0]["opacity"] = 1
        changed = revise_scene(start, {"material":opaque})
        self.assertEqual(changed["fields"]["scene"],start["fields"]["scene"])
        self.assertEqual(changed["fields"]["light"],start["fields"]["light"])
        self.assertFalse(require_coordination(compile_scene(changed,delivery=True))["ok"])
        corrected = revise_scene(changed, {"material":start["fields"]["material"]["value"]})
        self.assertTrue(require_coordination(compile_scene(corrected,delivery=True))["ok"])

    def test_physical_endpoint_survives_model_facing_projection(self):
        spec=typed_scene()
        spec["fields"]["material"]=field({"controls":{"surfaces":[{
            "id":"panel","region":"球面亮区","material":"哑光陶瓷","opacity":1,"reflectivity":0}]}})
        result=require_coordination(compile_scene(spec,delivery=True))
        self.assertTrue(result["ok"],result["issues"])
        self.assertIn("完全不透光",result["prompt"])
        self.assertIn("不反光",result["prompt"])

    def test_generic_side_key_with_negative_fill_keeps_both_not_two_side_shapes(self):
        row=create_portraits(BASE+"侧光+负补光")["options"][0]
        self.assertIn("鼻影向背光侧延伸",row["prompt"])
        self.assertIn("减少暗侧环境反光",row["prompt"])
        row=create_portraits(BASE+"侧光+左侧光+负补光")["options"][0]
        self.assertIn("鼻影落向背光侧",row["prompt"])
        self.assertNotIn("鼻影向背光侧延伸",row["prompt"])
        self.assertIn("减少暗侧环境反光",row["prompt"])
