"""Independent-round hair change handling, exercised through actual CLI output."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.rounds import start_round
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
OLD = "深红棕色长发"
NEW = "银灰色短发"


def base(*, alias=False, cast_hair=OLD):
    scene = json.loads((ROOT / "examples" / ("00-portrait-single.json" if alias else "01-portrait.json")).read_text())
    actor = "main" if alias else "a"
    if alias:
        scene["fields"] = {path.replace("subjects.a.", "character.", 1): entry
                           for path, entry in scene["fields"].items()}
    hair = "character.hair" if alias else "subjects.a.hair"
    scene["fields"][hair] = {"status": "specified", "value": OLD, "locked": True}
    scene["refs"] = [{"id": "face-ref", "role": "identity", "subject": actor}]
    scene["production"] = {
        "cast": {actor: {"id": "person-one", "revision": 2, "label": "甲",
                        "hair": cast_hair, "face": {"jaw": "圆柔下颌"},
                        "body": "中等体型", "marks": "眼旁浅痣",
                        "fixed": ["hair", "face"]}},
        "reference_bindings": [{"ref_id": "face-ref", "subject": actor, "parts": ["face"]}],
    }
    if not alias:
        scene["production"]["cast"]["b"] = {"id": "person-two", "revision": 1, "hair": "黑发齐肩"}
    return scene, actor, hair


def compile_(scene):
    return run("compile", "-", "--delivery", "--prompt-style", "compact", "--json",
               data=json.dumps(scene, ensure_ascii=False))


class RoundHairCast(unittest.TestCase):
    def test_named_and_alias_hair_rewrite_produces_only_new_cue(self):
        for alias in (False, True):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as temp:
                scene, actor, hair = base(alias=alias)
                changes = Path(temp) / "changes.json"
                changes.write_text(json.dumps({hair: NEW}), encoding="utf-8")
                code, result = run("round", "-", "--goal", "独立的一次人像构图", "--changes", str(changes),
                                   "--lock", hair, "--json", data=json.dumps(scene, ensure_ascii=False))
                self.assertEqual(code, 0, result)
                code, rendered = compile_(result)
                self.assertEqual(code, 0, rendered)
                self.assertIn(NEW, rendered["prompt"])
                self.assertNotIn(OLD, rendered["prompt"])
                self.assertIn("圆柔下颌", rendered["prompt"])
                self.assertEqual(result["refs"], scene["refs"])
                self.assertEqual(result["production"]["reference_bindings"],
                                 scene["production"]["reference_bindings"])
                record = result["production"]["cast"][actor]
                self.assertEqual(record, {"id": "person-one", "revision": 2, "label": "甲",
                                          "face": {"jaw": "圆柔下颌"}, "body": "中等体型", "marks": "眼旁浅痣"})
                if not alias:
                    self.assertEqual(result["production"]["cast"]["b"], scene["production"]["cast"]["b"])
                self.assertEqual(result["fields"][hair], {"status": "specified", "value": NEW, "locked": True})

    def test_keep_already_matching_cast_hair_and_no_mutation(self):
        scene, actor, hair = base(cast_hair={"color": "银灰色", "length": "短发"})
        before = deepcopy(scene)
        result = start_round(scene, "选择一致的新发型", changes={hair: {"length": "短发", "color": "银灰色"}})
        self.assertEqual(result["production"]["cast"][actor]["hair"], before["production"]["cast"][actor]["hair"])
        self.assertEqual(scene, before)

    def test_no_change_other_axis_and_same_authored_value_keep_cast_hair(self):
        scene, actor, hair = base(cast_hair="深红棕色长发，显微卷度")
        for change in (None, {"subjects.a.expression": "放松的嘴角"}, {hair: OLD}):
            with self.subTest(change=change):
                result = start_round(scene, "保留身份的独立构图", changes=change)
                self.assertEqual(result["production"]["cast"][actor]["hair"], scene["production"]["cast"][actor]["hair"])
                self.assertNotIn("fixed", result["production"]["cast"][actor])
