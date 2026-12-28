"""S4 scene-affordance acting: differentiate real gestures without new facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.create import create_portraits
from ds.visual_director import build_visual_director
from test_cli import run_cli


class SceneAdaptiveDirector(unittest.TestCase):
    def test_four_locations_deliver_distinct_visible_action_and_preserve_frame(self):
        cases = {
            "车站": ("脚步刚停稳", "视线越过", "前后错开"),
            "花园": ("头部微低", "近处植被", "稳落支撑脚"),
            "玻璃温室": ("头部略抬", "较远植被", "双脚稳定"),
            "唱片店": ("头部轻倾", "陈列范围", "双脚稳落"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for i, (place, marks) in enumerate(cases.items()):
                with self.subTest(place=place):
                    report = Path(tmp)/f'create{i}.json'
                    scene = Path(tmp)/f'scene{i}.json'
                    def call(*args):
                        proc = run_cli(*map(str, args), "--json")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        return json.loads(proc.stdout)
                    call("create", "女生在"+place, "--count", 1, "--out", report)
                    call("choose", report, "--number",1,"--out",scene)
                    receipt=call("compile",scene,"--delivery","--require-coordination","--handoff")
                    row=next((r for r in receipt["director_plan"]["relations"]
                              if r["id"]=="portrait.context-attention" and r["status"]=="ready"),None)
                    self.assertIsNotNone(row)
                    for mark in marks:
                        self.assertIn(mark,row["cue"])
                    self.assertEqual(receipt["prompt"].count(row["cue"]),1)
                    self.assertNotRegex(row["cue"], r"火车|时刻表|手机|花朵|唱片机|唱盘|耳机|台阶|桌椅")
                    fields=json.loads(scene.read_text())["fields"]
                    self.assertEqual(fields["aspect_ratio"]["value"],"9:16")
                    self.assertIn("全身",str(fields["framing"]["value"]))
                    geometry=fields["layout"]["value"]
                    self.assertEqual(len(geometry["anchors"]),1)
                    figure=geometry["anchors"][0]
                    self.assertEqual(geometry["attention"][0],figure["id"])
                    self.assertTrue(figure["keep"])
                    self.assertAlmostEqual(figure["box"][3],.84)
                    for axis in ("pose","action","gaze","head_pose","expression"):
                        self.assertNotIn("subjects.a."+axis,fields)
                    self.assertTrue({"fields.scene.value","fields.composition.value","fields.layout.value","fields.framing.value"} <= {w["path"] for w in row["evidence"]})

    def test_existing_guards_and_current_scene_scope(self):
        for brief in ("女生在车站，站立不动", "女生在花园，视线看向镜头",
                      "女生在玻璃温室，光线：伦勃朗光", "女生在唱片店外",
                      "女生在唱片店主题咖啡馆", "女生在车站主题咖啡馆",
                      "女生在花园主题咖啡馆", "女生在温室主题咖啡馆",
                      "女生在唱片店门口", "女生在唱片店，不要陈列",
                      "女生在花园，不要植被", "女生在花园，半身"):
            with self.subTest(brief=brief):
                spec=create_portraits(brief,count=1)["options"][0]["scene"]
                self.assertFalse(any(r["id"]=="portrait.context-attention"
                                     for r in build_visual_director(spec)["relations"]))
        side_light=create_portraits("女生在玻璃温室，侧光",count=1)["options"][0]["scene"]
        self.assertTrue(any("保留原有侧向受光" in r["cue"] for r in build_visual_director(side_light)["relations"]))
        spec=create_portraits("女生在唱片店",count=1)["options"][0]["scene"]
        changed=deepcopy(spec)
        changed["goal"]="女生在纯色墙前"
        changed["fields"]["scene"]={"status":"specified","source":"author","value":"纯色墙前"}
        self.assertFalse(any(r["id"]=="portrait.context-attention"
                             for r in build_visual_director(changed)["relations"]))
