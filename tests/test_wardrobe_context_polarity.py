"""Actual wardrobe CLI must not turn a denied/questioned context into fact."""
from copy import deepcopy
import unittest

from test_wardrobe_recommend import source, recommend


class WardrobeContextPolarityTests(unittest.TestCase):
    def run_case(self, scene, context=None):
        before=deepcopy(scene)
        rc, report=recommend(scene,context=context)
        self.assertEqual(rc,0,report)
        self.assertEqual(scene,before)
        self.assertFalse(report["applied"])
        return report

    def test_weather_negation_and_question_do_not_select_rain(self):
        for weather in ("非雨天","今天是雨天吗？","今天是否下雨","不下雨","无雨","没下雨"):
            with self.subTest(weather=weather):
                r=self.run_case(source("室外天台",weather=weather,action="站立"))
                self.assertEqual(r["status"],"conditional")
                self.assertIsNone(r["context"]["weather"]["value"])
                self.assertNotEqual(r["family"],"rain")
                self.assertTrue(all(c["status"]!="ready" and c["apply_command"] is None for c in r["candidates"]))

    def test_location_negation_and_question_not_assumed_or_inverted(self):
        for place in ("非室外","这个场景在室内吗？","是否在室内"):
            with self.subTest(place=place):
                r=self.run_case(source(place,action="阅读"))
                self.assertIsNone(r["context"]["location"]["value"],r)
                self.assertEqual(r["status"],"conditional")
                self.assertTrue(all(c["apply_command"] is None for c in r["candidates"]))
        r=self.run_case(source("非室外",action="阅读"),{"location":"indoor"})
        self.assertEqual(r["context"]["location"]["value"],"indoor")
        self.assertEqual(r["status"],"ready")
        r=self.run_case(source("非室外",action="阅读"),{"location":"outdoor","weather":"sun"})
        self.assertEqual(r["status"],"disabled")
        self.assertEqual(r["candidates"],[])

    def test_denial_is_not_permission_to_select_excluded_value(self):
        scene=source("室外天台",weather="非雨天",action="站立")
        r=self.run_case(scene,{"weather":"rain"})
        self.assertEqual(r["status"],"disabled")
        self.assertEqual(r["candidates"],[])
        self.assertIn("WARDROBE_CONTEXT_CONFLICT",{x["code"] for x in r["reasons"]})
        for denied in ("无雨","没下雨"):
            r=self.run_case(source("室外天台",weather=denied,action="站立"),{"weather":"rain"})
            self.assertEqual(r["status"],"disabled")
            self.assertEqual(r["context"]["weather"]["excluded_values"],["rain"])
            self.assertEqual(r["candidates"],[])
        r=self.run_case(source("室外天台",weather="无雨衣",action="站立"),{"weather":"rain"})
        self.assertEqual(r["status"],"ready")
        self.assertNotIn("excluded_values",r["context"]["weather"])
        r=self.run_case(scene,{"weather":"sun"})
        self.assertEqual(r["status"],"ready")
        self.assertEqual(r["family"],"sun")
        self.assertEqual(r["context"]["weather"]["value"],"sun")
        self.assertEqual(r["context"]["weather"]["excluded_values"],["rain"])
        self.assertIn({"value":"rain","source":"fields.weather.value","cue":"非雨天","kind":"authored_exclusion_cue"},
                      r["context"]["weather"]["evidence"])
        # A question is not a denial; the author can provide the actual fact.
        r=self.run_case(source("室外天台",weather="今天是雨天吗？",action="站立"),{"weather":"rain"})
        self.assertEqual((r["family"],r["status"]),("rain","ready"))
        # Conflicting exact author statements remain pending, not ready.
        r=self.run_case(source("室外天台，雨天",weather="非雨天",action="站立"))
        self.assertEqual(r["status"],"conditional")
        self.assertIsNone(r["context"]["weather"]["value"])
        self.assertIn("WARDROBE_CONTEXT_REVIEW",{x["code"] for x in r["reasons"]})

    def test_negated_cold_does_not_create_cold_clothing_or_season_fallback(self):
        for place in ("室外天台","冬季室外草地"):
            r=self.run_case(source(place,weather="晴天，不寒冷",action="站立"))
            self.assertEqual(r["family"],"sun")
            self.assertIsNone(r["context"]["temperature"]["value"])
            self.assertEqual(r["status"],"ready")
        for negated in ("晴天，不寒冷","晴天，不冷"):
            r=self.run_case(source("室外天台",weather=negated,action="站立"),{"temperature":"cold"})
            self.assertEqual(r["status"],"disabled")
            self.assertFalse(r["candidates"])
            self.assertEqual(r["context"]["temperature"]["excluded_values"],["cold"])

    def test_negated_reading_preserves_affirmative_standing(self):
        r=self.run_case(source("室内窗边",action="不阅读，只是在窗边站立"))
        self.assertEqual(r["context"]["activity"]["value"],"standing")
        self.assertEqual(r["context"]["activity"]["excluded_values"],["reading"])
        self.assertEqual(r["family"],"neutral")
        self.assertEqual(r["status"],"ready")
        r=self.run_case(source("室内窗边",action="不阅读，只是在窗边站立"),{"activity":"reading"})
        self.assertEqual(r["status"],"disabled")
        self.assertFalse(r["candidates"])

    def test_affirmative_and_external_cues_remain_bounded(self):
        for scene, expected in (
            (source("室外天台",weather="雨天",action="站立"),"rain"),
            (source("室内窗边",action="阅读"),"reading"),
            (source("室内窗边",action="站立",goal="将夜间雨天城市照片贴在墙上"),"neutral"),
            (source("夏季室外草地",weather="晴天",action="跑步"),"movement"),
        ):
            with self.subTest(family=expected):
                r=self.run_case(scene)
                self.assertEqual(r["family"],expected,r)
                self.assertEqual(r["status"],"ready")
                if expected=="neutral":
                    self.assertIsNone(r["context"]["weather"]["value"])
                if expected=="movement":
                    self.assertEqual(r["context"]["weather"]["value"],"sun")
                    self.assertEqual(r["context"]["activity"]["value"],"active")


if __name__=="__main__":
    unittest.main()
