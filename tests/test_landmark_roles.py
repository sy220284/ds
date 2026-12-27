"""Physical locations and independently protected landmark objects differ."""
import json
import tempfile
import unittest
from pathlib import Path

from ds.atlas_scene_plan import landmark_roles_for, landmarks_for
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.shot_semantics import READABLE_FULL_FIGURE_HEIGHT
from ds.workflow import WorkflowError
from test_cli import run_cli

BRIEF = "一位女生在雪山滑雪场回头"


def field(value):
    return {"scene": {"status": "specified", "value": value}}


class LandmarkRoleTests(unittest.TestCase):
    def test_compound_venue_admission_keeps_full_person_and_context(self):
        report = create_portraits(BRIEF, count=3)
        self.assertEqual(report["delivery_status"], "ready")
        self.assertTrue(report["options"])
        # Same ordinary-subject scale budget, not a smaller substitute for
        # the infeasible independent mountain box.
        baseline = create_portraits("一位女生在山野中回头", count=3)
        heights = lambda rows: [r["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3] for r in rows]
        self.assertEqual(heights(report["options"]), heights(baseline["options"]))
        self.assertGreaterEqual(heights(report["options"])[0], .78)
        for row in report["options"]:
            scene = row["scene"]
            fields = scene["fields"]
            self.assertEqual(fields["scene"]["value"], "在雪山滑雪场")
            self.assertEqual(fields["aspect_ratio"]["value"], "9:16")
            layout = fields["layout"]["value"]
            self.assertEqual(len(layout["anchors"]), 1)
            body = layout["anchors"][0]
            self.assertEqual(body["role"], "人物全身")
            self.assertTrue(body["keep"])
            self.assertGreaterEqual(body["box"][3], READABLE_FULL_FIGURE_HEIGHT)
            self.assertNotIn("landmark_plan", row["policy"])
            self.assertIn("雪山滑雪场", row["prompt"])
            self.assertIn("地形", fields["depth"]["value"])
            self.assertTrue(compile_scene(scene, delivery=True)["ok"])
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "candidates.json")
            created = run_cli("create", BRIEF, "--count", "3", "--out", path, "--json")
            self.assertEqual(created.returncode, 0, created.stdout)
            chosen = run_cli("choose", path, "--number", "1", "--json")
            self.assertEqual(chosen.returncode, 0, chosen.stdout)
        handoff = run_cli("compile", "-", "--delivery", "--require-coordination", "--handoff", "--json", data=chosen.stdout)
        self.assertEqual(handoff.returncode, 0, handoff.stdout)
        prompt = json.loads(handoff.stdout)["prompt"]
        self.assertIn("雪山滑雪场", prompt)
        for invented in ("滑雪板", "滑雪杖", "缆车", "护目镜"):
            self.assertNotIn(invented, prompt)

    def test_compound_heads_not_independent_but_explicit_relations_are(self):
        for site in ("雪山滑雪场", "灯塔咖啡馆", "教堂广场", "雪山滑雪场的入口", "雪山滑雪场旁的观景台"):
            self.assertEqual(landmarks_for(field(site)), (), site)
        for site, landmark in (("灯塔海边", "灯塔"), ("雪山旁", "雪山"),
                               ("教堂旁的广场", "教堂"), ("海边灯塔附近的观景台", "灯塔"),
                               ("雪山脚下的滑雪场", "雪山"), ("山峰滑雪场旁的山峰", "山峰")):
            self.assertEqual(landmarks_for(field(site)), (landmark,), site)
        self.assertEqual(landmarks_for(field("教堂和钟楼之间")), ("教堂", "钟楼"))
        self.assertEqual(landmark_roles_for(field("雪山滑雪场和钟楼之间")), {"雪山": "context", "钟楼": "independent"})
        self.assertEqual(landmark_roles_for(field("雪山滑雪场和钟楼之间"), goal="雪山完整入画"), {"雪山": "protected", "钟楼": "independent"})

    def test_explicit_full_first_read_and_no_occlusion_promote_not_drop(self):
        for clause in ("完整雪山", "雪山完整入画", "第一眼看雪山", "保留完整雪山", "雪山和人物都不要遮挡", "雪山与人物轮廓不重叠", "保留雪山全貌"):
            with self.subTest(clause=clause):
                self.assertEqual(landmarks_for(field("在雪山滑雪场"), goal=BRIEF+"，"+clause), ("雪山",))
                with self.assertRaises(WorkflowError) as e:
                    create_portraits(BRIEF+"，"+clause, count=3)
                self.assertIn("shot_landmark_space", {x["reason"] for x in e.exception.details["excluded"]})
        first = create_portraits("女生在雪山滑雪场，远景，横幅16:9，第一眼看雪山")["options"][0]
        layout = first["scene"]["fields"]["layout"]["value"]
        self.assertEqual(layout["attention"][0], "landmark")
        self.assertEqual(layout["anchors"][1]["label"], "雪山")
        self.assertTrue(layout["anchors"][1]["keep"])
        self.assertTrue(any(r["kind"] == "no_overlap" for r in layout["relations"]))

    def test_excluded_and_nonphysical_claims_do_not_promote(self):
        for clause in ("不要雪山入画", "完整雪山？", "“完整雪山”", "第一眼看雪山？", "“第一眼看雪山”", "不要保留完整雪山"):
            self.assertEqual(landmarks_for(field("在雪山滑雪场"), goal=BRIEF+"，"+clause), (), clause)
        # An explicit focal target without a known physical carrier stays unbound.
        self.assertEqual(landmarks_for(field("在滑雪场"), goal="第一眼看雪山"), ())

    def test_relocating_to_independent_landmark_requires_new_geometry(self):
        scene = create_portraits(BRIEF)["options"][0]["scene"]
        scene["goal"] = scene["goal"].replace("雪山滑雪场", "雪山旁")
        scene["fields"]["scene"]["value"] = "在雪山旁"
        invalid = compile_scene(scene, delivery=True)
        self.assertIn("SHOT_LANDMARK_CARRIER_CHANGED", {i["code"] for i in invalid["issues"]})

    def test_upgraded_protection_cannot_reuse_single_anchor_shot(self):
        for clause in ("完整雪山", "第一眼看雪山", "雪山和人物都不要遮挡"):
            with self.subTest(clause=clause):
                scene = create_portraits(BRIEF)["options"][0]["scene"]
                scene["goal"] += "，" + clause
                bad = compile_scene(scene, delivery=True)
                self.assertIn("SHOT_LANDMARK_CARRIER_CHANGED", {i["code"] for i in bad["issues"]})
        scene = create_portraits(BRIEF)["options"][0]["scene"]
        scene["fields"]["scene"]["value"] += "；完整雪山"
        bad = compile_scene(scene, delivery=True)
        self.assertIn("SHOT_LANDMARK_CARRIER_CHANGED", {i["code"] for i in bad["issues"]})


if __name__ == "__main__":
    unittest.main()
