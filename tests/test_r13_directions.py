"""Scene-owned physical facts and hierarchy survive a selected visual direction."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.create import create_portraits
from ds.directions import apply_direction, switch_direction
from ds.workflow import WorkflowError
from test_cli import run_cli


def cli(*args, data=None, ok=True):
    p = run_cli(*args, "--json", data=json.dumps(data, ensure_ascii=False) if data is not None else None)
    result = json.loads(p.stdout)
    if p.returncode != (0 if ok else 2):
        raise AssertionError((p.returncode, result))
    return result


def generated(scene):
    return " ".join(row["value"] for row in scene["fields"].values()
                    if row.get("source") == "direction:noir-neon" and isinstance(row.get("value"), str))


LEGACY_NOIR = {
    "style": "黑色电影与夜间霓虹摄影，硬边阴影、湿地反光和有限色光",
    "palette": "大面积深靛与炭黑，品红或青绿霓虹只占局部，物色在受光处仍可辨",
    "light": "方向明确的实景光与招牌光，暗部保留通道和地面反射",
}


class SceneAwareDirectionTests(unittest.TestCase):
    def test_actual_cli_noir_day_create_choose_compile(self):
        with TemporaryDirectory() as folder:
            report = str(Path(folder) / "create.json")
            cli("create", "一位女生，场景：正午街道，半身", "--direction", "noir-neon", "--out", report)
            scene = cli("choose", report, "--number", "1")
            cli("validate", "-", "--strict", "--require-coordination", data=scene)
            compiled = cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", data=scene)
            self.assertIn("正午街道", compiled["prompt"])
            self.assertEqual(scene["fields"]["framing"]["value"], "半身")
            for term in ("夜间霓虹摄影", "湿地反光", "招牌光", "地面反射"):
                self.assertNotIn(term, compiled["prompt"])
            self.assertIn("硬边阴影", compiled["prompt"])
            self.assertIn("深黑位", compiled["prompt"])

    def test_noir_existing_sources_and_exclusions_preserved(self):
        cases = ["白天室内咖啡馆，霓虹招牌", "夜晚干燥街道", "雨后街角，湿地反光"]
        for location in cases:
            with self.subTest(location=location):
                r = create_portraits("一位女生，场景：" + location, direction="noir-neon")
                row = r["options"][0]
                self.assertIn(location, row["prompt"])
                for term in ("夜间霓虹摄影", "湿地反光", "招牌光", "地面反射"):
                    self.assertNotIn(term, generated(row["scene"]))
                self.assertIn("硬边阴影", row["prompt"])
                self.assertIn("品红或青绿", row["prompt"])
        brief = {"direction": "noir-neon", "fields": {
            "light": {"status": "specified", "value": "室内已有青绿色霓虹招牌照亮右侧", "source": "author", "locked": True},
            "negative": {"status": "specified", "value": "不下雨，地面干燥，不新增招牌", "source": "author"}}}
        after = apply_direction(brief)
        for path in ("light", "negative"):
            self.assertEqual(after["fields"][path], brief["fields"][path])

    def test_noir_explicit_diffuse_and_hard_light_keep_author_shadow_quality(self):
        soft = create_portraits("一位女生，场景：阴天街道，光线：均匀柔和漫射光，无硬边阴影",
                                direction="noir-neon")["options"][0]
        self.assertEqual(soft["scene"]["fields"]["light"]["value"], "均匀柔和漫射光，无硬边阴影")
        self.assertNotIn("硬边阴影", generated(soft["scene"]))
        self.assertIn("鲜明对比", soft["prompt"])
        hard = create_portraits("一位女生，场景：影棚，光线：小面积硬光形成硬边阴影",
                                direction="noir-neon")["options"][0]
        self.assertEqual(hard["scene"]["fields"]["light"]["value"], "小面积硬光形成硬边阴影")
        self.assertIn("小面积硬光形成硬边阴影", hard["prompt"])
        self.assertIn("鲜明对比", hard["prompt"])

    def test_epic_respects_crop_and_exact_scale_across_create(self):
        for framing in ("面部特写", "半身", "人物占画高85%"):
            with self.subTest(framing=framing):
                row = create_portraits("一位女生，场景：海边，" + framing, direction="epic-widescreen")["options"][0]
                self.assertEqual(row["scene"]["fields"]["aspect_ratio"]["value"], "16:9")
                self.assertIn(framing, row["prompt"])
                self.assertNotIn("先读尺度与共同方向", row["prompt"])
                self.assertNotIn("群体方向和巨大空间", row["prompt"])
                self.assertNotIn("低位日光", row["prompt"])
                self.assertIn("恢宏、庄严", row["prompt"])
                if framing.endswith("85%"):
                    self.assertAlmostEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3], .85)
        wide = create_portraits("一位女生，场景：海边", direction="epic-widescreen")["options"][0]
        self.assertIn(wide["id"].split("/")[1].split("-")[0], {"envfull", "environment", "wide", "portrait"})
        self.assertIn("宽银幕史诗摄影", wide["prompt"])

    def test_epic_first_read_ranking_uses_actual_candidate_anchor(self):
        # First-read target alone does not authorize a partial crop.
        full = create_portraits("一位女生，场景：海边，先看面部，再看海面", direction="epic-widescreen", count=3)
        self.assertEqual(len(full["options"]),3)
        for row in full["options"]:
            self.assertEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"],"人物全身")
            self.assertIn("视觉焦点：先看面部，再看海面",row["prompt"])
            layout=row["scene"]["fields"]["layout"]["value"]
            self.assertEqual(layout.get("attention",[]),[])
            strict=cli("compile","-","--delivery","--require-coordination","--handoff",data=row["scene"])
            self.assertTrue(strict["ok"])
            self.assertIn("视觉焦点：先看面部，再看海面",strict["prompt"])
            self.assertNotIn("观画顺序：人物全身",strict["prompt"])
            self.assertEqual(row["policy"]["author_primary"]["status"],"conditional_unbound_author_target")
            self.assertEqual(row["ranking"]["decision"]["primary_read"],"conditional")
        report = create_portraits("一位女生，场景：海边，先看面部，再看海面，面部特写", direction="epic-widescreen", count=3)
        self.assertEqual(len(report["options"]),3)
        bound = report["options"][0]
        self.assertTrue(all("/face-" in row["id"] and row["policy"]["author_primary"]["status"] == "resolved"
                            for row in report["options"]))
        self.assertIn("/face-", bound["id"])
        decision = bound["ranking"]["decision"]
        self.assertEqual(decision["primary_read"], "face")
        self.assertIsNone(decision["direction_prior"])
        self.assertEqual(bound["policy"]["author_primary"]["status"], "resolved")
        self.assertEqual(bound["policy"]["author_primary"]["anchor"], "figure")
        self.assertIn("面部", bound["prompt"])
        unbound = create_portraits("一位女生，场景：海边，先看未知线索", direction="epic-widescreen")["options"][0]
        self.assertEqual(unbound["ranking"]["decision"]["primary_read"], "conditional")
        self.assertIsNone(unbound["ranking"]["decision"]["direction_prior"])
        self.assertEqual(unbound["policy"]["author_primary"]["unbound"], ["未知线索"])
        subject = create_portraits("一位女生，场景：海边，第一视觉重心：人物", direction="epic-widescreen")["options"][0]
        self.assertEqual(subject["ranking"]["decision"]["primary_read"], "subject")
        self.assertIsNone(subject["ranking"]["decision"]["direction_prior"])
        environment = create_portraits("女生在灯塔海边，人物只占画高5%，环境为主", direction="epic-widescreen")["options"][0]
        layout = environment["scene"]["fields"]["layout"]["value"]
        self.assertEqual(layout["attention"][0], "landmark")
        self.assertEqual(environment["ranking"]["decision"]["primary_read"], "environment")
        self.assertAlmostEqual(layout["anchors"][0]["box"][3], .05)

    def test_switch_preserves_source_and_retires_previous_direction(self):
        scene = create_portraits("一位女生，场景：正午街道，半身", direction="natural-raw")["options"][0]["scene"]
        before = deepcopy(scene)
        result = switch_direction(scene, "noir-neon")
        self.assertEqual(scene, before)
        after = result["scene"]
        for path in ("scene", "layout", "framing", "aspect_ratio", "subjects.a.appearance"):
            self.assertEqual(after["fields"][path], scene["fields"][path])
        self.assertNotIn("湿地反光", generated(after))
        restored = switch_direction(after, "natural-raw")
        self.assertIn("style", restored["retired"])
        self.assertNotIn("direction:noir-neon", [v.get("source") for v in restored["scene"]["fields"].values()])

    def test_legacy_generated_claims_require_explicit_atomic_replacement(self):
        scene = create_portraits("一位女生，场景：正午街道", direction="noir-neon")["options"][0]["scene"]
        for path, value in LEGACY_NOIR.items():
            scene["fields"][path]["value"] = value
            if path in scene["coherence"]["fixed"]:
                scene["coherence"]["fixed"][path] = value
        before = deepcopy(scene)
        report = cli("validate", "-", "--strict", data=scene, ok=False)
        self.assertIn("DIRECTION_LEGACY_SCENE_CLAIM", {row["code"] for row in report["issues"]})
        result = switch_direction(scene, "noir-neon")
        self.assertEqual(scene, before)
        self.assertEqual(result["status"], "applied_spec")
        self.assertNotIn("湿地反光", generated(result["scene"]))
        locked = deepcopy(scene)
        locked["fields"]["style"]["locked"] = True
        with self.assertRaises(WorkflowError):
            switch_direction(locked, "noir-neon")
        self.assertEqual(locked["fields"]["style"]["value"], LEGACY_NOIR["style"])
