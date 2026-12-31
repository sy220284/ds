"""Independent camera height/pitch with finite literal and strict replay."""
import unittest
from ds.create import create_portraits
from ds.intent_planner import _parse_text
from ds.optics import declared_pitch, validate_camera, explicit_pitch_conflict
from ds.goal_semantics import goal_literal_issues
from ds.shot_semantics import camera_height


class RecoveryCameraAxesTests(unittest.TestCase):
    def test_camera_controls_are_independent(self):
        for phrase, height, direction in (("低机位水平","低","level"),("低机位，俯拍","低","down"),
                                         ("腰高机位，仰拍","腰","up"),("相机放低保持水平","低","level")):
            with self.subTest(phrase=phrase):
                parsed=_parse_text(phrase,["a"])
                self.assertFalse(parsed["conflicts"] or parsed["unresolved"], parsed)
                fields=parsed["fields"]
                self.assertEqual(camera_height(fields["camera.angle"]["value"]),height)
                self.assertEqual(declared_pitch(fields["camera.angle"])[0],direction)
                result=create_portraits("一位女生在车站，全身，"+phrase)
                self.assertEqual(result["delivery_status"],"ready",result["questions"])

    def test_strength_and_direction_cannot_hide_invalid_angle(self):
        for phrase in ("垂直俯拍45度",):
            parsed=_parse_text(phrase,["a"])
            self.assertTrue(parsed["unresolved"],phrase)
            self.assertNotIn("camera.angle",parsed["fields"])
            # Directly typed/imported fields still receive the same physical
            # validity check independently of natural-language admission.
            fields={"camera.angle":{"status":"specified","value":phrase}}
            self.assertIn("OPTICS_ANGLE_INTENT_CONFLICT",{r["code"] for r in validate_camera(fields)})
        for phrase in ("轻微仰拍88度","斜俯拍0.1度"):
            parsed=_parse_text(phrase,["a"])
            self.assertFalse(parsed["unresolved"])
            self.assertFalse(validate_camera(parsed["fields"]))
        self.assertFalse(explicit_pitch_conflict(_parse_text("明显俯拍",["a"])["fields"],-.1))
        for phrase, bad in (("腰高机位仰拍",-5),("低机位俯拍",5),("低机位水平",7)):
            fields=_parse_text(phrase,["a"])["fields"]
            self.assertTrue(explicit_pitch_conflict(fields,bad),phrase)

    def test_goal_height_must_survive_replay(self):
        row=create_portraits("一位女生在车站，全身，低机位俯拍")["options"][0]
        row["scene"]["fields"]["camera.angle"]["value"]="俯拍"
        self.assertIn("GOAL_LITERAL_CONFLICT",{i["code"] for i in goal_literal_issues(row["scene"])})

    def test_exact_angle_and_strength_require_replay_witness(self):
        from copy import deepcopy
        scene=create_portraits("一位女生在车站，全身，俯拍35度")["options"][0]["scene"]
        changed=deepcopy(scene)
        changed["fields"]["camera.angle"]["value"]="俯拍"
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in goal_literal_issues(changed)))
        changed["fields"]["camera.orientation"]={"status":"specified","value":{"pitch_deg":-35}}
        self.assertFalse(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in goal_literal_issues(changed)))
        changed["goal"]="一位女生在车站，全身，轻微俯拍"
        changed["fields"]["camera.angle"]["value"]="垂直俯拍"
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in goal_literal_issues(changed)))
