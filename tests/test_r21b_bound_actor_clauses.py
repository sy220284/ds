"""Source-owned pronoun/predicate routing without guessing entity or phase."""
import unittest
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene


def parse(text):
    plan=plan_intent(text,_include_choices=False)
    literal=next((c for c in plan["candidates"] if c["id"]=="literal"),None)
    return plan,literal["scene"]["fields"] if literal else {}


def exact_receipt(plan, raw, path):
    original=plan["fact_receipt"]["text"]
    start=original.index(raw)
    end=start+len(raw)
    return all(any(s["span"][0]<=i<s["span"][1] and s["state"]=="structured"
                   and path in s["paths"] for s in plan["fact_receipt"]["spans"])
               for i in range(start,end))


class BoundActorClauses(unittest.TestCase):
    def test_unique_actor_pronoun_holds_two_distinct_objects(self):
        # Development D04: background red umbrella must not become the held one.
        text="女生在旧书店，书架上的红伞只是背景，她右手持黑色雨伞，左手托书。"
        plan,fields=parse(text)
        self.assertEqual(plan["questions"],[])
        held=fields["subjects.a.hand_gesture"]["value"]
        self.assertIn("她右手持黑色雨伞",held)
        self.assertIn("左手托书",held)
        self.assertNotIn("红伞",held)
        self.assertTrue(exact_receipt(plan,"她右手持黑色雨伞","subjects.a.hand_gesture"))
        result=create_portraits(text)
        self.assertEqual(result["delivery_status"],"ready")
        self.assertTrue(compile_scene(result["options"][0]["scene"],delivery=True)["ok"])

    def test_gaze_nominal_boundary_keeps_literal_but_not_camera_directness(self):
        for raw in ("目光看向画外的人","眼神落在远处的入口","目光越过镜头看向远处海面",
                    "目光落在镜头右边","目光看向远处的行人"):
            with self.subTest(raw=raw):
                text="一位女生在站台，"+raw+"，不看镜头"
                plan,fields=parse(text)
                # Established simple nominal phrases use a normalized action
                # value; the exact nominal form is still proved by receipt.
                expected = raw[2:] if raw.startswith(("目光看向","视线看向")) else raw
                self.assertIn(expected,str(fields["subjects.a.gaze"]["value"]))
                self.assertNotEqual(fields["subjects.a.gaze"]["value"],{"target":"camera:lens"})
                self.assertTrue(exact_receipt(plan,raw,"subjects.a.gaze"))
                self.assertFalse(plan["conflicts"],plan["conflicts"])

    def test_pronoun_exact_gaze_negative_conflict_preserved(self):
        text="女生在海边，她实际看向镜头，不看镜头"
        plan,_=parse(text)
        self.assertTrue(plan["conflicts"],plan)
        self.assertTrue(any(row["path"]=="subjects.a.gaze" for row in plan["conflicts"]))

    def test_actor_receiver_lighting_is_not_other_actor_or_clothing(self):
        text="女生在卧室窗边，走廊灯的暖光照在背景墙；她身上的主光却是窗外冷光。"
        plan,fields=parse(text)
        self.assertEqual(plan["questions"],[])
        light=fields["light"]["value"]
        self.assertIn("走廊灯的暖光照在背景墙",light)
        self.assertIn("她身上的主光却是窗外冷光",light)
        self.assertTrue(exact_receipt(plan,"她身上的主光却是窗外冷光","light"))
        self.assertNotIn("subjects.a.clothing",fields)

    def test_named_hand_wave_with_explicit_real_actor_and_offscreen_target(self):
        text="女生在公园和镜头外的朋友说话，朋友不进入画面，她本人右手轻轻挥手。"
        plan,fields=parse(text)
        self.assertIn("和镜头外的朋友说话",fields["subjects.a.action"]["value"])
        self.assertIn("她本人右手轻轻挥手",fields["subjects.a.hand_gesture"]["value"])
        self.assertTrue(exact_receipt(plan,"她本人右手轻轻挥手","subjects.a.hand_gesture"))
        self.assertTrue(exact_receipt(plan,"和镜头外的朋友说话","subjects.a.action"))
        self.assertEqual(plan["constraints"]["subject_count"],1)
        # The unresolved off-screen exclusion may not be silently discarded.
        self.assertTrue("朋友不进入画面" in str(plan["questions"]) or
                        "朋友不进入画面" in str(fields.get("negative",{})))

    def test_adjustment_pose_does_not_drop_action_phase_or_infer_hand_side(self):
        text="在江边码头，一位女性正把风衣领口理好，动作快要结束，手没有完全放下，神情很轻松。"
        plan,fields=parse(text)
        self.assertIn("正把风衣领口理好",fields["subjects.a.hand_gesture"]["value"])
        self.assertTrue(exact_receipt(plan,"正把风衣领口理好","subjects.a.hand_gesture"))
        self.assertNotIn("右手",fields["subjects.a.hand_gesture"]["value"])
        self.assertNotIn("左手",fields["subjects.a.hand_gesture"]["value"])
        for raw in ("动作快要结束","手没有完全放下"):
            # A phase stays pending unless represented by a typed relation.
            self.assertIn(raw,str(plan["questions"]))

    def test_no_unique_pronoun_scope_or_quoted_predicate_is_not_bound(self):
        for text in (
                "一位女生在车站，海报上的女孩微笑，她右手握书",
                "女生在车站，另一位女生在旁边，她看向镜头",
                "男士在车站，她右手握书",
                "女生在车站，朋友站在旁边，她看向镜头",
                "女生在车站，她的朋友看向镜头",
                "女生在车站，她如果下雨就右手握书",
                "女生在车站，她右手握书还是拿伞",
        ):
            with self.subTest(text=text):
                plan,fields=parse(text)
                # Count/embedding logic stays conservative; a new actor
                # binder must not make these ambiguous predicates concrete.
                self.assertTrue(plan["questions"] or plan["conflicts"])
                self.assertFalse(any("握书" in str(fields.get(k)) or "camera:lens" in str(fields.get(k))
                                     for k in ("subjects.a.hand_gesture","subjects.a.gaze")),
                                 (fields,plan["questions"]))

    def test_explicit_visible_text_is_not_a_pronoun_action(self):
        text="女生在车站，牌子写着‘她右手握书’"
        plan,fields=parse(text)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        self.assertIn("牌子写着‘她右手握书’",str(fields["scene"]["value"]))
        self.assertTrue(exact_receipt(plan,"牌子写着‘她右手握书’","scene"))
        self.assertNotIn("握书",str(fields.get("subjects.a.hand_gesture")))

    def test_second_predicate_and_temporal_relation_never_swallowed(self):
        for tail in ("目光看向窗外然后转身", "她同时挥手并闭眼", "她右手握书随后放下", "她右手握书并低头"):
            with self.subTest(tail=tail):
                text="女生在旧书店，"+tail
                plan,fields=parse(text)
                self.assertTrue(plan["questions"],plan)
                # A complete relation may become a fact later; not here.
                for axis in ("gaze","action","hand_gesture"):
                    self.assertNotEqual(fields.get("subjects.a."+axis,{}).get("value"),tail)
