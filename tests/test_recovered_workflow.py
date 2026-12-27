"""Reconstructed transaction and author placement regressions."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from ds import create, intent_planner
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent, apply_plan, summarize_plan

ORDINAL = "一位30岁女性，场景：美术馆白色柱廊；画幅：3:4；全身；服装：黑色西装；动作：迈步；构图：人物位于第二根与第三根立柱之间；光线：侧光；风格：真实摄影"
SIDE = "一位30岁女性，场景：温室花园；画幅：4:5；半身；服装：浅蓝色棉质衬衫；视线：看向左侧；构图：人物位于画面偏右的位置；光线：侧光；风格：真实摄影"

class RecoveredWorkflowTests(unittest.TestCase):
    def test_fresh_create_uses_one_plan(self):
        with patch.object(intent_planner, "plan_intent", wraps=intent_planner.plan_intent) as planner:
            with patch.object(create, "plan_intent", planner):
                result=create.create_portraits("女生在车站，半身")
        self.assertEqual(len(result["options"]), 1)
        self.assertEqual(planner.call_count, 1)
        self.assertFalse(planner.call_args.kwargs["_include_choices"])

    def test_author_side_is_actual_visible_geometry(self):
        report=create.create_portraits(SIDE)
        self.assertEqual(report["delivery_status"],"ready")
        s=report["options"][0]["scene"]
        self.assertEqual(s["fields"]["composition"]["value"],"人物位于画面偏右的位置")
        x,y,w,h=s["fields"]["layout"]["value"]["anchors"][0]["box"]
        self.assertGreater(x+w/2,.5)
        wrong=deepcopy(s)
        wrong["fields"]["layout"]["value"]["anchors"][0]["box"][0]=0
        self.assertFalse(compile_scene(wrong,delivery=True)["ok"])

    def test_ordinal_requires_actual_user_provided_pillars(self):
        plan=plan_intent(ORDINAL)
        self.assertFalse(plan["candidates"][0]["ready"])
        s=apply_plan(plan,"literal")
        self.assertFalse(compile_scene(s,delivery=True)["ok"])
        s["fields"]["layout"]={"status":"specified","source":"user","value":{"anchors":[
            {"id":"p2","label":"第二根立柱","role":"立柱","box":[.06,.02,.13,.95],"keep":True},
            {"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.32,.14,.34,.74],"keep":True},
            {"id":"p3","label":"第三根立柱","role":"立柱","box":[.78,.02,.13,.95],"keep":True}]}}
        self.assertTrue(compile_scene(s,delivery=True)["ok"])
        s["fields"]["layout"]["value"]["anchors"][0]["label"]="另一立柱"
        self.assertFalse(compile_scene(s,delivery=True)["ok"])

    def test_plan_guidance_distinguishes_structured_position(self):
        side=summarize_plan(plan_intent(SIDE), saved_path="plan.json")
        self.assertIn("ds shot-options scene.json --expand --json",side["next_commands"])
        ordinal=summarize_plan(plan_intent(ORDINAL+"；尚待核实一处复杂几何约束"),saved_path="plan.json")
        self.assertTrue(any(c.startswith("ds plan layout-request.json") for c in ordinal["next_commands"]))
        self.assertFalse(any("--accept-prose" in c for c in ordinal["next_commands"]))

    def test_planned_reader_is_real_anchor_not_invented_face_or_gaze(self):
        ordinary=create.create_portraits("女生在车站，半身")["options"][0]
        fields=ordinary["scene"]["fields"]
        self.assertEqual(fields["layout"]["value"]["attention"],["figure"])
        self.assertFalse(any(path.endswith(".gaze") for path in fields))
        self.assertEqual(ordinary["policy"]["planned_geometry"]["primary_read"],"subject")
        turn=create.create_portraits("女生在车站，回头")["options"][0]
        self.assertEqual(turn["policy"]["planned_geometry"]["primary_read_scope"],"visible_face_within_subject_anchor")
        self.assertEqual(len(turn["scene"]["fields"]["layout"]["value"]["anchors"]),1)
        unresolved=create.create_portraits("女生在车站，第一眼看太阳")["options"][0]
        self.assertFalse(unresolved["scene"]["fields"]["layout"]["value"].get("attention"))

    def test_wide_space_has_scene_grounded_second_read_and_stale_side_is_rejected(self):
        from ds.scene_visual_effects import stale_author_fact_effects
        row=create.create_portraits("女生在车站，迈步，全身，横幅16:9")["options"][0]
        scene=row["scene"]
        self.assertIn("第二层阅读关系",scene["fields"]["depth"]["value"])
        self.assertIn("下一步",scene["fields"]["depth"]["value"])
        self.assertIn("不指定行进方向",scene["fields"]["depth"]["value"])
        changed=deepcopy(scene)
        box=changed["fields"]["layout"]["value"]["anchors"][0]["box"]
        box[0]=1-box[0]-box[2]
        self.assertTrue(any(i["path"]=="fields.depth" for i in stale_author_fact_effects(changed)))
        vertical=create.create_portraits("女生在车站，半身，4:5")["options"][0]
        self.assertNotIn("第二层阅读关系",vertical["scene"]["fields"]["depth"]["value"])
        garden=create.create_portraits("女生在温室花园，半身，横幅16:9")["options"][0]
        self.assertIn("近远植被层次",garden["scene"]["fields"]["depth"]["value"])

    def test_ordinal_file_guidance_replays_through_actual_cli(self):
        from pathlib import Path
        import json, subprocess, sys, tempfile
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            def run(*args, expected=0):
                p=subprocess.run([sys.executable,"-m","ds",*map(str,args),"--json"],capture_output=True,text=True)
                self.assertEqual(p.returncode,expected,p.stdout)
                return json.loads(p.stdout)
            request=root/"request.json";request.write_text(json.dumps({"text":ORDINAL},ensure_ascii=False))
            plan=root/"plan.json";source=root/"scene.json"
            summary=run("plan",request,"--out",plan)
            self.assertIn("fields.layout",summary["layout_request_guidance"]["instruction"])
            run("apply-plan",plan,"--candidate","literal","--out",source)
            self.assertFalse(run("compile",source,"--delivery","--require-coordination","--handoff",expected=2)["ok"])
            layout={"anchors":[
                {"id":"p2","label":"第二根立柱","role":"立柱","box":[.06,.02,.13,.95],"keep":True},
                {"id":"figure","label":"人物全身","role":"人物全身","subject":"a","box":[.32,.14,.34,.74],"keep":True},
                {"id":"p3","label":"第三根立柱","role":"立柱","box":[.78,.02,.13,.95],"keep":True}]}
            request2=root/"layout-request.json";request2.write_text(json.dumps({"goal":ORDINAL,"fields":{"layout":{"status":"specified","source":"user","value":layout}}},ensure_ascii=False))
            p2=root/"layout-plan.json";selected=root/"selected.json"
            run("plan",request2,"--scene",source,"--out",p2)
            run("apply-plan",p2,"--candidate","literal","--scene",source,"--out",selected)
            self.assertTrue(run("compile",selected,"--delivery","--require-coordination","--handoff")["ok"])

    def test_bare_knee_crop_is_exact_control_not_clothing_word(self):
        from ds.shot_semantics import candidate_frame
        self.assertEqual(candidate_frame("膝上"),"七分身")
        self.assertIsNone(candidate_frame("裙摆到膝上"))
        row=create.create_portraits("女生在温室花园，膝上，4:5")["options"][0]
        self.assertEqual(row["scene"]["fields"]["framing"]["value"],"膝上")
        self.assertEqual(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["role"],"人物大腿以上")
        self.assertTrue(compile_scene(row["scene"],delivery=True)["ok"])

    def test_pose_alias_routes_to_actual_crop_guard(self):
        from ds.workflow import WorkflowError
        brief="一位女生，场景：复古列车窗边；半身；姿态：倚靠车窗；画幅：4:5"
        plan=plan_intent(brief)
        self.assertFalse(plan["questions"])
        self.assertEqual(plan["candidates"][0]["scene"]["fields"]["subjects.a.pose"]["value"],"倚靠车窗")
        with self.assertRaises(WorkflowError) as exc:
            create.create_portraits(brief)
        self.assertTrue(any(row["reason"]=="shot_action" for row in exc.exception.details["excluded"]))
