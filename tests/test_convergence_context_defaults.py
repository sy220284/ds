"""Context supplies visual mechanisms; sparse subjects do not get invented acting."""
import unittest
from test_visual_director_context import first


class ContextDefaultsTests(unittest.TestCase):
    def test_station_and_garden_keep_context_not_identical_invented_acting(self):
        station = first("女生在火车站，半身近景")
        garden = first("女生在花园，半身近景")
        for row in (station, garden):
            fields = row["scene"]["fields"]
            for axis in ("pose", "expression", "gaze", "hair_style"):
                self.assertNotIn("subjects.a."+axis, fields)
            for fact in ("20岁", "披肩散发", "不主动新增局部标记", "不额外添加随身包"):
                self.assertIn(fact, row["prompt"])
        self.assertNotIn("街景", station["prompt"])
        self.assertNotIn("街道", station["prompt"])
        self.assertNotEqual(station["scene"]["fields"]["depth"]["value"], garden["scene"]["fields"]["depth"]["value"])
        self.assertNotEqual(station["scene"]["fields"]["light"]["value"], garden["scene"]["fields"]["light"]["value"])
        self.assertIn("植被", garden["prompt"])
        self.assertIn("通行", station["prompt"])

    def test_named_action_and_attention_keep_evidence(self):
        station = first("女生在火车站，回头微笑，直视镜头，半身近景")
        for token in ("回头", "微笑"):
            self.assertIn(token, station["prompt"])
        self.assertEqual(station["scene"]["fields"]["subjects.a.gaze"]["value"]["target"], "camera:lens")
        self.assertIn("镜头", station["prompt"])
        moving = first("女生在海边玩手机，竖幅4:5")
        self.assertIn("玩手机", moving["prompt"])
        self.assertNotIn("subjects.a.gaze", moving["scene"]["fields"])
