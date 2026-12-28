"""New automatic portraits do not offer or add unwanted local marks."""
import json
from pathlib import Path
import unittest
from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]

class CleanSkinDefaults(unittest.TestCase):
    def test_default_skin_has_uniform_natural_appearance(self):
        r=run_cli("create","女生在海边","--json")
        self.assertEqual(r.returncode,0,r.stdout)
        o=json.loads(r.stdout)["options"][0]
        self.assertIn("肤色均匀",o["prompt"])
        # Full-body defaults cannot promise microscopic visible pores;
        # retain a natural, uniform finish and never invent local marks.
        self.assertIn("从头到脚入画",o["prompt"])
        self.assertIn("不主动新增局部标记",o["prompt"])
        self.assertNotIn("细小毛孔",o["prompt"])
        self.assertNotIn("雀斑",o["prompt"])
        self.assertNotIn("subjects.a.skin_detail",o["scene"]["fields"])
        close=run_cli("create","女生在海边，半身","--json")
        self.assertEqual(close.returncode,0,close.stdout)
        row=json.loads(close.stdout)["options"][0]
        self.assertIn("肤色均匀",row["prompt"])
        # A half-body frame can show natural skin texture, but a full
        # microscopic pore requirement is reserved for a readable face/close focus.
        self.assertIn("低反差的自然肤质纹理",row["prompt"])
        self.assertNotIn("细小毛孔",row["prompt"])
        self.assertNotIn("雀斑",row["prompt"])
        self.assertNotIn("subjects.a.skin_detail",row["scene"]["fields"])
        face = run_cli("create", "女生在海边，面部特写", "--count", "1", "--json")
        self.assertEqual(face.returncode, 0, face.stdout)
        self.assertIn("细小毛孔", json.loads(face.stdout)["options"][0]["prompt"])

    def test_positive_local_mark_choices_retired_from_recipe(self):
        r=run_cli("method","schema","atl-24-c3831e358467","--json")
        self.assertEqual(r.returncode,0,r.stdout)
        choices=json.loads(r.stdout)["params"]["pattern"]["choices"]
        for forbidden in ("雀斑","痣","晒色","不均匀"):
            self.assertFalse(any(forbidden in choice for choice in choices),choices)
        for old in ("稀疏细小雀斑","一颗浅色小痣","浅而断续的晒色边界"):
            r=run_cli("method","render","atl-24-c3831e358467","--params","-","--json", data=json.dumps({"pattern":old},ensure_ascii=False))
            self.assertEqual(r.returncode,2,r.stdout)

    def test_retired_mark_assets_are_not_selectable(self):
        for identity in ("marks-tiny-bridge-freckles","marks-actor-right-cheek-spot","marks-actor-left-brow-trace"):
            r=run_cli("assets","show",identity,"--json")
            self.assertEqual(r.returncode,2,r.stdout)

    def test_bundled_dual_portrait_no_incidental_mole(self):
        s=json.loads((ROOT/"examples/01-portrait.json").read_text())
        r=run_cli("compile","-","--delivery","--require-coordination","--prompt-style","compact","--json",data=json.dumps(s,ensure_ascii=False))
        self.assertEqual(r.returncode,0,r.stdout)
        self.assertNotIn("浅痣",json.loads(r.stdout)["prompt"])

    def test_explicit_existing_identity_is_preserved(self):
        s=json.loads((ROOT/"examples/00-portrait-single.json").read_text())
        s["fields"]["subjects.a.appearance"]["value"]="成年女性，作者明确的左颊浅痣"
        s["fields"]["subjects.a.appearance"]["locked"]=True
        r=run_cli("compile","-","--delivery","--require-coordination","--prompt-style","compact","--json",data=json.dumps(s,ensure_ascii=False))
        self.assertEqual(r.returncode,0,r.stdout)
        o=json.loads(r.stdout)
        self.assertEqual(o["scene"],s)
        self.assertIn("作者明确的左颊浅痣",o["prompt"])

    def test_closeup_gets_clean_skin_without_expression_override(self):
        r=run_cli("create","女生在窗边，面部特写，合上双眼","--json")
        self.assertEqual(r.returncode,0,r.stdout)
        row=json.loads(r.stdout)["options"][0]
        self.assertIn("肤色均匀",row["prompt"])
        self.assertIn("合上双眼",row["prompt"])
        self.assertNotIn("subjects.a.gaze",row["scene"]["fields"])
