"""Exact, source-owned automatic visual defaults may not contradict authors."""
import json
from copy import deepcopy
import unittest
from test_cli import run_cli

def cli(*args, data=None, ok=True):
    r = run_cli(*args, "--json", data=json.dumps(data,ensure_ascii=False) if data is not None else None)
    assert r.returncode == (0 if ok else 2), r.stdout+r.stderr
    return json.loads(r.stdout)

def scene(text):
    return cli("create",text,"--scene-only","--accept-prose")

def handoff(s,ok=True):
    return cli("compile","-","--delivery","--require-coordination","--handoff",data=s,ok=ok)

class DefaultVisualVetoes(unittest.TestCase):
    def test_exact_author_directions(self):
        for clause, absent in (("不要微张嘴","唇部放松微张"),
                               ("扎起头发","披肩散发"),
                               ("不要任何光斑","背景亮斑避开")):
            with self.subTest(clause=clause):
                s=scene("女生在公园，半身，"+clause)
                h=handoff(s)
                self.assertIn(clause,h["prompt"])
                self.assertNotIn(absent,h["prompt"])
                self.assertEqual(s["goal"],"女生在公园，半身，"+clause)
    def test_replay_stale_scene_rejected(self):
        from legacy_atlas_acting import historical_acting
        base=historical_acting(scene("女生在公园，半身"))
        for clause in ("不要微张嘴","扎起头发","不要任何光斑"):
            s=deepcopy(base)
            s["goal"]+="，"+clause
            h=handoff(s,False)
            self.assertFalse(h["ok"])
            self.assertIsNone(h["prompt"])
            self.assertIn("DEFAULT_VISUAL_CONFLICT", {i["code"] for i in h["issues"]})
    def test_controls(self):
        for clause in ("不要大张嘴","招牌写着“不要微张嘴”","不要微张嘴的照片"):
            s=scene("女生在公园，半身，"+clause)
            # Confirming quoted or represented text can withhold general soft
            # defaults, but it does not turn a phrase into a physical veto.
            handoff(s)
        s=scene("女生在公园，半身，微张唇")
        self.assertIn("微张唇",handoff(s)["prompt"])

    def test_source_and_operation_boundaries(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import hashlib
        from legacy_atlas_acting import historical_acting
        base=historical_acting(scene("女生在公园，半身"))
        stale=deepcopy(base)
        stale["goal"]+="，不要微张嘴"
        cli("confirm-intent","-","--accept-prose",data=stale,ok=False)
        self.assertEqual(cli("recommend","-","--atlas","--limit","1",data=stale)["status"],"disabled")
        cli("frame-review","-",data=stale,ok=False)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"scene.json"
            p.write_text(json.dumps(base,ensure_ascii=False),encoding="utf-8")
            original=p.read_bytes()
            change=Path(tmp)/"changes.json"
            change.write_text(json.dumps({"goal":stale["goal"]},ensure_ascii=False),encoding="utf-8")
            updated=cli("revise",str(p),"--changes",str(change))
            self.assertEqual(p.read_bytes(),original)
            self.assertNotIn("subjects.a.expression",updated["fields"])
            self.assertEqual(updated["goal"],stale["goal"])
            h=handoff(updated)
            self.assertIn("不要微张嘴",h["prompt"])
            expected=hashlib.sha256(json.dumps(updated,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            self.assertEqual(h["source_scene_sha256"],expected)
        for clause in ("扎起头发","不要任何光斑"):
            with TemporaryDirectory() as tmp:
                change=Path(tmp)/"changes.json"
                change.write_text(json.dumps({"goal":base["goal"]+"，"+clause},ensure_ascii=False),encoding="utf-8")
                cli("revise","-","--changes",str(change),data=base,ok=False)

    def test_exact_source_scoping_and_negative_field(self):
        from ds.default_visual_vetoes import exact_default_vetoes
        from legacy_atlas_acting import historical_acting
        base=historical_acting(scene("女生在公园，半身"))
        for clause in ("不要大张嘴","招牌写着“不要微张嘴”","不要微张嘴的照片",
                       "是否扎起头发","她扎起头发的照片","不要任何光斑的照片",
                       "先微张嘴再合上","其他人物不要微张嘴"):
            s=deepcopy(base); s["goal"]+="，"+clause
            self.assertEqual(exact_default_vetoes(s),{},clause)
        s=deepcopy(base); s["fields"]["negative"]={"status":"specified","value":"微张嘴"}
        self.assertIn("DEFAULT_VISUAL_CONFLICT", {i["code"] for i in handoff(s,False)["issues"]})
        s=deepcopy(base); s["fields"]["subjects.b.appearance"]={"status":"specified","value":"另一位女性"}
        s["goal"]+="，不要微张嘴，扎起头发"
        self.assertEqual(exact_default_vetoes(s),{})
