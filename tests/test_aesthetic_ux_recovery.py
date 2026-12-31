import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene


class AestheticUxRecovery(unittest.TestCase):
    def test_natural_crouched_activity_needs_no_invented_venue_or_manual_bindings(self):
        for brief in ("女生蹲身系鞋带","女生在车站蹲身系鞋带"):
            with self.subTest(brief=brief):
                report=create_portraits(brief,count=1)
                self.assertEqual(report["delivery_status"],"ready")
                scene=report["options"][0]["scene"]
                fields=scene["fields"]
                self.assertIn("蹲身",fields["subjects.a.pose"]["value"])
                self.assertIn("系鞋带",fields["subjects.a.action"]["value"])
                if "车站" not in brief:
                    self.assertNotIn("车站",fields["scene"]["value"])
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_visual_presets_apply_without_scene_objects_or_manual_bindings(self):
        import subprocess, sys, json
        for identity in ("context-candid","window-intimate","sculptural-editorial","direct-flash-snapshot"):
            for brief in ("女生蹲身系鞋带","女生在车站蹲身系鞋带"):
                with self.subTest(identity=identity,brief=brief):
                    proc=subprocess.run([sys.executable,"-m","ds","style-preset","apply","--brief",brief,"--preset",identity,"--json"],capture_output=True,text=True)
                    self.assertEqual(proc.returncode,0,proc.stdout[:600])
                    result=json.loads(proc.stdout)
                    self.assertEqual(result["status"],"applied_spec")
                    scene=result["scene"]
                    self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                    self.assertIn("系鞋带", scene["fields"]["subjects.a.action"]["value"])
                    self.assertNotIn("窗户",scene["fields"]["scene"]["value"])

    def test_visual_direction_reapply_matches_initial_prompt_and_keeps_author_facts(self):
        import subprocess, sys, json
        def call(*args,scene=None):
            proc=subprocess.run([sys.executable,"-m","ds",*args,"--json"],input=json.dumps(scene,ensure_ascii=False) if scene else None,capture_output=True,text=True)
            return proc.returncode,json.loads(proc.stdout)
        rc,first=call("style-preset","apply","--brief","女生在车站蹲身系鞋带","--preset","soft-side-light")
        self.assertEqual(rc,0,first)
        rc,retry=call("style-preset","apply","-","--preset","soft-side-light",scene=first["scene"])
        self.assertEqual(rc,0,retry)
        self.assertEqual(retry["scene"],first["scene"])
        self.assertEqual(retry["prompt"],first["prompt"])
        rc,switched=call("style-preset","apply","-","--preset","direct-flash",scene=first["scene"])
        self.assertEqual(rc,0,switched)
        for key in ("scene","subjects.a.pose","subjects.a.action","subjects.a.appearance","layout"):
            self.assertEqual(switched["scene"]["fields"][key],first["scene"]["fields"][key])
        self.assertNotEqual(switched["scene"]["fields"]["light"],first["scene"]["fields"]["light"])
        locked=first["scene"]
        locked["fields"]["style"]["locked"]=True
        rc,failed=call("style-preset","apply","-","--preset","direct-flash",scene=locked)
        self.assertEqual(rc,2,failed)

    def test_high_key_direction_is_real_delivery_not_scene_preset(self):
        report=create_portraits("女生在车站蹲身系鞋带",count=1,direction="high-key")
        self.assertEqual(report["delivery_status"],"ready")
        self.assertIn("高调摄影",report["options"][0]["prompt"])
        self.assertTrue(compile_scene(report["options"][0]["scene"],delivery=True)["ok"])
