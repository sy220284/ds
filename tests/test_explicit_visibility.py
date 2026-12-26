"""Closed-form visibility and mouth declarations cannot yield contradictory prompts."""
import unittest

from ds.compiler import compile_scene, validate_scene
from test_compiler import add_subject, field, make_scene

_PHONE = "COHERENCE_PHONE_VISIBILITY_CONFLICT"
_MOUTH = "FACE_MOUTH_EXPRESSION_CONFLICT"


def shot(negative, framing):
    scene = make_scene()
    scene["fields"]["negative"] = field(negative)
    scene["fields"]["framing"] = field(framing)
    return scene


class ExplicitVisibilityTests(unittest.TestCase):
    def test_no_phone_in_the_frame_conflicts_with_requested_device_or_reflection(self):
        for visible in ("capture-phone", "reflected-capture-phone", "手机实体", "手机倒影"):
            with self.subTest(visible=visible):
                scene = shot("画面内不出现手机", {"visible": [visible], "description": "中景"})
                checked = validate_scene(scene, strict=True)
                self.assertFalse(checked["ok"])
                issue = next(row for row in checked["issues"] if row["code"] == _PHONE)
                self.assertEqual(issue["path"], "negative")
                self.assertIn("framing.visible", issue["related_paths"])
                self.assertIsNone(compile_scene(scene)["prompt"])

    def test_explicit_paired_ban_conflicts_with_phone_required_in_plain_framing(self):
        scene = shot("拍摄手机和它的镜中倒影均不入画。", "部分手机入画")
        result = compile_scene(scene)
        self.assertFalse(result["ok"])
        self.assertTrue(any(i["code"] == _PHONE and "framing" in i["related_paths"] for i in result["issues"]))

    def test_phone_negation_checks_kept_and_focused_layout_ids_not_generic_labels(self):
        for keep, attention, anchor_id, expected in (
            (True, [], "reflected-capture-phone", False),
            (False, ["reflected-capture-phone"], "reflected-capture-phone", False),
            (False, [], "reflected-capture-phone", True),
            (True, [], "phone-shaped-paperweight", True),
        ):
            with self.subTest(keep=keep, attention=attention, anchor_id=anchor_id):
                scene = shot("手机和它的镜中倒影都不入画。", "中景")
                scene["fields"]["layout"] = field({
                    "anchors": [{"id":anchor_id, "label":"镜面细节", "role":"environment",
                                 "box":[0.2,0.2,0.2,0.2], "keep":keep}],
                    "attention": attention,
                })
                result = compile_scene(scene)
                self.assertEqual(result["ok"], expected, result["issues"])
                if not expected:
                    issue = next(i for i in result["issues"] if i["code"] == _PHONE)
                    self.assertTrue(any(p.startswith("layout.") for p in issue["related_paths"]))

    def test_physical_only_and_reflection_only_bans_stay_separate(self):
        for negative, permitted, forbidden in (
            ("不展示手机实体", "reflected-capture-phone", "capture-phone"),
            ("不展示手机倒影", "capture-phone", "reflected-capture-phone"),
        ):
            with self.subTest(negative=negative):
                self.assertTrue(compile_scene(shot(negative, {"visible": [permitted]}))["ok"])
                self.assertFalse(compile_scene(shot(negative, {"visible": [forbidden]}))["ok"])

    def test_extra_prop_request_quoted_words_and_mirror_method_are_not_presence_assertions(self):
        for negative, framing in (
            ("不额外增加一部手机", "部分手机入画"),
            ("避免额外道具。画面内不出现手机。", "采用镜子完成自拍，从镜中取景"),
            ("画面内不出现手机", "招牌写着「部分手机入画」"),
            ("画面内不出现手机", "手写字中写着「自拍；部分手机入画；测试」"),
            ("说明写「画面内不出现手机」", {"visible": ["capture-phone"]}),
            ("画面内不出现手机", {"visible": ["phone-shaped-card"]}),
            ("画面内不出现手机", "先设想部分手机入画，再把它裁掉"),
        ):
            with self.subTest(negative=negative, framing=framing):
                result = compile_scene(shot(negative, framing))
                self.assertTrue(result["ok"], result["issues"])

    def test_bare_single_moment_mouth_facts_conflict_for_one_subject_only(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        scene["fields"]["subjects.a.expression"] = field("闭唇浅笑")
        scene["fields"]["subjects.a.mouth_expression"] = field("大笑露齿。")
        result = compile_scene(scene)
        issue = next((i for i in result["issues"] if i["code"] == _MOUTH), None)
        self.assertIsNotNone(issue)
        self.assertEqual({issue["path"],*issue["related_paths"]}, {"subjects.a.mouth_expression","subjects.a.expression"})
        self.assertIsNone(result["prompt"])
        scene["fields"]["subjects.a.expression"]["value"] = "先闭唇浅笑，稍后大笑露齿"
        self.assertTrue(compile_scene(scene)["ok"])
        add_subject(scene, "b")
        scene["fields"]["interaction"] = field("两人一起看乐谱")
        scene["fields"]["subjects.a.expression"]["value"] = "闭唇浅笑"
        del scene["fields"]["subjects.a.mouth_expression"]
        scene["fields"]["subjects.b.mouth_expression"] = field("大笑露齿")
        self.assertTrue(compile_scene(scene)["ok"])


if __name__ == "__main__":
    unittest.main()
