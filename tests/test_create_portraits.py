"""End-to-end checks for portrait exploration and literal constraint boundaries."""
from copy import deepcopy
import itertools
import json
from pathlib import Path
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.shot_options import shot_options
from ds.workflow import WorkflowError
from ds.frame_review import frame_review_plan, review_frame
from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]
GOAL = "雨后的街角，一个女生回头微笑"


class PortraitCreation(unittest.TestCase):
    def test_wardrobe_boundaries(self):
        for garment, person, place in itertools.product(
                ("蓝裙", "白衬衣", "砖红开衫"), ("女士", "女性", "男士", "女生"), ("在公园", "在窗边", "在天台")):
            for subject in (f"{person}穿{garment}", f"穿{garment}的{person}"):
                text = subject+place+"微笑"
                with self.subTest(text=text):
                    plan = plan_intent({"text": text})
                    scene = plan["candidates"][0]["scene"]
                    self.assertEqual(scene["fields"]["subjects.a.clothing"]["value"], garment)
                    self.assertEqual(scene["fields"]["scene"]["value"], place)
                    self.assertEqual(scene["goal"], text)

    def test_real_pipeline(self):
        text = "一位20岁女生在天台穿砖红开衫右手托玻璃罐插三朵雏菊左手捏青绿衣夹，视线：看向左侧竖幅4:5，自然光"
        p = run_cli("plan", "--text", text, "--json")
        p = run_cli("apply-plan", "-", "--candidate", "literal", "--json", data=p.stdout)
        s = json.loads(p.stdout)
        p = run_cli("shot-options", "-", "--json", data=p.stdout)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertEqual(len(json.loads(p.stdout)["options"]), 9)
        s["fields"]["framing"]["source"] = "user"
        with self.assertRaises(WorkflowError):
            shot_options(s)
        del s["fields"]["framing"]["source"]
        with self.assertRaises(WorkflowError):
            shot_options(s)
        s["fields"]["framing"]["source"] = "plan:open"
        self.assertFalse(any("/face-" in o["id"] for o in shot_options(s, expand=True)["options"]))

    def test_final_admission_and_quotes(self):
        b = json.loads((ROOT / "docs/bridge-shot-brief.json").read_text())
        scene = shot_options(b, select="graphic-high-chroma/wide-left")
        for prefix in ("人物居中。", "只拍面部特写，不要全身。", "低机位仰拍。", "人物只占画高5%。"):
            result = compile_scene({**scene, "goal": prefix + b["goal"]}, delivery=True)
            self.assertFalse(result["ok"], prefix)
            self.assertIn("GOAL_LITERAL_CONFLICT", [x["code"] for x in result["issues"]])
        for prefix in ("标牌写着“人物居中”。", "穿着半身裙。", "人物只占画高12%。"):
            self.assertTrue(compile_scene({**scene, "goal": prefix+b["goal"]}, delivery=True)["ok"])

    def test_ranking_and_reuse(self):
        a = create_portraits(GOAL, count=5)
        self.assertEqual(a["shortfall"], 0)
        self.assertFalse(a["backend_called"])
        # A family label is a retrieval hint, not an independent visual
        # mechanism. Different actual frame/angle/light and composition
        # geometry are the witnesses; complementary positions may share a
        # crop without pretending to be different full-shot families.
        signatures=set()
        mechanisms=set()
        heights=set()
        for row in a["options"]:
            fields=row["scene"]["fields"]
            mechanism=tuple(json.dumps(fields[path]["value"],ensure_ascii=False,sort_keys=True)
                            for path in ("framing","camera.angle","light"))
            mechanisms.add(mechanism)
            anchor=fields["layout"]["value"]["anchors"][0]
            self.assertEqual(anchor["role"],"人物全身")
            self.assertIn("从头到脚入画",row["prompt"])
            heights.add(round(anchor["box"][3],4))
            signatures.add((*mechanism,json.dumps(fields["layout"]["value"],
                                                   ensure_ascii=False,sort_keys=True)))
        self.assertEqual(len(signatures),5)
        # With no automatic partial crop, variation must arise from
        # complete-figure scale, position and camera mechanisms.
        self.assertGreaterEqual(len(mechanisms),2)
        self.assertGreaterEqual(len(heights),3)
        first = a["options"][0]
        f = first["scene"]["fields"]
        self.assertEqual(f["aspect_ratio"]["value"], "9:16")
        self.assertEqual(f["subjects.a.hair"]["value"], "披肩散发")
        self.assertNotIn("subjects.a.clothing", f)
        self.assertIn("回头", first["prompt"])
        before = deepcopy(first["scene"])
        again = create_portraits(GOAL, avoid=[first["scene"]])
        self.assertNotEqual(first["id"], again["options"][0]["id"])
        self.assertEqual(first["scene"], before)

    def test_declared_controls_and_scale(self):
        for text, prefix in (("只拍面部特写，不要全身", "face"), ("半身", "waist"), ("人物只占画高5%", "scale")):
            # Fix the width explicitly for the three-position contract.
            result = create_portraits("一位女生在天台，"+text+"，4:5", count=5)
            self.assertEqual(result["shortfall"], 2)
            self.assertTrue(all("/"+prefix+"-" in o["id"] for o in result["options"]))
        self.assertIn("5%", result["options"][0]["prompt"])
        chosen = create_portraits("一位女生在天台，低机位仰拍，画幅：3:2")["options"][0]
        self.assertIn("低机位仰拍", chosen["prompt"])
        self.assertIn("3:2", chosen["prompt"])
        self.assertTrue(create_portraits("一位女生在天台看向左侧")["options"][0]["id"].endswith("right"))

    def test_create_cli_and_limits(self):
        p = run_cli("create", GOAL, "--scene-only", "--json")
        self.assertEqual(p.returncode, 0, p.stdout)
        q = run_cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style",
                    "compact", "--handoff", "--json", data=p.stdout)
        self.assertEqual(json.loads(q.stdout)["status"], "admitted")
        self.assertEqual(json.loads(q.stdout)["prompt"], run_cli("create", GOAL).stdout.strip())
        for args in ((GOAL, "--count", "9"), (GOAL, "--scene-only", "--count", "2"), ("无人山谷",)):
            self.assertEqual(run_cli("create", *args, "--json").returncode, 2)

    def test_review_protects_passing_axis(self):
        b = json.loads((ROOT / "docs/bridge-shot-brief.json").read_text())
        s = shot_options(b, select="graphic-high-chroma/wide-left")
        s["fields"]["layout"]["value"]["anchors"][0].update(label="旅行者", role="全身人像")
        plan = frame_review_plan(s, measurements="figures")
        items = [{"id": "layout.measure:figure:"+key, "state": "pass", "measured": val}
                 for key,val in (("center_x", .331), ("center_y", .585), ("height_fraction", .156))]
        r = review_frame(s, {"plan_id": plan["plan_id"], "items": items}, measurements="figures")
        self.assertIn("保持在33.10%", r["correction_prompt"])
        self.assertIn("向下移", r["correction_prompt"])

    def test_project_only_saves_on_request(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            args = ("create", GOAL, "--project", tmp, "--json")
            a = json.loads(run_cli(*args).stdout)
            self.assertFalse(list(Path(tmp).iterdir()))
            b = json.loads(run_cli(*args, "--remember").stdout)
            self.assertEqual(a["options"], b["options"])
            c = json.loads(run_cli(*args, "--avoid-recent", "1").stdout)
            self.assertNotEqual(b["options"][0]["id"], c["options"][0]["id"])
            self.assertEqual(len(list(Path(tmp).iterdir())), 1)

    def test_declining_axis_pauses_further_edits(self):
        from tempfile import TemporaryDirectory
        b = json.loads((ROOT / "docs/bridge-shot-brief.json").read_text())
        scene = shot_options(b, select="graphic-high-chroma/wide-left")
        plan = frame_review_plan(scene, measurements="figures")
        def observations(x, y, height):
            return {"plan_id": plan["plan_id"], "items": [
                {"id": "layout.measure:figure:"+key, "measured": value, "state": "pass"}
                for key, value in (("center_x", x), ("center_y", y), ("height_fraction", height))]}
        with TemporaryDirectory() as tmp:
            before, after = Path(tmp)/"a.json", Path(tmp)/"b.json"
            before.write_text(json.dumps(observations(.25, .605, .215)))
            after.write_text(json.dumps(observations(.331, .585, .156)))
            r = run_cli("frame-review", "-", "--measure-figures", "--previous", str(before),
                        "--observed", str(after), "--json", data=json.dumps(scene))
            self.assertEqual(r.returncode, 2)
            report = json.loads(r.stdout)
            self.assertTrue(report["comparison"]["pause_correction"])
            self.assertEqual(report["comparison"]["regressed"], ["layout.measure:figure:center_y"])
            self.assertNotIn("correction_prompt", report)
