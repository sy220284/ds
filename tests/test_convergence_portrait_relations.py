"""One physical frame: named light roles and actual visible receivers."""
import unittest
from test_visual_director_flow import fixture, compile_style, call
from ds.visual_director import build_visual_director


class PortraitRoleTests(unittest.TestCase):
    def test_main_light_conflicts_rejected_on_real_cli(self):
        for light in ("剪影＋正面柔光", "剪影＋强正面柔光", "蝴蝶光；伦勃朗光", "正面柔光；侧光分割"):
            with self.subTest(light=light):
                spec = fixture(light=light)
                receipt = call("compile", "-", "--delivery", data=spec, expected=2)
                self.assertTrue(any(row["code"] == "GOAL_LITERAL_CONFLICT" and row["path"]=="fields.light"
                                    for row in receipt["issues"]), receipt)

    def test_rembrandt_plus_negative_fill_preserves_both_on_real_cli(self):
        for value in ("伦勃朗光；负补光", "伦勃朗光；强负补光"):
            spec = fixture(light=value)
            receipt = compile_style(spec, "unified")
            self.assertIn("三角亮面", receipt["prompt"])
            self.assertIn("减少暗侧环境反光", receipt["prompt"])
            self.assertIn(value, receipt["prompt"])

    def test_back_face_visibility_and_no_invented_face_marks(self):
        spec = fixture(light="伦勃朗光", **{"subjects.a.body_orientation":"背对镜头"})
        plan = build_visual_director(spec)
        self.assertNotIn("三角亮面", "".join(row["cue"] or "" for row in plan["relations"]))
        unresolved = call("compile", "-", "--delivery", data=spec, expected=2)
        self.assertTrue(any(row["path"]=="fields.light" and "未确认" in row["message"]
                            for row in unresolved["issues"]), unresolved["issues"])
        spec["fields"]["subjects.a.head_pose"] = {"status":"specified","value":"脸完全不可见"}
        receipt = call("compile", "-", "--delivery", data=spec, expected=2)
        self.assertTrue(any(row["path"]=="fields.light" for row in receipt["issues"]), receipt)
        spec["fields"]["subjects.a.head_pose"]["value"] = "回头看向镜头"
        receipt = compile_style(spec, "unified")
        self.assertIn("三角亮面", receipt["prompt"])

    def test_bald_hair_motion_conflict_on_real_cli(self):
        for motion in ("头发随风飘动", "头发被风吹得剧烈飞扬"):
            spec = fixture(**{"subjects.a.hair":"光头", "subjects.a.hair_style":motion})
            receipt = call("compile", "-", "--delivery", data=spec, expected=2)
            self.assertTrue(any(row["path"]=="fields.subjects.a.hair" and row["code"]=="GOAL_LITERAL_CONFLICT"
                                for row in receipt["issues"]), receipt["issues"])

    def test_no_conflict_from_quote_or_different_typed_receiver(self):
        spec = fixture(light="伦勃朗光")
        spec["goal"] = '清冷肖像，背景招牌写着“蝴蝶光＋剪影”'
        receipt = compile_style(spec)
        self.assertIn("三角亮面", receipt["prompt"])
        self.assertIn("“蝴蝶光＋剪影”", receipt["prompt"])
        spec = fixture(light={"lights":[
            {"id":"person", "role":"key","target":{"kind":"subject","id":"a"},
             "azimuth_deg":-55,"elevation_deg":35},
            {"id":"background", "role":"key","target":{"kind":"background"},
             "azimuth_deg":0,"elevation_deg":45},
        ]})
        receipt = compile_style(spec)
        self.assertTrue(receipt["ok"])

    def test_actual_create_preserves_auxiliary_and_planning_rejects_conflict(self):
        from test_visual_director_context import first
        row = first("女生在花园，伦勃朗光，负补光，半身近景")
        self.assertIn("三角亮面", row["prompt"])
        self.assertIn("减少暗侧环境反光", row["prompt"])
        for text in ("女生在花园，剪影＋正面柔光", "女生在花园，蝴蝶光＋伦勃朗光",
                     "女生在花园，光头，头发随风飘动"):
            report = call("create", text, data=None, expected=2)
            self.assertFalse(report["ok"])

    def test_named_half_body_preserves_atlas_face_mechanism_without_distance_label(self):
        spec = fixture(light="蝴蝶光", framing="半身")
        receipt = compile_style(spec, "unified")
        self.assertIn("鼻下短影居中", receipt["prompt"])

    def test_shorthand_rembrandt_plus_auxiliary_is_not_unresolved_prose(self):
        from test_visual_director_context import first
        row = first("女生在花园，伦勃朗＋负补光，半身近景")
        self.assertIn("伦勃朗＋负补光", row["prompt"])
        self.assertIn("三角亮面", row["prompt"])
        self.assertIn("减少暗侧环境反光", row["prompt"])


    def test_back_orientation_with_explicit_face_visibility_is_compatible(self):
        spec = fixture(light="伦勃朗光",
                       framing={"description":"头肩近景","visible":["subject:a.face"]},
                       **{"subjects.a.body_orientation":"背对镜头"})
        receipt = compile_style(spec, "unified")
        self.assertIn("三角亮面", receipt["prompt"])

    def test_strength_qualified_wind_is_same_fact_for_direction_and_conflicts(self):
        spec = fixture(**{"subjects.a.hair":"头发被风吹得剧烈飞扬"})
        row = next((r for r in build_visual_director(spec)["relations"]
                    if r["id"]=="portrait.hair-rhythm" and r["status"]=="ready"), None)
        self.assertIsNotNone(row)
        receipt = compile_style(spec, "unified")
        self.assertIn("头发被风吹得剧烈飞扬", receipt["prompt"])
        self.assertIn(row["cue"], receipt["prompt"])

    def test_receiver_equivalent_camera_orientation_and_hidden_face_rejected(self):
        for axis, phrase in (("body_orientation","背对相机"),
                             ("body_orientation","背向镜头"),
                             ("head_pose","面部不可见")):
            with self.subTest(axis=axis, phrase=phrase):
                spec=fixture(light="伦勃朗光", **{"subjects.a."+axis:phrase})
                plan=build_visual_director(spec)
                self.assertNotIn("三角亮面", "".join(row["cue"] or "" for row in plan["relations"]))
                report=call("compile","-","--delivery",data=spec,expected=2)
                self.assertTrue(any(r["path"]=="fields.light" and r["code"]=="GOAL_LITERAL_CONFLICT"
                                    for r in report["issues"]),report["issues"])

    def test_named_light_conjunction_uses_same_roles_and_keeps_original(self):
        for separator in ("与","和"):
            spec=fixture(light=f"剪影{separator}强正面柔光")
            report=call("compile","-","--delivery",data=spec,expected=2)
            self.assertTrue(any(r["path"]=="fields.light" and "强正面柔光" in r["values"]
                                for r in report["issues"]),report["issues"])
            value=f"伦勃朗光{separator}强负补光"
            spec=fixture(light=value)
            receipt=compile_style(spec,"unified")
            self.assertIn(value,receipt["prompt"])
            self.assertIn("三角亮面",receipt["prompt"])
            self.assertIn("减少暗侧环境反光",receipt["prompt"])

    def test_conjunction_scope_and_affirmative_face_visibility(self):
        for text in ("招牌写着“剪影与强正面柔光”", "不要剪影和强正面柔光",
                     "背景剪影与人物强正面柔光"):
            spec=fixture(light="伦勃朗光")
            spec["goal"]=text
            report=compile_style(spec,"unified")
            self.assertTrue(report["ok"])
        for value in ('背景剪影与人物强正面柔光','不要剪影和强正面柔光',
                      '招牌写着“剪影与强正面柔光”'):
            receipt=compile_style(fixture(light=value),"unified")
            self.assertIn(value,receipt["prompt"])
        # 和 inside the already-known 阴影柔和 token is not a separator.
        receipt=compile_style(fixture(light="正面柔光和阴影柔和"),"unified")
        self.assertIn("两颊受光接近",receipt["prompt"])
        spec=fixture(light="伦勃朗光",
                     framing={"description":"头肩近景","visible":["subject:a.face"]},
                     **{"subjects.a.body_orientation":"背向相机"})
        self.assertIn("三角亮面",compile_style(spec,"unified")["prompt"])

    def test_shared_wind_cause_and_motion_combinations(self):
        for motion in ("头发被风吹起","头发被风吹散","头发在风中剧烈飞扬"):
            with self.subTest(motion=motion):
                bald=fixture(**{"subjects.a.hair":"光头","subjects.a.hair_style":motion})
                report=call("compile","-","--delivery",data=bald,expected=2)
                self.assertTrue(any(r["path"]=="fields.subjects.a.hair" and motion in r["values"]
                                    for r in report["issues"]),report["issues"])
                visible=fixture(**{"subjects.a.hair":"披肩散发","subjects.a.hair_style":motion})
                receipt=compile_style(visible,"unified")
                self.assertIn(motion,receipt["prompt"])
                self.assertIn("portrait.hair-rhythm",{r["id"] for r in receipt["director_plan"]["relations"]})

    def test_equivalent_back_fact_withholds_ordinary_face_defaults(self):
        from ds.composition_policy import classify_scene, propose_defaults
        spec={"profile":"portrait","goal":"女生在花园","fields":{
            "scene":{"status":"specified","value":"花园"},
            "subjects.a.appearance":{"status":"specified","value":"女性"},
            "subjects.a.body_orientation":{"status":"specified","value":"背向镜头"},
            "framing":{"status":"specified","value":"半身"},
        }}
        self.assertEqual(classify_scene(spec)["role"],"back_view")
        defaults, _, _ = propose_defaults(spec,candidate_family="waist")
        self.assertNotIn("subjects.a.skin_finish",defaults)
