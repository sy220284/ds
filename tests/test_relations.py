"""Opt-in gaze relation tests; no private or external inputs."""
import copy
import unittest
from pathlib import Path


def active(value):
    return {"status": "specified", "value": value}


class GazeRelationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((Path(__file__).resolve().parents[1] / "ds" / "relations.py").is_file(),
                        "gaze relation implementation is missing")
        from ds.relations import check_gaze_relations, prepare_gaze_prompt_value
        self.check = check_gaze_relations
        self.prepare = prepare_gaze_prompt_value
        self.ids = {"a", "b"}

    def test_matching_target_is_deduped_in_prompt_not_in_fields(self):
        fields = {
            "interaction": active({"action": "共同停步", "gaze_targets": {"a": "b", "b": "窗外"}}),
            "subjects.a.gaze": active({"target": "subject:b", "description": "先抬眼，再转头"}),
        }
        before = copy.deepcopy(fields)
        self.assertEqual(self.check(fields, self.ids), [])
        self.assertEqual(
            self.prepare("subjects.a.gaze", fields["subjects.a.gaze"]["value"], fields, self.ids),
            {"视线目标": "主体 b", "description": "先抬眼，再转头"},
        )
        self.assertEqual(
            self.prepare("interaction", fields["interaction"]["value"], fields, self.ids),
            {"action": "共同停步", "视线关系": "主体 b 看向窗外"},
        )
        self.assertEqual(before, fields)

    def test_no_duplicated_gaze_only_section(self):
        fields = {
            "interaction": active({"gaze_targets": {"a": "camera"}}),
            "subjects.a.gaze": active({"target": "camera"}),
        }
        self.assertEqual(self.check(fields, self.ids), [])
        self.assertIsNone(self.prepare("interaction", fields["interaction"]["value"], fields, self.ids))

    def test_conflicting_explicit_declarations_get_an_error(self):
        fields = {
            "interaction": active({"gaze_targets": {"a": "镜头"}}),
            "subjects.a.gaze": active({"target": "窗户"}),
        }
        found = self.check(fields, self.ids)
        self.assertEqual([(i["severity"], i["code"], i["path"]) for i in found],
                         [("error", "GAZE_TARGET_CONFLICT", "subjects.a.gaze")])
        self.assertIn("镜头", found[0]["message"])
        self.assertIn("窗户", found[0]["message"])

    def test_presentation_keeps_existing_editorial_keys(self):
        fields = {
            "interaction": active({"gaze_targets": {"a": "b"}, "视线关系": "另有一个被保留的描述"}),
            "subjects.a.gaze": active({"target": "镜头", "视线目标": "保留的原文"}),
        }
        projected = self.prepare("interaction", fields["interaction"]["value"], fields, self.ids)
        self.assertEqual(projected["视线关系"], "另有一个被保留的描述")
        self.assertEqual(projected["结构化视线关系"], "主体 a 看向主体 b")
        local = self.prepare("subjects.a.gaze", fields["subjects.a.gaze"]["value"], fields, self.ids)
        self.assertEqual(local["视线目标"], "保留的原文")
        self.assertEqual(local["结构化视线目标"], "镜头")

    def test_no_synonym_guessing(self):
        fields = {
            "interaction": active({"gaze_targets": {"b": "相机"}}),
            "subjects.b.gaze": active({"target": "镜头"}),
        }
        self.assertEqual(self.check(fields, self.ids)[0]["code"], "GAZE_TARGET_CONFLICT")

    def test_mixed_prose_stays_valid_and_is_not_rewritten(self):
        for prose in ("好像盯着第三个人", {"direction": "看窗户", "description": "只是旧对象"}):
            with self.subTest(prose=prose):
                fields = {
                    "interaction": active({"gaze_targets": {"a": "镜头"}}),
                    "subjects.a.gaze": active(prose),
                }
                self.assertEqual(self.check(fields, self.ids), [])
                self.assertEqual(self.prepare("subjects.a.gaze", prose, fields, self.ids), prose)
                self.assertEqual(self.prepare("interaction", fields["interaction"]["value"],
                                              fields, self.ids),
                                 {"视线关系": "主体 a 看向镜头"})
        fields = {
            "interaction": active("a 转向 b，像是朝窗外看"),
            "subjects.a.gaze": active({"target": "镜头"}),
        }
        self.assertEqual(self.check(fields, self.ids), [])
        self.assertEqual(self.prepare("interaction", fields["interaction"]["value"], fields, self.ids),
                         "a 转向 b，像是朝窗外看")

    def test_undeclared_map_sources_and_prefixed_targets_report_unknown_ids(self):
        fields = {
            "interaction": active({"gaze_targets": {"a": "subject:missing", "ghost": "镜头"}}),
            "subjects.b.gaze": active({"target": "subject:extra"}),
        }
        issues = self.check(fields, self.ids)
        self.assertCountEqual(
            [(i["code"], i["path"]) for i in issues],
            [("UNDECLARED_SUBJECT", "interaction.gaze_targets.a"),
             ("UNDECLARED_SUBJECT", "interaction.gaze_targets.ghost"),
             ("UNDECLARED_SUBJECT", "subjects.b.gaze")],
        )

    def test_reject_incorrect_shape_and_empty_explicit_target(self):
        for value in ([], "镜头", None):
            with self.subTest(value=value):
                fields = {"interaction": active({"action": "两人并肩", "gaze_targets": value})}
                self.assertEqual(self.check(fields, self.ids)[0]["code"], "INVALID_GAZE_TARGETS")
        for value in ([], "", "  ", "subject:", "subject:BAD", " camera", None):
            with self.subTest(value=value):
                fields = {"subjects.a.gaze": active({"target": value})}
                self.assertEqual(self.check(fields, self.ids)[0]["code"], "INVALID_GAZE_TARGET")
        fields = {"subjects.a.gaze": active({"target": "镜头", "description": []})}
        self.assertEqual(self.check(fields, self.ids)[0]["code"], "INVALID_GAZE_DESCRIPTION")

    def test_opt_in_does_not_forbid_unilateral_or_inactive_gaze(self):
        fields = {
            "interaction": active({"action": "两人各看各的", "gaze_targets": {"a": "camera", "b": "门外"}}),
            "subjects.a.gaze": {"status": "unknown", "value": None},
            "subjects.b.gaze": {"status": "not_applicable", "value": None},
            "subjects.a.expression": active({"target": "subject:missing"}),
        }
        self.assertEqual(self.check(fields, self.ids), [])
        self.assertEqual(self.prepare("interaction", fields["interaction"]["value"], fields, self.ids),
                         {"action": "两人各看各的", "视线关系": "主体 a 看向camera；主体 b 看向门外"})

    def test_canonical_single_subject_alias(self):
        fields = {
            "interaction": active({"gaze_targets": {"main": "镜头"}}),
            "character.gaze": active({"target": "镜头", "description": "下巴不动"}),
        }
        self.assertEqual(self.check(fields, {"main"}), [])
        self.assertIsNone(self.prepare("interaction", fields["interaction"]["value"], fields, {"main"}))
        self.assertEqual(self.prepare("character.gaze", fields["character.gaze"]["value"], fields, {"main"}),
                         {"视线目标": "镜头", "description": "下巴不动"})

    def test_unilateral_a_looks_at_b_does_not_require_reciprocation(self):
        fields = {
            "interaction": active({"gaze_targets": {"a": "b"}}),
            "subjects.a.gaze": active({"target": "b"}),
            "subjects.b.gaze": active({"target": "画外"}),
        }
        self.assertEqual(self.check(fields, self.ids), [])


if __name__ == "__main__":
    unittest.main()
