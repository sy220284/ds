"""Actual CLI tests for source-preserving figure geometry and manual admission."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli
from test_shot_options import BRIEF, WIDE
from test_handoff_receipt import scene as receipt_scene, digest
from test_compiler import field


def cli(*args, scene=None):
    p = run_cli(*args, "--json", data=json.dumps(scene, ensure_ascii=False))
    return p.returncode, json.loads(p.stdout)


def selected():
    rc, scene = cli("shot-options", "-", "--select", WIDE, scene=json.loads(BRIEF.read_text()))
    assert rc == 0, scene
    return scene


def strict(scene, style="compact"):
    return cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", style, scene=scene)


def observed(metric, value, state="pass"):
    return {"id": "layout.measure:figure:"+metric, "state": state, "measured": value}


def observation(scene, items, previous=None):
    rc, plan = cli("frame-review", "-", "--measure-figures", scene=scene)
    assert rc == 0, plan
    def payload(records):
        return {"plan_id":plan["plan_id"], "items":records}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"current.json"
        path.write_text(json.dumps(payload(items), ensure_ascii=False))
        args = ["frame-review","-","--measure-figures","--observed",str(path)]
        if previous is not None:
            old = Path(tmp)/"previous.json"
            old.write_text(json.dumps(payload(previous), ensure_ascii=False))
            args.extend(["--previous",str(old)])
        return cli(*args,scene=scene)


class AtlasGeometryGuard(unittest.TestCase):
    def test_required_full_figure_rejects_exact_partial_crop_and_endpoint_negation(self):
        for framing in (
            {"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}},
            {"description":"仅保留上方部分","excluded":["subject:a.feet"]},
            "半身，保留手和脸",
            {"shot":"headshot"},
            {"shot":"half_body"},
            {"controls":{"scale":"waist_up"}},
        ):
            with self.subTest(framing=framing):
                scene=selected()
                scene["fields"]["framing"]=field(framing)
                rc,out=strict(scene)
                self.assertEqual(rc,2,out)
                self.assertIsNone(out["prompt"])
                self.assertIn("FIGURE_SCOPE_CONFLICT",{i["code"] for i in out["issues"]})
                rc,review=cli("frame-review","-","--measure-figures",scene=scene)
                self.assertEqual(rc,2,review)
                self.assertNotIn("requirements",review)

    def test_pr23_all_full_figure_aliases_keep_actual_visible_geometry(self):
        for role in ("全身","人物全身","人物尺度标尺","全身人物","完整人物","全身人像"):
            with self.subTest(role=role):
                s=selected()
                s["fields"]["layout"]["value"]["anchors"][0].update(label="旅行者",role=role)
                rc,out=strict(s)
                self.assertEqual(rc,0,out)
                self.assertIn("旅行者：轮廓中心靠左侧三分线",out["prompt"])
                self.assertIn("完整人物为极小尺度落点，从头到脚入画",out["prompt"])
                box=s["fields"]["layout"]["value"]["anchors"][0]["box"]
                self.assertTrue(any(t["path"]=="fields.layout.value.anchors.0.box" and t["value"]==box
                                    for t in out["prompt_projection"]["semantic_trace"]))
                rc,plan=cli("frame-review","-","--measure-figures",scene=s)
                self.assertEqual(rc,0,plan)
                measurements=[r["expected"] for r in plan["requirements"] if r["kind"]=="anchor_measurement"]
                self.assertEqual(len(measurements),3)
                self.assertEqual({r["anchor"] for r in measurements},{"figure"})
                self.assertEqual({r["metric"]:r["target"] for r in measurements},
                    {"center_x":box[0]+box[2]/2,"center_y":box[1]+box[3]/2,"height_fraction":box[3]})

    def test_offscreen_project_preserve_source_and_locked_identity(self):
        for framing in (
            {"subject_visibility":{"a":{"mode":"offscreen"}}},
            {"excluded":["subject:a"]},
            {"controls":{"excluded":["subject:a"]}},
        ):
            with self.subTest(framing=framing):
                s=receipt_scene();s["goal"]="摄影棚的静态场景"
                s["fields"]["composition"]=field("空旷摄影棚")
                s["fields"]["framing"]=field(framing)
                s["production"].pop("reference_edits")
                before=deepcopy(s)
                for style in ("compact","full","legacy"):
                    rc,out=strict(s,style)
                    self.assertEqual(rc,0,out)
                    self.assertEqual(before,out["scene"])
                    for absent in ("头顶和脚底分别","取景尺度：","成年女性"):
                        self.assertNotIn(absent,out["prompt"])
                    self.assertTrue(any(row["path"]=="fields.layout.value.anchors" for row in out["frame_projection"]["omitted"]))
                rc,receipt=cli("compile","-","--delivery","--require-coordination","--prompt-style","compact","--handoff",scene=s)
                self.assertEqual(rc,0,receipt)
                self.assertEqual(receipt["source_scene_sha256"],digest(before))
                self.assertEqual(receipt["author_constraints"]["locked_fields"]["subjects.a.appearance"],before["fields"]["subjects.a.appearance"])
                rc,review=cli("frame-review","-",scene=s)
                self.assertEqual(rc,0,review)
                self.assertFalse(any(row["kind"]=="anchor_measurement" for row in review["requirements"]))
                rc,review=cli("frame-review","-","--measure-figures",scene=s)
                self.assertEqual(rc,2,review)
                self.assertEqual(review["error"]["code"],"FRAME_REVIEW_INVALID_MEASUREMENT")

    def test_offscreen_hard_required_visible_body_remains_conflicted(self):
        s=receipt_scene();s["goal"]="摄影棚的静态场景"
        s["fields"]["composition"]=field("空旷摄影棚")
        s["production"].pop("reference_edits")
        for token in ("subject:a.hands","anchor:person"):
            with self.subTest(token=token):
                s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"offscreen"}},"visible":[token]})
                rc,out=strict(s)
                self.assertEqual(rc,2,out)
                self.assertFalse(out["prompt"])
                self.assertIn("FRAME_VISIBILITY_CONFLICT",{i["code"] for i in out["issues"]})

    def test_direct_legacy_exclusion_and_required_anchor_keep_canonical_diagnostic(self):
        s=receipt_scene();s["goal"]="摄影棚的静态场景"
        s["fields"]["composition"]=field("空旷摄影棚")
        s["production"].pop("reference_edits")
        for framing in (
            {"excluded":["subject:a"],"visible":["anchor:person"]},
            {"controls":{"excluded":["subject:a"],"visible":["anchor:person"]}},
        ):
            with self.subTest(framing=framing):
                s["fields"]["framing"]=field(framing)
                rc,out=strict(s)
                self.assertEqual(rc,2,out)
                self.assertFalse(out["prompt"])
                issue=next(i for i in out["issues"] if i["severity"]=="error")
                self.assertEqual(issue["code"],"LAYOUT_CONTROL_VISIBILITY_CONFLICT")
                self.assertEqual(issue["path"],"fields.framing.value.excluded")

    def test_legal_partial_anchor_and_distinct_actor_do_not_claim_wrong_full_box(self):
        s=selected()
        s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}})
        s["fields"]["layout"]["value"]["anchors"][0].update(label="人物双手",role="双手")
        rc,out=strict(s)
        self.assertEqual(rc,0,out)
        self.assertNotIn("从头到脚入画",next(line for line in out["prompt"].splitlines() if line.startswith("布局与保护：")))
        rc,review=cli("frame-review","-","--measure-figures",scene=s)
        self.assertEqual(rc,2,review)
        self.assertEqual(review["error"]["code"],"FRAME_REVIEW_INVALID_MEASUREMENT")

        s=selected()
        for path,row in list(s["fields"].items()):
            if path.startswith("subjects.a."):
                s["fields"][path.replace("subjects.a.","subjects.b.")]=deepcopy(row)
        s["fields"]["interaction"]=field("两人各自处于已声明位置")
        s["fields"]["framing"]=field({"subject_visibility":{"b":{"mode":"partial","parts":["hands"]}}})
        s["fields"]["layout"]["value"]["anchors"].append({"id":"hand-b","subject":"b","label":"人物 b 的双手","role":"双手","keep":True,"box":[.7,.4,.15,.13]})
        rc,out=strict(s)
        self.assertEqual(rc,0,out)
        layout=next(line for line in out["prompt"].splitlines() if line.startswith("布局与保护："))
        self.assertEqual(layout.count("从头到脚入画"),1)
        self.assertIn("双手",layout)
        self.assertNotIn("从头到脚入画",layout.split("双手",1)[1])
        rc,review=cli("frame-review","-","--measure-figures",scene=s)
        self.assertEqual(rc,0,review)
        self.assertEqual({r["expected"]["anchor"] for r in review["requirements"] if r["kind"]=="anchor_measurement"},{"figure"})

    def test_global_typed_crop_does_not_bind_background_full_actor_in_mixed_frame(self):
        scene=selected()
        scene["goal"]="前景人物和远处行人的空间关系"
        for path,row in list(scene["fields"].items()):
            if path.startswith("subjects.a."):
                scene["fields"][path.replace("subjects.a.","subjects.b.")]=deepcopy(row)
        scene["fields"]["negative"]=field("无文字")
        scene["fields"]["interaction"]=field("主体 b 在前景，主体 a 在远处，各自保留对应位置")
        scene["fields"]["composition"]=field("近侧 b 为主，远侧完整 a 为次")
        scene["fields"]["layout"]["value"]["anchors"][0].update(label="远处完整单人",box=[.15,.44,.035,.12])
        scene["fields"]["layout"]["value"]["anchors"].append(
            {"id":"near","label":"前景近侧人物胸部以上","role":"半身","subject":"b","box":[.38,.1,.4,.7],"keep":True})
        scene["fields"]["layout"]["value"]["attention"]=["near","figure"]
        framing={"shot":"half_body","subject_visibility":{"a":{"mode":"full"},"b":{"mode":"partial","parts":["face","hair","shoulders","torso","arms"]}}}
        scene["fields"]["framing"]=field(framing)
        rc,out=strict(scene)
        self.assertEqual(rc,0,out)
        self.assertEqual(out["scene"],scene)
        layout=next(line for line in out["prompt"].splitlines() if line.startswith("布局与保护："))
        self.assertIn("主体 a的远处完整单人：",layout)
        self.assertIn("完整人物为极小尺度落点，从头到脚入画",layout)
        self.assertIn("主体 b的前景近侧人物胸部以上：",layout)
        self.assertNotIn("从头到脚入画",layout.split("主体 b的前景近侧人物胸部以上：",1)[1])
        self.assertTrue(any(t["path"]=="fields.layout.value.anchors.0.box" and t["value"]==[.15,.44,.035,.12]
                            for t in out["prompt_projection"]["semantic_trace"]))
        rc,review=cli("frame-review","-","--measure-figures",scene=scene)
        self.assertEqual(rc,0,review)
        self.assertEqual({r["expected"]["anchor"] for r in review["requirements"] if r["kind"]=="anchor_measurement"},{"figure"})

        # The global shot is not assigned to both actors, but a direct
        # per-actor crop/end-point exclusion still conflicts with its own box.
        with_partial=deepcopy(scene)
        with_partial["fields"]["framing"]["value"]["subject_visibility"]["a"]={"mode":"partial","parts":["hands"]}
        rc,out=strict(with_partial)
        self.assertEqual(rc,2,out)
        self.assertIn("FIGURE_SCOPE_CONFLICT",{i["code"] for i in out["issues"]})
        with_exclusion=deepcopy(scene)
        with_exclusion["fields"]["framing"]["value"]["excluded"]=["subject:a.feet"]
        rc,out=strict(with_exclusion)
        self.assertEqual(rc,2,out)
        self.assertIn("FIGURE_SCOPE_CONFLICT",{i["code"] for i in out["issues"]})

        # Once b is explicitly offscreen the unowned shot has a unique
        # visible actor again. It cannot describe a retained full-body box.
        one_visible=deepcopy(scene)
        one_visible["fields"]["framing"]["value"]["subject_visibility"]["b"]={"mode":"offscreen"}
        rc,out=strict(one_visible)
        self.assertEqual(rc,2,out)
        self.assertIn("FIGURE_SCOPE_CONFLICT",{i["code"] for i in out["issues"]})

    def test_quote_question_and_actual_literal_scale_distinguished(self):
        s=selected();s["fields"].pop("layout")
        for text in ("墙面牌子写着“示例，人物从头到脚只占画高12%。”","人物全身占画高12%，还是18%？",
                     "人物全身占画高5%，或8%。","人物全身占画高5%，或人物全身占画高8%。"):
            with self.subTest(text=text):
                s["fields"]["framing"]=field(text)
                rc,out=strict(s)
                self.assertEqual(rc,0,out)
                self.assertNotIn("取景尺度：",out["prompt"])
        s["fields"]["framing"]=field("牌子写着“示例，人物从头到脚只占画高12%。”；人物全身占画高18%。")
        rc,out=strict(s)
        self.assertEqual(rc,0,out)
        self.assertIn("取景尺度：人物仅占画高18%",out["prompt"])
        self.assertNotIn("取景尺度：人物仅占画高12%",out["prompt"])
        for text in ("人物全身占画高5%，背景用红色或蓝色。", "人物全身占画高5%，背景占比30%或40%。"):
            with self.subTest(text=text):
                s["fields"]["framing"]=field(text)
                rc,out=strict(s)
                self.assertEqual(rc,0,out)
                self.assertIn("取景尺度：人物仅占画高5%",out["prompt"])

    def test_impossible_height_center_never_yields_correction(self):
        s=selected()
        for h,cy in ((0,.67),(.8,.1),(.8,.95)):
            with self.subTest(h=h,cy=cy):
                rc,out=observation(s,[observed("height_fraction",h),observed("center_y",cy),observed("center_x",.25)])
                self.assertEqual(rc,2,out)
                self.assertEqual(out["status"],"failed")
                self.assertNotIn("correction_prompt",out)
                self.assertIn("figure",out["measurement_review"])
                self.assertTrue(all("correction" not in row.get("measurement",{}) for row in out["results"]))

    def test_invalid_previous_never_compared_as_real_measurement(self):
        s=selected()
        prior=[observed("height_fraction",0),observed("center_y",.67),observed("center_x",.25)]
        current=[observed("height_fraction",.22),observed("center_y",.67),observed("center_x",.25)]
        rc,out=observation(s,current,previous=prior)
        self.assertEqual(rc,2,out)
        comparison=out["comparison"]
        self.assertTrue(comparison["pause_correction"])
        self.assertNotIn("correction_prompt",out)
        self.assertIn("layout.measure:figure:height_fraction",comparison["missing"])
        self.assertNotIn("layout.measure:figure:height_fraction",comparison["change_in_error_percentage_points"])

    def test_protected_observed_height_not_overwritten_by_center_only_correction(self):
        s=selected()
        rc,out=observation(s,[observed("height_fraction",.13),observed("center_y",.585),observed("center_x",.3333)])
        self.assertEqual(rc,2,out)
        prompt=out["correction_prompt"]
        # The measured 13% height is already within tolerance. Center-only
        # correction must keep it and not instruct a 12% size via endpoints.
        self.assertIn("高度占画高保持在13.00%",prompt)
        self.assertIn("头顶距画面上边缘60.17%",prompt)
        self.assertIn("脚底距上边缘73.17%",prompt)
        self.assertNotIn("脚底距上边缘72.67%",prompt)

    def test_impossible_current_review_pauses_comparison_without_numeric_rank(self):
        s=selected()
        prior=[observed("height_fraction",.22),observed("center_y",.67),observed("center_x",.25)]
        current=[observed("height_fraction",.8),observed("center_y",.1),observed("center_x",.25)]
        rc,out=observation(s,current,previous=prior)
        self.assertEqual(rc,2,out)
        self.assertTrue(out["comparison"]["pause_correction"])
        self.assertEqual(out["comparison"]["change_in_error_percentage_points"],{})
        self.assertIn("figure",out["comparison"]["measurement_review"]["current"])
        self.assertNotIn("correction_prompt",out)

    def test_center_move_cannot_crop_protected_height_at_frame_edge(self):
        s=selected()
        s["fields"]["layout"]["value"]["anchors"][0]["box"][1]=0
        rc,out=observation(s,[observed("height_fraction",.13),observed("center_y",.30),observed("center_x",.3333)])
        self.assertEqual(rc,2,out)
        self.assertIn("figure",out["measurement_review"])
        self.assertNotIn("correction_prompt",out)

    def test_height_resize_cannot_crop_around_protected_center_at_edge(self):
        s=selected()
        s["fields"]["layout"]["value"]["anchors"][0]["box"][1]=0
        rc,out=observation(s,[observed("height_fraction",.04),observed("center_y",.04),observed("center_x",.3333)])
        self.assertEqual(rc,2,out)
        self.assertIn("figure",out["measurement_review"])
        self.assertNotIn("correction_prompt",out)

    def test_valid_regression_pauses_and_single_axis_measurement_remains_actionable(self):
        s=selected()
        prior=[observed("height_fraction",.215),observed("center_y",.605),observed("center_x",.25)]
        current=[observed("height_fraction",.156),observed("center_y",.585),observed("center_x",.331)]
        rc,out=observation(s,current,previous=prior)
        self.assertEqual(rc,2,out)
        self.assertTrue(out["comparison"]["pause_correction"])
        self.assertEqual(out["comparison"]["regressed"],["layout.measure:figure:center_y"])
        self.assertNotIn("correction_prompt",out)
        rc,out=observation(s,[observed("center_x",.25)])
        self.assertEqual(rc,2,out)
        self.assertIn("向右移",out["correction_prompt"])
        self.assertNotIn("measurement_review",out)

    def test_create_5_percent_goal_and_named_crop_keep_existing_admission(self):
        for text, expected in (("人物只占画高5%","5%"),("半身","半身"),("只拍面部特写，不要全身","面部特写")):
            with self.subTest(text=text):
                p=run_cli("create","一位女生在天台，"+text,"--count","3","--json")
                self.assertEqual(p.returncode,0,p.stdout)
                out=json.loads(p.stdout)
                self.assertEqual(out["requested_count"],3)
                # An automatically fitted half-body side is valid only if
                # it really reaches the lower image boundary, preserves the
                # waist envelope and keeps meaningful side clearance. Face
                # close-up still has no safe side options at this ratio.
                face_only = text == "只拍面部特写，不要全身"
                self.assertEqual(len(out["options"]), 1 if face_only else 3)
                self.assertEqual(out["shortfall"], 2 if face_only else 0)
                if face_only:
                    self.assertEqual(out["status"], "partial")
                    self.assertTrue(out["options"][0]["id"].endswith("-center"))
                    excluded={row["id"]:row["reason"] for row in out["excluded"]}
                    for side in ("left","right"):
                        self.assertEqual(excluded.get(f"natural-snapshot/face-{side}"),"shot_width")
                elif text == "半身":
                    for option in out["options"]:
                        a=option["scene"]["fields"]["layout"]["value"]["anchors"][0]
                        self.assertEqual(a["role"],"人物上半身")
                        x,y,w,h=a["box"]
                        self.assertAlmostEqual(y+h,1.)
                        self.assertGreaterEqual(h,.65-1e-8)
                        self.assertLessEqual(h,.8+1e-8)
                        self.assertGreaterEqual(x,.06-1e-8)
                        self.assertLessEqual(x+w,.94+1e-8)
                        self.assertAlmostEqual(w*9/16/h,.64)
                        if not option["id"].endswith("-center"):
                            self.assertGreaterEqual(abs(x+w/2-.5),.045-1e-8)
                            self.assertNotIn("侧三分线",option["prompt"])
                for option in out["options"]:
                    self.assertEqual(option["scene"]["fields"]["aspect_ratio"]["value"],"9:16")
                    self.assertIn(expected,option["prompt"])
                    self.assertEqual(strict(option["scene"])[0],0)
                    if text!="人物只占画高5%":
                        self.assertNotIn("头顶和脚底分别",option["prompt"])
