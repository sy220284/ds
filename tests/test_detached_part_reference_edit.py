"""Integration checks for exact physical part IDs across authored stage origins."""
import json
from pathlib import Path
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
CODE = "REFERENCE_EDIT_REQUIRED_ENTITY_CONFLICT"
ORIGINS = ("actor", "frame", "subjects.a.action", "subjects.a.pose", "character.action", "character.pose")


def scene_for(origin, target="object:lid", policy="remove", *, with_part=True):
    scene = json.loads((ROOT / "examples/00-portrait-single.json").read_text(encoding="utf-8"))
    scene["refs"] = [{"id": "base", "role": "edit_base"}]
    blocking = {
        "objects": {"jar": {"kind": "prop", "label": "陶罐"},
                    "lid": {"kind": "prop", "label": "哑银色的盖"},
                    "lid-other": {"kind": "prop", "label": "哑银色的盖"}},
        "actors": {},
    }
    scene["production"] = {
        "blocking": blocking,
        "reference_edits": [{"ref_id": "base", "target": target, "policy": policy, "evidence": "observed"}],
    }
    stage = {"action": "jar_open", "phase": "separated", "target": "object:jar"}
    if with_part:
        stage["part"] = "object:lid"
    if origin == "actor":
        blocking["actors"]["a"] = {"action_stage": stage}
    elif origin == "frame":
        blocking["frame_action"] = {"subject": "a", **stage}
    else:
        if origin.startswith("character."):
            scene["fields"] = {path.replace("subjects.a.", "character.", 1): entry
                               for path, entry in scene["fields"].items()}
        scene["fields"][origin] = {"status": "specified", "value": {"action_stage": stage}}
    return scene


def compile_(scene):
    return run("compile", "-", "--json", data=json.dumps(scene, ensure_ascii=False))


class DetachedPartReferenceEdits(unittest.TestCase):
    def test_part_is_protected_in_each_stage_origin(self):
        for origin in ORIGINS:
            with self.subTest(origin=origin):
                code, out = compile_(scene_for(origin))
                self.assertEqual(code, 2, out)
                self.assertIsNone(out["prompt"])
                issues = [i for i in out["issues"] if i["code"] == CODE]
                self.assertEqual([i["path"] for i in issues], ["production.reference_edits[0].policy"])

    def test_keep_or_adjust_part_and_remove_unrelated_equal_label_still_compile(self):
        for origin in ORIGINS:
            for target, policy in (("object:lid", "preserve"), ("object:lid", "change"), ("object:lid-other", "remove")):
                with self.subTest(origin=origin, target=target, policy=policy):
                    code, out = compile_(scene_for(origin, target, policy))
                    self.assertEqual(code, 0, out)
                    self.assertIn("盖已经离开罐口", out["prompt"])
                    self.assertNotIn(CODE, {i["code"] for i in out["issues"]})

    def test_reflected_lid_anchor_is_not_the_physical_lid(self):
        scene = scene_for("frame", "anchor:reflection-lid")
        scene["fields"]["layout"] = {"status": "specified", "value": {
            "anchors": [{"id": "reflection-lid", "label": "画角的盖子倒影",
                         "role": "prop", "box": [0.2, 0.7, 0.1, 0.1], "keep": False}],
            "controls": {"bindings": {"reflection-lid": "reflection:object:lid"}},
        }}
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        self.assertIn("移除「画角的盖子倒影」", out["prompt"])
        scene["production"]["reference_edits"][0]["target"] = "object:lid"
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn(CODE, {i["code"] for i in out["issues"]})

    def test_no_part_from_narrative_or_name_and_jar_body_stays_protected(self):
        scene = scene_for("subjects.a.action", with_part=False)
        scene["fields"]["subjects.a.action"]["value"]["description"] = "手臂托住旁边哑银色的盖，具体位置见参考。"
        code, out = compile_(scene)
        self.assertEqual(code, 0, out)
        scene["production"]["reference_edits"][0]["target"] = "object:jar"
        code, out = compile_(scene)
        self.assertEqual(code, 2, out)
        self.assertIn(CODE, {i["code"] for i in out["issues"]})
