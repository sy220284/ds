"""Compact output remains a faithful model-facing projection of SceneSpec."""
import json
from pathlib import Path
import unittest

from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]


class ModelVisualLanguage(unittest.TestCase):
    def base(self):
        return json.loads((ROOT / "examples/01-portrait.json").read_text())

    def compile(self, scene, style="compact"):
        r = run_cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", style, "--json",
                    data=json.dumps(scene, ensure_ascii=False))
        self.assertEqual(r.returncode, 0, r.stdout)
        return json.loads(r.stdout)

    def test_model_dedup_and_concrete_language(self):
        s = self.base()
        s["goal"] = "两位成年人在雨后旧车站交接雨伞，女性闭唇浅笑，眉眼放松；男性轻轻抿嘴，表情平静。真实生活抓拍。"
        s["fields"]["style"]["value"] = "真实生活抓拍，清晰实景"
        s["fields"]["aesthetics"]["value"] = "真实生活抓拍，人物关系优先于背景装饰"
        s["fields"]["light"]["value"] = "左前方柔光照向两人，脸最亮，背景低两档"
        out = self.compile(s)
        prompt = out["prompt"]
        self.assertEqual(out["scene"], s)
        self.assertEqual(prompt.count("闭唇浅笑，眉眼放松"), 1)
        self.assertEqual(prompt.count("轻轻抿嘴，表情平静"), 1)
        self.assertEqual(prompt.count("真实生活抓拍"), 1)
        self.assertNotIn("人物 a：", prompt)
        self.assertNotIn("神情 b：", prompt)
        self.assertIn("神情（男性）", prompt)
        self.assertIn("视线（女性）", prompt)
        # Unknown-provenance prose is deliberately conservative; its contrast
        # must survive just like explicit author/locked instructions.
        self.assertIn("背景低两档", prompt)
        self.assertNotIn("人物关系优先于背景装饰", prompt)
        self.assertIn("交接雨伞", prompt)
        for style in ("full", "legacy"):
            self.assertEqual(self.compile(s, style)["prompt"], prompt)

    def test_author_light_ratio_and_automatic_contrast_are_distinct(self):
        s = self.base()
        original = "左前方柔光照向两人，脸最亮，背景低两档"
        for origin, locked, abstract in (("author", False, False),
                                         ("default:atlas-quality-v1", True, False),
                                         ("default:atlas-quality-v1", False, True)):
            with self.subTest(origin=origin, locked=locked):
                s["fields"]["light"] = {"status": "specified", "value": original,
                                          "source": origin, "locked": locked}
                out = self.compile(s)
                self.assertEqual(out["scene"], s)
                if abstract:
                    self.assertNotIn("背景低两档", out["prompt"])
                    self.assertIn("背景暗部", out["prompt"])
                    self.assertTrue(any(row.get("path") == "fields.light.value"
                                        and row.get("reason") == "visible_design_projection"
                                        for row in out["prompt_projection"]["omitted"]))
                else:
                    self.assertIn(original, out["prompt"])
                for style in ("full", "legacy"):
                    self.assertEqual(self.compile(s, style)["prompt"], out["prompt"])

    def test_unique_actor_typed_gaze_label_without_free_text_rewrite(self):
        s = self.base()
        s["fields"]["subjects.a.gaze"]["value"] = {"target": "subject:b"}
        out = self.compile(s)
        self.assertIn("视线（女性）：看向男性", out["prompt"])
        self.assertEqual(out["scene"]["fields"]["subjects.a.gaze"]["value"], {"target": "subject:b"})

    def test_quotes_and_negated_goal_survive(self):
        s = self.base()
        s["goal"] = "两人交接雨伞；画内标牌写着“真实生活抓拍”；女性不要闭唇浅笑，眉眼放松。"
        # Not a supported literal hard conflict; must never silently erase the negation.
        out = self.compile(s)
        self.assertIn("“真实生活抓拍”", out["prompt"])
        self.assertIn("女性不要闭唇浅笑", out["prompt"])

    def test_model_person_rows_contiguous_and_identity_locks_retained(self):
        s = self.base()
        # Explicit author identity still survives despite retired catalog options.
        s["fields"]["subjects.a.appearance"]["value"] += "；作者明确的左颊浅痣"
        prompt = self.compile(s)["prompt"]
        self.assertLess(prompt.index("人物（女性）"), prompt.index("视线（女性）"))
        self.assertLess(prompt.index("神情（女性）"), prompt.index("人物（男性）"))
        self.assertIn("保持外貌", prompt)
        self.assertIn("左颊浅痣", prompt)

    def test_typed_light_quantities_stay_in_spec_not_model_exposure_claim(self):
        s = json.loads((ROOT / "examples/09-camera-light.json").read_text())
        out = self.compile(s)
        self.assertEqual(out["scene"], s)
        self.assertNotIn("相对亮度意图约为其 25%", out["prompt"])
        self.assertIn("较弱", out["prompt"])
        self.assertTrue(any(row.get("path","").endswith("relative_ev") for row in out["prompt_projection"]["omitted"]))

    def test_typed_participant_ids_are_projected_not_erased(self):
        s = self.base()
        s["fields"]["interaction"] = {"status":"specified","value":{"participants":["a","b"],"description":"两位成年人交换雨伞"}}
        out = self.compile(s)
        self.assertIn("女性、男性", out["prompt"])
        self.assertNotIn("（a、b）", out["prompt"])
        self.assertEqual(out["scene"]["fields"]["interaction"]["value"]["participants"], ["a","b"])

    def test_same_gender_uses_distinct_authored_garments(self):
        s = self.base()
        s["fields"]["subjects.b.appearance"]["value"] = "虚构成年女性；方圆脸、单眼皮"
        out = self.compile(s)
        self.assertIn("人物（暖杏色棉质雨衣的人）", out["prompt"])
        self.assertIn("人物（青灰外衣的人）", out["prompt"])
        self.assertNotIn("人物 a：", out["prompt"])
        self.assertNotIn("人物 b：", out["prompt"])
