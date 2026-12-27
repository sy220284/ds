"""Grounded visible attention after the #59 real-image pilot."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_cli import run_cli
from ds.create import create_portraits
from ds.visual_director import build_visual_director

ARCADE = "一位20岁女生，场景：红砖拱廊；画幅：4:5；半身；服装：藏青色外套；光线：斑驳光；风格：真实摄影"
WINDOW = "女生在窗边，半身，4:5"
IDENTITY = "portrait.context-attention"


def entry(value, *, source="user", status="specified"):
    return {"status": status, "value": value, "source": source}


def candidate(text):
    return create_portraits(text, count=1)["options"][0]["scene"]


def relation(spec):
    return next((row for row in build_visual_director(spec)["relations"]
                 if row["id"] == IDENTITY and row["status"] == "ready"), None)


class ContextualAttentionTests(unittest.TestCase):
    def test_arcade_actual_create_choose_strict_compile(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, scene = Path(tmp)/"create.json", Path(tmp)/"scene.json"
            def call(*args):
                proc = run_cli(*map(str,args), "--json")
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                return json.loads(proc.stdout)
            call("create", ARCADE, "--count", 1, "--out", report)
            call("choose", report, "--number", 1, "--out", scene)
            result = call("compile", scene, "--delivery", "--require-coordination", "--handoff")
            rows = result["director_plan"]["relations"]
            gaze = next((row for row in rows if row["id"] == IDENTITY), None)
            self.assertIsNotNone(gaze)
            self.assertEqual(gaze["status"], "ready")
            self.assertIn("拱廊", gaze["cue"])
            self.assertIn("视线", gaze["cue"])
            self.assertIn("头部", gaze["cue"])
            self.assertIn("肩", gaze["cue"])
            self.assertNotRegex(gaze["cue"], "微张|微笑|笑意|有人|脚步|回头")
            self.assertEqual(result["prompt"].count(gaze["cue"]), 1)
            line = next(line for line in result["prompt"].splitlines() if gaze["cue"] in line)
            self.assertTrue(line.startswith(("人物：", "动作与接触：")), line)
            self.assertIn("肩部和衣料上",result["prompt"])
            self.assertNotIn(IDENTITY,result["prompt"])
            stored=json.loads(scene.read_text())
            self.assertTrue({"fields.scene.value","fields.composition.value","fields.layout.value","fields.framing.value"} <= {row["path"] for row in gaze["evidence"]})
            for axis in ("pose","gaze","head_pose","expression"):
                self.assertNotIn("subjects.a."+axis,stored["fields"])

    def test_context_changes_target_without_inventing_scene_or_static_placeholder(self):
        arcade = candidate(ARCADE)
        window = candidate(WINDOW)
        original = deepcopy(window)
        a, w = relation(arcade), relation(window)
        self.assertIsNotNone(a)
        self.assertIsNotNone(w)
        self.assertIn("窗",w["cue"])
        self.assertNotIn("拱廊",w["cue"])
        self.assertNotEqual(a["cue"],w["cue"])
        self.assertEqual(original,window)
        self.assertIsNone(relation(candidate("女生在花园，半身，4:5")))
        # Reprojection cannot keep an earlier field-based suggestion after the
        # actual scene carrier is gone (the original goal is also updated).
        changed=deepcopy(arcade)
        changed["goal"]=ARCADE.replace("红砖拱廊","纯色墙面")
        changed["fields"]["scene"]=entry("纯色墙面")
        self.assertIsNone(relation(changed))

    def test_corresponding_light_preserves_visible_orientation_and_no_unknown_carrier(self):
        source="一位20岁女生，场景：旧书店窗边；画幅：3:4；半身；光线：侧光；风格：真实摄影"
        spec=candidate(source)
        self.assertIn("侧向受光",relation(spec)["cue"])
        self.assertTrue(any(row["id"]=="light.side" for row in build_visual_director(spec)["relations"]))
        for light in ("左侧光","右侧光","硬侧光","斜侧光","正面柔光"):
            with self.subTest(light=light):
                self.assertIsNone(relation(candidate(source.replace("侧光",light))))
        self.assertIsNone(relation(candidate("女生，场景：纯色背景；半身")))
        # A location name alone is not proof of a usable center-axis subject
        # relation. The shared classifier currently identifies a clock tower,
        # not an admitted symmetric arcade in this candidate.
        self.assertIsNone(relation(candidate("一位20岁女生，场景：旧石砌钟楼连廊；画幅：4:5；半身；光线：斑驳光；风格：真实摄影")))

    def test_existing_author_controls_veto_automatic_relation(self):
        base=candidate(ARCADE)
        for axis,value in (("gaze",{"target":"camera:lens"}),
                           ("gaze",{"target":"offscreen:left"}),
                           ("pose","站立不动"),("head_pose","正面"),
                           ("expression","微笑"),("eyelids",{"state":"closed"}),
                           ("body_orientation","背对镜头"),
                           ("gaze_expression","神情严肃"),("footwork","静止")):
            with self.subTest(axis=axis,value=value):
                spec=deepcopy(base)
                spec["fields"]["subjects.a."+axis]=entry(value)
                self.assertIsNone(relation(spec))
        spec=deepcopy(base)
        spec["fields"]["subjects.a.gaze"]=entry(None,status="unknown")
        self.assertIsNone(relation(spec))
        spec=deepcopy(base)
        spec["coherence"]={"fixed":{"subjects.a.gaze":{"target":"camera:lens"}}}
        self.assertIsNone(relation(spec))

    def test_actual_cli_head_turn_negation_aliases_preserve_author(self):
        text=ARCADE.replace("；光线：斑驳光", "")
        with tempfile.TemporaryDirectory() as tmp:
            for i, constraint in enumerate(("不要转动头部","不要扭转头部","不要扭头","不要转动脸部")):
                with self.subTest(constraint=constraint):
                    report=Path(tmp)/f"create{i}.json"
                    scene=Path(tmp)/f"scene{i}.json"
                    def call(*args):
                        proc=run_cli(*map(str,args),"--json")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        return json.loads(proc.stdout)
                    call("create",text+"；"+constraint,"--count",1,"--out",report)
                    call("choose",report,"--number",1,"--out",scene)
                    receipt=call("compile",scene,"--delivery","--require-coordination","--handoff")
                    self.assertIn(constraint,receipt["prompt"])
                    self.assertFalse(any(row["id"]==IDENTITY for row in receipt.get("director_plan",{}).get("relations",[])))
                    self.assertNotIn("头部随之轻转",receipt["prompt"])

    def test_head_motion_semantics_scoped_to_the_actual_person(self):
        spec=candidate(ARCADE)
        for clause in ("头部不要转动","脸部不要扭转","不要转动头部","头部不能转动","不要让头部转动","头部不要微微转动","头部不要转"):
            with self.subTest(clause=clause):
                changed=deepcopy(spec)
                changed["fields"]["negative"]=entry(clause)
                self.assertIsNone(relation(changed))
        for clause in ("不要转动灯具","镜头不要转动","招牌写着“不要转动头部”"):
            with self.subTest(clause=clause):
                changed=deepcopy(spec)
                changed["fields"]["negative"]=entry(clause)
                self.assertIsNotNone(relation(changed))

    def test_negative_special_and_hidden_scopes_veto(self):
        base=candidate(ARCADE)
        self.assertIsNotNone(relation(base))
        for path,value in (("negative","不要转头"),("negative","不要看向拱廊"),
                           ("style","证件照摄影"),("style","水彩插画"),
                           ("light","伦勃朗光"),("light","剪影"),
                           ("framing",{"description":"半身","excluded":["subject:a.eyes"]}),
                           ("framing","远景"),("negative","拱廊不入画")):
            with self.subTest(path=path,value=value):
                spec=deepcopy(base)
                spec["fields"][path]=entry(value)
                self.assertIsNone(relation(spec))
        for goal_suffix in ("不要转头","静态人像","正面摆拍","只看镜头"):
            with self.subTest(goal_suffix=goal_suffix):
                spec=deepcopy(base)
                spec["goal"] += "；"+goal_suffix
                self.assertIsNone(relation(spec))
        spec=deepcopy(base)
        spec["production"]["blocking"]={"actors":{"a":{"gaze":{"target":"camera:lens"}}}}
        self.assertIsNone(relation(spec))
        spec=deepcopy(base)
        spec["fields"]["subjects.b.appearance"]=entry("另一位人物")
        self.assertIsNone(relation(spec))
