"""Review the original R17 mature candidate, without inventing layout or measurements."""
import json
from pathlib import Path
import unittest

from ds.frame_review import frame_review_plan, review_frame


def fixture():
    return json.loads((Path(__file__).parent / "fixtures/r17_mature_acceptance_scene.json").read_text())


class MatureAcceptanceTests(unittest.TestCase):
    def test_every_explicit_field_has_independent_manual_criterion(self):
        scene = fixture()
        plan = frame_review_plan(scene)
        self.assertTrue(plan["coverage"]["coverage_complete"], plan["coverage"])
        for path in scene["fields"]:
            matching = [r for r in plan["requirements"] if r["source"] == "fields." + path]
            self.assertTrue(matching, path)
            self.assertTrue(all(r["required"] and r["evidence_required"] for r in matching), path)
        contact = [r for r in plan["requirements"] if r["kind"] == "contact"]
        self.assertEqual(len(contact), 1)
        self.assertEqual(contact[0]["expected"]["subject"], "a")
        self.assertEqual(contact[0]["expected"]["target"], "lower_lip")
        self.assertNotIn("hand", contact[0]["expected"])
        self.assertFalse(any(r["kind"] == "anchor_measurement" for r in plan["requirements"]))
        obs = {"plan_id": plan["plan_id"], "items": [
            {"id": r["id"], "state": "pass"} for r in plan["requirements"]]}
        self.assertFalse(review_frame(scene, obs)["production_ready"])
        obs["items"] = [{"id": contact[0]["id"], "state": "unknown", "note": "contact cannot be confirmed"}]
        self.assertFalse(review_frame(scene, obs)["production_ready"])

    def test_missing_hidden_quoted_and_negated_visibility_does_not_admit_contact(self):
        for change in (None, "“触唇手指及其与下唇接触处清楚可见”",
                       "触唇手指及其与下唇接触处清楚可见？",
                       "触唇手指及其与下唇接触处不清楚可见"):
            scene = fixture()
            if change is None:
                scene["fields"].pop("occlusion")
            else:
                scene["fields"]["occlusion"]["value"] = change
            with self.subTest(change=change):
                plan = frame_review_plan(scene)
                self.assertFalse(any(r["kind"] == "contact" for r in plan["requirements"]))
                self.assertIn("fields.subjects.a.hand_gesture", plan["coverage"]["uncovered_authored_paths"])
        for hidden in ("不拍嘴唇", "手部不入画", "戴着口罩", "不要手指触碰嘴唇", "手指不可见"):
            scene = fixture()
            scene["goal"] += "，" + hidden
            plan = frame_review_plan(scene)
            self.assertFalse(any(r["kind"] == "contact" for r in plan["requirements"]), hidden)

    def test_layoutless_scope_does_not_invent_face_body_or_nonphoto_checks(self):
        for path, value in (("framing", "近景"), ("framing", "面部特写"),
                            ("style", "水彩画"), ("framing", "“头肩近景”")):
            scene = fixture()
            scene["fields"][path]["value"] = value
            plan = frame_review_plan(scene)
            self.assertFalse(any(r["id"].startswith("literal_portrait") for r in plan["requirements"]))
            self.assertFalse(any(r["kind"] == "contact" for r in plan["requirements"]))

    def test_ambiguous_or_represented_actor_does_not_gain_coverage(self):
        for text in ("两位20岁成年女性", "照片中的一位20岁成年女性",
                     "一位20岁成年女性和另一位女性", "一张人物画像"):
            scene = fixture()
            scene["goal"] = scene["goal"].replace("一位20岁成年女性", text)
            scene["fields"]["subjects.a.appearance"]["value"] = text
            plan = frame_review_plan(scene)
            self.assertFalse(any(r["id"].startswith("literal_portrait") for r in plan["requirements"]), text)
            self.assertFalse(any(r["kind"] == "contact" for r in plan["requirements"]), text)

    def test_explicitly_hidden_or_negated_local_carrier_not_admitted(self):
        scene = fixture()
        scene["fields"]["subjects.a.ornament"]["value"] = "不要发饰"
        scene["fields"]["subjects.a.gaze"]["value"] = "“直视镜头”"
        plan = frame_review_plan(scene)
        for path in ("fields.subjects.a.ornament", "fields.subjects.a.gaze"):
            self.assertFalse(any(r["source"] == path for r in plan["requirements"]))
            self.assertIn(path, plan["coverage"]["uncovered_authored_paths"])

    def test_contradictory_face_crop_does_not_add_shoulder_requirements(self):
        scene = fixture()
        scene["goal"] += "，面部特写"
        plan = frame_review_plan(scene)
        self.assertFalse(any(r["id"].startswith("literal_portrait") for r in plan["requirements"]))
        self.assertFalse(any(r["kind"] == "contact" for r in plan["requirements"]))
