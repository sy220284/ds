"""Projection removes proven duplicates, never author constraints or facts."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, data=None):
    cp = subprocess.run([sys.executable, "-m", "ds", *args, "--json"], cwd=ROOT,
                        input=data, capture_output=True, text=True)
    if cp.returncode:
        raise AssertionError(cp.stdout or cp.stderr)
    return json.loads(cp.stdout)


BRIEF = "女生在雨夜便利店，撑透明伞，回头，霓虹反光"


class ProjectionCleanup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.option = cli("create", BRIEF, "--count", "1")["options"][0]

    def compile(self, scene):
        return cli("compile", "-", "--delivery", data=json.dumps(scene, ensure_ascii=False))

    def test_parser_uncertainty_is_trace_not_model_instruction(self):
        scene = self.option["scene"]
        result = self.compile(scene)
        row = next(line for line in result["prompt"].splitlines() if line.startswith("头颈姿态："))
        self.assertIn("回头", row)
        self.assertIn("头部相对肩线转向回望方向", row)
        self.assertNotIn("具体转向未指定", row)
        path = "subjects.a.head_pose"
        self.assertEqual(result["scene"]["fields"][path], scene["fields"][path])
        self.assertTrue(any(x["path"] == "fields."+path+".value" and x["value"] == "具体转向未指定"
                            for x in result["prompt_projection"]["omitted"]))

    def test_held_group_uses_one_full_figure_requirement(self):
        scene = self.option["scene"]
        result = self.compile(scene)
        prompt = result["prompt"]
        self.assertIn("景别与裁切：全身\n", prompt)
        self.assertIn("从头到脚入画", prompt)
        self.assertIn("完整保留持物手和整把伞", prompt)
        self.assertIn("伞面上方与两侧留空间", prompt)
        self.assertIn("在同一画幅内收全头脚", prompt)  # Exact director cue is a review witness.
        self.assertIn("保持垂直线平行", prompt)
        self.assertEqual(result["scene"]["fields"]["layout"], scene["fields"]["layout"])
        self.assertEqual(result["scene"]["fields"]["framing"], scene["fields"]["framing"])
        # The director's evidence and full review check remain intact.
        self.assertTrue(any("收全头脚" in x["cue"] for x in result["director_plan"]["relations"]))
        self.assertIn("9:16", prompt)

    def test_exact_authored_turn_and_camera_constraints_not_dropped(self):
        result = cli("create", "女生在石廊，回头，全身，等效焦距35毫米，高机位俯拍25度", "--count", "1")
        option = result["options"][0]
        prompt = option["prompt"]
        self.assertIn("35毫米", prompt)
        self.assertIn("25度", prompt)
        self.assertIn("回头", prompt)
        scene = option["scene"]
        scene["fields"]["subjects.a.head_pose"] = {"value": "回头；具体转向未指定", "status": "specified",
                                                  "source": "user"}
        result = self.compile(scene)
        self.assertIn("具体转向未指定", result["prompt"])
        self.assertIn("25度", result["prompt"])
        scene["fields"]["subjects.a.head_pose"]["source"] = "intent:literal"
        scene["goal"] += "；具体转向未指定"
        self.assertIn("具体转向未指定", self.compile(scene)["prompt"])

    def test_partial_direction_bundle_preserves_fixed_style_and_aesthetic_values_together(self):
        scene = self.option["scene"]
        prompt = self.option["prompt"]
        for path in ("style", "aesthetics"):
            self.assertEqual(scene["coherence"]["fixed"][path], scene["fields"][path]["value"])
            self.assertIn(scene["fields"][path]["value"], prompt)
        self.assertNotIn("保持风格与媒介：", prompt)
        self.assertNotIn("保持审美目标：", prompt)
        self.assertIn("保持统一的风格与审美：", prompt)
        # The scene-aware palette is independent, not swept into the fixed
        # direction: a distinct value with distinct provenance stays local.
        self.assertIn("配色："+scene["fields"]["palette"]["value"], prompt)
        # An explicitly locked axis is no longer a default bundle.
        from copy import deepcopy
        edited = deepcopy(scene)
        edited["fields"]["style"]["locked"] = True
        scoped = self.compile(edited)["prompt"]
        self.assertIn("保持风格与媒介："+scene["fields"]["style"]["value"], scoped)
        self.assertIn("保持审美目标："+scene["fields"]["aesthetics"]["value"], scoped)

    def test_rain_reflection_relation_stays_with_the_actual_light(self):
        prompt = self.option["prompt"]
        row = next(line for line in prompt.splitlines() if line.startswith("光线："))
        self.assertIn("透明伞的透光与已有霓虹反光相呼应", row)
        self.assertNotIn("画面关系：让透明伞", prompt)
        self.assertEqual(prompt.count("让透明伞的透光与已有霓虹反光相呼应"), 1)
        self.assertEqual(prompt.count("霓虹反光"), 1)
        scene=self.option["scene"]
        result=self.compile(scene)
        self.assertEqual(result["scene"]["fields"]["light"],scene["fields"]["light"])
        self.assertTrue(any(row["path"]=="fields.light.value" and row["value"]=="霓虹反光"
                            and row["reason"]=="exact_light_represented_by_director"
                            for row in result["prompt_projection"]["omitted"]))

    def test_light_compound_and_locked_literal_are_not_elided(self):
        from copy import deepcopy
        for value, locked in (("霓虹反光；墙面反光补亮脸部",False),
                              ("霓虹反光；不让反光照亮伞面",False),("霓虹反光",True)):
            scene=deepcopy(self.option["scene"])
            scene["fields"]["light"]["value"]=value
            if locked:
                scene["fields"]["light"]["locked"]=True
            result=self.compile(scene)
            self.assertIn(value,result["prompt"])
            self.assertEqual(result["scene"]["fields"]["light"],scene["fields"]["light"])
            self.assertFalse(any(row.get("reason")=="exact_light_represented_by_director"
                                 for row in result["prompt_projection"]["omitted"]))

    def test_canonical_create_compile_handoff_exact(self):
        scene = self.option["scene"]
        result = self.compile(scene)
        receipt = cli("compile", "-", "--delivery", "--handoff", data=json.dumps(scene, ensure_ascii=False))
        self.assertEqual(receipt["prompt"], result["prompt"])
        self.assertEqual(result["prompt"], self.option["prompt"])
        from ds.frame_review import frame_review_plan
        review = frame_review_plan(scene, handoff=receipt)
        self.assertTrue(review["handoff_admission"]["prompt_replayed"])
        # Projection never removes an exact director cue needed at review.
        self.assertEqual({r["expected"]["relation_id"] for r in review["requirements"]
                          if r["kind"] == "aesthetic_attainment" and "relation_id" in r["expected"]},
                         {"environment.rain-umbrella", "camera.level"})
