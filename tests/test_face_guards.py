"""Same-authored-frame, same-actor facial conflicts; never inspect pixels."""
from copy import deepcopy
import importlib.util
import json
import subprocess
import sys
import unittest

from test_compiler import add_subject, field, make_scene

if importlib.util.find_spec("ds.face_guards"):
    from ds.face_guards import validate_face_guards
else:
    validate_face_guards = None

EYES = "FACE_GAZE_EYELIDS_CONFLICT"
MOUTH = "FACE_MOUTH_EXPRESSION_CONFLICT"


def portrait(two=False):
    data = make_scene("portrait")
    add_subject(data, "a")
    if two:
        add_subject(data, "b")
        data["fields"]["interaction"] = field("两人在桌边交流")
    return data


def production(**actors):
    return {"blocking": {"objects": {"cup": {"kind":"prop", "label":"陶杯"}}, "actors": actors}}


class FaceGuards(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(validate_face_guards, "face guard missing")

    def check(self, scene):
        return validate_face_guards(scene["fields"], scene.get("production"))

    def test_closed_eyelids_and_local_gaze_target_are_incompatible(self):
        scene = portrait()
        scene["fields"]["subjects.a.eyelids"] = field({"state":"closed","description":"双眼闭合"})
        scene["fields"]["subjects.a.gaze"] = field({"target":"camera:lens"})
        before = deepcopy(scene)
        issues = self.check(scene)
        self.assertEqual([(row["code"], row["severity"]) for row in issues], [(EYES,"error")])
        self.assertEqual(scene, before)
        self.assertIn("subjects.a.gaze.target",issues[0]["related_paths"])

    def test_existing_blocking_and_local_gaze_fact_exchange_both_directions(self):
        for eyelid_path in ("production", "field"):
            with self.subTest(eyelid_path=eyelid_path):
                scene = portrait()
                if eyelid_path == "production":
                    scene["production"]=production(a={"gaze":{"lids":"closed"}})
                    scene["fields"]["subjects.a.gaze"]=field("直视镜头。")
                else:
                    scene["production"]=production(a={"gaze":{"target":"object:cup"}})
                    scene["fields"]["subjects.a.expression"]=field("闭眼微笑")
                issue = self.check(scene)[0]
                self.assertEqual(issue["code"],EYES)
                paths={issue["path"], *issue["related_paths"]}
                self.assertTrue(any(p.startswith("production.blocking.actors.a.gaze") for p in paths))
                self.assertTrue(any(p.startswith("subjects.a.") for p in paths))

    def test_target_and_eyelids_within_production_gaze_are_checked(self):
        scene=portrait()
        scene["production"]=production(a={"gaze":{"lids":"closed","target":"offscreen:left"}})
        self.assertEqual([i["code"] for i in self.check(scene)],[EYES])

    def test_target_by_identity_and_exact_declared_object_label(self):
        scene=portrait(two=True)
        scene["production"]=production()
        scene["fields"]["subjects.a.eyelids"] = field("closed")
        for target in ("b","subject:b","object:cup","陶杯"):
            with self.subTest(target=target):
                scene["fields"]["interaction"]=field({"description":"两人正在交流","gaze_targets":{"a":target}})
                self.assertEqual([i["code"] for i in self.check(scene)],[EYES])
        scene["fields"]["interaction"]["value"]["gaze_targets"]={"b":"camera:lens"}
        self.assertEqual(self.check(scene),[])

    def test_no_conflict_from_blink_guess_direction_or_separated_free_text(self):
        cases = (
            ({"state":"blinking"}, {"target":"camera:lens"}),
            ({"state":"half_open"}, {"target":"camera:lens"}),
            ("单眼轻闭", "直视镜头"),
            ("偏好闭眼", "直视镜头"),
            ("闭眼微笑", "头朝向镜头"),
            ("闭眼微笑", "先闭眼，再直视镜头"),
            ("闭眼微笑", "如果需要可以看向镜头"),
            ("闭眼微笑", "牌子写着「直视镜头」"),
            ("闭眼微笑", {"target":"脑海中的画面"}),
            ("闭眼微笑", {"target":"object:unknown"}),
            ("闭眼后睁眼", "直视镜头"),
            ("闭眼？", "直视镜头"),
        )
        for eyelids,gaze in cases:
            with self.subTest(eyelids=eyelids,gaze=gaze):
                scene=portrait()
                scene["fields"]["subjects.a.eyelids"]=field(eyelids)
                scene["fields"]["subjects.a.gaze"]=field(gaze)
                self.assertEqual(self.check(scene),[])
        scene=portrait()
        scene["production"]=production(a={"gaze":{"lids":"closed","head_direction":"forward","eye_direction":"left"}})
        self.assertEqual(self.check(scene),[])

    def test_closed_lips_conflict_with_exact_or_typed_exposed_teeth(self):
        for other in ("露齿大笑", {"teeth_visible":True}):
            with self.subTest(other=other):
                scene=portrait()
                scene["fields"]["subjects.a.mouth_expression"]=field({"state":"closed"})
                scene["fields"]["subjects.a.expression"]=field(other)
                self.assertEqual([i["code"] for i in self.check(scene)],[MOUTH])
        scene=portrait()
        scene["fields"]["subjects.a.mouth_expression"]=field({"state":"closed","teeth_visible":True})
        self.assertEqual([i["code"] for i in self.check(scene)],[MOUTH])

    def test_blocking_mouth_and_local_smile_participate_without_guessing_general_smile(self):
        scene=portrait(two=True)
        scene["production"]=production(a={"gaze":{"mouth":"closed"}})
        for generic in ("微笑", "闭唇微笑","先闭唇，随后露齿大笑", {"smile_intensity":"subtle"}):
            scene["fields"]["subjects.a.mouth_expression"]=field(generic)
            scene["fields"]["subjects.b.mouth_expression"]=field("露齿大笑")
            self.assertEqual(self.check(scene),[])
        scene["fields"]["subjects.a.mouth_expression"]=field("露齿大笑")
        self.assertEqual([i["code"] for i in self.check(scene)],[MOUTH])

    def test_unknown_and_explicit_na_do_not_become_facts(self):
        for state in ("unknown","not_applicable"):
            scene=portrait()
            scene["fields"]["subjects.a.eyelids"]=field({"state":"closed"},state)
            scene["fields"]["subjects.a.gaze"]=field("直视镜头")
            self.assertEqual(self.check(scene),[])

    def test_character_alias_matches_main_production_actor(self):
        scene=portrait()
        scene["fields"]={path.replace("subjects.a.","character."):val for path,val in scene["fields"].items()}
        scene["fields"]["character.eyelids"]=field("闭眼")
        scene["production"]=production(main={"gaze":{"target":"camera:lens"}})
        self.assertEqual([i["code"] for i in self.check(scene)],[EYES])

    def test_composite_and_canonical_mouth_report_one_conflict(self):
        scene=portrait()
        scene["fields"]["subjects.a.expression"]=field("闭唇浅笑")
        scene["fields"]["subjects.a.mouth_expression"]=field("大笑露齿。")
        self.assertEqual([i["code"] for i in self.check(scene)],[MOUTH])

    def test_real_compile_hard_conflict_and_blink_are_distinguished(self):
        scene=portrait()
        scene["fields"]["subjects.a.gaze"]=field({"target":"camera:lens"})
        for lids,expected in (("closed",2),("blinking",0)):
            scene["fields"]["subjects.a.eyelids"]=field({"state":lids})
            result=subprocess.run([sys.executable,"-m","ds","compile","-","--json"],
                                  input=json.dumps(scene),text=True,capture_output=True)
            payload=json.loads(result.stdout)
            self.assertEqual(result.returncode,expected,payload)
            if expected:
                self.assertIsNone(payload["prompt"])
                self.assertIn(EYES,[row["code"] for row in payload["issues"]])
            else:
                self.assertIsNotNone(payload["prompt"])

    def test_general_gaze_expression_is_neither_target_nor_an_eye_closure_claim(self):
        scene=portrait()
        scene["fields"]["subjects.a.eyelids"]=field({"state":"closed"})
        scene["fields"]["subjects.a.gaze_expression"]=field("眼神温和")
        self.assertEqual(self.check(scene),[])
        scene["fields"]["subjects.a.gaze_expression"]=field({"target":"camera:lens"})
        self.assertEqual(self.check(scene),[])

    def test_literal_object_labels_are_not_parsed_substrings_or_assumed_unique(self):
        scene=portrait()
        scene["production"]=production()
        scene["fields"]["subjects.a.eyelids"]=field({"state":"closed"})
        scene["fields"]["subjects.a.gaze"]=field({"target":"陶杯旁边想象的光点"})
        self.assertEqual(self.check(scene),[])
        scene["fields"]["subjects.a.gaze"]["value"]["target"]="陶杯"
        scene["production"]["blocking"]["objects"]["second"]={"kind":"prop","label":"陶杯"}
        self.assertEqual(self.check(scene),[])

    def test_cli_mouth_a_b_keeps_legal_closed_lip_smile_and_blocks_exposed_teeth(self):
        scene=portrait()
        scene["fields"]["subjects.a.mouth_expression"]=field("自然微笑")
        scene["fields"]["subjects.a.eyelids"]=field({"state":"closed"})
        for shown, expected in ((False,0),(True,2)):
            scene["fields"]["subjects.a.mouth_expression"]=field({"state":"closed","teeth_visible":shown})
            run=subprocess.run([sys.executable,"-m","ds","compile","-","--prompt-style","compact","--json"],
                               input=json.dumps(scene),text=True,capture_output=True)
            out=json.loads(run.stdout)
            self.assertEqual(run.returncode,expected,out["issues"])
            self.assertEqual(out["prompt"] is None, bool(expected))
            if shown:
                self.assertIn("FACE_INVALID_VALUE",[row["code"] for row in out["issues"]])

    def test_explicit_typed_closed_and_open_eyelids_conflict_but_blink_is_allowed(self):
        scene=portrait()
        scene["fields"]["subjects.a.eyelids"]=field({"state":"closed"})
        for alternate in ("open","half_open"):
            with self.subTest(alternate=alternate):
                scene["production"]=production(a={"gaze":{"lids":alternate}})
                self.assertEqual([i["code"] for i in self.check(scene)],["FACE_EYELIDS_STATE_CONFLICT"])
        scene["production"]=production(a={"gaze":{"lids":"blinking"}})
        self.assertEqual(self.check(scene),[])
        scene["fields"]["subjects.a.eyelids"]=field("闭眼微笑")
        scene["production"]=production(a={"gaze":{"lids":"open"}})
        self.assertEqual([i["code"] for i in self.check(scene)], ["FACE_EYELIDS_STATE_CONFLICT"])  # Exact prose and typed states share the same frame.

    def test_explicit_typed_closed_or_pressed_mouth_and_parted_conflict(self):
        scene=portrait(two=True)
        scene["production"]=production(a={"gaze":{"mouth":"parted"}},b={"gaze":{"mouth":"closed"}})
        for closed in ("closed","pressed"):
            with self.subTest(closed=closed):
                scene["fields"]["subjects.a.mouth_expression"]=field({"state":closed})
                self.assertEqual([i["code"] for i in self.check(scene)],["FACE_MOUTH_STATE_CONFLICT"])
        scene["production"]=production(a={"gaze":{"mouth":"smile"}},b={"gaze":{"mouth":"parted"}})
        self.assertEqual(self.check(scene),[])
        scene["fields"]["subjects.a.mouth_expression"]=field("抿嘴微笑")
        scene["production"]=production(a={"gaze":{"mouth":"parted"}})
        self.assertEqual(self.check(scene),[])
