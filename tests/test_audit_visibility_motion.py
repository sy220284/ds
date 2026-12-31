"""R3b historical strict/actual CLI regressions, no image inference."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from test_cli import run_cli


def record(value, **extra):
    return {"status":"specified","value":value,**extra}


def scene():
    s=json.loads((Path(__file__).resolve().parents[1]/"examples/00-portrait-single.json").read_text())
    s["goal"]="独立单人肖像"
    s["fields"]["subjects.a.pose"]=record("站立")
    s["fields"]["subjects.a.gaze"]={"status":"not_applicable","value":None}
    return s


def invoke(*args, source=None):
    p=run_cli(*args,"--json",data=json.dumps(source,ensure_ascii=False) if source is not None else None)
    return p.returncode,json.loads(p.stdout)


def compile_scene(s, style="compact"):
    return invoke("compile","-","--delivery","--prompt-style",style,source=s)


class AuditVisibilityMotion(unittest.TestCase):
    def test_chair_chin_rest_has_half_body_candidate_not_missing_scene(self):
        code,out=invoke("create","女生在木椅上坐着，右手托腮，半身4:5","--count","1")
        self.assertEqual(code,0,out)
        self.assertEqual(out["status"],"complete",out)
        candidate=out["options"][0];s=candidate["scene"]
        self.assertIn("木椅",s["fields"]["scene"]["value"])
        self.assertEqual(s["fields"]["subjects.a.pose"]["value"],"坐着")
        self.assertEqual(s["fields"]["subjects.a.hand_gesture"]["value"],"右手托腮")
        self.assertIn("半身",s["fields"]["framing"]["value"])
        self.assertIn("右手托腮",candidate["prompt"])
        self.assertIn("手与面颊的接触处入画",candidate["prompt"])
        code,compiled=compile_scene(s)
        self.assertEqual(code,0,compiled)
        self.assertNotIn("人物全身占画高",candidate["prompt"])
        self.assertNotIn("双脚入画",candidate["prompt"])
        # The other hand may legitimately be out of frame; the hand that
        # performs the contact and the cheek cannot be excluded.
        for exclusion in ("不要右手入画","不要脸入画","不要双手和脸入画"):
            code,err=invoke("create","女生在木椅上坐着，右手托腮，半身4:5，"+exclusion,"--count","1")
            self.assertNotEqual(code,0,err)
            self.assertIn("shot_action",str(err))
        code,other=invoke("create","女生在木椅上坐着，右手托腮，半身4:5，不要左手入画","--count","1")
        self.assertEqual(code,0,other)
        for key,value in (("negative","不要右手入画"),
                          ("framing",{"description":"半身","excluded":["subject:a.right_hand"]}),
                          ("framing",{"subject_visibility":{"a":{"mode":"partial","parts":["right_hand"]}}})):
            revised=deepcopy(s);revised["fields"][key]=record(value)
            code,err=compile_scene(revised)
            self.assertEqual(code,2,err)
            self.assertIn("PORTRAIT_CROP_CONTACT",{i["code"] for i in err["issues"]})
        code,err=invoke("create","女生在木椅上坐着，双手触地，半身4:5","--count","1")
        self.assertEqual(code,0,err)  # explicit half-body view may preserve ground contact outside the frame
        self.assertIn("双手触地",err["options"][0]["prompt"])

    def test_authored_chin_rest_requires_contact_even_after_composition_revise(self):
        from ds.workflow import revise_scene
        code,out=invoke("create","女生在木椅上坐着，右手托腮，半身4:5","--count","1")
        self.assertEqual(code,0,out)
        s=revise_scene(out["options"][0]["scene"],{"composition":"居中构图"})
        for value in ({"excluded":["body:a:right_hand"]},
                      {"excluded":["body:a:head"]}):
            revised=deepcopy(s);revised["fields"]["framing"]=record(value)
            code,err=compile_scene(revised)
            self.assertEqual(code,2,err)
            self.assertIn("PORTRAIT_CROP_CONTACT",{i["code"] for i in err["issues"]})
        revised=deepcopy(s);revised["fields"]["negative"]=record("不要头部入画")
        code,err=compile_scene(revised)
        self.assertEqual(code,2,err)
        self.assertIn("PORTRAIT_CROP_CONTACT",{i["code"] for i in err["issues"]})
        for part in ("left_hand","eyes"):
            revised=deepcopy(s);revised["fields"]["framing"]=record({"excluded":["subject:a."+part]})
            code,out=compile_scene(revised);self.assertEqual(code,0,out)

    def test_chin_rest_without_layout_still_requires_visible_contact(self):
        s=scene()
        self.assertNotIn("layout",s["fields"])
        s["fields"]["subjects.a.hand_gesture"]=record("右手托腮")
        s["fields"]["framing"]=record({"excluded":["subject:a.right_hand"]})
        code,out=compile_scene(s);self.assertEqual(code,2,out)
        self.assertIn("PORTRAIT_CROP_CONTACT",{i["code"] for i in out["issues"]})
        s["fields"]["framing"]=record({"excluded":["subject:a.left_hand"]})
        code,out=compile_scene(s);self.assertEqual(code,0,out)

    def test_cast_part_exclusions_and_include_fields_precedence(self):
        s=scene()
        s["production"]={"cast":{"a":{"id":"portrait-a","revision":1,
            "face":{"eyes":"档案眼型甲","mouth":"档案嘴型甲","shape":"档案脸型甲"},
            "hair":"档案发型甲","fixed":["face","hair"]}}}
        s["fields"]["framing"]=record({"excluded":["subject:a.eyes","subject:a.hair"]})
        for style in ("full","compact","legacy"):
            code,out=compile_scene(s,style)
            self.assertEqual(code,0,out)
            self.assertNotIn("档案眼型甲",out["prompt"])
            self.assertNotIn("档案发型甲",out["prompt"])
            self.assertIn("档案嘴型甲",out["prompt"])
            self.assertEqual(out["scene"],s)
            omitted=out["frame_projection"]["omitted"]
            self.assertTrue(any(i["path"]=="production.cast.a.face.eyes" for i in omitted),omitted)
            self.assertTrue(any(i["path"]=="production.cast.a.hair" for i in omitted),omitted)
    def test_include_fields_cannot_override_explicit_exclusion(self):
        s=scene()
        s["fields"]["subjects.a.gaze"]=record("视线细节甲")
        s["fields"]["subjects.a.hand_gesture"]=record("手势细节甲")
        s["fields"]["framing"]=record({"excluded":["subject:a.eyes"],"subject_visibility":{
            "a":{"mode":"partial","parts":["hands"],"include_fields":["gaze","hand_gesture"]}}})
        code,out=compile_scene(s);self.assertEqual(code,0,out)
        self.assertNotIn("视线细节甲",out["prompt"])
        self.assertIn("手势细节甲",out["prompt"])

    def test_wardrobe_aliases(self):
        s=scene()
        s["production"]={"look":{"subjects":{"a":{"accessories":[
            {"id":"left","location":"left_wrist","state":"present","label":"左腕装饰甲"},
            {"id":"right","location":"right_wrist","state":"present","label":"右腕装饰甲"}]}}}}
        for alias in ("body:a:left_hand","subject:a.left_hand","a.left_hand"):
            with self.subTest(alias=alias):
                s["fields"]["framing"]=record({"excluded":[alias]})
                code,out=compile_scene(s);self.assertEqual(code,0,out)
                self.assertNotIn("左腕装饰甲",out["prompt"])
                self.assertIn("右腕装饰甲",out["prompt"])
        s["fields"]={p.replace("subjects.a.","character."):row for p,row in s["fields"].items()}
        s["production"]["look"]["subjects"]["main"]=s["production"]["look"]["subjects"].pop("a")
        for alias in ("character.left_hand","body:main:left_hand"):
            s["fields"]["framing"]=record({"excluded":[alias]})
            code,out=compile_scene(s);self.assertEqual(code,0,out)
            self.assertNotIn("左腕装饰甲",out["prompt"])
            self.assertIn("右腕装饰甲",out["prompt"])
    def test_head_parent_direction(self):
        s=scene()
        s["fields"]["framing"]=record({"visible":["subject:a.eyes"],"excluded":["body:a:head"]})
        code,out=compile_scene(s);self.assertEqual(code,2,out)
        self.assertIn("FRAME_VISIBILITY_CONFLICT",{i["code"] for i in out["issues"]})
        s["fields"]["framing"]=record({"visible":["body:a:head"],"excluded":["subject:a.eyes"]})
        code,out=compile_scene(s);self.assertEqual(code,0,out)

    def test_parent_child_scope_conflicts_across_alias_and_nested_lists(self):
        for v,e in (("subject:a.left_eye","subject:a.eyes"),
                    ("subject:a.left_hand","subjects.a.hands"),
                    ("subjects.a.eyes","subject:a.face"),
                    ("subjects.a.eyes","subject:a.left_eye"),
                    ("a.left_hand","body:a:right_hand"),  # sibling is legal, checked below
                    ("a.left_hand","subjects.a.hands"),
                    ("body:a:left_hand","subject:a.hands"),
                    ("body:a:left_forearm","subject:a.arms")):
            if (v,e)==("a.left_hand","body:a:right_hand"):
                continue
            with self.subTest(v=v,e=e):
                s=scene();s["fields"]["framing"]=record({"description":"上半身","visible":[v],
                   "controls":{"excluded":[e]}})
                code,out=compile_scene(s)
                self.assertEqual(code,2,out);self.assertIsNone(out["prompt"])
                self.assertIn("FRAME_VISIBILITY_CONFLICT",{i["code"] for i in out["issues"]})
        for v,e in (("subject:a","subject:a.eyes"),("a.left_hand","body:a:right_hand")):
            s=scene();s["fields"]["framing"]=record({"visible":[v],"excluded":[e]})
            code,out=compile_scene(s)
            self.assertEqual(code,0,out)
        s=scene();s["fields"]["framing"]=record({"visible":["body:undeclared:left_hand"]})
        code,out=compile_scene(s);self.assertEqual(code,2,out)
        self.assertIn("FRAME_VISIBILITY_CONFLICT",{i["code"] for i in out["issues"]})
        # Historical single-subject alias is the same declared owner.
        s=scene()
        s["fields"]={p.replace("subjects.a.","character."):row for p,row in s["fields"].items()}
        s["fields"]["framing"]=record({"visible":["character.left_hand"],"excluded":["subjects.main.hands"]})
        code,out=compile_scene(s);self.assertEqual(code,2,out)
        self.assertIn("FRAME_VISIBILITY_CONFLICT",{i["code"] for i in out["issues"]})
        s["fields"]["framing"]=record({"visible":["character.left_hand"],"excluded":["subject:main.right_hand"]})
        code,out=compile_scene(s);self.assertEqual(code,0,out)
        s=scene()
        for p,row in list(s["fields"].items()):
            if p.startswith("subjects.a."):s["fields"][p.replace("subjects.a.","subjects.b.")]=deepcopy(row)
        s["fields"]["interaction"]=record("两位人物站立")
        s["fields"]["framing"]=record({"visible":["subject:a.left_hand"],"excluded":["subject:b.hands"]})
        code,out=compile_scene(s);self.assertEqual(code,0,out)

    def test_still_conflicts_with_every_explicit_trace_from_either_capture(self):
        for kind,trace in (("camera_motion",{"effect":"rotation_trace"}),
                           ("subject_motion",[{"subject":"a","effect":"blur"}]),
                           ("environment_motion",[{"element":"背景路人","effect":"blur"}])):
            for which in ("field","production","both"):
                with self.subTest(kind=kind,which=which):
                    s=scene();controls={kind:trace}
                    if which in ("field","both"):controls["capture"]={"motion_intent":"still"}
                    if which in ("production","both"):s["production"]={"capture":{"motion_intent":"still"}}
                    s["fields"]["motion"]=record({"controls":controls})
                    code,out=compile_scene(s)
                    self.assertEqual(code,2,out);self.assertIsNone(out["prompt"])
                    self.assertIn("SCENE_CONTROL_MOTION_CONFLICT",{i["code"] for i in out["issues"]})
        for capture in ("freeze",None):
            s=scene();controls={"subject_motion":[{"subject":"a","effect":"freeze"}],
                                "environment_motion":[{"element":"背景路人","effect":"blur"}]}
            if capture:s["production"]={"capture":{"motion_intent":capture}}
            s["fields"]["motion"]=record({"controls":controls})
            code,out=compile_scene(s);self.assertEqual(code,0,out)
        s=scene();s["production"]={"capture":{"motion_intent":"still"}}
        s["fields"]["motion"]=record({"controls":{"camera_motion":{"effect":"locked"},
                              "subject_motion":[{"subject":"a","effect":"freeze"}],
                              "environment_motion":[{"element":"树叶","effect":"still"}]}})
        code,out=compile_scene(s);self.assertEqual(code,0,out)
        for which in ("field","production"):
            s=scene()
            if which=="field":s["fields"]["motion"]=record({"controls":{"capture":{"motion_intent":"still"}}})
            else:s["production"]={"capture":{"motion_intent":"still"}}
            before=deepcopy(s)
            code,out=invoke("method","apply","-","atl-10-8f93374b2b40","--append",source=s)
            self.assertEqual(code,2,out)
            self.assertTrue("CAPTURE_METHOD_CONFLICT" in str(out) or "SCENE_CONTROL_MOTION_CONFLICT" in str(out),out)
            self.assertEqual(s,before)

    def test_part_exclusion_removes_only_hidden_typed_blocking_relation_in_all_styles(self):
        s=scene();s["fields"]["framing"]=record({"visible":["subject:a"],"excluded":["a.right_hand","subject:a.eyes"]})
        s["production"]={"blocking":{"objects":{"secret":{"kind":"prop","label":"右手独有物件甲"},
              "keep":{"kind":"prop","label":"左手保留物件甲"}},
              "actors":{"a":{"hands":{"left":"object:keep","right":"object:secret"},
                             "gaze":{"target":"camera:lens","eye_direction":"left","mouth":"closed"}}}}}
        original=deepcopy(s)
        for style in ("full","compact","legacy"):
            code,out=compile_scene(s,style)
            self.assertEqual(code,0,out)
            self.assertEqual(out["scene"],original)
            self.assertIn("左手保留物件甲",out["prompt"])
            self.assertNotIn("右手独有物件甲",out["prompt"])
            self.assertNotIn("眼睛朝",out["prompt"])
            self.assertNotIn("视线落在镜头",out["prompt"])
            self.assertTrue(any(i["path"].startswith("production.blocking.actors.a") for i in out["frame_projection"]["omitted"]))

    def test_detailed_contact_endpoint_crop_and_single_hand_stage(self):
        s=scene()
        s["fields"]["framing"]=record({"excluded":["body:a:left_forearm","subject:a.eyes"]})
        s["production"]={"blocking":{"objects":{"shelf":{"kind":"support","label":"前臂专用支撑甲"}},
             "actors":{"a":{"contacts":[{"part":"left_forearm","target":"object:shelf","mode":"lean"},
                    {"part":"right_hand","target":"body:a:head","mode":"touch"}]}}}}
        code,out=compile_scene(s)
        self.assertEqual(code,0,out)
        self.assertNotIn("前臂专用支撑甲",out["prompt"])
        self.assertIn("右手轻触",out["prompt"])
        self.assertIn("头部",out["prompt"])
        s=scene()
        s["fields"]["framing"]=record({"subject_visibility":{"a":{"mode":"partial","parts":["left_hand"]}}})
        stage={"action":"button_knob","phase":"pressing","target":"object:button"}
        s["fields"]["subjects.a.action"]=record({"description":"整人身体动作隐藏说明甲","action_stage":stage})
        s["production"]={"blocking":{"objects":{"button":{"kind":"prop","label":"操作按钮甲"}},
             "actors":{"a":{"hands":{"left":"object:button"}}}}}
        code,out=compile_scene(s);self.assertEqual(code,0,out)
        self.assertIn("指腹压向按钮表面",out["prompt"])
        self.assertNotIn("整人身体动作隐藏说明甲",out["prompt"])
        self.assertTrue(any(i["path"]=="fields.subjects.a.action.value.description"
                            for i in out["frame_projection"]["omitted"]))
        self.assertFalse(any(i["path"]=="fields.subjects.a.action"
                             for i in out["frame_projection"]["omitted"]))

    def test_offscreen_timeline_prop_and_transfer_omitted_without_erasing_source(self):
        s=scene()
        for p,row in list(s["fields"].items()):
            if p.startswith("subjects.a."):s["fields"][p.replace("subjects.a.","subjects.b.")]=deepcopy(row)
        s["fields"]["interaction"]=record("两位人物处在同一场景")
        s["fields"]["framing"]=record({"subject_visibility":{"b":{"mode":"offscreen"}}})
        s["production"]={"blocking":{"objects":{"hidden":{"kind":"prop","label":"画外保管物件甲"},
            "visible":{"kind":"prop","label":"画内保留物件甲"}},"actors":{}},
            "timeline":{"mode":"sequence","step":2,"props":{"hidden":{"holder":"b","state":"画外状态甲"},
            "visible":{"holder":"a","state":"画内状态甲"}},"actors":{"b":{"state":"画外人物状态甲"}},
            "transitions":[{"type":"transfer","prop":"visible","from":"b","to":"a"}]}}
        original=deepcopy(s)
        for style in ("full","compact","legacy"):
            code,out=compile_scene(s,style);self.assertEqual(code,0,out)
            self.assertEqual(out["scene"],original)
            self.assertNotIn("画外保管物件甲",out["prompt"])
            self.assertNotIn("画外状态甲",out["prompt"])
            self.assertNotIn("画外人物状态甲",out["prompt"])
            self.assertNotIn("跨镜持有关系",out["prompt"])
            self.assertIn("画内保留物件甲",out["prompt"])
            self.assertIn("画内状态甲",out["prompt"])
            self.assertTrue(any(i["path"].startswith("production.timeline.props") for i in out["frame_projection"]["omitted"]))

    def test_visible_two_hand_stage_survives_all_three_sources_and_crops(self):
        for owner in ("field","actor","frame"):
            s=scene();s["fields"]["framing"]=record({"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}})
            stage={"action":"jar_open","phase":"twist","target":"object:jar"}
            blocking={"objects":{"jar":{"kind":"prop","label":"实验玻璃罐"}},
                      "actors":{"a":{"hands":{"left":"object:jar","right":"object:jar"}}}}
            s["production"]={"blocking":blocking}
            if owner=="field":s["fields"]["subjects.a.action"]=record({"action_stage":stage})
            elif owner=="actor":blocking["actors"]["a"]["action_stage"]=stage
            else:blocking["frame_action"]={"subject":"a",**stage}
            original=deepcopy(s)
            for style in ("full","compact","legacy"):
                with self.subTest(owner=owner,style=style):
                    code,out=compile_scene(s,style);self.assertEqual(code,0,out)
                    self.assertEqual(out["scene"],original)
                    self.assertIn("另一只手旋动盖缘",out["prompt"])
                    self.assertEqual(out["prompt"].count("另一只手旋动盖缘"),1)
            s["fields"]["framing"]=record({"subject_visibility":{"a":{"mode":"partial","parts":["left_hand"]}}})
            code,out=compile_scene(s);self.assertEqual(code,0,out)
            self.assertNotIn("另一只手旋动盖缘",out["prompt"])


if __name__=="__main__":unittest.main()
