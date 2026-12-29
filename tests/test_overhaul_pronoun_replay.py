"""A source-owned single-person gaze must survive candidate handoff and replay."""
import copy
import json
import subprocess
import sys
import unittest

from ds.intent_planner import plan_intent


class PronounReplayTests(unittest.TestCase):
    @staticmethod
    def cli(*args, data=None):
        p = subprocess.run([sys.executable, "-m", "ds", *args, "--json"],
                           input=json.dumps(data, ensure_ascii=False) if data else None,
                           text=True, capture_output=True, check=False)
        return p.returncode, json.loads(p.stdout)

    def test_existing_pronoun_gaze_admission_cannot_be_mutated_at_delivery(self):
        for text, raw, changed in (
            ("女生在书店，她实际看向镜头。", "她实际看向镜头", "左侧"),
            ("女生在书店，她确实看向右侧。", "她确实看向右侧", "左侧"),
            ("男生在书店，他看向镜头。", "他看向镜头", "左侧"),
            ("女生在书店，她本人视线朝右。", "她本人视线朝右", "左侧"),
        ):
            with self.subTest(text=text):
                code, created = self.cli("create", text, "--count", "1")
                self.assertEqual(code, 0, created)
                scene = created["options"][0]["scene"]
                code, report = self.cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(code, 0, report)
                edited = copy.deepcopy(scene)
                edited["fields"]["subjects.a.gaze"]["value"] = {"target": changed, "description": "看向左侧"}
                code, failure = self.cli("compile", "-", "--delivery", "--require-coordination", data=edited)
                self.assertEqual(code, 2, (text, failure))
                self.assertIn("GOAL_LITERAL_CONFLICT", json.dumps(failure))
                self.assertIn("subjects.a.gaze", json.dumps(failure))

    def test_bound_target_cannot_hide_a_contradictory_description_or_missing_field(self):
        text = "女生在书店，她实际看向镜头。"
        _, created = self.cli("create", text, "--count", "1")
        original = created["options"][0]["scene"]
        for field in (
            {"status": "unknown"},
            {"status": "specified", "value": {"target": "camera:lens", "description": "她实际看向左侧"}},
            {"status": "specified", "value": {"target": "camera:lens", "description": "不看镜头"}},
        ):
            with self.subTest(field=field):
                edited = copy.deepcopy(original)
                edited["fields"]["subjects.a.gaze"] = field
                code, failure = self.cli("compile", "-", "--delivery", "--require-coordination", data=edited)
                self.assertEqual(code, 2, failure)
        # An explicitly updated author goal is not a mutation of the old intent.
        changed = copy.deepcopy(original)
        changed["goal"] = text.replace("看向镜头", "看向左侧")
        changed["fields"]["subjects.a.gaze"]["value"] = "她实际看向左侧"
        code, accepted = self.cli("compile", "-", "--delivery", "--require-coordination", data=changed)
        self.assertEqual(code, 0, accepted)

    def test_bound_source_projection_has_exact_full_owner_witness(self):
        for text, raw, target in (
            ("女生在书店，她实际看向镜头。", "她实际看向镜头", "camera"),
            ("女生在书店，她本人视线朝右。", "她本人视线朝右", "right"),
            ("女生在便利店门口，墙上招贴写着“不要看镜头”，她实际看向镜头。", "她实际看向镜头", "camera"),
        ):
            with self.subTest(text=text):
                report = plan_intent(text, _include_choices=False)
                facts = [f for f in report["semantic_facts"]["facts"] if f["axis"] == "gaze"]
                self.assertEqual(len(facts), 1, facts)
                fact = facts[0]
                start = text.index(raw)
                self.assertEqual((fact["owner"], fact["raw"], fact["span"], fact["canonical"]),
                                 ("a", raw, [start, start + len(raw)], target))

    def test_same_source_owner_proof_keeps_hand_object_and_exact_witness(self):
        for text, raw, other in (
            ("女生在旧书店，书架上的红伞只是背景，她右手持黑色雨伞，左手托书。",
             "她右手持黑色雨伞", "右手持红伞；左手托书"),
            ("男生在书店，他自己右手握书。", "他自己右手握书", "右手握手机"),
        ):
            with self.subTest(text=text):
                report = plan_intent(text, _include_choices=False)
                facts = [f for f in report["semantic_facts"]["facts"]
                         if f["axis"] == "hand_gesture" and f["raw"] == raw]
                self.assertEqual(len(facts), 1, facts)
                start = text.index(raw)
                self.assertEqual((facts[0]["owner"], facts[0]["span"], facts[0]["canonical"]["hand"]),
                                 ("a", [start, start + len(raw)], "right"))
                code, created = self.cli("create", text, "--count", "1")
                self.assertEqual(code, 0, created)
                scene = created["options"][0]["scene"]
                code, accepted = self.cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(code, 0, accepted)
                scene["fields"]["subjects.a.hand_gesture"]["value"] = other
                code, rejected = self.cli("compile", "-", "--delivery", "--require-coordination", data=scene)
                self.assertEqual(code, 2, rejected)
                self.assertIn("GOAL_LITERAL_CONFLICT", json.dumps(rejected))
                self.assertIn("subjects.a.hand_gesture", json.dumps(rejected))

    def test_unproved_referent_never_becomes_strict_source_claim(self):
        from ds.goal_claims import goal_claims
        for text in (
            "女生在书店，他实际看向镜头。",
            "女生在书店，海报上的女孩微笑，她实际看向镜头。",
            "女生在书店，朋友站在旁边，她实际看向镜头。",
            "女生在书店，她的朋友看向镜头。",
            "女生在书店，她实际看向镜头吗？",
            "女生在书店，牌子写着‘她实际看向镜头’。",
        ):
            with self.subTest(text=text):
                report = plan_intent(text, _include_choices=False)
                self.assertFalse(any(f["axis"] == "gaze" and f["raw"].startswith(("她", "他"))
                                     for f in report["semantic_facts"]["facts"]))
                scene = {"goal": text, "profile": "portrait", "fields": {
                    "subjects.a.appearance": {"status": "specified", "value": "一位女生"},
                    "subjects.a.gaze": {"status": "specified", "value": "看向左侧"},
                }}
                self.assertFalse(any(c.path == "subjects.a.gaze" for c in goal_claims(scene)))
