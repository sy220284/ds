import unittest
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.portrait_cues import has_explicit_light_receiver


class LightRelationIntent(unittest.TestCase):
    def test_source_roles_and_receiver_remain_independent_literals(self):
        clauses = ("主光从右后方来", "补光从左前方来", "脸由灰墙反光轻轻提亮",
                   "小片树影落在衣服上")
        brief = "女生在旧工厂门口，全身，" + "，".join(clauses)
        p = plan_intent(brief, _include_choices=False)
        self.assertFalse(p["questions"], p["questions"])
        self.assertFalse(p["conflicts"], p["conflicts"])
        for raw in clauses:
            self.assertTrue(any(r["text"] == raw and r["paths"] == ["light"] for r in p["fact_receipt"]["spans"]),raw)
        result = create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        scene = result["options"][0]["scene"]
        self.assertTrue(has_explicit_light_receiver(scene))
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        for raw in clauses:
            self.assertIn(raw,scene["fields"]["light"]["value"])

    def test_same_key_optical_axis_cannot_be_opposed_but_auxiliary_can(self):
        for a,b in (("主光从左后方来","主光从右后方来"), ("主光从右前方来","主光从右后方来"), ("主光从左侧来","右侧光"),
                    ("主光从右侧来","左侧光")):
            with self.subTest(a=a,b=b):
                p = plan_intent("女生在公园，" + a + "，" + b,_include_choices=False)
                self.assertTrue(any(a in row.get("values",[]) and b in row.get("values",[]) for row in p["conflicts"]), p["conflicts"])
        p = plan_intent("女生在公园，主光从右侧来，主光从右上方照来，补光从左前方来",_include_choices=False)
        self.assertFalse(p["conflicts"],p["conflicts"])
        self.assertFalse(p["questions"],p["questions"])

    def test_named_face_light_receiver_is_not_an_independent_unbound_lamp(self):
        p = plan_intent("女生在窗边，伦勃朗主光照亮右颊，面部暗侧保持负补光",_include_choices=False)
        self.assertFalse(p["questions"],p["questions"])
        self.assertFalse(p["conflicts"],p["conflicts"])
        p = plan_intent("女生在窗边，伦勃朗主光照亮右颊，蝴蝶光",_include_choices=False)
        self.assertTrue(p["conflicts"],p["conflicts"])

    def test_source_condition_or_representation_is_not_affirmative_direction(self):
        for raw in ("如果下雨主光从左后方来", "海报写着‘主光从右后方来’", "主光可能从左后方来",
                    "主光不要从左后方来", "反射光源尚不明确"):
            p = plan_intent("女生在公园，" + raw,_include_choices=False)
            self.assertFalse(any(r["text"]==raw and "light" in r["paths"] for r in p["fact_receipt"]["spans"]))
        p = plan_intent("女生在公园，主光从右后方来，海报写着‘主光从左后方来’",_include_choices=False)
        self.assertFalse(p["conflicts"],p["conflicts"])

    def test_reflected_face_detail_and_clothes_shadow_clauses_are_renderable(self):
        for raw in ("脸依靠环境反射光有细节","小片树影落在衣服上","脸颊由窗外暖光照亮"):
            with self.subTest(raw=raw):
                brief="女生在公园，全身，"+raw
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"],p["questions"])
                self.assertTrue(any(r["text"]==raw and r["paths"]==["light"] for r in p["fact_receipt"]["spans"]))
                self.assertTrue(has_explicit_light_receiver(p["candidates"][0]["scene"]))
