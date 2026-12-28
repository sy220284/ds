"""Reflected illumination has independent carrier position and receiver."""
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.semantic_facts import candidate_value_matches


class ReflectedLightDirectionTests(unittest.TestCase):
    def test_positioned_reflector_is_bound_without_losing_the_direct_source(self):
        for clause in ("右侧墙面反射光补亮面部暗侧",
                       "右边墙的反射光轻轻填亮面部暗侧",
                       "面部暗侧由右侧墙面反射光补亮"):
            with self.subTest(clause=clause):
                brief = "女生在窗边，左侧窗光照亮脸，" + clause
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                result = create_portraits(brief, count=1)
                self.assertEqual(result["delivery_status"], "ready")
                option = result["options"][0]
                field = option["scene"]["fields"]["light"]
                self.assertIn(clause, field["value"])
                self.assertIn(clause, option["prompt"])
                rows = [r for r in plan["semantic_facts"]["facts"]
                        if r["axis"] in ("direct.receiver", "indirect.receiver")]
                self.assertEqual({(r["owner"], r["axis"], r["canonical"]) for r in rows},
                                 {("window_light", "direct.receiver", "a.face"),
                                  ("wall_reflection", "indirect.receiver", "a.shadow_face")})
                for row in rows:
                    self.assertEqual(brief[slice(*row["span"])], row["raw"])
                    self.assertTrue(candidate_value_matches(row, field))

    def test_position_does_not_make_an_unbound_receiver_or_quoted_source_live(self):
        for suffix in ("右侧墙面反射光补亮暗侧", "海报写着‘右侧墙面反射光补亮面部暗侧’",
                       "若下雨则右侧墙面反射光补亮面部暗侧"):
            plan = plan_intent("女生在窗边，" + suffix, _include_choices=False)
            rows = plan["semantic_facts"]["facts"]
            self.assertFalse(any(r["axis"] == "indirect.receiver" for r in rows), suffix)
