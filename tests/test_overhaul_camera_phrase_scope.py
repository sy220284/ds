"""Actor-relative camera height and optical rotation share exact source grammar."""
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent
from ds.shot_semantics import camera_axes


class CameraPhraseScope(unittest.TestCase):
    def test_current_actor_height_and_redundantly_owned_pitch_are_independent(self):
        for phrase,height,direction,degrees in (
            ("相机在人物胸口高度，镜头向下俯拍15度","胸","down",15),
            ("相机与人物胸口齐高，镜头朝上仰拍10度","胸","up",10),
            ("相机在她眼睛高度，镜头保持水平","眼","level",0),
            ("相机放得低一些，镜头保持水平","低","level",0),
            ("相机架得高一点，镜头向下俯视20度","高","down",20),
        ):
            with self.subTest(phrase=phrase):
                brief="成年女生在老城石板街，全身，9:16，"+phrase
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                fields=p["candidates"][0]["scene"]["fields"]
                a=camera_axes(fields["camera.angle"]["value"])
                self.assertEqual((height,direction,degrees),(a.height,a.direction,a.degrees))
                for text in phrase.split("，"):
                    span=[s for s in p["fact_receipt"]["spans"] if text in s["text"]]
                    self.assertTrue(any(s["state"]=="structured" and "camera.angle" in s["paths"] for s in span),p["fact_receipt"])
                facts=p["semantic_facts"]["facts"]
                self.assertTrue(any(f["axis"]=="camera.height" for f in facts),facts)
                self.assertTrue(any(f["axis"]=="camera.pitch" for f in facts),facts)
                r=create_portraits(brief,count=1)
                self.assertEqual("ready",r["delivery_status"],r["questions"])
                scene=r["options"][0]["scene"]
                self.assertEqual("9:16",scene["fields"]["aspect_ratio"]["value"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_strict_replay_rejects_mutated_height_or_pitch(self):
        from copy import deepcopy
        brief="女生在公园，全身，相机在人物胸口高度，镜头向下俯拍15度"
        original=create_portraits(brief,count=1)["options"][0]["scene"]
        for value in ("眼高机位俯拍15度","胸高机位仰拍15度"):
            changed=deepcopy(original)
            changed["fields"]["camera.angle"]["value"]=value
            self.assertFalse(compile_scene(changed,delivery=True)["ok"])
        self.assertTrue(compile_scene(original,delivery=True)["ok"])

    def test_explicitly_opposed_direction_words_never_get_a_pitch(self):
        for phrase in ("镜头向上俯拍15度","镜头朝下仰拍10度"):
            with self.subTest(phrase=phrase):
                a=camera_axes(phrase)
                self.assertIsNotNone(a)
                self.assertTrue(a.conflict)
                p=plan_intent("女生在公园，"+phrase,_include_choices=False)
                self.assertTrue(p["questions"] or p["conflicts"])
                self.assertFalse(any(f["axis"]=="camera.pitch" for f in p["semantic_facts"]["facts"]))

    def test_represented_or_other_actor_does_not_provide_height_reference(self):
        for text in (
            "女生在公园，海报写着“相机在人物胸口高度”",
            "一位女生和一位男生在公园，相机在人物胸口高度",
            "男生在公园，相机在她眼睛高度",
            "女生在公园，相机在人物胸口高度？",
            "男生在公园，相机比她的腰部略低",
            "女生和男生在公园，机位略高于人物眼睛",
        ):
            with self.subTest(text=text):
                p=plan_intent(text,_include_choices=False)
                self.assertFalse(any(f["axis"]=="camera.height" for f in p["semantic_facts"]["facts"]),p["semantic_facts"])

    def test_strict_body_relative_height_checks_actual_referent(self):
        scene=create_portraits("男生在公园，全身，机位与腰部等高",count=1)["options"][0]["scene"]
        scene["goal"]="男生在公园，全身，相机比她的腰部略低"
        scene["fields"]["camera.angle"]["value"]="机位略低于人物腰部"
        out=compile_scene(scene,delivery=True)
        self.assertFalse(out["ok"],out)
        self.assertTrue(any("参照" in i.get("message","") for i in out["issues"]),out["issues"])
