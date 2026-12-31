"""Person presets remain editable, local to each role, and visible in the CLI contract."""
from copy import deepcopy
import io
from contextlib import redirect_stderr
import unittest
from unittest.mock import patch

from ds import cli
from ds.compiler import compile_scene, scene_schema
from ds.draft import build_draft
from ds.intent_planner import plan_intent
from ds.workflow import revise_scene


def given(value):
    return {"status": "specified", "value": value}


def portrait(**kwargs):
    return build_draft({"profile": "portrait", "goal": "棚拍", **kwargs})["scene"]


class PersonPresets(unittest.TestCase):
    def test_contract_and_editable_per_role(self):
        preset = scene_schema()["person_defaults"]
        self.assertEqual((preset["age"], preset["gender"], preset["hair"]), (None, None, None))
        s = portrait(subjects=["a", "b"], fields={"subjects.a.appearance": given("45岁男性"),
                                                   "subjects.b.hair": given("短发")})
        f = s["fields"]
        self.assertNotIn("subjects.a.hair", f)
        self.assertEqual(f["subjects.a.appearance"], given("45岁男性"))
        self.assertEqual(f["subjects.b.appearance"]["value"], "人物")
        self.assertEqual(f["subjects.b.hair"], given("短发"))
        s["fields"]["subjects.a.hair"]={"status":"unknown","value":None}
        edited = revise_scene(s, {"subjects.a.hair": "马尾"})
        self.assertEqual(edited["fields"]["subjects.a.hair"], given("马尾"))

    def test_direct_compile_alias_is_pure_and_idempotent(self):
        s = {"schema_version": 1, "goal": "室内", "profile": "portrait",
             "fields": {"character.pose": given("站立")}}
        before = deepcopy(s)
        result = compile_scene(s, strict=False)
        self.assertEqual(s, before)
        self.assertNotIn("20岁女性", result["prompt"])
        self.assertNotIn("披肩散发", result["prompt"])
        self.assertEqual(compile_scene(result["scene"], strict=False)["prompt"], result["prompt"])

    def test_explicit_pending_reference_or_na(self):
        for s in (portrait(prepare=["subjects.a.appearance", "subjects.a.hair"]),
                  portrait(refs=[{"id": "person", "subject": "a", "role": "identity"}])):
            for key in ("appearance", "hair"):
                self.assertEqual(s["fields"]["subjects.a." + key]["status"], "unknown")
        s = portrait(fields={"subjects.a.hair": {"status": "not_applicable", "value": None}})
        self.assertNotIn("披肩散发", compile_scene(s, strict=False)["prompt"])

    def test_later_style_supersedes_only_fallback(self):
        s = portrait()
        s["fields"]["subjects.a.hair_style"] = given("齐耳短发")
        prompt = compile_scene(s, strict=False)["prompt"]
        self.assertIn("齐耳短发", prompt)
        self.assertNotIn("披肩散发", prompt)
        self.assertNotIn("subjects.a.hair",s["fields"])

    def test_natural_identity_and_age(self):
        for text, cues in [("35岁短发男子", ("35岁", "男子", "短发")), ("男士，40岁", ("男士", "40岁")),
                           ("女生回眸", ("女生",)), ("人物，不要短发", ("人物",))]:
            with self.subTest(text=text):
                f = plan_intent(text)["candidates"][0]["scene"]["fields"]
                values = f["subjects.a.appearance"]["value"] + (f.get("subjects.a.hair",{}).get("value") or "")
                for cue in cues:
                    self.assertIn(cue, values)
        f = plan_intent({"profile": "portrait", "goal": "棚拍"})["candidates"][0]["scene"]["fields"]
        self.assertEqual(f["subjects.a.appearance"]["value"], "人物")

    def test_group_and_nonadjacent_age(self):
        people = plan_intent("两位男性")["candidates"][0]["scene"]["fields"]
        for owner in ("a", "b"):
            self.assertIn("男性",people[f"subjects.{owner}.appearance"]["value"])
            self.assertNotIn("20岁",people[f"subjects.{owner}.appearance"]["value"])
        person = plan_intent("一位35岁留着短发的男子")["candidates"][0]["scene"]["fields"]
        self.assertIn("35岁", person["subjects.a.appearance"]["value"])
        self.assertNotIn("20岁", person["subjects.a.appearance"]["value"])

    def test_cli_rejects_other_minor_versions(self):
        for minor in (13, 15):
            with patch.object(cli.sys, "version_info", (3, minor, 0)), redirect_stderr(io.StringIO()) as error:
                self.assertEqual(cli.main(["--version"]), 2)
                self.assertIn("3.14", error.getvalue())
