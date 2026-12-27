"""Fit a declared partial portrait without stretching or moving its thirds axis."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import PlanError
from ds.shot_semantics import frame_axes
from ds.figure_scale import full_figure
from ds.workflow import WorkflowError
from test_cli import run_cli

SEASIDE = (
    "一位20岁女生；场景：海边白石露台的拱形窗框，左侧窗框外可见蔚蓝海面与粉红三角梅，白墙细微风化纹理；"
    "前后景：左下近处三角梅枝叶柔和失焦，人物在右侧窗框边，远处海面与拱形轮廓保持可辨；"
    "服装：象牙白亚麻衬衫；服装材质：细腻自然亚麻纹理；身体朝向：侧对镜头；视线：看向左侧；神情：眉眼舒展，嘴角自然放松；"
    "发型：披肩散发；构图：三分构图；景别：半身；机位：平视；"
    "光线：午后阳光从拱窗左侧斜照人物脸颊和肩线，石窗台反射柔和白光托起暗侧，阴影沿拱形边缘落在墙上；画幅：9:16"
)

class SidePartialFitTests(unittest.TestCase):
    def assert_fit(self, scene, ratio, center, framing, role, body_ratio):
        fields=scene["fields"]
        self.assertEqual(fields["aspect_ratio"]["value"],ratio)
        self.assertEqual(fields["composition"]["value"],"三分构图")
        self.assertEqual(frame_axes(fields["framing"]["value"]).body,framing)
        a=fields["layout"]["value"]["anchors"][0]
        self.assertEqual(a["role"],role)
        self.assertTrue(a["keep"])
        self.assertFalse(full_figure(a))
        x,y,w,h=a["box"]
        self.assertAlmostEqual(x+w/2,center)
        self.assertGreaterEqual(x,.06-1e-9)
        self.assertLessEqual(x+w,.94+1e-9)
        self.assertGreaterEqual(y,0)
        self.assertAlmostEqual(y+h,1.,places=8)
        rx,ry=map(int,ratio.split(":"))
        self.assertAlmostEqual(w*rx/ry/h,body_ratio)
        self.assertGreaterEqual(h,.65-1e-9)
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def assert_conditional(self,brief):
        with self.assertRaises(WorkflowError) as caught:
            create_portraits(brief)
        reason=next((row for row in caught.exception.details["excluded"] if row["reason"]=="shot_partial_boundary"),None)
        self.assertIsNotNone(reason)
        self.assertEqual(reason["status"],"conditional")
        self.assertLess(reason["details"]["maximum_visible_height"],reason["details"]["minimum_readable_visible_height"])

    def test_real_seaside_right_third_half_requires_explicit_tradeoff_at_9_16(self):
        self.assert_conditional(SEASIDE)
        with TemporaryDirectory() as tmp:
            report=Path(tmp)/"report.json"
            wider=SEASIDE.replace("9:16","4:5")
            result=run_cli("create",wider,"--direction","summer-faded-film","--out",str(report),"--json")
            self.assertEqual(result.returncode,0,result.stdout)
            data=json.loads(report.read_text())
            self.assertEqual(data["delivery_status"],"ready")
            chosen=run_cli("choose",str(report),"--number","1","--json")
            self.assertEqual(chosen.returncode,0,chosen.stdout)
            scene=json.loads(chosen.stdout)
            self.assert_fit(scene,"4:5",2/3,"half","人物上半身",.64)
            self.assertEqual(scene["goal"],wider)
            self.assertEqual(scene["fields"]["camera.angle"]["value"],"平视")
            compiled=run_cli("compile","-","--delivery","--require-coordination","--json",data=json.dumps(scene,ensure_ascii=False))
            self.assertEqual(compiled.returncode,0,compiled.stdout)

    def test_opposite_gaze_and_aspect_respect_real_bottom_boundary(self):
        for ratio in ("9:16","4:5"):
            for gaze,center in (("左",2/3),("右",1/3)):
                for shot,body,role,shape in (("半身","half","人物上半身",.64),("七分身","three_quarter","人物大腿以上",.52)):
                    with self.subTest(ratio=ratio,gaze=gaze,shot=shot):
                        brief=f"女生在公园，{shot}，三分构图，看向{gaze}侧，画幅{ratio}"
                        if ratio=="9:16":
                            self.assert_conditional(brief)
                            continue
                        report=create_portraits(brief)
                        self.assertEqual(report["delivery_status"],"ready")
                        row=report["options"][0]
                        self.assert_fit(row["scene"],ratio,center,body,role,shape)
                        self.assertIsNotNone(row["policy"]["composition_method"])
                        self.assertNotIn("人物从头到脚",row["prompt"])
                        self.assertNotIn("下方贴近画边但不截断",row["prompt"])
                        self.assertIn("下边缘",row["prompt"])
                        if shot=="半身":
                            self.assertIn("腰部以下不入画",row["prompt"])
                            self.assertIn("不拉伸人体",row["prompt"])

    def test_loose_side_and_center_are_feasible_on_narrow_portrait_canvas(self):
        for brief in (
            "女生在公园，半身，画幅9:16",
            "女生在公园，半身，画幅9:16，构图：人物位于画面偏右的位置",
            "女生在公园，七分身，画幅9:16",
        ):
            with self.subTest(brief=brief):
                report=create_portraits(brief)
                self.assertEqual(report["delivery_status"],"ready")
                a=report["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]
                self.assertAlmostEqual(a["box"][1]+a["box"][3],1.)
                self.assertGreaterEqual(a["box"][3],.65-1e-9)
                if "偏右" in brief:
                    self.assertGreater(a["box"][0]+a["box"][2]/2,.54)
                self.assertTrue(compile_scene(report["options"][0]["scene"],delivery=True)["ok"])

    def test_generated_scene_replay_rejects_floating_lower_edge(self):
        from copy import deepcopy
        scene=create_portraits("女生在公园，半身，4:5")["options"][0]["scene"]
        sc=deepcopy(scene)
        a=sc["fields"]["layout"]["value"]["anchors"][0]["box"]
        a[1]=.02
        self.assertLess(a[1]+a[3],1.)
        self.assertFalse(compile_scene(sc,delivery=True)["ok"])

    def test_infeasible_full_body_constraint_or_face_bound_not_bypassed(self):
        for brief in (
            "女生在公园，半身，三分构图，看向左侧，9:16，人物占画高70%-80%",
            "女生在公园，半身，三分构图，看向左侧，9:16，面部占画高60%",
        ):
            with self.subTest(brief=brief):
                with self.assertRaises((WorkflowError,PlanError)):
                    create_portraits(brief)

    def test_default_full_body_is_not_reinterpreted_as_partial_crop(self):
        scene=create_portraits("女生在公园，人物占画高70%-80%，竖幅9:16")["options"][0]["scene"]
        a=scene["fields"]["layout"]["value"]["anchors"][0]
        self.assertTrue(full_figure(a))
        self.assertTrue(.70<=a["box"][3]<=.80)
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

if __name__=="__main__":
    unittest.main()
