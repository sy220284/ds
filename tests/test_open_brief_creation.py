"""Public creative entry does not require a closed content vocabulary."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from test_adaptive_parameters import cli


class OpenBriefCreation(unittest.TestCase):
    def test_unrecognized_content_does_not_require_confirmation(self):
        for brief in (
            "女生在厨房，踮脚去拿高处的玻璃罐，像突然听见熟悉的声音",
            "一位女生在车站，头部偏转20度，画面如印象派的旧明信片",
            "女生，眼睛仍然看着远方，气氛像从梦里刚醒",
        ):
            with self.subTest(brief=brief):
                rc,report=cli("create",brief,"--count","1")
                self.assertEqual(rc,0,report)
                self.assertEqual(report["delivery_status"],"ready",report.get("questions"))
                row=report["options"][0]
                self.assertEqual(row["scene"]["goal"],brief)
                self.assertIn(brief,row["prompt"])
                self.assertFalse(row["scene"].get("provenance",{}).get("intent_review"))
                rc,compiled=cli("compile","-","--delivery","--require-coordination",data=row["scene"])
                self.assertEqual(rc,0,compiled)
                self.assertEqual(compiled["prompt"],row["prompt"])

    def test_unbound_subjects_do_not_invent_a_roster(self):
        for brief in (
            "旧铜壶，深色桌面，金属冷光，背景压暗",
            "两位朋友正在街边聊天，像一场即兴舞台剧",
            "雨后城市街角，霓虹灯映在玻璃上",
        ):
            with self.subTest(brief=brief):
                rc,report=cli("create",brief,"--count","1")
                self.assertEqual(rc,0,report)
                row=report["options"][0]
                self.assertEqual(report["delivery_status"],"ready")
                self.assertIn(brief,row["prompt"])
                self.assertNotIn("20岁",row["prompt"])
                self.assertFalse(any(k.startswith("subjects.") for k in row["scene"]["fields"]))

    def test_explicit_aesthetic_constraints_survive_and_report_is_selectable(self):
        brief="画幅9:16，人物为主，女生在车站，低机位，陌生质感"
        with TemporaryDirectory() as folder:
            output=Path(folder)/"candidates.json"
            rc,report=cli("create",brief,"--count","3","--out",str(output))
            self.assertEqual(rc,0,report)
            self.assertEqual(report["delivery_status"],"ready")
            saved=json.loads(output.read_text())
            for row in saved["options"]:
                fields=row["scene"]["fields"]
                self.assertEqual(fields["aspect_ratio"]["value"],"9:16")
                self.assertEqual(fields["camera.angle"]["value"],"低机位")
                self.assertIn(brief,row["prompt"])
            self.assertGreaterEqual(len(saved["options"]),2)
            rc,chosen=cli("choose",str(output),"--number","1")
            self.assertEqual(rc,0,chosen)
            rc,compiled=cli("compile","-","--delivery","--require-coordination",data=chosen)
            self.assertEqual(rc,0,compiled)

    def test_real_conflicts_are_not_treated_as_unstructured_prose(self):
        for brief in ("女生，半身，双脚必须入画",
                      "女生在海边，闭眼注视镜头",
                      "女生在车站，镜头向上倾斜，镜头保持水平"):
            with self.subTest(brief=brief):
                rc,report=cli("create",brief)
                self.assertEqual(rc,2,report)
                self.assertNotIn("options",report)

    def test_style_direction_and_create_share_the_open_content_entry(self):
        brief="旧铜壶，深色桌面，像一段被遗忘的记忆"
        rc,result=cli("style-preset","apply","--brief",brief,"--preset","soft-side-light")
        self.assertEqual(rc,0,result)
        self.assertEqual(result["status"],"applied_spec")
        self.assertIn(brief,result["prompt"])
        self.assertEqual(result["direction"],"soft-side-light")

    def test_exact_geometry_is_solved_even_with_unfamiliar_prose(self):
        brief="女生在公园，全身，人物占画高85%，在一种未命名的梦境质感中"
        rc,report=cli("create",brief)
        self.assertEqual(rc,0,report)
        self.assertEqual(report["delivery_status"],"ready")
        row=report["options"][0]
        figure=row["scene"]["fields"]["layout"]["value"]["anchors"][0]
        self.assertAlmostEqual(figure["box"][3],.85)
        self.assertIn(brief,row["prompt"])
        self.assertNotIn("自然电影感写实摄影",row["prompt"])
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=row["scene"])
        self.assertEqual(rc,0,compiled)

    def test_open_content_retains_explicit_closed_set(self):
        brief="旧铜壶，像一段无人能解释的记忆"
        rc,report=cli("create",brief,"--closed-set")
        self.assertEqual(rc,0,report)
        self.assertIn("不额外添加交通工具",report["options"][0]["prompt"])

    def test_creative_defaults_never_supply_person_identity_or_action_content(self):
        for brief in ("女生在海边，半身","女生在厨房，踮脚去拿高处的玻璃罐，像突然听见熟悉的声音"):
            with self.subTest(brief=brief):
                rc,report=cli("create",brief)
                self.assertEqual(rc,0,report)
                row=report["options"][0]
                fields=row["scene"]["fields"]
                self.assertEqual(fields["subjects.a.appearance"]["value"],"女生")
                self.assertNotIn("subjects.a.hair",fields)
                self.assertNotIn("20岁",row["prompt"])
                self.assertNotIn("披肩散发",row["prompt"])
                for axis in ("pose","action","expression","gaze","clothing","hand_gesture","ornament"):
                    self.assertNotIn("subjects.a."+axis,fields)

    def test_agent_structured_brief_uses_open_values_without_content_parsing(self):
        brief={"goal":"夜里，修复一个陌生的机械装置","profile":"portrait","subjects":["a"],
               "fields":{"subjects.a.appearance":{"status":"specified","value":"成年工匠"},
                         "subjects.a.action":{"status":"specified","value":"用光纤针重排细小的旧机械簧片"},
                         "aspect_ratio":{"status":"specified","value":"9:16"},
                         "composition":{"status":"specified","value":"偏右主体，阶梯状负空间"},
                         "style":{"status":"specified","value":"清冷的电影纪实质感"}}}
        with TemporaryDirectory() as folder:
            path=Path(folder)/"brief.json"
            path.write_text(json.dumps(brief,ensure_ascii=False))
            rc,report=cli("create","--brief",str(path))
            self.assertEqual(rc,0,report)
            self.assertEqual(report["delivery_status"],"ready")
            row=report["options"][0]
            for key,value in brief["fields"].items():
                self.assertEqual(row["scene"]["fields"][key]["value"],value["value"])
            self.assertIn("用光纤针重排细小的旧机械簧片",row["prompt"])
            self.assertNotIn("20岁",row["prompt"])
            self.assertNotIn("披肩散发",row["prompt"])

    def test_structured_spec_does_not_call_the_content_extractor(self):
        from unittest.mock import patch
        from ds.create import create_from_spec
        spec={"profile":"scene","goal":"静置的无名物体在暗处",
              "fields":{"aspect_ratio":{"status":"specified","value":"4:5"}}}
        with patch("ds.intent_planner._parse_text",side_effect=AssertionError("content extractor called")):
            result=create_from_spec(spec)
        self.assertEqual(result["delivery_status"],"ready")
        self.assertEqual(result["options"][0]["scene"]["fields"]["aspect_ratio"]["value"],"4:5")

    def test_compiler_does_not_propose_wardrobe_or_context_acting_even_without_new_metadata(self):
        from ds.create import create_portraits
        from ds.compiler import compile_scene
        scene=create_portraits("女生在车站",count=1)["options"][0]["scene"]
        result=compile_scene(scene,delivery=True)
        self.assertTrue(result["ok"],result["issues"])
        ids={r["id"] for r in result["director_plan"]["relations"]}
        self.assertNotIn("portrait.context-attention",ids)
        self.assertNotIn("portrait.context-wardrobe",ids)

    def test_diagonal_composition_does_not_invent_walk(self):
        from ds.visual_director import diagonal_body_plan
        from ds.intent_planner import plan_intent
        scene=plan_intent("女生在公园，全身，对角线构图",_include_choices=False)["candidates"][0]["scene"]
        self.assertIsNone(diagonal_body_plan(scene,propose=True))

    def test_declared_subject_does_not_get_demographics_or_hairstyle(self):
        from ds.person_defaults import complete_identity, preset_fields
        self.assertEqual(complete_identity("女生",goal="女生在旧街"),"女生")
        self.assertEqual(complete_identity("人物",goal="人物在旧街"),"人物")
        scene={"goal":"一位人物在旧街","profile":"portrait","fields":{}}
        defaults=preset_fields({},["subjects.a."],scene)
        self.assertNotIn("subjects.a.hair",defaults)
        self.assertNotIn("20岁",str(defaults))
        self.assertNotIn("女性",str(defaults))

    def test_declared_portrait_visual_defaults_do_not_author_content(self):
        from ds.create import create_portraits
        scene=create_portraits("女生在车站，半身",count=1)["options"][0]["scene"]
        for path,row in scene["fields"].items():
            if path.startswith("subjects."):
                self.assertNotIn(row.get("source"),("default:person","default:atlas-quality-v1"),
                                 (path,row))

    def test_open_vocabulary_examples_are_author_content_not_preset_requests(self):
        for action in ("编织粗麻绳","修补破损陶片","整理散落的图纸","擦拭老唱片",
                       "抱书穿过长廊","给角落盆栽浇水","骑自行车驶过斜坡"):
            brief="一位人物正在"+action+"，侧向光，9:16"
            with self.subTest(action=action):
                rc,report=cli("create",brief,"--count","1")
                self.assertEqual(rc,0,report)
                row=report["options"][0]
                self.assertIn(action,row["prompt"])
                self.assertNotIn("20岁",row["prompt"])
                self.assertNotIn("披肩散发",row["prompt"])
                rc,result=cli("compile","-","--delivery","--require-coordination",data=row["scene"])
                self.assertEqual(rc,0,result)
                self.assertEqual(result["prompt"],row["prompt"])

    def test_unprovable_open_composition_does_not_lock_a_normal_brief(self):
        for brief in ("人物在玻璃温室，侧光，半身", "人物在车站，迈步，人物居中"):
            with self.subTest(brief=brief):
                rc,report=cli("create",brief,"--count","1")
                self.assertEqual(rc,0,report)
                row=report["options"][0]
                self.assertEqual(row["scene"]["goal"],brief)
                self.assertIn(brief,row["prompt"])
                rc,result=cli("compile","-","--delivery","--require-coordination",data=row["scene"])
                self.assertEqual(rc,0,result)
