"""Local object-use is not evidence of a specific hand/object attachment."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.frame_review import frame_review_plan
from ds.held_geometry import held_members

class HeldContactWitness(unittest.TestCase):
    def row(self, suffix):
        return create_portraits("窗边，女生，"+suffix+"，4:5")["options"][0]

    def test_local_use_does_not_become_a_held_group(self):
        for action,relation in (("阅读书本","书本与阅读关系完整入画"),
                                ("翻看一本书","书本与阅读关系完整入画"),
                                ("看手机","手机与使用关系完整入画"),
                                ("玩手机","手机与使用关系完整入画")):
            for framing in ("半身","全身"):
                with self.subTest(action=action,framing=framing):
                    row=self.row(action+"，"+framing);scene=row["scene"]
                    self.assertNotIn("joint_geometry",row["policy"])
                    self.assertEqual(held_members(scene,"a"),[])
                    self.assertNotIn("持物手",row["prompt"])
                    if framing=="半身":self.assertIn(relation,row["prompt"])
                    else:
                        plan=frame_review_plan(scene,measurements="figures")
                        self.assertFalse(any(r["kind"]=="held_group" for r in plan["requirements"]))

    def test_explicit_relations_keep_the_group(self):
        for action in ("手里拿着一本书","握着一部手机","手持书本","撑透明伞"):
            with self.subTest(action=action):
                row=self.row(action+"，全身");scene=row["scene"]
                self.assertIn("joint_geometry",row["policy"])
                self.assertTrue(held_members(scene,"a"))
                plan=frame_review_plan(scene,measurements="figures")
                self.assertTrue(any(r["kind"]=="held_group" for r in plan["requirements"]))
        half=self.row("手里拿着一本书，半身")
        self.assertIn("持物手与物件完整入画",half["prompt"])
        self.assertIn("joint_geometry",half["policy"])

    def test_mixed_activity_and_explicit_hold_keep_only_the_contact_witness(self):
        for action,use in (("阅读书本","书本与阅读关系完整入画"),
                           ("玩手机","手机与使用关系完整入画")):
            row=self.row(action+"，手里拿着一本书，半身")
            self.assertEqual(row["policy"]["joint_geometry"]["members"],["figure","手里拿着一本书"])
            self.assertIn("持物手与物件完整入画",row["prompt"])
            self.assertIn(use,row["prompt"])

    def test_stale_generated_hold_protection_not_justified_by_phone_use(self):
        original=self.row("手里拿着一部手机，半身")["scene"]
        edit=deepcopy(original)
        edit["goal"]="窗边，女生，看手机，半身，4:5"
        edit["fields"].pop("subjects.a.hand_gesture")
        edit["fields"]["subjects.a.action"]={"status":"specified","value":"看手机"}
        result=compile_scene(edit,delivery=True)
        self.assertFalse(result["ok"])
        self.assertIn("PORTRAIT_LOCAL_CAPTURE_CONFLICT",{i["code"] for i in result["issues"]})

if __name__=="__main__": unittest.main()
