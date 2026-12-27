"""Refinement: do not erase proven requirements because of neighboring modality."""
import unittest

from ds.author_facts import scoped_matches
from ds.intent_planner import plan_intent, _clause_sources


def parsed(text):
    plan = plan_intent(text, _include_choices=False)
    return plan, {p:r.get("value") for p,r in plan["candidates"][0]["scene"]["fields"].items()}


class ModalRefinement(unittest.TestCase):
    def assert_binding(self, text, plan, phrase, path, *, structured=True):
        start = text.index(phrase)
        end = start + len(phrase)
        rows = [r for r in plan["fact_receipt"]["spans"] if r["span"][0] < end and start < r["span"][1]]
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(r["text"], text[slice(*r["span"])])
            if structured:
                self.assertEqual(r["state"], "structured", rows)
                self.assertIn(path, r["paths"], rows)
            else:
                self.assertNotIn(path, r["paths"], rows)

    def test_c03_definite_exclusion_survives_optional_expression(self):
        for text in ("女生在花园，风不吹头发而只吹裙摆，不要微笑但可以抿嘴。",
                     "女生在花园，禁止微笑但是可以抿嘴。"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                neg = "不要微笑" if "不要微笑" in text else "禁止微笑"
                self.assertIn(neg, fields.get("negative") or "")
                self.assertFalse(fields.get("subjects.a.expression"))
                self.assertFalse(fields.get("subjects.a.mouth_expression"))
                self.assert_binding(text,plan,neg,"negative")
                self.assert_binding(text,plan,"抿嘴","subjects.a.expression",structured=False)
                self.assertEqual([(h.text,h.state) for h in scoped_matches(text,r"微笑|抿嘴")],
                                 [("微笑","negated"),("抿嘴","uncertain")])

    def test_c06_only_is_requirement_prefix_not_an_unresolved_predicate(self):
        for prefix in ("只", "仅"):
            text = f"女孩在广场，不要站着走路；{prefix}安静坐着并看向左侧。"
            plan, fields = parsed(text)
            self.assertEqual(fields.get("subjects.a.pose"),prefix+"安静坐着")
            self.assertEqual(fields.get("subjects.a.gaze"),"看向左侧")
            self.assertEqual(fields.get("negative"),"不要站着走路")
            self.assertFalse(plan["questions"])
            self.assert_binding(text,plan,prefix+"安静坐着","subjects.a.pose")
            self.assert_binding(text,plan,"看向左侧","subjects.a.gaze")

    def test_c11_only_light_is_asserted_and_negative_modes_remain_separate(self):
        for requirement in ("只要侧光","仅要侧光"):
            text = f"女生在室内，{requirement}，不要逆光也不需要顶光。"
            plan, fields = parsed(text)
            self.assertEqual(fields.get("light"),requirement)
            self.assertEqual(fields.get("negative"),"不要逆光；不需要顶光")
            self.assertFalse(plan["questions"])
            self.assert_binding(text,plan,requirement,"light")
            self.assert_binding(text,plan,"不要逆光","negative")
            self.assert_binding(text,plan,"不需要顶光","negative")

    def test_c15_completed_conditional_allows_independent_negative_after_contrast(self):
        for contrast in ("但","但是"):
            text = f"女生在雪地，如果她冷就戴手套，{contrast}别让围巾遮住脸。"
            plan, fields = parsed(text)
            self.assertEqual(fields.get("negative"),"别让围巾遮住脸")
            self.assertFalse(fields.get("subjects.a.action"))
            self.assertFalse(fields.get("subjects.a.ornament"))
            self.assertTrue(plan["questions"])
            self.assert_binding(text,plan,"别让围巾遮住脸","negative")
            self.assert_binding(text,plan,"戴手套","subjects.a.ornament",structured=False)
            self.assertEqual([(h.text,h.state) for h in scoped_matches(text,r"戴手套|围巾")],
                             [("戴手套","uncertain"),("围巾","negated")])

    def test_conditional_interior_must_not_be_split_early(self):
        for text in ("女生在雪地，如果她冷，但别让围巾遮住脸。",
                     "女生在雪地，如果她冷就戴手套但别让围巾遮住脸。",
                     "女生在雪地，只要她冷，就戴手套，但可以抿嘴。",
                     "女生在室内，只要需要侧光就拍照。",
                     "女生在室内，只要侧光，就不要逆光。",
                     "女生在雪地，如果她在便利店，但别让围巾遮住脸。",
                     "女生在雪地，如果她那么冷，但别让围巾遮住脸。",
                     "女生在雪地，人物只要她冷就戴手套。"):
            with self.subTest(text=text):
                plan, fields = parsed(text)
                self.assertFalse(fields.get("negative"))
                self.assertFalse(fields.get("subjects.a.expression"))
                self.assertFalse(fields.get("subjects.a.ornament"))
                self.assertFalse(fields.get("light"))
                self.assertTrue(plan["questions"])
                for source in _clause_sources(text):
                    self.assertEqual(text[source.offsets[0]:source.offsets[-1]+1],source.text)

    def test_repeated_modifiers_do_not_create_an_unbounded_parse(self):
        text = "女生在室内，" + "只" * 1100 + "侧光"
        plan, fields = parsed(text)
        self.assertTrue(plan["questions"])
        self.assertFalse(fields.get("light"))
