"""Canonical renderer: actual admitted scenes, evidence-bound projection."""
import copy
import json
import unittest

from ds.compiler import compile_scene
from ds.render.unified_prompt import unified_prompt
from ds.render.compact_prompt import compact_prompt
from tests.test_method_cli import ROOT
from tests import test_method_parameter_receipts as receipts


class UnifiedProjectionTests(unittest.TestCase):
    def test_default_method_versus_explicit_equal(self):
        case = receipts.ReceiptTests()
        case.setUp()
        soft = case.apply()
        hard = case.apply(params=case.rendered["parameters"])
        old = copy.deepcopy(soft)
        old.pop("provenance")
        prompts = []
        for scene in (soft, hard, old):
            compiled = compile_scene(scene, delivery=True)
            self.assertTrue(compiled["ok"], compiled["issues"])
            frozen = copy.deepcopy(compiled)
            projected = unified_prompt(compiled)
            self.assertEqual(frozen, compiled)
            self.assertEqual(projected["prompt_style"], "unified")
            prompts.append(projected)
        self.assertNotEqual(prompts[0]["prompt"], prompts[1]["prompt"])
        self.assertEqual(prompts[1]["prompt"], prompts[2]["prompt"])
        self.assertTrue(any(t.get("path") == "fields.light.value" and t.get("action") == "qualified"
                            for t in prompts[0]["prompt_projection"]["semantic_trace"]))
        self.assertIn("伦勃朗", prompts[0]["prompt"])
        def light_sources(out):
            return {t.get("parameter_source") for t in out["prompt_projection"]["semantic_trace"]
                    if t.get("path")=="fields.light.value" and t.get("parameter")}
        self.assertEqual(light_sources(prompts[1]), {"explicit"})
        self.assertEqual(light_sources(prompts[2]), {"unknown"})
        locked = copy.deepcopy(soft)
        locked["fields"]["light"]["locked"] = True
        lock_out = unified_prompt(compile_scene(locked, delivery=True))
        self.assertEqual(light_sources(lock_out), {"locked"})

    def test_original_and_locked_numbers_remain_exact(self):
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        scene["fields"]["camera.lens_mm"] = {"status": "specified", "value": 85, "source": "intent:literal", "locked": True}
        compiled = compile_scene(scene, delivery=True)
        self.assertTrue(compiled["ok"], compiled["issues"])
        projected = unified_prompt(compiled)
        self.assertIn("85", projected["prompt"])
        self.assertEqual(projected["scene"]["fields"]["camera.lens_mm"], compiled["scene"]["fields"]["camera.lens_mm"])

    def test_legacy_projector_not_rewritten(self):
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        compiled = compile_scene(scene, delivery=True)
        self.assertTrue(compiled["ok"])
        old = compact_prompt(compiled)
        self.assertEqual(compact_prompt(compiled), old)
        new = unified_prompt(compiled)
        self.assertEqual(old["scene"], new["scene"])
        self.assertEqual(old["sections"], new["sections"])
        self.assertEqual(old.get("director_plan"), new.get("director_plan"))

    def test_explicit_light_ratio_not_softened_by_abstract_wording_cleanup(self):
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        scene["fields"]["light"] = {"status":"specified", "source":"intent:literal", "value":"脸最亮，背景低两档"}
        c = compile_scene(scene, delivery=True)
        self.assertTrue(c["ok"], c["issues"])
        self.assertIn("两档", unified_prompt(c)["prompt"])
        self.assertIn("脸最亮", unified_prompt(c)["prompt"])

    def test_receipt_replays_canonical_texture_without_reverse_regex_guess(self):
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        method = "atl-07-414ec40d6fac"
        # apply through genuine domain service, not forged receipt
        from tests.test_method_cli import run
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"scene.json"
            p.write_text(json.dumps(scene,ensure_ascii=False))
            rc, after = run("method","apply",str(p),method,"--json")
        self.assertEqual(rc,0,after)
        c = compile_scene(after,delivery=True)
        self.assertTrue(c["ok"],c["issues"])
        out = unified_prompt(c)
        self.assertTrue(any(t.get("path")=="fields.texture.value" and t.get("action")=="qualified" for t in out["prompt_projection"]["semantic_trace"]))

    def test_all_dimension_decisions_travel_in_model_handoff_audit_not_prompt(self):
        from ds.render.handoff_receipt import handoff_receipt
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        c = compile_scene(scene, delivery=True)
        self.assertTrue(c["ok"], c["issues"])
        out = unified_prompt(c)
        ledger = out["prompt_projection"]["dimension_coverage"]
        self.assertEqual(ledger["evaluated"], 90)
        self.assertEqual(len(ledger["dimensions"]), 90)
        self.assertEqual(sum(ledger["counts"].values()), 90)
        self.assertNotIn("dimension_coverage", out["prompt"])
        self.assertTrue(any(row["state"]=="unknown" for row in ledger["dimensions"]))
        receipt = handoff_receipt(out, scene, prompt_style="unified", delivery=True, require_coordination=False)
        self.assertEqual(receipt["prompt_projection"]["dimension_coverage"], ledger)

    def test_quoted_focal_text_does_not_satisfy_actual_lens_requirement(self):
        scene = json.loads((ROOT / "examples/01-portrait.json").read_text())
        scene["goal"] += "；站牌写着“镜头实际焦距50毫米”"
        scene["fields"]["camera.lens_mm"] = {"status":"specified","source":"user","value":50}
        c=compile_scene(scene,delivery=True)
        self.assertTrue(c["ok"],c["issues"])
        p=unified_prompt(c)["prompt"]
        self.assertIn("“镜头实际焦距50毫米”",p)
        self.assertIn("必须遵守的精确约束：镜头实际焦距50毫米",p)
