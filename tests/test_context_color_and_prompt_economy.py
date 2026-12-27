"""Natural snapshot palette is a source-bound scene relationship."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.composition_policy import owned_default_value
from ds.scene_visual_effects import stale_author_fact_effects
from ds.default_lifecycle import reconcile_default_lifecycle

class ContextColorPromptEconomyTests(unittest.TestCase):
    def test_context_color_proposals_use_actual_scene_carriers(self):
        cases=(("温室花园","植被"),("美术馆白色柱廊","建筑"),("老车站长椅旁","车站"),("海边","水面"))
        values=set()
        for location,expected in cases:
            with self.subTest(location=location):
                row=create_portraits(f"20岁成年女生，场景：{location}；全身，4:5；服装：浅蓝色连衣裙")["options"][0]
                p=row["scene"]["fields"]["palette"]
                values.add(p["value"])
                self.assertIn(expected,p["value"])
                self.assertIn(p["value"],row["prompt"])
                self.assertTrue(owned_default_value("palette",p["value"]))
        self.assertEqual(len(values),len(cases))
    def test_author_palette_is_not_overwritten(self):
        row=create_portraits("20岁成年女生，场景：温室花园；半身，4:5；配色：高饱和冷暖对照")["options"][0]
        self.assertEqual(row["scene"]["fields"]["palette"]["value"],"高饱和冷暖对照")
    def test_raw_location_edit_cannot_reuse_stale_palette(self):
        scene=create_portraits("20岁成年女生，场景：温室花园；半身，4:5")["options"][0]["scene"]
        scene["goal"]="20岁成年女生，场景：美术馆；半身，4:5"
        scene["fields"]["scene"]["value"]="美术馆"
        self.assertTrue(any(issue["path"]=="fields.palette" for issue in stale_author_fact_effects(scene)))
    def test_transactional_scene_edit_retires_the_automatic_palette(self):
        scene=create_portraits("20岁成年女生，场景：温室花园；半身，4:5")["options"][0]["scene"]
        changed=deepcopy(scene)
        changed["goal"]="20岁成年女生，场景：美术馆；半身，4:5"
        changed["fields"]["scene"]["value"]="美术馆"
        retired=reconcile_default_lifecycle(scene,changed,explicit_paths=("scene",))
        self.assertEqual(retired["palette"],"scene_visual_effect_context_changed")
        self.assertNotIn("palette",changed["fields"])
    def test_upper_body_keeps_crop_but_not_duplicate_keep_clause(self):
        row=create_portraits("20岁成年女生，场景：复古列车；半身，4:5")["options"][0]
        self.assertIn("保留头顶与上半身",row["prompt"])
        self.assertNotIn("保留头顶与上半身，保留该轮廓",row["prompt"])
    def test_named_location_does_not_restore_excluded_water(self):
        row=create_portraits("20岁女生，场景：海边；半身；不要海面")["options"][0]
        palette=row["scene"]["fields"]["palette"]["value"]
        self.assertNotIn("水面",palette)
        self.assertNotIn("海面",palette)
        self.assertNotIn("背景保留连续的水面",row["prompt"])

    def test_raw_colour_author_fact_retires_owned_palette_and_uses_shared_evidence(self):
        from ds.composition_policy import classify_scene, palette_author_facts
        from ds.compiler import compile_scene
        from unittest.mock import patch
        scene=create_portraits("20岁成年女生，场景：温室花园；半身，4:5")["options"][0]["scene"]
        for phrase in ("；高饱和", "；黑白摄影"):
            changed=deepcopy(scene)
            changed["goal"]+=phrase
            with self.subTest(phrase=phrase):
                evidence=palette_author_facts(changed)
                self.assertTrue(any(evidence.values()))
                self.assertEqual(evidence,{key:classify_scene(changed)["facts"][key] for key in evidence})
                with patch("ds.composition_policy.classify_scene", side_effect=AssertionError("full classification must not run for stale palette")):
                    self.assertTrue(any(i["path"]=="fields.palette" for i in stale_author_fact_effects(changed)))
                self.assertFalse(compile_scene(changed,delivery=True)["ok"])
                changed["fields"]["palette"]={"status":"specified","source":"user","value":phrase[1:]}
                reconcile_default_lifecycle(scene,changed,explicit_paths=("palette",))
                self.assertEqual(changed["fields"]["palette"]["value"],phrase[1:])
