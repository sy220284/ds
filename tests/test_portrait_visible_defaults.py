"""Visible independent default behavior."""
import unittest
from test_portrait_fact_motion_review import BASE, option

class VisibleDefaultsTests(unittest.TestCase):
    def test_full_photo_does_not_discard_clean_appearance(self):
        row = option(BASE + "，全身")
        f = row["scene"]["fields"]
        self.assertIn("肤色均匀", f["subjects.a.skin_finish"]["value"])
        self.assertNotIn("毛孔", f["subjects.a.skin_finish"]["value"])
        self.assertIn("随身包", f["subjects.a.ornament"]["value"])
        self.assertIn("不持道具", f["subjects.a.hand_gesture"]["value"])
        self.assertNotIn("subjects.a.clothing", f)

    def test_action_keeps_visible_appearance_but_does_not_invent_hand_pose(self):
        row = option(BASE + "，倒退着走，全身")
        f = row["scene"]["fields"]
        self.assertIn("肤色均匀", row["prompt"])
        self.assertIn("随身包", row["prompt"])
        self.assertNotIn("subjects.a.hand_gesture", f)
        self.assertNotIn("subjects.a.expression", f)

    def test_turn_smile_gets_visible_skin_and_bag_guard(self):
        row = option("雨后的街角，一个女生回头微笑")
        self.assertIn("肤色均匀", row["prompt"])
        self.assertIn("随身包", row["prompt"])
        self.assertIn("微笑", row["prompt"])

    def test_explicit_items_and_marks_and_remote_readability(self):
        row = option(BASE + "，右手拿着包，全身")
        self.assertIn("右手拿着包", row["prompt"])
        self.assertNotIn("不额外添加随身包", row["prompt"])
        row = option(BASE + "，肤色均匀，半身")
        self.assertEqual(row["scene"]["fields"]["subjects.a.skin_finish"]["value"], "肤色均匀")
        far = option(BASE + "，人物占画高5%")
        self.assertNotIn("subjects.a.skin_finish", far["scene"]["fields"])
        self.assertNotIn("subjects.a.hand_gesture", far["scene"]["fields"])

    def test_mask_and_back_view_do_not_gain_face_or_hand_defaults(self):
        for text in (BASE + "，戴口罩，全身", BASE + "，背对镜头，全身"):
            row = option(text)
            self.assertNotIn("subjects.a.skin_finish", row["scene"]["fields"])
