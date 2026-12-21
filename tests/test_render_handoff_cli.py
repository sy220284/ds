"""Test opt-in renderer checks and concise prompts at the real CLI boundary."""
import json
import tempfile
import unittest
from pathlib import Path

from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]

def case():
    spec=json.loads((ROOT/"examples/07-layout.json").read_text(encoding="utf-8"))
    spec["production"]={"delivery":{"count":1,"independent":True,"resolution_preset":"2k"}}
    return spec

class HandoffCLITests(unittest.TestCase):
    def test_measured_smaller_canvas_blocks_if_preflight_requested(self):
        scene=json.dumps(case(),ensure_ascii=False)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"cap.json"
            path.write_text(json.dumps({"name":"合成观察记录","evidence":"observed",
                                        "sizes":[{"width_px":1536,"height_px":1024}]}),encoding="utf-8")
            code, report=run("preflight","-","--backend",str(path),"--json",data=scene)
            self.assertEqual(code,2,report)
            self.assertEqual(report["status"],"unverified")
            self.assertEqual(report["expected_size"],{"width_px":2049,"height_px":1366})
            self.assertFalse(report["automatic_resize"])
            code, err=run("compile","-","--delivery","--backend",str(path),"--json",data=scene)
            self.assertEqual(code,2,err)
            self.assertEqual(err["error"]["code"],"render_preflight_blocked")
            self.assertNotIn("prompt",err)

    def test_declared_backend_exact_size_keeps_strict_compiler(self):
        scene=json.dumps(case(),ensure_ascii=False)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"cap.json"
            path.write_text(json.dumps({"name":"合成渲染计划","evidence":"declared",
                                        "sizes":[{"width_px":2049,"height_px":1366}]}),encoding="utf-8")
            code, report=run("compile","-","--backend",str(path),"--json",data=scene)
            self.assertEqual(code,0,report)
            self.assertIn("2049×1366",report["prompt"])
            self.assertEqual(report["render_preflight"]["status"],"declared_exact")

    def test_compact_is_explicit_and_keeps_delivery_and_original_spec(self):
        raw=case()
        raw["fields"]["framing"]["value"]={"shot":"双人中景","description":"两张脸和交接的手完整入画"}
        scene=json.dumps(raw,ensure_ascii=False)
        code, base=run("compile","-","--json",data=scene)
        self.assertEqual(code,0,base)
        code, out=run("compile","-","--prompt-style","compact","--json",data=scene)
        self.assertEqual(code,0,out)
        self.assertLess(len(out["prompt"]),len(base["prompt"]))
        self.assertEqual(out["scene"],base["scene"])
        self.assertEqual(out["sections"],base["sections"])
        self.assertIn("2049×1366",out["prompt"])
        self.assertIn("交接",out["prompt"])
        self.assertIn("完整入画",out["prompt"])
        self.assertNotIn("shot：",out["prompt"])
        self.assertNotIn("左上角为原点",out["prompt"])

    def test_default_layered_prompt_keeps_spatial_detail_and_legacy_is_explicit(self):
        scene=json.dumps(case(),ensure_ascii=False)
        code, full=run("compile","-","--json",data=scene)
        self.assertEqual(code,0,full)
        self.assertIn("左上角为原点",full["prompt"])
        for prefix in ("场景", "构图", "光线", "配色", "材质"):
            self.assertTrue(any(line.startswith(prefix+"：") for line in full["prompt"].splitlines()),
                            (prefix,full["prompt"]))
        code, old=run("compile","-","--prompt-style","legacy","--json",data=scene)
        self.assertEqual(code,0,old)
        self.assertTrue(old["prompt"].startswith("画面："))
        self.assertEqual(full["scene"],old["scene"])
        self.assertEqual(full["sections"],old["sections"])
        self.assertNotEqual(full["prompt"],old["prompt"])
