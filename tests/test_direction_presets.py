"""Explicit multi-axis art-direction defaults, not identity defaults."""

import json
import unittest
from test_method_cli import run
from test_visual_diversity import AESTHETIC_DIRECTIONS, MATURE_DIRECTIONS


class DirectionPresetTests(unittest.TestCase):
    def test_list_and_draft_share_a_single_approved_direction(self):
        code, directions = run("directions", "--json")
        self.assertEqual(code, 0, directions)
        self.assertEqual({x["id"] for x in directions},
                         {"natural-snapshot", "natural-raw", "controlled-editorial",
                          "hard-light-low-key", "graphic-high-chroma", "documentary-monochrome", "eastern-ink-space"}
                         | AESTHETIC_DIRECTIONS | MATURE_DIRECTIONS | {"soft-side-light","direct-flash","high-key"})
        brief = {"profile":"portrait", "goal":"先看人手中的书", "subjects":["a"], "direction":"natural-raw"}
        code, result = run("draft", "-", "--json", data=json.dumps(brief))
        self.assertEqual(code, 0, result)
        scene = result["scene"]
        for path in ("style", "aesthetics", "light", "palette"):
            self.assertEqual(scene["fields"][path]["source"], "direction:natural-raw")
        self.assertEqual(scene["coherence"]["fixed"]["style"], scene["fields"]["style"]["value"])
        self.assertEqual(scene["fields"]["subjects.a.appearance"]["value"], "20岁女性")
        self.assertNotIn("direction", scene)

    def test_conflicting_fixed_direction_cannot_silently_mix_or_override(self):
        brief = {"profile":"portrait", "goal":"先看人", "direction":"natural-raw",
                 "subjects":["a"], "fields":{"style":{"value":"黑白水墨插画","status":"specified"}}}
        code, result = run("draft", "-", "--json", data=json.dumps(brief))
        self.assertEqual(code, 2, result)
        self.assertEqual(result["error"]["code"], "direction_field_conflict")
        self.assertEqual(result["error"]["path"], "style")
        self.assertNotIn("scene", result)
