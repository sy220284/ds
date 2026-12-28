"""S4 omitted wardrobe is a scene-aware design proposal, not an author fact."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.create import create_portraits
from ds.visual_director import build_visual_director
from test_cli import run_cli


IDENTITY="portrait.context-wardrobe"


def proposal(scene):
    return next((r for r in build_visual_director(scene)["relations"]
                 if r["id"]==IDENTITY and r["status"]=="ready"), None)


class AutoWardrobe(unittest.TestCase):
    def test_actual_cli_material_and_color_across_distinct_affordances(self):
        cases={
            "女生在车站": ("细织面", "连续色块"),
            "女生在花园": ("柔软哑光织物", "中明度"),
            "女生在海边": ("自然垂坠", "中深色"),
            "女生在唱片店": ("细针织", "陈列"),
            "女生在室外公园跑步": ("有弹性的织物", "活动余量"),
            "女生在室外街道；天气：雨天": ("低光泽细织面外层","衣缘收束"),
            "女生在室外公园；天气：冬季": ("厚薄层次","中深主色"),
            "女生在室外公园；天气：夏季": ("轻薄不透明织面","中明度"),

            "女生在图书馆，动作：阅读": ("衣袖边缘利落","阅读动作"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for i,(brief,marks) in enumerate(cases.items()):
                with self.subTest(brief=brief):
                    report=Path(tmp)/f"create{i}.json"
                    scene=Path(tmp)/f"scene{i}.json"
                    def call(*args):
                        p=run_cli(*map(str,args),"--json")
                        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
                        return json.loads(p.stdout)
                    call("create",brief,"--count",1,"--out",report)
                    call("choose",report,"--number",1,"--out",scene)
                    receipt=call("compile",scene,"--delivery","--require-coordination","--handoff")
                    row=next((r for r in receipt["director_plan"]["relations"] if r["id"]==IDENTITY),None)
                    self.assertIsNotNone(row)
                    self.assertEqual(row["status"],"ready")
                    for mark in marks:self.assertIn(mark,row["cue"])
                    self.assertEqual(receipt["prompt"].count(row["cue"]),1)
                    self.assertNotRegex(row["cue"],r"连衣裙|短裙|西装|制服|耳环|帽子|手机|皮包|雨伞|防水等级")
                    handoff=Path(tmp)/f"handoff{i}.json"
                    handoff.write_text(json.dumps(receipt,ensure_ascii=False))
                    review=call("frame-review",scene,"--handoff",handoff)
                    self.assertTrue(review["handoff_admission"]["prompt_replayed"])
                    self.assertTrue(any(check["id"]=="director:"+IDENTITY and check["expected"]["cue"]==row["cue"]
                                        for check in review["requirements"]))
                    fields=json.loads(scene.read_text())["fields"]
                    self.assertFalse(any("clothing" in key or "garment" in key for key in fields))
                    self.assertEqual(fields["aspect_ratio"]["value"],"9:16")
                    figure=fields["layout"]["value"]["anchors"][0]
                    # Motion has its own silhouette-driven geometry. It must
                    # not be forced back to a standing figure's height.
                    self.assertAlmostEqual(figure["box"][3],.7834821428571428 if "跑步" in brief else .84)
                    self.assertTrue(figure["keep"])
                    self.assertTrue({"fields.scene.value","fields.layout.value","fields.framing.value"} <= {w["path"] for w in row["evidence"]})
                    if "跑步" in brief or "阅读" in brief:
                        self.assertTrue(any(w["path"].endswith(".action.value") for w in row["evidence"]))
                    if "雨天" in brief:
                        self.assertTrue(any(w["path"]=="goal" and w["value"]=="雨天" for w in row["evidence"]))

    def test_explicit_clothing_background_style_and_scope_win(self):
        for brief in ("女生在花园，穿红色外套","女生在花园，不要绿色服装",
                      "女生在花园，不穿裙子","女生在花园，背景为红色",
                      "女生在花园，黑白摄影","女生在花园，面部特写",
                      "女生在纯色墙前","女生在唱片店门口"):
            with self.subTest(brief=brief):
                self.assertIsNone(proposal(create_portraits(brief,count=1)["options"][0]["scene"]))
        spec=create_portraits("女生在花园",count=1)["options"][0]["scene"]
        self.assertIsNotNone(proposal(spec))
        for axis in ("clothing","garment_material","garment_palette","silhouette"):
            with self.subTest(axis=axis):
                changed=deepcopy(spec)
                changed["fields"]["subjects.a."+axis]={"status":"unknown","value":None,"source":"author"}
                self.assertIsNone(proposal(changed))
        changed=deepcopy(spec)
        changed["coherence"]={"fixed":{"subjects.a.clothing":"白色衬衫"}}
        self.assertIsNone(proposal(changed))
        for path in ("scene","palette","depth"):
            changed=deepcopy(spec)
            changed["fields"][path]["locked"]=True
            self.assertIsNone(proposal(changed))
        for production in ({"cast":{"a":{"fixed":["clothing"]}}},{"look":{"subjects":{"a":{"garments":[{"id":"top"}]}}}}):
            changed=deepcopy(spec)
            changed["production"].update(production)
            self.assertIsNone(proposal(changed))
        changed=deepcopy(spec)
        changed["refs"]=[{"id":"identity-ref","role":"identity","subject":"a"}]
        self.assertIsNone(proposal(changed))
        changed=deepcopy(spec)
        changed["goal"]="女生在纯色墙前"
        changed["fields"]["scene"]={"status":"specified","value":"纯色墙前","source":"author"}
        self.assertIsNone(proposal(changed))
