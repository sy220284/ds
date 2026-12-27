"""Relative wardrobe and local body support must not own the whole scene."""
import unittest

from ds.intent_planner import plan_intent


def parsed(text):
    plan = plan_intent(text, _include_choices=False)
    return plan, plan["candidates"][0]["scene"]["fields"]


class DomainOwnership(unittest.TestCase):
    def assert_witness(self, plan, phrase, path):
        rows = plan["fact_receipt"]["spans"]
        start = plan["request"]["text"].index(phrase)
        end = start + len(phrase)
        found = [row for row in rows if row["span"][0] < end and start < row["span"][1]]
        self.assertTrue(found)
        self.assertTrue(all(row["state"] == "structured" and path in row["paths"] for row in found), found)

    def test_relative_garment_stops_before_identity_then_locative_and_action(self):
        text = "身穿深蓝针织衫、深灰阔腿裤和棕色短靴的二十岁女生在雨后的旧铁道旁散步。"
        p, f = parsed(text)
        self.assertEqual(f["subjects.a.clothing"]["value"], "深蓝针织衫、深灰阔腿裤和棕色短靴")
        self.assertEqual(f["scene"]["value"], "在雨后的旧铁道旁")
        self.assertEqual(f["subjects.a.action"]["value"], "散步")
        self.assertIn("二十岁女生",f["subjects.a.appearance"]["value"])
        self.assertFalse(p["questions"])
        self.assert_witness(p,"身穿深蓝针织衫、深灰阔腿裤和棕色短靴","subjects.a.clothing")
        self.assert_witness(p,"在雨后的旧铁道旁","scene")
        self.assert_witness(p,"散步","subjects.a.action")

    def test_suffix_unknown_keeps_review_not_clothing(self):
        p, f = parsed("一位穿着软呢大衣和系带短靴的女生在旧书店里来回踱步")
        self.assertEqual(f["subjects.a.clothing"]["value"], "软呢大衣和系带短靴")
        self.assertEqual(f["scene"]["value"],"在旧书店里")
        self.assertIn("来回踱步", str(p["questions"]))
        self.assertFalse(f.get("subjects.a.action", {}).get("value"))

    def test_garment_synonym_and_known_motion(self):
        for garment in ("浅灰风衣和帆布鞋", "手工刺绣长袍配皮靴"):
            with self.subTest(garment=garment):
                p, f = parsed(f"身穿{garment}的女生在河岸散步")
                self.assertEqual(f["subjects.a.clothing"]["value"], garment)
                self.assertEqual(f["scene"]["value"],"在河岸")
                self.assertEqual(f["subjects.a.action"]["value"],"散步")
                self.assertFalse(p["questions"])

    def test_local_foot_support_and_balance_do_not_replace_location(self):
        text = "一位女生在古城石阶，左脚在高一级台阶，右脚落在低一级台阶，重心落左腿。"
        p, f = parsed(text)
        self.assertEqual(f["scene"]["value"],"在古城石阶")
        self.assertEqual(f["subjects.a.footwork"]["value"],"左脚在高一级台阶；右脚落在低一级台阶")
        self.assertEqual(f["subjects.a.body_balance"]["value"],"重心落左腿")
        self.assert_witness(p,"左脚在高一级台阶","subjects.a.footwork")
        self.assert_witness(p,"右脚落在低一级台阶","subjects.a.footwork")
        self.assert_witness(p,"重心落左腿","subjects.a.body_balance")
        self.assertFalse(p["questions"])

    def test_local_support_unknown_not_promoted_to_scene(self):
        p, f = parsed("女生在古城门口，左脚在某种奇形平台上做动作")
        self.assertEqual(f["scene"]["value"],"在古城门口")
        self.assertIn("左脚在某种奇形平台上做动作",str(p["questions"]))

    def test_labelled_scene_cannot_swallow_independent_local_body_support(self):
        p, f = parsed("女生，场景：古城石阶，左脚放在高一级台阶，右脚在低一级台阶，重心落在左腿")
        self.assertEqual(f["scene"]["value"],"古城石阶")
        self.assertEqual(f["subjects.a.footwork"]["value"],"左脚放在高一级台阶；右脚在低一级台阶")
        self.assertEqual(f["subjects.a.body_balance"]["value"],"重心落在左腿")
        self.assertFalse(p["questions"])

    def test_body_position_prefix_with_unknown_relation_prevents_scene_claim(self):
        p, f = parsed("女生在古城石阶，左脚的位置在台阶上的某种装置")
        self.assertEqual(f["scene"]["value"],"在古城石阶")
        self.assertIn("左脚的位置在台阶上的某种装置",str(p["questions"]))

    def test_negative_and_quoted_support_not_asserted(self):
        for text in ("女生在古城门口，不要左脚踩在台阶上",
                     "女生在古城门口，海报写着“左脚在高一级台阶”",
                     "女生在古城门口，海报写着“身穿棕色短靴的女生在铁道旁散步”"):
            with self.subTest(text=text):
                p, f = parsed(text)
                self.assertFalse(f.get("subjects.a.footwork",{}).get("value"))
                self.assertFalse(f.get("subjects.a.clothing",{}).get("value"))
                self.assertFalse(f.get("subjects.a.action",{}).get("value"))
                self.assertIn("在古城门口",f["scene"]["value"])


if __name__ == "__main__":
    unittest.main()
