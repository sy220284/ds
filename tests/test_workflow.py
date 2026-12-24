import copy
import unittest

from ds.workflow import (
    WorkflowError,
    diff_scenes,
    merge_fields,
    merge_scenes,
    revise_scene,
    variants,
)


def field(value, *, status="specified", **kwargs):
    return {"value": value, "status": status, **kwargs}


def portrait():
    return {
        "schema_version": 1,
        "goal": "同一人物的户外汉服写真",
        "profile": "portrait",
        "fields": {
            "subjects.lei.appearance": field(
                {"face": "圆脸", "mark": ["左眉尾小痣"]}, source="身份卡", locked=True
            ),
            "subjects.lei.hair": field(
                {"length": "长发", "part": "偏分"}, source="身份卡", locked=True
            ),
            "subjects.lei.pose": field("倚栏", status="variable", source="底图"),
            "subjects.lei.expression": field("含笑", status="variable"),
            "subjects.lei.gaze": field(None, status="unknown"),
            "subjects.bo.interaction": field(None, status="not_applicable"),
            "light": field({"direction": "窗左", "quality": ["漫射"]}),
        },
        "refs": [
            {"id": "lei-face", "subject": "lei", "role": "identity", "path": "example/reference.jpg"}
        ],
    }


class ReviseTests(unittest.TestCase):
    def test_only_target_is_changed_and_copies_are_isolated(self):
        base = portrait()
        intent = {"motion": "拾花", "hand": ["右"]}
        revised = revise_scene(base, {"subjects.lei.pose": intent})
        self.assertEqual(
            revised["fields"]["subjects.lei.pose"], field(intent, status="variable")
        )
        self.assertEqual(revised["fields"]["subjects.lei.hair"], base["fields"]["subjects.lei.hair"])
        revised["fields"]["light"]["value"]["quality"][0] = "硬光"
        revised["refs"][0]["path"] = "different.jpg"
        intent["hand"][0] = "左"
        self.assertEqual(revised["fields"]["subjects.lei.pose"]["value"]["hand"], ["右"])
        self.assertEqual(base["fields"]["light"]["value"]["quality"], ["漫射"])
        self.assertEqual(base["refs"][0]["path"], "example/reference.jpg")

    def test_multi_field_edit_is_atomic_on_a_locked_field(self):
        base = portrait()
        original = copy.deepcopy(base)
        with self.assertRaises(WorkflowError) as failure:
            revise_scene(base, {"subjects.lei.pose": "拾花", "subjects.lei.hair": "短发"})
        self.assertEqual((failure.exception.code, failure.exception.path),
                         ("locked_field", "subjects.lei.hair"))
        self.assertEqual(base, original)

    def test_unlock_is_exact_one_time_and_keeps_lock(self):
        base = portrait()
        change = {"subjects.lei.hair": "高马尾长发"}
        revised = revise_scene(base, change, unlock=["subjects.lei.hair"])
        self.assertTrue(revised["fields"]["subjects.lei.hair"]["locked"])
        self.assertEqual(revised["fields"]["subjects.lei.hair"]["value"], "高马尾长发")
        self.assertEqual(revised["fields"]["subjects.lei.appearance"], base["fields"]["subjects.lei.appearance"])
        with self.assertRaises(WorkflowError) as failure:
            revise_scene(base, change, unlock=["subjects.lei"])
        self.assertEqual(failure.exception.code, "cross_ownership")

    def test_deep_or_ancestor_override_is_rejected_even_with_unlock(self):
        for path, unlock in (
            ("subjects.lei.hair.length", ()),
            ("subjects.lei.hair.length", ("subjects.lei.hair.length",)),
            ("subjects.lei", ("subjects.lei",)),
        ):
            with self.subTest(path=path, unlock=unlock):
                with self.assertRaises(WorkflowError) as failure:
                    revise_scene(portrait(), {path: "短发"}, unlock)
                self.assertEqual(failure.exception.code, "cross_ownership")

    def test_unknown_can_be_filled_but_not_applicable_cannot(self):
        revised = revise_scene(portrait(), {"subjects.lei.gaze": "左侧"})
        self.assertEqual(revised["fields"]["subjects.lei.gaze"], field("左侧"))
        with self.assertRaises(WorkflowError) as failure:
            revise_scene(portrait(), {"subjects.bo.interaction": "接伞"})
        self.assertEqual(failure.exception.code, "not_applicable")

    def test_numeric_subject_id_matches_scene_schema(self):
        base = portrait()
        base["fields"]["subjects.2a.pose"] = base["fields"].pop("subjects.lei.pose")
        revised = revise_scene(base, {"subjects.2a.pose": "靠墙"})
        self.assertEqual(revised["fields"]["subjects.2a.pose"]["value"], "靠墙")

    def test_empty_and_nonfinite_values_rejected(self):
        for val in ("  ", [], {}, None, float("nan"), {"detail": [None, " "]}, "\ud800"):
            with self.subTest(value=val), self.assertRaises(WorkflowError):
                revise_scene(portrait(), {"subjects.lei.pose": val})


class MergeTests(unittest.TestCase):
    def test_merge_preserves_baseline_refs_locks_and_withdrawn_unknown_draft(self):
        base = portrait()
        overlay = {"goal": "第六幅", "fields": {
            "light": field(None, status="unknown"),
            "subjects.lei.pose": field("弯腰拾花", source="第六幅"),
        }}
        revised = merge_scenes(base, overlay, replace_goal=True)
        self.assertEqual(revised["goal"], "第六幅")
        self.assertEqual(revised["refs"], base["refs"])
        self.assertEqual(revised["fields"]["light"],
                         field({"direction": "窗左", "quality": ["漫射"]}, status="inherited"))
        self.assertEqual(revised["fields"]["subjects.lei.appearance"]["status"], "inherited")
        self.assertTrue(revised["fields"]["subjects.lei.appearance"]["locked"])
        self.assertEqual(revised["fields"]["subjects.lei.pose"], field("弯腰拾花", source="第六幅"))
        self.assertEqual(base, portrait())

    def test_never_overrides_or_unlocks_inherited_identity(self):
        for override in (field("短发"), field({"length": "长发", "part": "偏分"}, locked=False)):
            with self.subTest(override=override), self.assertRaises(WorkflowError) as failure:
                merge_scenes(portrait(), {"fields": {"subjects.lei.hair": override}})
            self.assertEqual(failure.exception.code, "locked_field")

    def test_merge_rejects_cross_ownership_from_any_layer(self):
        for layers in (
            ({"light": field("正面")}, {"light.direction": field("侧面")}),
            ({"light.direction": field("侧面")}, {"light": field("正面")}),
        ):
            with self.subTest(layers=layers), self.assertRaises(WorkflowError) as failure:
                merge_fields(*layers)
            self.assertEqual(failure.exception.code, "cross_ownership")

    def test_merge_does_not_mutate_top_level_contract(self):
        for change in (
            {"profile": "scene"}, {"schema_version": 2}, {"schema_version": True},
            {"refs": []}, {"unsupported": 1},
        ):
            with self.subTest(change=change), self.assertRaises(WorkflowError):
                merge_scenes(portrait(), {"fields": {}, **change})


class DiffTests(unittest.TestCase):
    def test_diff_has_stable_detached_field_records_and_metadata(self):
        before = portrait()
        after = revise_scene(before, {"subjects.lei.gaze": "望向左侧"})
        after["goal"] = "修订后"
        changes = diff_scenes(before, after)
        self.assertEqual(changes, [
            {"path": "goal", "before": "同一人物的户外汉服写真", "after": "修订后"},
            {"path": "subjects.lei.gaze", "before": field(None, status="unknown"),
             "after": field("望向左侧")},
        ])
        changes[1]["after"]["value"] = "右侧"
        self.assertEqual(after["fields"]["subjects.lei.gaze"]["value"], "望向左侧")
        self.assertEqual(diff_scenes(before, before), [])


class VariantTests(unittest.TestCase):
    def test_seeded_distinct_variants_exclude_identical_baseline(self):
        base = portrait()
        options = {
            "subjects.lei.pose": ["倚栏", "倚栏", "拾花", "转身"],
            "subjects.lei.expression": ["含笑", "凝神"],
        }
        scenes = variants(base, options, 5, 7)
        self.assertEqual(scenes, variants(base, dict(reversed(list(options.items()))), 5, 7))
        self.assertEqual(
            {(s["fields"]["subjects.lei.pose"]["value"], s["fields"]["subjects.lei.expression"]["value"])
             for s in scenes},
            {("拾花", "含笑"), ("转身", "含笑"), ("倚栏", "凝神"),
             ("拾花", "凝神"), ("转身", "凝神")},
        )
        self.assertTrue(all(s["fields"]["subjects.lei.hair"] == base["fields"]["subjects.lei.hair"]
                            for s in scenes))
        scenes[0]["fields"]["light"]["value"]["quality"].clear()
        self.assertEqual(scenes[1]["fields"]["light"]["value"]["quality"], ["漫射"])
        self.assertEqual(base, portrait())

    def test_variant_requires_unlocked_variable_field(self):
        for path in ("subjects.lei.hair", "subjects.bo.interaction", "subjects.lei.gaze", "light"):
            with self.subTest(path=path), self.assertRaises(WorkflowError) as failure:
                variants(portrait(), {path: ["随便改"]}, 1, 7)
            self.assertEqual(failure.exception.code, "non_variable_axis")
            self.assertEqual(failure.exception.path, path)

    def test_too_few_unique_nonbaseline_variants_reports_availability(self):
        with self.assertRaises(WorkflowError) as failure:
            variants(portrait(), {"subjects.lei.pose": ["倚栏", "拾花", "拾花"]}, 2, 7)
        self.assertEqual(failure.exception.code, "insufficient_variants")
        self.assertIn("1", str(failure.exception))

    def test_complex_options_are_deduplicated_by_value_not_object_order(self):
        options = {"subjects.lei.pose": [
            {"pose": ["拾花"], "angle": 1}, {"angle": 1.0, "pose": ["拾花"]}
        ]}
        with self.assertRaises(WorkflowError) as failure:
            variants(portrait(), options, 2, 7)
        self.assertEqual(failure.exception.code, "insufficient_variants")

    def test_huge_search_space_only_builds_requested_candidates(self):
        base = portrait()
        options = {}
        for n in range(30):
            path = f"axis{n}.value"
            base["fields"][path] = field(0, status="variable")
            options[path] = list(range(10))
        scenes = variants(base, options, 4, 19)
        signatures = {tuple(s["fields"][path]["value"] for path in options) for s in scenes}
        self.assertEqual(len(signatures), 4)
        self.assertNotIn((0,) * 30, signatures)


if __name__ == "__main__":
    unittest.main()
