"""Physical cues in real portraits, with author-owned receiver protection."""
import unittest
from ds.create import create_portraits
from ds.portrait_motion import motion_witnesses

BASE="20岁成年女生，场景：温室花园；全身，4:5；"

class JointVisibleLightMotionTests(unittest.TestCase):
    def test_full_body_side_and_dapple_light_have_visible_receivers(self):
        for light, clue in (("侧光","受光侧肩线"),("硬侧光","阴影边界"),("斑驳光","光斑落在肩部")):
            with self.subTest(light=light):
                row=create_portraits(BASE+"服装：浅蓝色连衣裙；光线："+light)["options"][0]
                self.assertIn(light,row["prompt"]);self.assertIn(clue,row["prompt"]);self.assertIn("衣料",row["prompt"])
    def test_unset_clothing_does_not_invent_garment_receiver(self):
        row=create_portraits(BASE+"光线：斑驳光")["options"][0]
        self.assertIn("光斑落在肩部和身体轮廓",row["prompt"]); self.assertNotIn("光斑落在肩部和衣料",row["prompt"])
    def test_head_turn_has_visible_head_shoulder_phase(self):
        row=create_portraits(BASE+"动作：回头")["options"][0]
        self.assertIn("头部相对肩线",row["prompt"])
        self.assertTrue(any(w["phase"]=="head_turn" for w in motion_witnesses(row["scene"])))
    def test_head_turn_does_not_override_explicit_body_or_locked_scope(self):
        scene=create_portraits(BASE+"动作：回头")["options"][0]["scene"]
        scene["fields"]["subjects.a.body_orientation"]={"status":"specified","value":"躯干与头部朝向一致","source":"intent:literal"}
        self.assertFalse(any(w["phase"]=="head_turn" for w in motion_witnesses(scene)))
    def test_face_only_does_not_invent_shoulders_for_a_turn(self):
        scene=create_portraits("20岁成年女生，场景：温室花园；面部特写，4:5")["options"][0]["scene"]
        scene["fields"]["subjects.a.head_pose"]={"status":"specified","value":"回头","source":"intent:literal"}
        self.assertFalse(any(w["phase"]=="head_turn" for w in motion_witnesses(scene)))
    def test_explicit_light_receiver_limits_automatic_projection(self):
        for constraint in ("光斑只落在地面","光斑不要落在人物身上","只让光斑落在地面","仅地面有光斑","光斑不照到人物","光斑只照地面", "光斑落在地面", "地面有光斑", "光斑集中在墙面", "光斑避开人物"):
            with self.subTest(constraint=constraint):
                row=create_portraits(BASE+"光线：斑驳光；"+constraint)["options"][0]
                self.assertNotIn("光斑落在肩部",row["prompt"]);self.assertIn(constraint,row["scene"]["goal"])
    def test_natural_head_turn_uses_same_witness_as_typed_action(self):
        row=create_portraits("女生在温室花园，4:5，全身，回头")["options"][0]
        self.assertIn("头部相对肩线",row["prompt"]);self.assertEqual(len([w for w in motion_witnesses(row["scene"]) if w["phase"]=="head_turn"]),1)
    def test_back_facing_half_body_can_use_visible_torso_side_light(self):
        row=create_portraits("20岁成年女生，场景：温室花园；半身，4:5；背对镜头；服装：浅蓝色连衣裙；光线：侧光")["options"][0]
        self.assertIn("受光侧肩线",row["prompt"]);self.assertNotIn("鼻影向背光侧延伸",row["prompt"])
