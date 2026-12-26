"""Test opt-in renderer checks and unified prompts at the real CLI boundary."""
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

    def test_compact_compatibility_alias_keeps_delivery_and_original_spec(self):
        raw=case()
        raw["fields"]["framing"]["value"]={"shot":"双人中景","description":"两张脸和交接的手完整入画"}
        scene=json.dumps(raw,ensure_ascii=False)
        code, base=run("compile","-","--json",data=scene)
        self.assertEqual(code,0,base)
        code, out=run("compile","-","--prompt-style","compact","--json",data=scene)
        self.assertEqual(code,0,out)
        self.assertEqual(out["prompt_style"],"unified")
        self.assertEqual(out["prompt"],base["prompt"])
        self.assertEqual(out["prompt_projection"],base["prompt_projection"])
        self.assertEqual(out["scene"],base["scene"])
        self.assertEqual(out["sections"],base["sections"])
        self.assertIn("2049×1366",out["prompt"])
        self.assertIn("交接",out["prompt"])
        self.assertIn("完整入画",out["prompt"])
        self.assertNotIn("shot：",out["prompt"])
        self.assertNotIn("左上角为原点",out["prompt"])

    def test_unified_prompt_keeps_spatial_detail_and_legacy_is_compatibility_alias(self):
        authored=case()
        scene=json.dumps(authored,ensure_ascii=False)
        code, full=run("compile","-","--json",data=scene)
        self.assertEqual(code,0,full)
        self.assertEqual(full["prompt_style"],"unified")
        self.assertNotIn("左上角为原点",full["prompt"])
        self.assertIn("布局与保护：",full["prompt"])
        self.assertIn("两手与伞柄交接处",full["prompt"])
        self.assertIn("下方湿石地留白",full["prompt"])
        self.assertIn("必保元素不得侵入",full["prompt"])
        self.assertNotRegex(full["prompt"],r"人物 [ab](?:的|：)")
        exact={row["path"]:row for row in full["prompt_projection"]["semantic_trace"]
               if row["precision"]=="literal_required"}
        layout=authored["fields"]["layout"]["value"]
        # Manual geometry is a hard constraint, unlike automatic estimates.
        # Keep exact original box values and the actual visible literal cue.
        for i, anchor in enumerate(layout["anchors"]):
            record=exact[f"fields.layout.value.anchors.{i}.box"]
            self.assertEqual(record["value"],anchor["box"])
            self.assertIn(anchor["label"],record["cue"])
            self.assertIn(record["cue"],full["prompt"])
        self.assertEqual(exact["fields.layout.value.safe"]["value"],layout["safe"])
        self.assertEqual(exact["fields.layout.value.reserved.0.box"]["value"],layout["reserved"][0]["box"])
        for prefix in ("场景", "构图", "光线", "配色", "材质与纹理"):
            self.assertTrue(any(line.startswith(prefix+"：") for line in full["prompt"].splitlines()),
                            (prefix,full["prompt"]))
        code, old=run("compile","-","--prompt-style","legacy","--json",data=scene)
        self.assertEqual(code,0,old)
        self.assertEqual(old,full)
        # The old grouped renderer remains accessible to historical receipt
        # replay only, not a distinct new user-facing prompt mode.
        from ds.compiler import compile_scene
        from ds.render.render_service import prepare_render_prompt
        historic=prepare_render_prompt(compile_scene(authored), "legacy", None, historical=True)
        self.assertTrue(historic["prompt"].startswith("画面："))
        self.assertNotEqual(historic["prompt"],full["prompt"])
        self.assertEqual(historic["scene"],full["scene"])
