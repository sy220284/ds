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
