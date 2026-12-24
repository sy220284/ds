"""Ordinary scene defaults have distinct concrete visual plans."""
import json
import unittest
from test_cli import run_cli


def create(text, *args):
    r = run_cli("create", text, *args, "--json")
    assert r.returncode == 0, r.stdout
    return json.loads(r.stdout)["options"][0]


class SceneVisualEffects(unittest.TestCase):
    def test_plain_scenic_locations_get_different_effects(self):
        coast = create("女生在海边")
        park = create("女生在公园")
        window = create("女生在窗边")
        for row in (coast, park, window):
            f = row["scene"]["fields"]
            self.assertEqual(f["light"]["source"], "default:atlas-quality-v1")
            self.assertEqual(f["depth"]["source"], "default:atlas-quality-v1")
            self.assertIn("scene_effects", row["policy"])
            self.assertEqual(row["policy"]["scene_effects"]["actual_image"], "not_inspected")
        self.assertIn("海天", coast["prompt"])
        self.assertIn("侧向天光", coast["prompt"])
        self.assertIn("植被", park["prompt"])
        self.assertIn("窗光", window["prompt"])
        self.assertEqual(len({row["scene"]["fields"]["light"]["value"] for row in (coast,park,window)}), 3)

    def test_user_light_and_crop_not_replaced(self):
        row = create("女生在海边，光线：正面柔光，面部特写")
        f = row["scene"]["fields"]
        self.assertEqual(f["light"]["value"], "正面柔光")
        self.assertNotEqual(f["light"].get("source"), "default:atlas-quality-v1")
        self.assertIn("/face-", row["id"])
        self.assertNotIn("海天交界", row["prompt"])

    def test_explicit_high_impact_site_prefers_environment_full(self):
        row = create("女生，场景：朱红鸟居长廊")
        self.assertIn("/envfull-", row["id"])
        self.assertIn("透视", row["prompt"])
        self.assertIn("明暗", row["prompt"])
        self.assertNotIn("斑驳阳光", row["prompt"])

    def test_exact_scale_still_precedes_effect_defaults(self):
        row = create("女生在海边，人物只占画高5%")
        f = row["scene"]["fields"]
        self.assertAlmostEqual(f["layout"]["value"]["anchors"][0]["box"][3], .05)
        self.assertIn("海天", row["prompt"])
        self.assertNotIn("面颊", f["light"]["value"])

    def test_explicit_nonphotographic_medium_remains_protected(self):
        row = create("女生在海边，风格：水彩")
        self.assertNotIn("侧向天光", row["prompt"])
        self.assertNotIn("scene_effects", row["policy"])

    def test_night_scene_creative_lighting_without_inventing_weather(self):
        row = create("女生，场景：山城江边观景台夜景")
        self.assertIn("夜间环境亮区", row["prompt"])
        self.assertIn("远处灯光", row["prompt"])
        self.assertNotIn("雨", row["scene"]["fields"]["light"]["value"])
        self.assertEqual(row["policy"]["scene_effects"]["context"]["kind"], "night")

    def test_revise_scene_retires_generated_effects_without_overwriting(self):
        from test_atlas_default_lifecycle import edits
        row = create("女生在海边")
        scene = row["scene"]
        code, result = edits(scene, changes={"scene": "窗边", "goal": "女生在窗边"})
        self.assertEqual(code, 0, result)
        self.assertNotIn("depth", result["fields"])
        self.assertNotIn("light", result["fields"])
        self.assertEqual(result["fields"]["scene"]["value"], "窗边")
