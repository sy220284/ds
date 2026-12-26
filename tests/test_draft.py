"""Synthetic onboarding contracts for a draft with no invented decisions."""

import copy
import unittest

from ds.compiler import compile_scene, validate_scene
from ds.draft import DraftError, build_draft
from ds.workflow import revise_scene

UNKNOWN = {"status": "unknown", "value": None}


def supplied(value, **attrs):
    return {"status": "specified", "value": value, **attrs}


class DraftTests(unittest.TestCase):
    def test_partial_portrait_keeps_authored_values_and_locks(self):
        brief = {
            "goal": "先看递伞，再看人物之间的关系。",
            "profile": "portrait",
            "subjects": ["a", "b"],
            "fields": {
                "scene": supplied("虚构的雨后公交站"),
                "subjects.a.appearance": supplied(
                    "左眉尾一点浅痣", source="角色卡", locked=True
                ),
                "subjects.a.hair": supplied("深褐色长发", locked=True),
            },
            "refs": [{"id":"r-a","role":"identity","subject":"a","path":"missing-local-ref.png"}],
            "prepare": ["subjects.a.action", "camera.focus_distance_m"],
        }
        old = copy.deepcopy(brief)
        plan = build_draft(brief)
        draft = plan["scene"]
        self.assertFalse(plan["ready"])
        self.assertTrue(validate_scene(draft)["ok"])
        self.assertFalse(compile_scene(draft)["ok"])
        self.assertEqual(draft["refs"], brief["refs"])
        self.assertEqual(draft["fields"]["subjects.a.appearance"], brief["fields"]["subjects.a.appearance"])
        self.assertNotIn("subjects.a.gaze", draft["fields"])
        self.assertEqual(draft["fields"]["subjects.b.appearance"]["value"], "20岁女性")
        self.assertEqual(draft["fields"]["interaction"], UNKNOWN)
        self.assertEqual(draft["fields"]["subjects.a.action"], UNKNOWN)
        self.assertNotIn("subjects.a.mouth_expression", draft["fields"])
        self.assertNotIn("subjects.b.action", draft["fields"])
        self.assertNotIn("layout", draft["fields"])
        tasks = {item["path"]: item for item in plan["next"]}
        self.assertNotIn("subjects.a.gaze", tasks)
        self.assertEqual(next(r for r in plan["dimension_coverage"]["dimensions"] if r["dimension"] == "gaze")["state"], "unknown")
        self.assertNotIn("subjects.b.appearance", tasks)
        self.assertFalse(tasks["subjects.a.action"]["required"])
        self.assertEqual(tasks["subjects.a.action"]["action"], "fill_optional")
        priorities = [item["required"] for item in plan["next"]]
        self.assertEqual(priorities, sorted(priorities, reverse=True))
        prepared = build_draft({**draft, "prepare": ["subjects.a.gaze"]})["scene"]
        revised = revise_scene(prepared, {"subjects.a.gaze":{"target":"伞柄"}})
        self.assertEqual(revised["fields"]["subjects.a.gaze"], supplied({"target":"伞柄"}))
        self.assertEqual(brief,old)

    def test_explicit_empty_people_are_not_filled(self):
        out = build_draft({"goal":"静候一个人","profile":"portrait","subjects":[]})
        self.assertFalse(out["ready"])
        self.assertFalse(any(k.startswith("subjects.") for k in out["scene"]["fields"]))
        self.assertEqual(out["next"][0]["path"], "subjects")
        self.assertEqual(out["next"][0]["action"], "declare_subjects")

    def test_product_identity_is_required_even_when_material_and_texture_ready(self):
        brief = {
            "goal": "突出杯口和釉面的轻微反光",
            "profile": "product",
            "fields": {"scene":supplied("素灰桌面"),"material":supplied("陶"),"texture":supplied("釉面")},
        }
        out = build_draft(brief)
        self.assertEqual(out["scene"]["fields"]["product"],UNKNOWN)
        self.assertIn("product",out["coverage"]["required"])
        self.assertFalse(out["ready"])
        self.assertIn("product",out["coverage"]["missing"])
        self.assertFalse(any(k.startswith("subjects.") for k in out["scene"]["fields"]))

    def test_complete_scene_is_ready_and_keeps_explicit_na(self):
        brief = {"goal":"先看到门口的光带","profile":"scene","prepare":["motion"],"fields":{
            "scene":supplied("空走廊"),"composition":supplied("纵深居中"),"framing":supplied("全景"),
            "aspect_ratio":supplied("3:2"),"palette":supplied("冷灰和暖白"),"style":supplied("纪实"),
            "light":supplied("左前方窗光"),"aesthetics":{"status":"not_applicable"},
            "material":supplied("砖墙"),"texture":supplied("粗颗粒"),
            "camera.lens_mm":supplied(35),"camera.angle":supplied("平视"),
        }}
        out = build_draft(brief)
        self.assertTrue(out["ready"])
        self.assertTrue(compile_scene(out["scene"])["ok"])
        self.assertEqual(out["scene"]["fields"]["aesthetics"],{"status":"not_applicable"})
        self.assertEqual([i["path"] for i in out["next"]],["motion"])
        self.assertFalse(out["next"][0]["required"])

    def test_existing_authored_subject_remains_when_no_subject_list_present(self):
        out = build_draft({"goal":"交互肖像","profile":"portrait","fields":{
            "subjects.01.hair":supplied("长发"),"subjects.01.appearance":supplied("深棕眼睛"),
        },"prepare":["subjects.01.mouth_expression"]})
        self.assertNotIn("subjects",out["coverage"]["missing"])
        self.assertEqual(out["scene"]["fields"]["subjects.01.mouth_expression"],UNKNOWN)
        self.assertNotIn("subjects.01.pose",out["scene"]["fields"])

    def test_delivery_validator_marks_pending_optional_as_a_single_required_task(self):
        class Delivery:
            def __bool__(self):
                return False

            def __call__(self, scene):
                report = validate_scene(scene, strict=True)
                return {**report, "ok":False, "issues":report["issues"] + [{
                    "severity":"error", "code":"DELIVERY_NEEDS_MOTION", "path":"motion",
                    "message":"该交付类型需说明动作。",
                }]}

        out = build_draft({"goal":"交付动作示例","profile":"scene","prepare":["motion"]},
                          delivery_validator=Delivery())
        self.assertEqual(out["readiness"],"delivery")
        self.assertFalse(out["ready"])
        self.assertEqual([item for item in out["next"] if item["path"]=="motion"], [{
            "path":"motion", "label":"快门与动感", "code":"DELIVERY_NEEDS_MOTION",
            "action":"resolve_issue", "required":True, "message":"该交付类型需说明动作。",
        }])

    def test_filling_scaffolded_product_and_portrait_reaches_ready(self):
        for profile in ("product","portrait"):
            with self.subTest(profile=profile):
                brief = {"goal":"让主体和空间都可辨认", "profile":profile}
                if profile == "portrait":
                    brief["subjects"] = ["a"]
                    brief["fields"] = {"subjects.a.appearance":supplied("深棕眼睛",locked=True)}
                start = build_draft(brief)
                values = {
                    "product":"白釉陶杯", "scene":"靠窗处的灰桌面", "framing":"中景", "composition":"居中并保留右侧空间",
                    "aspect_ratio":"4:5", "palette":"灰白", "style":"自然纪实", "light":"左侧窗光",
                    "material":"陶土", "texture":"微反光表面", "camera.angle":"平视", "camera.lens_mm":50,
                    "aesthetics":"简洁、留白", "subjects.a.hair":"深褐色长发", "subjects.a.clothing":"素布上衣",
                    "subjects.a.pose":"侧身倚靠桌边", "subjects.a.expression":"眉眼放松", "subjects.a.gaze":"视线落向左窗",
                }
                revised = revise_scene(start["scene"], {p:values[p] for p in start["coverage"]["missing"]})
                settled = build_draft(revised)
                self.assertTrue(settled["ready"])
                self.assertTrue(compile_scene(settled["scene"])["ok"])
                if profile == "portrait":
                    self.assertTrue(settled["scene"]["fields"]["subjects.a.appearance"]["locked"])

    def test_invalid_shapes_are_not_silent_guesses_or_changes(self):
        for brief, code in (
            ({"goal":"x","profile":"portrait","subjects":["X"]},"draft_invalid_subjects"),
            ({"goal":"x","profile":"portrait","subjects":["a", "a"]},"draft_invalid_subjects"),
            ({"goal":"x","profile":"portrait","subjects":["a"],"fields":{"subjects.b.hair":supplied("深色长发")}},
             "draft_subject_conflict"),
            ({"goal":"x","profile":"portrait","prepare":["subjects.b.mouth_expression"]},"draft_subject_conflict"),
            ({"goal":"x","profile":"scene","prepare":["camera.made_up"]},"draft_invalid_prepare"),
            ({"goal":"x","profile":"portrait","fields":{"subjects.a.hair":{"status":"unknown","locked":True}}},
             "draft_invalid_scene"),
        ):
            with self.subTest(brief=brief), self.assertRaises(DraftError) as failure:
                build_draft(brief)
            self.assertEqual(failure.exception.code,code)

    def test_authored_reference_records_are_not_modified_in_place(self):
        brief = {"goal":"构图探索","profile":"scene",
                 "refs":[{"id":"local","path":"/not/a/real/image","role":"composition"}]}
        out = build_draft(brief)
        out["scene"]["refs"][0]["path"] = "another"
        self.assertEqual(brief["refs"][0]["path"],"/not/a/real/image")


if __name__ == "__main__":
    unittest.main()
