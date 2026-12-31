"""Explicit same-frame facts cannot be waived by accepting unparsed prose."""
import unittest
from copy import deepcopy

from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene
from test_adaptive_parameters import cli


class AssertedPhysicalStates(unittest.TestCase):
    CASES = (
        ("完整剪影，正面柔光照亮双眼与脸颊", "light"),
        ("左侧主光，右侧主光", "light"),
        ("闭着眼，眼神注视镜头", "subjects.a.gaze"),
        ("右手拿杯子，右手空着", "subjects.a.hand_gesture"),
        ("镜头略俯拍，镜头保持水平", "camera.angle"),
        ("镜头和腰同高，机位高于头顶", "camera.angle"),
    )

    def test_plan_and_confirm_cannot_admit_incompatible_physical_claims(self):
        for clauses, path in self.CASES:
            with self.subTest(clauses=clauses):
                brief = "女生在博物馆，全身，" + clauses
                plan = plan_intent(brief, _include_choices=False)
                self.assertTrue(any(row["path"] == path for row in plan["conflicts"]),
                                plan["conflicts"])
                rc, report = cli("create", brief, "--count", 1, "--accept-prose")
                self.assertEqual(rc, 2, report)

    def test_strict_delivery_rechecks_goal_even_after_accepted_prose(self):
        scene = create_portraits("女生在博物馆，全身", count=1)["options"][0]["scene"]
        for clauses, path in self.CASES:
            with self.subTest(clauses=clauses):
                edited = deepcopy(scene)
                edited["goal"] = "女生在博物馆，全身，" + clauses
                result = compile_scene(edited, delivery=True)
                self.assertFalse(result["ok"], result.get("prompt"))
                self.assertTrue(any(path in str(issue) for issue in result["issues"]),
                                result["issues"])

    def test_independent_roles_axes_and_quoted_text_are_not_conflicts(self):
        for clauses in ("主光来自左侧，补光来自右侧",
                        "腰高机位，镜头略俯拍",
                        "闭眼，头朝向镜头",
                        "左手拿杯子，右手空着",
                        "剪影，不要正面补光",
                        "牌子写着『闭着眼，眼神注视镜头』"):
            with self.subTest(clauses=clauses):
                plan = plan_intent("女生在博物馆，全身，" + clauses,
                                   _include_choices=False)
                self.assertFalse(plan["conflicts"], plan["conflicts"])

    def test_multiple_receivers_preserve_each_canonical_region(self):
        text = "女生在博物馆，全身，正面柔光照亮双眼与脸颊"
        plan = plan_intent(text, _include_choices=False)
        self.assertFalse(plan["conflicts"] or plan["questions"])
        rows = [row for row in plan["semantic_facts"]["facts"]
                if row["axis"] == "light.source" and row["canonical"].get("kind") == "key"]
        self.assertEqual({row["canonical"]["receiver"] for row in rows}, {"eyes","cheeks"})
        self.assertTrue(all(text[slice(*row["span"])] == row["raw"] for row in rows))

    def test_independent_camera_axes_and_more_precise_high_reference_admit(self):
        from ds.shot_semantics import camera_axes
        for phrase, height, direction in (
                ("镜头和腰同高，镜头略俯拍","腰","down"),
                ("相机架在她的腰部高度，镜头略向上倾","腰","up"),
                ("机位高于头顶，镜头略俯拍","高于头顶","down"),
                ("高机位，机位高于头顶，镜头保持水平","高于头顶","level")):
            with self.subTest(phrase=phrase):
                result = create_portraits("女生在博物馆，全身，"+phrase, count=1)
                self.assertEqual(result["delivery_status"],"ready")
                scene=result["options"][0]["scene"]
                actual=camera_axes(scene["fields"]["camera.angle"]["value"])
                self.assertEqual((actual.height,actual.direction),(height,direction))
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        from ds.intent_planner import _parse_text
        implicit="机位与腰部等高保持镜头水平"
        single=_parse_text(implicit,["a"])
        self.assertEqual(camera_axes(single["fields"]["camera.angle"]["value"]).height,"腰")
        ambiguous=_parse_text(implicit,["a","b"])
        self.assertNotIn("camera.angle",ambiguous["fields"])
        self.assertTrue(ambiguous["unresolved"])

    def test_nonfacial_local_light_does_not_assert_a_facial_key(self):
        p=plan_intent("女生在博物馆，全身，剪影，正面柔光照亮墙面与窗帘",
                      _include_choices=False)
        self.assertFalse(p["conflicts"],p["conflicts"])

    def test_empty_hand_assertion_uses_the_same_physical_object_predicate(self):
        for empty in ("右手空着","右手不持物","双手空空","右手没有拿任何东西"):
            with self.subTest(empty=empty):
                p=plan_intent("女生在博物馆，全身，右手拿杯子，"+empty,
                              _include_choices=False)
                self.assertTrue(any(row["path"]=="subjects.a.hand_gesture"
                                    for row in p["conflicts"]),p["conflicts"])
        p=plan_intent("女生在博物馆，全身，右手拿杯子，左手空着",_include_choices=False)
        self.assertFalse(p["conflicts"] or p["questions"])

    def test_direct_source_receiver_groups_preserve_each_operand(self):
        text="女生在博物馆，全身，主光只照亮双眼与脸颊"
        plan=plan_intent(text,_include_choices=False)
        self.assertFalse(plan["conflicts"] or plan["questions"])
        rows=[row for row in plan["semantic_facts"]["facts"] if row["axis"]=="direct.receiver"]
        self.assertEqual({row["canonical"] for row in rows},{"a.eyes","a.cheeks"})
        self.assertEqual({row["relation"]["object_raw"] for row in rows},{"双眼","脸颊"})
        for clause in ("完整剪影，主光照亮双眼与脸颊",
                       "主光只照亮双眼与脸颊，主光直接照亮肩部",
                       "主光照亮双眼与脸颊，主光不直接照亮脸颊"):
            with self.subTest(clause=clause):
                p=plan_intent("女生在博物馆，全身，"+clause,_include_choices=False)
                self.assertTrue(any(row["path"]=="light" for row in p["conflicts"]),
                                p["conflicts"])
        allowed=plan_intent(text+"，主光照亮脸颊，补光照亮肩部",_include_choices=False)
        self.assertFalse(allowed["conflicts"],allowed["conflicts"])

    def test_unresolved_author_retraction_never_projects_prior_eyelids(self):
        # A literal correction is not an affirmative current-frame state.
        # Keep the still-unstructured replacement reviewable rather than
        # guessing that a prior rejected state remains active.
        for closed in ("闭眼","闭着眼"):
            with self.subTest(closed=closed):
                plan=plan_intent("女生在花园，"+closed+"；不，还是睁开眼睛。",
                                 _include_choices=False)
                for candidate in plan["candidates"]:
                    value=candidate["scene"]["fields"].get("subjects.a.eyelids",{}).get("value")
                    self.assertFalse(isinstance(value,dict) and value.get("state")=="closed",value)

    def test_visible_hand_default_is_not_an_explicit_all_hands_exclusion(self):
        from ds.composition_policy import explicit_all_hands_empty
        self.assertFalse(explicit_all_hands_empty("入画的手自然放松，不持道具"))
        self.assertTrue(explicit_all_hands_empty("双手空空"))
        self.assertFalse(explicit_all_hands_empty("左手空着"))
