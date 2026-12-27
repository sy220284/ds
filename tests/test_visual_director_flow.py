"""Real CLI tests for shared source-grounded projection and visual receipt."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_cli import run_cli
from test_visual_director import scene
from ds.visual_director import build_visual_director


def fixture(**overrides):
    spec = scene(**overrides)
    spec.update(schema_version=1, detail_level="core")
    spec["fields"]["aspect_ratio"] = {"status": "specified", "value": "4:5"}
    return spec


def call(*args, data, expected=0):
    result = run_cli(*args, "--json", data=json.dumps(data, ensure_ascii=False))
    if result.returncode != expected:
        raise AssertionError(result.stdout + result.stderr)
    return json.loads(result.stdout)


def compile_style(spec, style="compact"):
    return call("compile", "-", "--delivery", "--require-coordination",
                "--prompt-style", style, "--handoff", data=spec)


class DirectorFlowTests(unittest.TestCase):
    def test_ready_same_all_styles_and_only_opt_in_coordination(self):
        spec = fixture()
        before = deepcopy(spec)
        plan = build_visual_director(spec)
        ready = [row for row in plan["relations"] if row["status"] == "ready"]
        self.assertEqual(len(ready), 4)
        report = call("coordination", "-", data=spec)
        self.assertNotIn("director_plan", report)
        directed = call("coordination", "--director", "-", data=spec)
        self.assertEqual(directed.pop("director_plan"), plan)
        self.assertEqual(directed, report)
        for style in ("compact", "full", "legacy"):
            receipt = compile_style(spec, style)
            self.assertEqual(receipt["director_plan"], plan)
            for row in ready:
                self.assertEqual(receipt["prompt"].count(row["cue"]), 1)
                self.assertNotIn(row["id"], receipt["prompt"])
            self.assertNotIn("红雾观感，但区域", receipt["prompt"])
            self.assertEqual(receipt["actual_image"], "not_inspected")
        full = call("compile", "-", "--delivery", "--prompt-style", "full", data=spec)
        self.assertEqual(full["scene"]["fields"], before["fields"])
        self.assertEqual(spec, before)

    def test_professional_same_active_source(self):
        spec = fixture()
        professional = deepcopy(spec)
        professional["detail_level"] = "professional"
        for k in ("aesthetics", "camera.angle", "camera.lens_mm", "material", "subjects.a.gaze", "texture"):
            professional["fields"][k] = {"status": "not_applicable", "value": None}
        self.assertEqual(compile_style(professional)["director_plan"], compile_style(spec)["director_plan"])

    def test_hidden_priority_and_sparse_no_competing_cue(self):
        spec = fixture(layout={"anchors": [
            {"id": "hand", "subject": "a", "label": "触唇手势", "role": "手部", "box": [.5,.48,.12,.13]},
            {"id": "face", "subject": "a", "label": "面部", "role": "面部", "box": [.25,.14,.48,.42]}],
            "attention": ["hand", "face"]}, visual_priority={"anchor": "hand"})
        receipt = compile_style(spec)
        self.assertEqual(receipt["director_plan"]["primary"], "触唇手势")
        self.assertEqual(receipt["director_plan"]["counts"]["ready"], 0)
        self.assertNotIn("画面关系：", receipt["prompt"])
        sparse = fixture()
        sparse["fields"] = {key: sparse["fields"][key] for key in
                            ("scene","composition","framing","style","aspect_ratio","subjects.a.appearance")}
        self.assertNotIn("director_plan", compile_style(sparse))

    def test_actual_ordinary_create_and_mono_visibility(self):
        created = call("create", "雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16",
                       data=None)
        option = created["options"][0]
        receipt = compile_style(option["scene"])
        ready = [r for r in receipt["director_plan"]["relations"] if r["status"] == "ready"]
        relations = {r["id"]: r["cue"] for r in ready}
        # The actual level camera/complete-body framing is independent of
        # the rain-umbrella color/light interaction. Preserve both once.
        self.assertEqual(len(relations), len(ready))
        self.assertEqual(set(relations), {"environment.rain-umbrella", "camera.level"})
        self.assertIn("伞", relations["environment.rain-umbrella"])
        self.assertIn("镜头不向上或向下倾斜", relations["camera.level"])
        for cue in relations.values():
            self.assertEqual(option["prompt"].count(cue), 1)
            self.assertEqual(receipt["prompt"].count(cue), 1)
        mono = compile_style(fixture(style="黑白纪实摄影", palette="纯黑白灰阶", grading=None))
        self.assertFalse(any(r["kind"] == "color_depth" for r in mono["director_plan"]["relations"]))
        negative = compile_style(fixture(negative="不要花朵；不要红雾", scene="暗色背景", grading=None))
        self.assertFalse(any(r["kind"] == "color_depth" for r in negative["director_plan"]["relations"]))
        hidden = compile_style(fixture(framing={"description":"面部特写",
                    "excluded":["subject:a.hair","subject:a.hands"]},
                    **{"subjects.a.hand_gesture":None}))
        ready = [r["cue"] for r in hidden["director_plan"]["relations"] if r["status"] == "ready"]
        self.assertNotRegex("".join(ready), "触唇|发丝|手指|飘发")
        # Exact duplicate cues already in model delivery should not be repeated.
        from ds.render.director_projection import director_prompt_row
        plan = receipt["director_plan"]
        self.assertIsNone(director_prompt_row(plan, receipt["prompt"]))

    def test_preview_handoff_not_accepted_as_delivered_relation(self):
        spec = fixture()
        receipt = call("compile", "-", "--require-coordination",
                       "--prompt-style", "compact", "--handoff", data=spec)
        self.assertEqual(receipt["prompt_scope"], "specification_preview")
        with tempfile.TemporaryDirectory() as tmp:
            handoff = Path(tmp)/"preview.json"
            handoff.write_text(json.dumps(receipt, ensure_ascii=False))
            plan = call("frame-review", "-", "--handoff", str(handoff), data=spec)
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
            self.assertFalse(plan["spec_ready"])
            self.assertFalse(any(r["id"].startswith("director:") for r in plan["requirements"]))

    def test_actual_delivery_review_requires_note_and_rejects_tamper(self):
        spec = fixture()
        for style in ("compact", "full", "legacy"):
            receipt = compile_style(spec, style)
            with tempfile.TemporaryDirectory() as tmp:
                handoff = Path(tmp)/"handoff.json"
                handoff.write_text(json.dumps(receipt, ensure_ascii=False))
                plan = call("frame-review", "-", "--handoff", str(handoff), data=spec)
                self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
                checks = [r for r in plan["requirements"] if r["id"].startswith("director:")]
                self.assertEqual(len(checks), 4)
                self.assertTrue(all(r["evidence_required"] and r["required"] for r in checks))
                self.assertNotIn("color.red-region", {r["expected"]["relation_id"] for r in checks})
                observation = Path(tmp)/"observation.json"
                chosen = checks[0]["id"]
                observation.write_text(json.dumps({"plan_id": plan["plan_id"], "items":[{"id":chosen,"state":"pass"}]}))
                review = call("frame-review", "-", "--handoff", str(handoff), "--observed", str(observation),
                              "--strict-production", data=spec, expected=2)
                rows = review["results"]
                self.assertEqual(next(r["state"] for r in rows if r["id"] == chosen), "unknown")
                observation.write_text(json.dumps({"plan_id": plan["plan_id"], "items":[
                    {"id":chosen,"state":"pass","note":"人工描述：实际指尖靠近下唇，眼部清晰。"}]}, ensure_ascii=False))
                review = call("frame-review", "-", "--handoff", str(handoff), "--observed", str(observation),
                              "--strict-production", data=spec, expected=2)
                self.assertEqual(next(r["state"] for r in review["results"] if r["id"] == chosen), "pass")
                self.assertFalse(review["production_ready"])
                damaged = deepcopy(receipt)
                damaged["prompt"] = damaged["prompt"].replace(checks[0]["expected"]["cue"], "")
                handoff.write_text(json.dumps(damaged, ensure_ascii=False))
                result = call("frame-review", "-", "--handoff", str(handoff), data=spec, expected=2)
                self.assertEqual(result["error"]["code"], "FRAME_REVIEW_HANDOFF_REPLAY_MISMATCH")
                damaged = deepcopy(receipt)
                damaged["director_plan"]["relations"][0]["observation"] = "篡改"
                handoff.write_text(json.dumps(damaged, ensure_ascii=False))
                result = call("frame-review", "-", "--handoff", str(handoff), data=spec, expected=2)
                self.assertEqual(result["error"]["code"], "FRAME_REVIEW_HANDOFF_REPLAY_MISMATCH")


if __name__ == "__main__":
    unittest.main()
