import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.workflow import WorkflowError
from ds.intent_planner import PlanError
from ds.composition_policy import classify_scene


class AestheticFreedomScope(unittest.TestCase):
    def test_crouching_can_continue_outside_authored_half_body_view(self):
        result=create_portraits("女生在公园，半身，蹲身系鞋带",count=1)
        self.assertEqual(result["delivery_status"],"ready")
        scene=result["options"][0]["scene"]
        compiled=compile_scene(scene,delivery=True)
        self.assertTrue(compiled["ok"],compiled["issues"])
        self.assertNotIn("鞋面与双手同时入画",compiled["prompt"])
        self.assertIn("系鞋带",compiled["prompt"])
        with self.assertRaises((WorkflowError, PlanError)):
            create_portraits("女生在公园，半身，蹲身系鞋带，双脚必须入画",count=1)

    def test_sun_shower_does_not_inherently_conflict(self):
        scene={"profile":"portrait","goal":"女生在海边","fields":{
            "scene":{"status":"specified","value":"海边"},
            "subjects.a.appearance":{"status":"specified","value":"女性"},
            "weather":{"status":"specified","value":"正在下雨"},
            "light":{"status":"specified","value":"晴朗无云的烈日"},
        }}
        self.assertNotIn("authored_weather_light_conflict",{r["reason"] for r in classify_scene(scene)["blocked"]})

    def test_closed_eyes_can_face_camera_but_not_visually_fixate(self):
        report=create_portraits("女生在海边，闭眼看向镜头",count=1)
        self.assertEqual(report["delivery_status"],"ready")
        scene=report["options"][0]["scene"]
        self.assertEqual(scene["fields"]["subjects.a.eyelids"]["value"]["state"],"closed")
        self.assertIn("朝向镜头",scene["fields"]["subjects.a.head_pose"]["value"])
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        with self.assertRaises(PlanError):
            create_portraits("女生在海边，闭眼注视镜头",count=1)
        from copy import deepcopy
        changed=deepcopy(scene)
        changed["fields"]["subjects.a.eyelids"]["value"]={"state":"open","description":"双眼睁开"}
        self.assertFalse(compile_scene(changed,delivery=True)["ok"])

    def test_local_silhouette_with_a_lit_face_is_not_complete_silhouette(self):
        brief="女生在博物馆，全身，剪影，正面柔光照亮双眼与脸颊"
        report=create_portraits(brief,count=1)
        self.assertEqual(report["delivery_status"],"ready")
        row=report["options"][0]
        self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])
        self.assertNotIn("避免正面补光冲淡轮廓",row["prompt"])
        self.assertIn("双眼与脸颊",row["prompt"])
        self.assertIn("局部剪影",row["prompt"])
        with self.assertRaises(PlanError):
            create_portraits(brief.replace("剪影","完整剪影"),count=1)
