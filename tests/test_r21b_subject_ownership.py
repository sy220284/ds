"""Physical actor roster must not count representations or merge people."""
import unittest

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.workflow import WorkflowError


def plan(text):
    return plan_intent(text, _include_choices=False)


def literal_fields(report):
    return next((c["scene"]["fields"] for c in report["candidates"] if c["id"]=="literal"),{})


class PhysicalSubjectRoster(unittest.TestCase):
    def assert_count(self, report, count):
        self.assertEqual(report["constraints"]["subject_count"],count,report["questions"])
        for row in report["fact_receipt"]["spans"]:
            a,b=row["span"]
            self.assertEqual(report["request"]["text"][a:b],row["text"])

    def test_distinct_person_markers_require_binding_not_single_actor(self):
        for text in (
            "一位女生在天台坐着，另一位男生站在她右后方，两人都不看镜头。",
            "在海边，左边一位女生穿蓝衣，右边一位女生穿白衣，她们都看向彼此。",
            "在庭院拍一对男女，女性站在画面左侧看男生，男性在右侧看镜头；男性手里是空的。",
            "一名女子在公园，另外一名男子站着",
            "画面右侧一位女士，画面左侧一位男士",
        ):
            with self.subTest(text=text):
                report=plan(text)
                self.assert_count(report,2)
                self.assertTrue(any(q["path"]=="subjects" and q["blocking"] for q in report["questions"]))
                self.assertFalse(any(k.startswith("subjects.") for k in literal_fields(report)))
                self.assertFalse(any(c["can_apply"] for c in report["candidates"]))
                with self.assertRaises(WorkflowError):
                    create_portraits(text)

    def test_representation_denial_is_not_an_affirmative_count(self):
        for text in (
            "湖边女生正面全身照，背后玻璃反射出她自己，倒影的人不是第二个人，别让倒影更亮。",
            "女青年在地铁站，身后玻璃反射她自己的背影，请保留这一倒影但不要变成两个人。",
            "一个女生在旧仓库门口，墙画上有三个人，不要让墙画里的人走出来。",
            "女生在展厅，插画中有四个人",
            "女士在镜子前，镜像中的另一位女士不是第二个人",
        ):
            with self.subTest(text=text):
                report=plan(text)
                self.assert_count(report,1)
                self.assertFalse(any(k.startswith("subjects.b.") for k in literal_fields(report)))

    def test_poster_other_person_is_not_real_actor_or_wardrobe_owner(self):
        text="在广场，一位女孩与海报上的另一位女孩对望，真人穿青衣，海报中的人穿白衣。"
        report=plan(text)
        self.assert_count(report,1)
        self.assertEqual(literal_fields(report)["subjects.a.clothing"]["value"],"青衣")
        self.assertNotIn("白衣",str(literal_fields(report).get("subjects.a.appearance")))
        self.assertFalse(any("subjects.a.clothing" in row["paths"] for row in report["fact_receipt"]["spans"] if "白衣" in row["text"]))

    def test_sculpture_does_not_bind_real_identity_or_clothing(self):
        for text in (
            "拍一位女生在博物馆，左侧是一尊男性雕像，雕像穿白衣但真人穿红衣。",
            "女生在博物馆，旁边是一尊男性雕像",
        ):
            with self.subTest(text=text):
                report=plan(text)
                self.assert_count(report,1)
                self.assertNotIn("男性",literal_fields(report)["subjects.a.appearance"]["value"])
                self.assertNotIn("白衣",str(literal_fields(report).get("subjects.a.clothing",{})))
                self.assertIn("博物馆",literal_fields(report)["scene"]["value"])

    def test_ambiguous_second_actor_has_unknown_roster_and_blocks_create(self):
        text="女孩与另一人去旧城散步，另一人可能在画外也可能在画内，我还没有定。"
        report=plan(text)
        self.assertTrue(any(q["path"]=="subjects" and q["blocking"] and q["inferred_count"] is None for q in report["questions"]))
        self.assertFalse(any(c["can_apply"] for c in report["candidates"]))
        with self.assertRaises(WorkflowError):
            create_portraits(text)

    def test_other_actors_cannot_be_counted_when_visibility_or_total_is_uncertain(self):
        for text in (
            "女生在公园，另一位男生也在公园，另一位女士站在旁边",
            "女生在公园，另一位男生在画外",
        ):
            with self.subTest(text=text):
                report=plan(text)
                if text.endswith("画外"):
                    self.assert_count(report,1)
                    self.assertNotIn("男生",literal_fields(report)["subjects.a.appearance"]["value"])
                else:
                    self.assertTrue(any(q["path"]=="subjects" and q["inferred_count"] is None for q in report["questions"]))

    def test_visibly_offframe_gaze_target_does_not_remove_actor_gaze(self):
        report=plan("女生在甲板上，目光看向画外的人")
        self.assert_count(report,1)
        self.assertIn("画外的人",str(literal_fields(report)["subjects.a.gaze"]["value"]))

    def test_negated_pair_does_not_override_actual_actor(self):
        report=plan("女生在庭院不要拍一对男女")
        self.assert_count(report,1)
        self.assertFalse(any(k.startswith("subjects.b.") for k in literal_fields(report)))

    def test_roster_ids_do_not_erase_unresolved_visibility(self):
        report=plan_intent({"text":"女孩在公园，另一人可能在画外也可能在画内",
                            "subjects":["a","b"]}, _include_choices=False)
        self.assertTrue(any(q["path"]=="subjects" and q["blocking"] for q in report["questions"]))
        self.assertFalse(any(c["can_apply"] for c in report["candidates"]))

    def test_represented_pair_is_not_physical_pair(self):
        report=plan("一对男女的海报")
        self.assert_count(report,0)
        self.assertFalse(any(k.startswith("subjects.") for k in literal_fields(report)))

    def test_background_offframe_and_quoted_people_are_not_main_subjects(self):
        for text in (
            "女生在站台，远处模糊的行人是环境，不另拍主体。",
            "女生在甲板上，看向画外的一位男生",
            "女生在公园，墙上写着“另一位男生和三个人”",
            "女生在博物馆，旁边是一尊男性雕像",
        ):
            with self.subTest(text=text):
                report=plan(text)
                self.assert_count(report,1)
                self.assertNotIn("男生",str(literal_fields(report).get("subjects.a.appearance")))
                self.assertNotIn("男性",str(literal_fields(report).get("subjects.a.appearance")))

if __name__=="__main__":
    unittest.main()
