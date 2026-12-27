"""One readable projection retains exact author facts, direction and layout."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.render.render_service import prepare_render_prompt
from ds.render.handoff_receipt import handoff_receipt
from ds.frame_review import frame_review_plan

BASE = "一位20岁女生；场景：旧剧院石质旋梯；服装：酒红色羊毛长大衣和黑色短靴；姿势：站在台阶上；身体朝向：侧对镜头；手势：右手轻扶扶手；景别：全身；等效焦距：35毫米；机位：高机位俯拍25度；人物占画高七成至八成；光线：高窗斜向暖光照亮人物脸颊与肩线；画幅：9:16"

def create(text=BASE, **kwargs):
    return create_portraits(text,count=1,**kwargs)["options"][0]

class PromptProjectionQuality(unittest.TestCase):
    def test_exact_labeled_equivalent_focal_and_pitch_render_once(self):
        row=create()
        prompt=row["prompt"]
        self.assertEqual(prompt.count("35毫米"),1,prompt)
        self.assertEqual(prompt.count("25度"),1,prompt)
        self.assertIn("全画幅等效焦距35毫米",prompt)
        self.assertIn("人物占画高七成至八成",prompt)
        self.assertIn("高机位俯拍25度",prompt)
        self.assertIn("广角镜头视角（全画幅等效）",prompt)
        scene=row["scene"]
        self.assertEqual(scene["fields"]["camera.equivalent_focal_mm"]["value"],35.0)
        self.assertEqual(scene["fields"]["camera.angle"]["value"],"高机位俯拍25度")

    def test_numeric_label_cannot_be_proven_by_sign_text(self):
        from ds.prompt_goal import _literal_goal_projection
        path="camera.equivalent_focal_mm"
        goal="等效焦距：35毫米"
        fields={path:{"source":"intent:literal","status":"specified","value":35.0}}
        model={path:"全画幅等效焦距35毫米"}
        projected, omitted=_literal_goal_projection(
            goal,fields,model,"场景：牌子写着“全画幅等效焦距35毫米”",professional=True)
        self.assertEqual(projected,goal)
        self.assertEqual(omitted,[])

    def test_same_direction_fixed_axes_one_group_without_dropping_any_value(self):
        row=create(direction="cinematic-teal-orange")
        scene=row["scene"]
        prompt=row["prompt"]
        paths=("palette","style","aesthetics","mood","grading")
        for path in paths:
            self.assertIn(scene["fields"][path]["value"],prompt)
            self.assertEqual(scene["coherence"]["fixed"][path],scene["fields"][path]["value"])
        self.assertEqual(sum(line.startswith("保持") for line in prompt.splitlines()),1,prompt)
        self.assertIn("保持统一的色彩与成像：",prompt)

    def test_automatic_single_visual_centre_and_motion_do_not_repeat_labels(self):
        row=create("女生在茶园青石小路，迈步，全身")
        prompt=row["prompt"]
        self.assertNotIn("观画顺序：人物全身",prompt)
        self.assertIn("人物全身为视觉中心",prompt)
        self.assertIn("从头到脚入画",prompt)
        self.assertNotIn("动作与接触：动作：",prompt)
        self.assertIn("动作与接触：迈步",prompt)
        self.assertEqual(row["scene"]["fields"]["aspect_ratio"]["value"],"9:16")
        self.assertTrue(row["scene"]["fields"]["layout"]["value"]["anchors"][0]["keep"])

    def test_generated_crop_completeness_once_but_authored_variant_is_not_rewritten(self):
        row=create("女生在茶园青石小路，迈步")
        self.assertIn("景别与裁切：全身\n",row["prompt"])
        self.assertIn("从头到脚入画",row["prompt"])
        self.assertNotIn("从头到脚完整入画",row["prompt"])
        scene=deepcopy(row["scene"])
        scene["fields"]["framing"]["source"]="user"
        result=prepare_render_prompt(compile_scene(scene,delivery=True),"unified",None)
        self.assertTrue(result["ok"])
        self.assertIn("全身，从头到脚完整入画",result["prompt"])

    def test_authored_and_multi_anchor_read_order_stay_independent(self):
        row=create("女生站在海边灯塔旁的观景台，日落逆光，横幅16:9，远景")
        self.assertIn("观画顺序：",row["prompt"])
        scene=deepcopy(create("女生在茶园青石小路，迈步，全身")["scene"])
        scene["fields"]["layout"]["source"]="user"
        result=prepare_render_prompt(compile_scene(scene,delivery=True),"unified",None)
        self.assertTrue(result["ok"])
        self.assertIn("观画顺序：人物全身",result["prompt"])

    def test_one_canonical_projection_strictly_replays_author_scene(self):
        row=create(direction="cinematic-teal-orange")
        scene=row["scene"]
        original=deepcopy(scene)
        compiled=compile_scene(scene,delivery=True)
        self.assertTrue(compiled["ok"])
        for style in ("unified","full","compact","legacy"):
            rendered=prepare_render_prompt(compiled,style,None)
            self.assertEqual(rendered["prompt"],row["prompt"])
        rendered=prepare_render_prompt(compiled,"unified",None)
        receipt=handoff_receipt(rendered,scene,delivery=True,prompt_style="unified",require_coordination=False)
        review=frame_review_plan(scene,handoff=receipt)
        self.assertTrue(review["handoff_admission"]["prompt_replayed"])
        self.assertEqual(scene,original)
