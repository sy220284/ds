"""Broad appearance writes obey the same explicit cast policy as detail axes."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from ds.cli import main
from test_compiler import add_subject, field, make_scene

_APPEARANCE = "subjects.a.appearance"
_HAIR = "subjects.a.hair"
_FACE_RULE = "atl-24-3319bf85b68e"
_HAIR_RULE = "atl-24-0e8a971be573"


def scene(*fixed, approved=None):
    value = make_scene("portrait")
    add_subject(value, "a")
    cast = {"id": "hero-a", "revision": 1, "face": "椭圆脸", "hair": "深棕长卷发",
            "body": "平肩", "marks": "左颊浅痣", "fixed": list(fixed)}
    if approved is not None:
        cast["approved_changes"] = approved
    value["production"] = {"cast": {"a": cast}}
    return value


class CastEditScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def document(self, name, value):
        path = Path(self.tmp.name) / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(args)
        return code, json.loads(out.getvalue())

    def edit_cli(self, command, base, path, value, *extras):
        source = self.document("base", base)
        if command == "revise":
            changes = self.document("changes", {path: value})
            return self.cli(command, source, "--changes", changes, *extras)
        if command == "merge":
            overlay = self.document("overlay", {"fields": {path: field(value)}})
            return self.cli(command, source, overlay, *extras)
        raise AssertionError(command)

    def assert_locked(self, result, path, feature, *, actor="a"):
        code, output = result
        self.assertEqual(code, 2, output)
        self.assertEqual(output["error"]["code"], "locked_field")
        self.assertEqual(output["error"]["path"], path)
        error = output["error"]
        self.assertEqual(error.get("related_path", error.get("details", {}).get("related_path")),
                         f"production.cast.{actor}.{feature}")

    def test_revise_and_merge_reject_changed_broad_values_but_keep_equal_values(self):
        for command in ("revise", "merge"):
            for path, feature in ((_APPEARANCE, "face"), (_APPEARANCE, "body"),
                                  (_APPEARANCE, "marks"), (_HAIR, "hair")):
                with self.subTest(command=command, feature=feature):
                    base = scene(feature)
                    before = deepcopy(base)
                    self.assert_locked(self.edit_cli(command, base, path, "重新设计"), path, feature)
                    original_value = base["fields"][path]["value"]
                    code, same = self.edit_cli(command, base, path, original_value)
                    self.assertEqual(code, 0, same)
                    self.assertEqual(same["fields"][path]["value"], original_value)
                    self.assertEqual(same["production"], before["production"])
                    self.assertEqual(base, before)

    def test_direct_unlock_cannot_override_cast_but_normal_exact_unlock_still_works(self):
        base = scene("hair")
        base["fields"][_HAIR]["locked"] = True
        self.assert_locked(self.edit_cli("revise", base, _HAIR, "新发型", "--unlock", _HAIR),
                           _HAIR, "hair")
        del base["production"]
        code, updated = self.edit_cli("revise", base, _HAIR, "新发型", "--unlock", _HAIR)
        self.assertEqual(code, 0, updated)
        self.assertEqual(updated["fields"][_HAIR], field("新发型", locked=True))

    def test_whitelist_approved_hair_and_transient_scene_states_stay_editable(self):
        base = scene("face", approved=["hair"])
        base["fields"]["subjects.a.physiology"] = field("内眼角微湿")
        for command in ("revise", "merge"):
            for path, value in ((_HAIR, "黑色短发"), ("subjects.a.expression", "平静微笑"),
                                ("subjects.a.physiology", "鼻翼轻张")):
                with self.subTest(command=command, path=path):
                    code, updated = self.edit_cli(command, base, path, value)
                    self.assertEqual(code, 0, updated)
                    self.assertEqual(updated["fields"][path]["value"], value)
        # The declared approval list alone limits unlisted identity details;
        # it is not necessary to redundantly list the face under fixed.
        self.assert_locked(self.edit_cli("revise", scene(approved=["hair"]), _APPEARANCE, "新面部"),
                           _APPEARANCE, "face")

    def test_variants_and_method_apply_protect_broad_cast_fields(self):
        for target, dimension, rule in ((_APPEARANCE, "face", _FACE_RULE), (_HAIR, "hair", _HAIR_RULE)):
            with self.subTest(target=target):
                base = scene(dimension)
                base["fields"][target]["status"] = "variable"
                source = self.document("base", base)
                options = self.document("variants", {target: ["新外观"]})
                selections = self.document("selections", {"selections": [{"id": rule, "subject": "a"}]})
                for label, args in (
                    ("variants", ("variants", source, "--options", options, "--count", "1")),
                    ("method apply", ("method", "apply", source, rule, "--subject", "a")),
                    ("method compose", ("method", "compose", source, "--selections", selections)),
                ):
                    with self.subTest(command=label):
                        self.assert_locked(self.cli(*args), target, dimension)

    def test_existing_asset_policy_keeps_protected_face_but_allows_approved_hair(self):
        source = self.document("base", scene("face", approved=["hair"]))
        code, output = self.cli("assets", "apply", source, "face-broad-jaw", "--subject", "a")
        self.assertEqual(code, 2, output)
        self.assertEqual(output["error"]["code"], "asset_locked_field")
        self.assertEqual(output["error"]["details"]["owner"], "production.cast.a.face")
        code, after = self.cli("assets", "apply", source, "hair-detail-temple-fine-strands", "--subject", "a")
        self.assertEqual(code, 0, after)
        self.assertNotEqual(after["fields"][_HAIR]["value"], scene()["fields"][_HAIR]["value"])

    def test_series_allow_cannot_open_a_protected_appearance(self):
        source = self.document("base", scene("face"))
        beats = self.document("beats", {
            "beats": [{"id": "one", "purpose": "合成回归样例", "changes": {}}],
            "variation": {"allow": [_APPEARANCE], "must_lock": []},
        })
        code, output = self.cli("series-plan", source, "--beats", beats)
        self.assertEqual(code, 2, output)
        self.assertEqual(output["error"]["code"], "variation_lock_conflict")
        self.assertEqual(output["error"]["path"], _APPEARANCE)

    def test_independent_round_drops_previous_cast_lock(self):
        base = scene("face", "hair", approved=["marks"])
        before = deepcopy(base)
        changes = self.document("changes", {_HAIR: "齐肩短发"})
        code, after = self.cli("round", self.document("base", base),
                               "--goal", "新一轮室内人像", "--changes", changes)
        self.assertEqual(code, 0, after)
        self.assertEqual(after["fields"][_HAIR]["value"], "齐肩短发")
        self.assertNotIn("fixed", after["production"]["cast"]["a"])
        self.assertNotIn("approved_changes", after["production"]["cast"]["a"])
        self.assertEqual(before, base)

    def test_legacy_character_uses_main_cast_and_other_subjects_are_not_locked(self):
        base = scene("face")
        base["fields"] = {path.replace("subjects.a.", "character."): value
                          for path, value in base["fields"].items()}
        base["production"]["cast"]["main"] = base["production"]["cast"].pop("a")
        self.assert_locked(self.edit_cli("revise", base, "character.appearance", "新外观"),
                           "character.appearance", "face", actor="main")
        multiple = scene("face")
        add_subject(multiple, "b")
        multiple["fields"]["interaction"] = field("两人同桌")
        code, after = self.edit_cli("revise", multiple, "subjects.b.appearance", "另一张脸")
        self.assertEqual(code, 0, after)
        self.assertEqual(after["fields"]["subjects.b.appearance"]["value"], "另一张脸")
