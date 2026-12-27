"""R1-C: actual author part exclusions + scoped movement interpretation."""
from copy import deepcopy
import json
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.frame_review import frame_review_plan
from ds.portrait_motion import motion_witness
from test_cli import run_cli


BASE = "女生在街道"
def option(text):
    return create_portraits(text, count=1)["options"][0]


def rec(value, **extra):
    return {"status": "specified", "value": value, **extra}


def errors(scene):
    return {i["code"] for i in compile_scene(scene, delivery=True)["issues"] if i["severity"] == "error"}


class MotionEndpointContract(unittest.TestCase):
    def test_original_create_cli_never_delivers_both_feet_and_no_feet(self):
        cli = run_cli("create", BASE+"，倒退着走，不要拍到脚", "--count", "1", "--json")
        self.assertNotEqual(cli.returncode, 0, cli.stdout)
        self.assertIn("FIGURE_SCOPE_CONFLICT", cli.stdout)

    def test_full_anchor_exact_body_exclusions_rejected_on_replay(self):
        scene = option(BASE+"，全身")["scene"]
        for text in ("不要拍到脚", "脚部不入画", "不要左脚出现", "不要腿入画", "不要头部入画", "躯干在画外"):
            with self.subTest(text=text):
                changed = deepcopy(scene)
                changed["fields"]["negative"] = rec(text)
                self.assertIn("FIGURE_SCOPE_CONFLICT", errors(changed))

    def test_goal_only_constraint_and_explicit_typed_aliases(self):
        scene = option(BASE+"，全身")["scene"]
        changed = deepcopy(scene)
        changed["goal"] += "，不要拍到脚"
        self.assertIn("FIGURE_SCOPE_CONFLICT", errors(changed))
        for part in ("subject:a.left_foot", "body:a:right_knee", "a.left_knee", "subjects.a.head"):
            with self.subTest(part=part):
                changed = deepcopy(scene)
                changed["fields"]["framing"] = rec({"description":"全身", "controls":{"excluded":[part]}})
                self.assertIn("FIGURE_SCOPE_CONFLICT", errors(changed))

    def test_actual_hard_motion_endpoint_contract_without_layout(self):
        scene = option(BASE+"，倒退着走")["scene"]
        scene["fields"].pop("layout")
        scene["fields"]["framing"] = rec("平视观察人物动作")
        scene["fields"]["negative"] = rec("不要拍到脚")
        self.assertIn("PORTRAIT_MOTION_ENDPOINT", errors(scene))
        cli = run_cli("compile", "-", "--delivery", "--require-coordination", "--handoff", "--json",
                      data=json.dumps(scene, ensure_ascii=False))
        self.assertNotEqual(cli.returncode, 0, cli.stdout)
        self.assertIn("PORTRAIT_MOTION_ENDPOINT", cli.stdout)

    def test_no_false_conflict_for_non_crop_exclusion_or_quote_or_question(self):
        orig = option(BASE+"，全身")["scene"]
        for text in ("不要脚太亮", "不要脚踝处太暗", "招牌上写着“不要拍到脚”", "不要拍到脚？", "不要脸入画", "不要左手入画"):
            with self.subTest(text=text):
                scene = deepcopy(orig)
                scene["goal"] += "，"+text
                self.assertNotIn("FIGURE_SCOPE_CONFLICT", errors(scene))
        scene=option("女生在木椅上坐着，右手托腮，半身4:5，不要拍到脚")["scene"]
        self.assertFalse(errors(scene))

    def test_face_crop_and_explicit_typed_footwork_have_visible_endpoints(self):
        face = option(BASE+"，面部特写")["scene"]
        face["fields"]["negative"]=rec("不要脸入画")
        with self.subTest(crop="face"):
            self.assertIn("FIGURE_SCOPE_CONFLICT", errors(face))
        half=option(BASE+"，半身")["scene"]
        half["fields"]["negative"]=rec("不要头部入画")
        with self.subTest(crop="half"):
            self.assertIn("FIGURE_SCOPE_CONFLICT", errors(half))
        scene=option(BASE+"，倒退着走")["scene"]
        scene["fields"].pop("layout")
        scene["fields"].pop("subjects.a.action")
        scene["goal"]=BASE
        scene["fields"]["framing"]=rec("平视观察人物动作")
        scene["fields"]["subjects.a.footwork"]=rec("左脚前掌轻触地面")
        scene["fields"]["negative"]=rec("不要拍到脚")
        with self.subTest(crop="footwork"):
            self.assertIn("PORTRAIT_MOTION_ENDPOINT", errors(scene))

    def test_named_footwork_does_not_require_unrelated_sibling(self):
        scene=option(BASE+"，倒退着走")["scene"]
        scene["fields"].pop("layout")
        scene["fields"].pop("subjects.a.action")
        scene["goal"]=BASE
        scene["fields"]["framing"]=rec("只保留动作细节")
        scene["fields"]["subjects.a.footwork"]=rec("左脚前掌轻触地面")
        scene["fields"]["negative"]=rec("不要右脚入画")
        self.assertNotIn("PORTRAIT_MOTION_ENDPOINT", errors(scene))
        scene["fields"]["negative"]=rec("不要左脚入画")
        self.assertIn("PORTRAIT_MOTION_ENDPOINT", errors(scene))

    def test_generic_walk_with_hidden_leg_history_does_not_claim_footfall(self):
        scene=option(BASE+"，行走")["scene"]
        scene["fields"].pop("layout")
        scene["fields"]["framing"]=rec("只保留动作细节")
        scene["fields"]["negative"]=rec("不要脚入画")
        # A hand-authored scene can retain the action without pretending the
        # feet are shown. It has no conflicting whole-figure anchor.
        self.assertFalse(errors(scene))
        path="subjects.a.action"
        self.assertIsNone(motion_witness(path,scene["fields"][path]["value"],scene))

    def test_source_gaze_and_turn_direction_preserved(self):
        scene=option(BASE+"，回头，半身")["scene"]
        scene["fields"]["subjects.a.head_pose"]=rec("头部朝右")
        scene["fields"]["subjects.a.gaze"]=rec("看向右侧")
        report=compile_scene(scene,delivery=True)
        self.assertTrue(report["ok"],report.get("issues"))
        from ds.render.render_service import prepare_render_prompt
        prompt=prepare_render_prompt(report,"compact",None)["prompt"]
        self.assertIn("头部朝右",prompt)
        self.assertIn("看向右侧",prompt)
        self.assertNotIn("朝左回转",prompt)

    def test_current_framing_conflicts_without_layout(self):
        scene=option(BASE+"，全身")["scene"]
        scene["fields"].pop("layout")
        scene["goal"]=BASE
        for framing, exclusion in (
            ("全身","不要拍到脚"),
            ("从头到脚完整入画","不要拍到脚"),
            ("面部特写","不要头部入画"),
            ("半身","不要头部入画"),
            ({"shot":"full_body"},"不要拍到脚"),
            ({"description":"竖幅单人半身，保留近侧眼"},"不要头部入画"),
        ):
            with self.subTest(framing=framing):
                changed=deepcopy(scene)
                changed["fields"]["framing"]=rec(framing)
                changed["fields"]["negative"]=rec(exclusion)
                self.assertIn("FIGURE_SCOPE_CONFLICT",errors(changed))
        for framing, exclusion in (("半身","不要拍到脚"),("面部特写","不要左手入画"),
                                   ("全身","不要脸入画"),("远景","不要拍到脚"),
                                   ("展品上写着“全身”","不要拍到脚")):
            with self.subTest(valid=framing):
                changed=deepcopy(scene)
                changed["fields"]["framing"]=rec(framing)
                changed["fields"]["negative"]=rec(exclusion)
                self.assertNotIn("FIGURE_SCOPE_CONFLICT",errors(changed))

    def test_local_foot_or_knee_not_invented_bilateral(self):
        scene=option(BASE+"，全身")["scene"]
        scene["fields"].pop("layout")
        scene["goal"]=BASE
        scene["fields"]["framing"]=rec("局部动作细节")
        cases=(("脚跟抬起","不要右脚入画",False),
               ("脚尖先落地","不要右脚入画",False),
               ("重心后移","不要右脚入画",False),
               ("左膝弯曲","不要双脚入画",False),
               ("左膝弯曲","不要左腿入画",True),
               ("左脚前掌轻触地面","不要右脚入画",False),
               ("左脚前掌轻触地面","不要左脚入画",True),
               ("脚尖先落地","不要双脚入画",True),
               ({"description":"左脚前掌轻触地面"},"不要双脚入画",True),
               ({"description":"左膝弯曲"},"不要双脚入画",False),
               ("一脚刚落地另一脚脚尖还没离地","不要右脚入画",True))
        for value,exclusion,blocked in cases:
            with self.subTest(value=value,exclusion=exclusion):
                changed=deepcopy(scene)
                changed["fields"]["subjects.a.footwork"]=rec(value)
                changed["fields"]["negative"]=rec(exclusion)
                self.assertEqual("PORTRAIT_MOTION_ENDPOINT" in errors(changed),blocked)

    def test_leg_aliases_and_equivalent_crop_phrase(self):
        scene=option(BASE+"，全身")["scene"]
        for part in ("a.legs","body:a:legs","a.right_leg","body:a:right_leg"):
            with self.subTest(part=part):
                changed=deepcopy(scene)
                changed["fields"]["framing"]=rec({"description":"全身","excluded":[part]})
                self.assertIn("FIGURE_SCOPE_CONFLICT",errors(changed))
        scene["fields"]["negative"]=rec("不要脚在画面中出现")
        self.assertIn("FIGURE_SCOPE_CONFLICT",errors(scene))

    def test_visible_head_pose_rejects_explicit_hidden_head_not_hidden_face(self):
        scene=option(BASE+"，回头，半身")["scene"]
        scene["fields"].pop("layout")
        scene["goal"]=BASE
        scene["fields"]["framing"]=rec("局部动作细节")
        for value in ("回头；具体转向未指定", {"description":"头部朝右"}):
            for hidden in ("raw","typed"):
                with self.subTest(value=value,hidden=hidden):
                    changed=deepcopy(scene)
                    changed["fields"]["subjects.a.head_pose"]=rec(value)
                    if hidden=="raw":
                        changed["fields"]["negative"]=rec("不要头部入画")
                    else:
                        changed["fields"]["framing"]=rec({"description":"只保留躯干","excluded":["subject:a.head"]})
                    self.assertIn("PORTRAIT_MOTION_ENDPOINT",errors(changed))
        scene["fields"]["negative"]=rec("不要脸入画")
        self.assertNotIn("PORTRAIT_MOTION_ENDPOINT",errors(scene))
        scene["fields"]["negative"]=rec("不要头部入画")
        scene["fields"]["subjects.a.head_pose"]=rec("回头",source="default:legacy")
        self.assertNotIn("PORTRAIT_MOTION_ENDPOINT",errors(scene))

    def test_partial_scope_must_support_actual_face_and_upper_anchors(self):
        for crop,parts in (("面部特写",["eyes"]),("半身",["face"])):
            with self.subTest(crop=crop):
                scene=option(BASE+"，"+crop)["scene"]
                scene["fields"]["framing"]=rec({"description":crop,"subject_visibility":{"a":{"mode":"partial","parts":parts}}})
                self.assertIn("FIGURE_SCOPE_CONFLICT",errors(scene))
                scene["fields"].pop("layout")
                self.assertIn("FIGURE_SCOPE_CONFLICT",errors(scene))
        scene=option(BASE+"，面部特写")["scene"]
        scene["fields"]["framing"]=rec({"description":"面部特写","subject_visibility":{"a":{"mode":"partial","parts":["face"]}}})
        self.assertNotIn("FIGURE_SCOPE_CONFLICT",errors(scene))
        # A genuine eye detail anchor does not claim a whole face.
        anchor=scene["fields"]["layout"]["value"]["anchors"][0]
        anchor.update(role="眼部",label="眼部")
        scene["fields"]["framing"]=rec({"description":"眼部特写","subject_visibility":{"a":{"mode":"partial","parts":["eyes"]}}})
        self.assertNotIn("FIGURE_SCOPE_CONFLICT",errors(scene))

    def test_footwork_only_affirmative_side_is_required(self):
        scene=option(BASE+"，全身")["scene"]
        scene["fields"].pop("layout")
        scene["goal"]=BASE
        scene["fields"]["framing"]=rec("局部动作细节")
        scene["fields"]["negative"]=rec("不要右脚入画")
        for text in ("左脚前掌轻触地面，右脚不入画",
                     "左脚前掌轻触地面，不要右脚踢起",
                     "左脚前掌轻触地面，右脚要不要踢起？",
                     "左脚前掌轻触地面，参考图写着“右脚踢起”"):
            with self.subTest(text=text):
                scene["fields"]["subjects.a.footwork"]=rec(text)
                self.assertNotIn("PORTRAIT_MOTION_ENDPOINT",errors(scene))
        scene["fields"]["negative"]=rec("不要双脚入画")
        for text in ("右脚要不要踢起？","不要右脚踢起","未指定","参考图写着“右脚踢起”"):
            with self.subTest(unknown=text):
                scene["fields"]["subjects.a.footwork"]=rec(text)
                self.assertNotIn("PORTRAIT_MOTION_ENDPOINT",errors(scene))

    def test_unrelated_negatives_do_not_cancel_motion_witness(self):
        rows = (
            ("倒退着走，不要奔跑", "前脚掌先触地"),
            ("哈欠打到一半，不要奔跑，半身", "双唇分开但未张到最大"),
            ("哈欠打到一半，不要微笑，半身", "双唇分开但未张到最大"),
            ("哈欠打到一半，不要口罩，半身", "双唇分开但未张到最大"),
        )
        for text, cue in rows:
            with self.subTest(text=text):
                row = option(BASE+"，"+text)
                self.assertIn(cue, row["prompt"])
                self.assertTrue(any(cue in mw["prompt"] for mw in row["policy"]["motion_plan"]))

    def test_matching_negative_and_author_axis_state_remain_protected(self):
        scene = option(BASE+"，倒退着走")["scene"]
        path = "subjects.a.action"
        scene["goal"] += "，不要倒退着走"
        self.assertIsNone(motion_witness(path, scene["fields"][path]["value"], scene))
        scene = option(BASE+"，倒退着走")["scene"]
        scene["fields"]["subjects.a.footwork"]={"status":"unknown","value":None}
        scene["fields"]["subjects.a.body_balance"]=rec("重心保持",source="default:legacy",locked=True)
        witness=motion_witness(path,scene["fields"][path]["value"],scene)
        self.assertIsNotNone(witness)
        self.assertNotIn("footwork",witness["axes"])
        self.assertNotIn("body_balance",witness["axes"])
        self.assertIn("body_orientation",witness["axes"])

    def test_projected_action_witness_does_not_invent_hidden_gesture(self):
        scene=option(BASE+"，奔跑")["scene"]
        scene["fields"]["framing"]=rec({"description":"全身","excluded":["subject:a.left_hand","subject:a.right_hand","subject:a.left_arm"]})
        path="subjects.a.action"
        witness=motion_witness(path,scene["fields"][path]["value"],scene)
        self.assertIsNotNone(witness)
        self.assertIn("footwork",witness["axes"])
        self.assertNotIn("hand_gesture",witness["axes"])

    def test_walking_no_fixed_landing_side_and_turn_does_not_choose_gaze(self):
        row=option(BASE+"，行走，全身")
        self.assertIn("前脚刚踏实，后脚脚跟抬起、前脚掌仍贴地",row["prompt"])
        self.assertIn("重心正向前方支撑脚平稳转移",row["prompt"])
        self.assertNotIn("前脚掌先触地",row["prompt"])
        self.assertFalse(any(s in row["prompt"] for s in ("左脚先","右脚先","脚跟先","脚尖先")))
        w=row["policy"]["motion_plan"][0]
        self.assertEqual(w["phase"], "walking")
        plan=frame_review_plan(row["scene"])
        review_axes={r["expected"]["axis"]:r["expected"]["declared"]
                     for r in plan["requirements"] if r["expected"].get("phase")=="walking"}
        self.assertEqual(review_axes,w["axes"])
        self.assertEqual(set(review_axes),{"footwork","body_balance"})
        row=option(BASE+"，回头，半身")
        self.assertNotIn("视线",row["scene"]["fields"].get("subjects.a.head_pose",{}).get("value",""))
        self.assertNotIn("朝左回转",row["prompt"])
        self.assertNotIn("朝右回转",row["prompt"])


if __name__=="__main__":
    unittest.main()
