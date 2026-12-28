"""Real-release regressions for usable near-frame and background clearance."""
import json
import tempfile
import unittest
from pathlib import Path

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.default_lifecycle import replaceable_shot_composition
from ds.semantic_geometry import project_geometry
from test_cli import run_cli


PIER = "一位20岁女生，场景：旧码头木栈道；画幅：4:5；半身；服装：米白针织衫；视线：看向左侧；光线：侧光；风格：真实摄影"
ARCH = "一位20岁女生，场景：红砖拱廊；画幅：4:5；半身；服装：藏青色外套；光线：斑驳光；风格：真实摄影"


def box(row):
    return row["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"]


class PortraitEdgeClearanceTests(unittest.TestCase):
    def test_pier_keeps_height_and_gaze_room_without_right_edge_tangency(self):
        row = create_portraits(PIER)["options"][0]
        x, y, w, h = box(row)
        self.assertAlmostEqual(h, .80)
        self.assertAlmostEqual(y+h,1.)
        self.assertGreater(x+w/2, .54)
        self.assertGreaterEqual(1-x-w, .06-1e-8)
        self.assertGreater(x, 1-x-w)
        self.assertIn("画面偏右", row["prompt"])
        self.assertNotIn("右侧三分线", row["prompt"])
        # Full sized visible half-body, aligned to the bottom, leaves a
        # moderate top margin rather than the previously inflated narrow band.
        self.assertAlmostEqual(y,.20)
        self.assertNotIn("头顶上方留出一条清楚的背景窄带", row["prompt"])
        self.assertIn("上方少量空间", row["prompt"])
        self.assertAlmostEqual(w*(4/5)/h,.64)
        self.assertIn("右侧肩臂与画边之间留出可辨的窄带背景", row["prompt"])
        self.assertTrue(replaceable_shot_composition(row["scene"]))

    def test_center_architecture_places_existing_structure_away_from_head(self):
        row = create_portraits(ARCH)["options"][0]
        x, y, w, h = box(row)
        self.assertAlmostEqual(x+w/2, .5)
        self.assertAlmostEqual(h, .80)
        self.assertAlmostEqual(y+h,1.)
        self.assertGreaterEqual(min(x,1-x-w),.06-1e-8)
        self.assertAlmostEqual(w*(4/5)/h,.64)
        self.assertIn("头肩后保留连续背景", row["prompt"])
        self.assertIn("已有结构边线与交接点避开头肩", row["prompt"])
        self.assertIn("若上方已有构件入画，发顶与其轮廓之间留出可辨空隙", row["prompt"])
        self.assertNotIn("吊灯", row["prompt"])
        self.assertTrue(compile_scene(row["scene"], delivery=True)["ok"])

    def test_explicit_thirds_small_scale_and_intentional_face_are_not_rewritten(self):
        third = create_portraits(PIER+"；构图：三分法")["options"][0]
        x, _, w, _ = box(third)
        self.assertAlmostEqual(x+w/2, 2/3)
        self.assertIn("右侧纵向三分线", third["prompt"])
        small = create_portraits("女生在天台，人物只占画高5%")["options"][0]
        self.assertAlmostEqual(box(small)[3], .05)
        face = create_portraits("女生在天台，面部特写")["options"][0]
        self.assertNotIn("头顶上方留出一条清楚的背景窄带", face["prompt"])
        self.assertNotIn("肩臂与画边", face["prompt"])
        # The exact author layout is not reinterpreted as a protected
        # photographic recommendation, even if tight near one edge.
        scene=third["scene"]
        scene["fields"]["layout"]["locked"]=True
        self.assertNotIn("肩臂与画边", "；".join(project_geometry(scene)["details"]))

    def test_narrow_canvas_fit_and_author_side_still_leave_real_space(self):
        narrow = create_portraits("女生在车站，半身，9:16")["options"][0]
        x, _, w, h = box(narrow)
        self.assertAlmostEqual(x+w/2, .5)
        self.assertGreaterEqual(min(x,1-x-w), .06-1e-8)
        self.assertGreater(h,.75)
        right = create_portraits(PIER.replace("4:5", "9:16")+"；构图：人物位于画面偏右的位置")["options"][0]
        x, _, w, h = box(right)
        self.assertGreater(x+w/2, .54)
        self.assertGreaterEqual(1-x-w, .06-1e-8)
        self.assertGreater(h,.65)
        self.assertEqual(right["scene"]["fields"]["composition"]["value"], "人物位于画面偏右的位置")
        full=create_portraits("女生在天台，全身，9:16，看向左侧")["options"][0]
        x, _, w, h=box(full)
        self.assertGreaterEqual(1-x-w,.06-1e-8)
        self.assertGreater(h,.7)
        wide=create_portraits(PIER.replace("4:5","3:2"))["options"][0]
        x, y, w, h=box(wide)
        self.assertAlmostEqual(x+w/2,2/3)
        self.assertAlmostEqual(h,.80)
        self.assertAlmostEqual(y+h,1.)
        self.assertAlmostEqual(w*(3/2)/h,.64)

    def test_background_clearance_is_owned_and_bound_to_existing_scene(self):
        from ds.scene_visual_effects import effect_value, stale_author_fact_effects
        from copy import deepcopy
        row = create_portraits(ARCH)["options"][0]
        original = row["scene"]
        self.assertTrue(effect_value("depth",original["fields"]["depth"]["value"]))
        changed = deepcopy(original)
        changed["fields"]["scene"]["value"] = "空旷海滩"
        self.assertTrue(any(i["path"] == "fields.depth" for i in stale_author_fact_effects(changed)))
        # No invented fixture/architecture for a scene with no such carrier.
        self.assertNotIn("已有结构边线与交接点避开头肩", create_portraits(PIER)["options"][0]["prompt"])

    def test_author_veto_beats_automatic_clearance_through_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            for i,clause in enumerate(("不要让头肩后面有背景", "不要背景结构避开头部")):
                report=Path(directory) / f"veto-{i}.json"
                scene=Path(directory) / f"veto-scene-{i}.json"
                created=run_cli("create",ARCH+"；"+clause,"--count","1","--out",str(report),"--json")
                self.assertEqual(created.returncode,0,created.stdout)
                chosen=run_cli("choose",str(report),"--number","1","--out",str(scene),"--json")
                self.assertEqual(chosen.returncode,0,chosen.stdout)
                result=run_cli("compile",str(scene),"--delivery","--require-coordination","--handoff","--json")
                self.assertEqual(result.returncode,0,result.stdout)
                prompt=json.loads(result.stdout)["prompt"]
                self.assertIn(clause,prompt)
                self.assertNotIn("头肩后保留连续背景",prompt)
                self.assertNotIn("已有结构边线与交接点避开头肩",prompt)
                self.assertNotIn("头顶上方留出一条清楚的背景窄带",prompt)
            # An ordinary model-ready half-body anchor with positive top
            # clearance cannot promise a genuinely zero head margin.
            blocked=run_cli("create",ARCH+"；不要头顶留白","--count","1","--json")
            self.assertEqual(blocked.returncode,2,blocked.stdout)
            self.assertIn("头顶",blocked.stdout)
            # General negative space remains a separate concept from exact
            # shoulder-to-edge contact; do not add the contradicted soft cue.
            row=create_portraits(PIER+"；不要右边留白")["options"][0]
            self.assertIn("不要右边留白",row["prompt"])
            self.assertNotIn("右侧肩臂与画边之间留出可辨的窄带背景",row["prompt"])
            blocked=run_cli("create",PIER+"；不要右侧肩臂与画边留空","--count","1","--json")
            self.assertEqual(blocked.returncode,2,blocked.stdout)
            self.assertIn("肩臂",blocked.stdout)
            # Older context-specific depth recipes are not another route
            # for an opposite automatic head/background instruction.
            roof=create_portraits("女生在天台，半身，不要背景结构避开头部")["options"][0]
            self.assertIn("不要背景结构避开头部",roof["prompt"])
            self.assertNotIn("边缘线避开头部",roof["prompt"])
            self.assertNotIn("轮廓与背景分离",roof["prompt"])

    def test_veto_scoping_and_persisted_conflict(self):
        from copy import deepcopy
        from ds.default_visual_vetoes import frame_clearance_vetoes
        from ds.scene_visual_effects import stale_author_fact_effects
        base=create_portraits(ARCH)["options"][0]["scene"]
        for phrase in ("展示牌写着“不要头顶留白”", "不要头顶留白的照片", "是否不要头顶留白？"):
            quoted=deepcopy(base)
            quoted["goal"]+="；"+phrase
            self.assertNotIn("frame_top_space",frame_clearance_vetoes(quoted))
        stale=deepcopy(base)
        stale["goal"]+="；不要背景结构避开头部"
        self.assertTrue(any(i["path"]=="fields.depth" for i in stale_author_fact_effects(stale)))
        blocked=deepcopy(base)
        blocked["goal"]+="；不要头顶留白"
        self.assertFalse(compile_scene(blocked,delivery=True)["ok"])
        with tempfile.TemporaryDirectory() as directory:
            changes=Path(directory)/"changes.json"
            changes.write_text(json.dumps({"goal":stale["goal"]},ensure_ascii=False),encoding="utf-8")
            revised=run_cli("revise","-","--changes",str(changes),"--json",data=json.dumps(base,ensure_ascii=False))
            self.assertEqual(revised.returncode,0,revised.stdout)
            updated=json.loads(revised.stdout)
            self.assertEqual(updated["goal"],stale["goal"])
            self.assertNotIn("depth",updated["fields"])
            self.assertIn("头肩后保留连续背景",base["fields"]["depth"]["value"])
            result=run_cli("compile","-","--delivery","--require-coordination","--handoff","--json",
                           data=json.dumps(updated,ensure_ascii=False))
            self.assertEqual(result.returncode,0,result.stdout)
            prompt=json.loads(result.stdout)["prompt"]
            self.assertIn("不要背景结构避开头部",prompt)
            self.assertNotIn("头肩后保留连续背景",prompt)

    def test_actual_create_choose_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            for prefix, brief, expected in (("pier", PIER, "右侧肩臂与画边之间"),
                                             ("arch", ARCH, "已有结构边线与交接点避开头肩")):
                report=Path(directory) / (prefix+".json")
                scene=Path(directory) / (prefix+"-scene.json")
                created=run_cli("create",brief,"--count","1","--out",str(report),"--json")
                self.assertEqual(created.returncode,0,created.stdout)
                chosen=run_cli("choose",str(report),"--number","1","--out",str(scene),"--json")
                self.assertEqual(chosen.returncode,0,chosen.stdout)
                result=run_cli("compile",str(scene),"--delivery","--require-coordination","--handoff","--json")
                self.assertEqual(result.returncode,0,result.stdout)
                self.assertIn(expected,json.loads(result.stdout)["prompt"])
