"""R16 framing replay guard and oriented shot admission."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.workflow import WorkflowError
from test_r13_directions import cli

class FramingGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenes = {shot:create_portraits("女生在公园，"+shot)["options"][0]["scene"]
                      for shot in ("环境全景","半身近景","面部特写","近景")}

    def test_replay_environment_partial_or_face_anchor(self):
        for donor in ("半身近景","面部特写"):
            s=deepcopy(self.scenes["环境全景"])
            s["fields"]["layout"]=deepcopy(self.scenes[donor]["fields"]["layout"])
            self.assertFalse(compile_scene(s, delivery=True)["ok"])
        self.assertTrue(compile_scene(self.scenes["环境全景"],delivery=True)["ok"])

    def test_replay_body_anchor_and_nested_controls(self):
        s=deepcopy(self.scenes["半身近景"])
        s["fields"]["layout"]=deepcopy(self.scenes["面部特写"]["fields"]["layout"])
        self.assertFalse(compile_scene(s,delivery=True)["ok"])
        for shot, raw in (("半身近景", {"controls":{"distance_class":"近景","size":"half_body"}}),
                          ("近景", {"controls":{"distance_class":"近景"}})):
            s=deepcopy(self.scenes[shot])
            s["fields"]["framing"]["value"]=raw
            self.assertTrue(compile_scene(s,delivery=True)["ok"])
            s["fields"]["subjects.a.action"]={"status":"specified","value":"奔跑","source":"user"}
            result=compile_scene(s, delivery=True)
            if shot=="半身近景":
                self.assertTrue(result["ok"],result["issues"])
            else:
                self.assertFalse(result["ok"])
                self.assertIn("PORTRAIT_CROP",{r["code"] for r in result["issues"]})
        s=deepcopy(self.scenes["半身近景"])
        s["fields"]["framing"]["value"]={"description":"半身近景，人物全身完整可见"}
        self.assertFalse(compile_scene(s,delivery=True)["ok"])

    def test_direction_and_redundant_head_scope(self):
        for text in ("横幅近景，4:5","竖幅半身中景，16:9","横幅近景4:5"):
            self.assertTrue(plan_intent("女生在公园，"+text)["conflicts"], text)
        for text in ("头肩近景，近景","近景，头肩近景"):
            self.assertFalse(plan_intent("女生在公园，"+text)["conflicts"])
            report=create_portraits("女生在公园，"+text)
            self.assertEqual(report["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"],"人物头肩")
        s=deepcopy(self.scenes["半身近景"])
        s["goal"]="女生在公园，横幅半身近景"
        self.assertFalse(compile_scene(s,delivery=True)["ok"])
        s["goal"]="女生在公园，竖幅半身近景"
        self.assertTrue(compile_scene(s,delivery=True)["ok"])
        with self.assertRaisesRegex(WorkflowError,"完整人物画高"):
            create_portraits("女生在公园，半身中景，人物占画高80%")

    def test_actual_clickthrough_oriented(self):
        with TemporaryDirectory() as directory:
            report=str(Path(directory)/"create.json")
            cli("create","女生在公园，横幅近景，16:9","--out",report)
            scene=cli("choose",report,"--number","1")
            self.assertEqual(scene["fields"]["framing"]["value"],"近景")
            self.assertEqual(scene["fields"]["aspect_ratio"]["value"],"16:9")
            self.assertTrue(cli("compile","-","--delivery","--require-coordination",data=scene)["ok"])
