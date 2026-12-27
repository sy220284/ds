"""Replay all source-derived fields and require manual aesthetic witnesses."""
from copy import deepcopy
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from ds.intent_planner import plan_intent
from test_cli import run_cli
from test_compound_goal_projection import TEXT
from test_frame_admission_policy import scene as portrait, synthetic
from test_handoff_receipt import scene as reference_scene
from test_series_receipt import png
from test_unified_replay import read


class R12ReplayEvidence(unittest.TestCase):
    def cli(self, source, *args):
        run = run_cli(*args, "--json", data=json.dumps(source, ensure_ascii=False))
        self.assertFalse(run.stderr, run.stderr)
        return run.returncode, json.loads(run.stdout)

    def handoff(self, source, *args):
        code, receipt = self.cli(source, "compile", "-", "--handoff", "--delivery",
                                 "--require-coordination", *args)
        self.assertEqual(code, 0, receipt)
        return receipt

    def plan(self, source, receipt, folder, *args):
        path = Path(folder) / "handoff.json"
        path.write_text(json.dumps(receipt), encoding="utf-8")
        return self.cli(source, "frame-review", "-", "--handoff", str(path), *args)

    def assert_mismatch(self, source, bad, folder, key):
        code, out = self.plan(source, bad, folder)
        self.assertEqual(code, 2, (key, code, out.get("spec_ready")))
        self.assertEqual(out["error"]["code"], "FRAME_REVIEW_HANDOFF_REPLAY_MISMATCH")
        self.assertEqual(out["error"]["path"], "handoff." + key)

    def test_actual_cli_structured_values_and_presence(self):
        source = reference_scene()
        receipt = self.handoff(source)
        with TemporaryDirectory() as folder:
            code, plan = self.plan(source, receipt, folder)
            self.assertEqual(code, 0, plan)
            self.assertTrue(plan["spec_ready"])
            self.assertTrue(plan["handoff_admission"]["structured_replayed"])
            self.assertFalse(plan["handoff_admission"]["preflight_replayed"])
            self.assertFalse(plan["backend_called"])
            self.assertFalse(plan["media_read"])
            for key, wrong in {
                "aspect_ratio": "1:1", "delivery": None, "refs": [],
                "reference_bindings": [], "reference_edits": [],
                "author_constraints": {}, "coverage": {},
                "prompt_projection": None, "frame_projection": None,
                "goal_projection": {"omitted": []}, "director_plan": None,
            }.items():
                with self.subTest(key=key, operation="change/add"):
                    bad = {**deepcopy(receipt), key: wrong}
                    self.assert_mismatch(source, bad, folder, key)
                if key in receipt:
                    with self.subTest(key=key, operation="delete"):
                        bad = deepcopy(receipt)
                        del bad[key]
                        self.assert_mismatch(source, bad, folder, key)
            # Python equality would confuse the JSON int and bool.
            bad = deepcopy(receipt)
            bad["delivery"]["count"] = True
            self.assert_mismatch(source, bad, folder, "delivery")
            bad = deepcopy(receipt)
            bad["policy"]["delivery"] = False
            self.assert_mismatch(source, bad, folder, "prompt_scope")

    def test_actual_cli_nonempty_optional_projections(self):
        cropped = reference_scene()
        cropped["goal"] = "摄影棚的静态场景"
        cropped["fields"]["framing"]["value"] = {"subject_visibility": {"a": {"mode": "offscreen"}}}
        cropped["production"].pop("reference_edits")
        literal = plan_intent(TEXT)["candidates"][0]["scene"]
        for source, field in ((cropped, "frame_projection"), (literal, "goal_projection")):
            receipt = self.handoff(source)
            self.assertTrue(receipt[field]["omitted"])
            with TemporaryDirectory() as folder:
                code, plan = self.plan(source, receipt, folder)
                self.assertEqual(code, 0, plan)
                self.assertTrue(plan["spec_ready"])
                for replacement in ({}, None):
                    with self.subTest(field=field, replacement=replacement):
                        self.assert_mismatch(source, {**receipt, field: replacement}, folder, field)
                with self.subTest(field=field, operation="delete"):
                    bad = deepcopy(receipt)
                    del bad[field]
                    self.assert_mismatch(source, bad, folder, field)

    def test_historical_structured_fields_are_replayed(self):
        source = read("scene")
        receipt = read("handoff-v1-full")
        with TemporaryDirectory() as folder:
            code, plan = self.plan(source, receipt, folder)
            self.assertEqual(code, 0, plan)
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
            self.assert_mismatch(source, {**receipt, "aspect_ratio": "1:1"}, folder, "aspect_ratio")

    def test_artifact_bound_aesthetic_notes_required(self):
        source = portrait()
        for key, text in (("mood", "安静"), ("grading", "保留暗部层次"), ("secondary_read", "远处小出口")):
            source["fields"][key] = {"status": "specified", "value": text}
        receipt = self.handoff(source)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            image = root / "synthetic.png"
            image.write_bytes(png(size=(1080,1920)))
            args = ("--artifact-image", str(image))
            code, plan = self.plan(source, receipt, folder, *args)
            self.assertEqual(code, 0, plan)
            aesthetic_ids = {"aesthetic:mood", "aesthetic:grading", "aesthetic:secondary_read"}
            observations = synthetic(plan)
            observations["artifact_sha256"] = plan["artifact"]["sha256"]
            for row in observations["items"]:
                if row["id"] in aesthetic_ids:
                    row.pop("note")
            path = root / "observed.json"
            path.write_text(json.dumps(observations), encoding="utf-8")
            code, result = self.plan(source, receipt, folder, *args, "--observed", str(path), "--strict-production")
            self.assertEqual(code, 2, result)
            self.assertFalse(result["production_ready"])
            self.assertEqual(result["assessment"]["actual_image_quality"], "not_inspected")
            for row in result["results"]:
                if row["id"] in aesthetic_ids:
                    self.assertEqual(row["state"], "unknown")
                    self.assertTrue(row["evidence_required"])
            for row in observations["items"]:
                if row["id"] in aesthetic_ids:
                    row["note"] = "合成测试手工声明：人物与背景留距、暗部保留边缘，出口较低亮度；并非实际识图"
            path.write_text(json.dumps(observations), encoding="utf-8")
            code, result = self.plan(source, receipt, folder, *args, "--observed", str(path), "--strict-production")
            self.assertEqual(code, 0, result)
            self.assertTrue(result["production_ready"])
            self.assertFalse(result["pixel_analysis"])
            self.assertEqual(result["assessment"]["actual_image_quality"], "not_inspected")

    def test_visible_typed_surface_requires_separate_manual_evidence(self):
        from ds.assets import apply_assets
        from test_bound_content_assets import base, selected, GLASS, GLASS_TEXTURE
        for witness in ("framing", "anchor"):
            source = base()
            if witness == "anchor":
                source["fields"]["framing"]["value"] = {"description": "产品近景"}
                source["fields"]["layout"]["value"]["controls"] = {"bindings": {"bottle": "object:bottle"}}
            source = apply_assets(source, [selected(GLASS), selected(GLASS_TEXTURE)])
            with self.subTest(witness=witness), TemporaryDirectory() as folder:
                receipt = self.handoff(source)
                code, plan = self.plan(source, receipt, folder)
                self.assertEqual(code, 0, plan)
                rows = {r["source"]: r for r in plan["requirements"]}
                paths = {"fields.material.value.controls.surfaces.0", "fields.texture.value.controls.surfaces.0"}
                self.assertTrue(paths <= rows.keys(), rows.keys())
                self.assertTrue(all(rows[path]["evidence_required"] for path in paths))
                self.assertEqual(rows["fields.material.value.controls.surfaces.0"]["expected"]["declared"],
                                 source["fields"]["material"]["value"]["controls"]["surfaces"][0])
                self.assertEqual(rows["fields.texture.value.controls.surfaces.0"]["expected"]["object"], "bottle")
                obs = synthetic(plan)
                ids = {rows[path]["id"] for path in paths}
                for item in obs["items"]:
                    if item["id"] in ids:
                        del item["note"]
                path = Path(folder) / "obs.json"
                path.write_text(json.dumps(obs), encoding="utf-8")
                code, result = self.plan(source, receipt, folder, "--observed", str(path))
                self.assertEqual(code, 2, result)
                self.assertTrue(all(r["state"] == "unknown" for r in result["results"] if r["id"] in ids))
                for item in obs["items"]:
                    if item["id"] in ids:
                        item["note"] = "合成测试：玻璃轮廓和边缘纹理相符；不鉴定真实成分"
                path.write_text(json.dumps(obs), encoding="utf-8")
                code, result = self.plan(source, receipt, folder, "--observed", str(path))
                self.assertEqual(code, 0, result)
                self.assertTrue(result["ready"])
                self.assertFalse(result["media_read"])

    def test_unbound_and_excluded_surfaces_are_not_invented(self):
        from ds.assets import apply_assets
        from test_bound_content_assets import base, selected, GLASS, GLASS_TEXTURE
        source = apply_assets(base(), [selected(GLASS), selected(GLASS_TEXTURE)])
        source["fields"]["material"]["value"]["controls"]["surfaces"].append({
            "id": "other", "region": "另一未绑定表面", "material": "陶瓷"})
        source["fields"]["texture"]["value"]["controls"]["surfaces"].extend([
            {"surface_id": "other", "pattern": "釉面"},
            {"region": "透明玻璃香水瓶", "detail": "未按已声明表面 ID 绑定的同名描述"},
        ])
        code, plan = self.cli(source, "frame-review", "-")
        self.assertEqual(code, 0, plan)
        sources = {r["source"] for r in plan["requirements"]}
        self.assertIn("fields.material.value.controls.surfaces.0", sources)
        self.assertIn("fields.texture.value.controls.surfaces.0", sources)
        for axis in ("material", "texture"):
            absent = f"fields.{axis}.value.controls.surfaces.1"
            self.assertNotIn(absent, sources)
            self.assertIn(absent, plan["coverage"]["uncovered_authored_paths"])
        self.assertNotIn("fields.texture.value.controls.surfaces.2", sources)
        self.assertIn("fields.texture.value.controls.surfaces.2", plan["coverage"]["uncovered_authored_paths"])
        # The original layout includes a bottle-named anchor but no typed
        # object binding; a name alone is not the surface contract.
        source["fields"]["framing"]["value"] = {"description": "产品近景"}
        code, plan = self.cli(source, "frame-review", "-")
        self.assertEqual(code, 0, plan)
        self.assertFalse(any(r["source"].startswith(("fields.material.value.controls.surfaces.",
                                                     "fields.texture.value.controls.surfaces."))
                             for r in plan["requirements"]))
        source["fields"]["framing"]["value"] = {"description": "产品近景", "excluded": ["object:bottle"]}
        code, plan = self.cli(source, "frame-review", "-")
        self.assertEqual(code, 0, plan)
        self.assertFalse(any(r["source"].startswith(("fields.material.value.controls.surfaces.",
                                                     "fields.texture.value.controls.surfaces."))
                             for r in plan["requirements"]))
        self.assertFalse(plan["coverage"]["coverage_complete"])
