"""Front orientation must survive exact aliases of an existing shot extent."""
import unittest

from ds.shot_semantics import exact_frame_axes, front_framing
from test_adaptive_parameters import cli


class FrontFramingAliases(unittest.TestCase):
    def test_front_view_and_body_extent_are_independent_literal_axes(self):
        for brief, expected in (
            ("女生在湖边，正面全身照", "full"),
            ("女生在湖边正面全身人像", "full"),
            ("湖边女生正面全身照", "full"),
            ("女生在湖边，正面半身肖像", "half"),
            ("女生在湖边，正面膝盖以上", "three_quarter"),
            ("女生在湖边，正面头肩特写", "head_shoulders"),
            ("女生在湖边，景别：正面全身照", "full"),
        ):
            with self.subTest(brief=brief):
                rc, scene = cli("create", brief, "--scene-only")
                self.assertEqual(rc, 0, scene)
                fields = scene["fields"]
                self.assertEqual(fields["subjects.a.body_orientation"]["value"], "正面")
                self.assertEqual(fields["subjects.a.body_orientation"]["source"], "intent:literal")
                self.assertEqual(fields["framing"]["source"], "intent:literal")
                self.assertEqual(exact_frame_axes(fields["framing"]["value"]).body, expected)
                rc, out = cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(rc, 0, out.get("issues"))

    def test_non_body_or_depicted_controls_do_not_become_live_orientation(self):
        for part in ("正面远景", "正面全身照海报", "正面双人全身照"):
            with self.subTest(part=part):
                self.assertIsNone(front_framing(part))
        rc, scene = cli("create", "女生在湖边，海报上正面全身照，半身", "--scene-only")
        self.assertEqual(rc, 0, scene)
        self.assertNotEqual(scene["fields"].get("subjects.a.body_orientation", {}).get("source"), "intent:literal")

    def test_declared_body_and_distance_both_survive(self):
        axes = exact_frame_axes("正面全身远景")
        self.assertIsNotNone(axes)
        self.assertEqual(axes.body, "full")
        self.assertEqual(axes.distance, "远景")

    def test_strict_replay_preserves_both_authored_axes(self):
        from copy import deepcopy
        brief = "湖边女生正面全身照"
        rc, scene = cli("create", brief, "--scene-only")
        self.assertEqual(rc, 0, scene)
        for change in (None, "背对镜头"):
            stale = deepcopy(scene)
            path = "subjects.a.body_orientation"
            if change is None:
                stale["fields"].pop(path)
            else:
                stale["fields"][path]["value"] = change
            rc, out = cli("compile", "-", "--delivery", "--require-coordination", data=stale)
            self.assertNotEqual(rc, 0, out.get("prompt"))
            self.assertTrue(any(i["code"] == "GOAL_LITERAL_CONFLICT" for i in out["issues"]))
        stale = deepcopy(scene)
        stale["fields"]["framing"]["value"] = "半身"
        rc, out = cli("compile", "-", "--delivery", "--require-coordination", data=stale)
        self.assertNotEqual(rc, 0, out.get("prompt"))

    def test_reflected_identity_is_not_a_second_live_subject(self):
        brief = "湖边女生正面全身照，背后玻璃反射出她自己，倒影的人不是第二个人，别让倒影更亮。"
        rc, scene = cli("create", brief, "--scene-only")
        self.assertEqual(rc, 0, scene)
        fields = scene["fields"]
        self.assertEqual(fields["framing"]["source"], "intent:literal")
        self.assertEqual(fields["subjects.a.body_orientation"]["value"], "正面")
        self.assertFalse(any(p.startswith("subjects.b.") for p in fields))
        self.assertIn("倒影的人不是第二个人", scene["goal"])
