"""Projection of typed visibility IDs is separate from trusted prose and trace."""
import copy
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt


EXAMPLE_ROOT = (Path(__file__).resolve().parents[1] / "examples")
if not EXAMPLE_ROOT.is_dir():
    # The detached content-only lane can run against the staged baseline fixtures.
    EXAMPLE_ROOT = Path.cwd() / "examples"


class AssetVisibilityLanguageTests(unittest.TestCase):
    def fixture(self):
        return json.loads((EXAMPLE_ROOT / "07-layout.json").read_text(encoding="utf-8"))

    def test_canonical_phone_mirror_and_unique_explicit_labels_translate_only_in_output(self):
        scene = self.fixture()
        scene["fields"]["framing"]["value"] = {
            "shot":"中景", "description":"保留物件上的原文字样“capture-phone”。",
            "visible":["mirror","reflected-capture-phone","umbrella-handoff","reading-lamp","unknown-token"],
            "excluded":["capture-phone"],
        }
        scene["production"] = {"blocking":{"actors":{}, "objects":{
            "reading-lamp":{"kind":"prop","label":"黄铜台灯"},
        }}}
        full = compile_scene(scene)
        self.assertTrue(full["ok"], full["issues"])
        snapshot = copy.deepcopy(full)
        for fn in (layered_prompt, compact_prompt):
            compact = fn(full)
            row = next(row for row in compact["prompt"].splitlines() if row.startswith("景别与裁切："))
            self.assertIn("镜面、拍摄手机的镜中倒影、两手与伞柄交接处、黄铜台灯、unknown-token", row)
            self.assertIn("需出画：（实际拍摄手机）", row)
            self.assertIn("“capture-phone”", row)
            self.assertNotIn("reflected-capture-phone", row)
            self.assertNotIn("reading-lamp", row)
            self.assertEqual(compact["scene"], full["scene"])
            self.assertEqual(compact["sections"], full["sections"])
            self.assertEqual(compact["prompt_blocks"], full["prompt_blocks"])
        self.assertEqual(full, snapshot)
        self.assertIn("reflected-capture-phone",full["prompt"])

    def test_ambiguous_label_and_unknown_id_without_shot_remain_literal(self):
        scene = self.fixture()
        scene["fields"]["framing"]["value"] = {"visible":["shared-id","mirror","original-literal"]}
        scene["fields"]["layout"]["value"]["anchors"].append({
            "id":"shared-id","label":"镜框轮廓","role":"环境","box":[.02,.02,.02,.02],"keep":False,
        })
        scene["production"] = {"blocking":{"actors":{}, "objects":{
            "shared-id":{"kind":"prop","label":"黄铜台灯"},
        }}}
        full=compile_scene(scene)
        self.assertTrue(full["ok"],full["issues"])
        row=next(row for row in compact_prompt(full)["prompt"].splitlines() if row.startswith("景别与裁切："))
        self.assertIn("需入画：（shared-id、镜面、original-literal）",row)


if __name__ == "__main__":
    unittest.main()
