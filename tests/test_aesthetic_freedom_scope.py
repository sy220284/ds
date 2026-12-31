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
