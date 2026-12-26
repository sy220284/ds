"""Real CLI tests for one-frame focus and scoped over-shoulder composition."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_compiler import add_subject, field, make_scene

ROOT = Path(__file__).resolve().parents[1]
FOCUS = "depth-focus"
OTS = "over-shoulder"


def example(kind=FOCUS, alternate=False):
    scene = make_scene("portrait")
    scene["goal"] = "同一时刻的独立画面，人物和道具不移动"
    scene["fields"]["scene"] = field("玻璃温室" if alternate else "门廊与旧木桌")
    scene["fields"]["style"] = field("水彩插画" if alternate else "自然摄影")
    scene["fields"]["focus"] = field(None, "unknown")
    scene["production"] = {"cast": {}, "blocking": {"actors": {}, "objects": {}},
                           "capture": {"motion_intent": "still"}}
    for ident, label, pos in (("a", "青衣旅人", "门边"), ("b", "灰衣向导", "木桌边"))[:1 if kind == FOCUS else 2]:
        add_subject(scene, ident)
        scene["fields"][f"subjects.{ident}.appearance"] = field("FACE-"+ident.upper()+" 既有五官", locked=True)
        scene["fields"][f"subjects.{ident}.clothing"] = field("全身衣裙鞋 " + ident, locked=True)
        scene["fields"][f"subjects.{ident}.clothing_detail"] = field({"shoulders": ident.upper()+"-SHOULDER 布料和肩缝", "collar": ident.upper()+"-COLLAR 立领"})
        scene["fields"][f"subjects.{ident}.pose"] = field({"position": pos, "stance": "站立不移动"})
        scene["fields"][f"subjects.{ident}.gaze"] = field({"target": "offscreen:left"} if kind == FOCUS else {"target": "subject:" + ("b" if ident == "a" else "a")})
        scene["production"]["cast"][ident] = {"id": "person-"+ident, "revision": 1, "label": label}
    if kind == FOCUS:
        scene["production"]["blocking"]["objects"]["token"] = {"kind": "prop", "label": "黄铜罗盘" if alternate else "蜡封信封"}
        scene["fields"]["layout"] = field({"anchors": [
            {"id": "near", "label": "前景道具", "role": "道具", "box": [.1,.6,.3,.2], "layer": "foreground", "keep": True},
            {"id": "far", "label": "后景人物", "role": "人物", "box": [.55,.2,.25,.65], "layer": "background", "subject": "a", "keep": True}],
            "controls": {"bindings": {"near": "object:token", "far": "subject:a"}}})
        scene["fields"]["framing"] = field({"description": "道具与人物完整入画", "visible": ["anchor:near", "anchor:far"]})
        params = {"actor": "a", "prop": "token", "prop_anchor": "near", "actor_anchor": "far", "target":"prop"}
    else:
        scene["fields"]["interaction"] = field({"participants": ["a", "b"], "description": "两人站在原位交谈，没有递物或移动"})
        for path in ("composition", "framing", "camera.angle"):
            scene["fields"][path] = field(None, "unknown")
        params = {"near": "a", "far": "b", "shoulder_edge": "left"}
    return scene, params


class FrameRecipeTests(unittest.TestCase):
    def cli(self,*args):
        p=subprocess.run([sys.executable,"-m","ds",*args,"--json"],cwd=ROOT,capture_output=True,text=True)
        self.assertFalse(p.stderr,p.stderr)
        return p.returncode,json.loads(p.stdout)

    def operation(self,kind,scene,params,op="preview",flags=()):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"scene.json",Path(tmp)/"params.json"
            a.write_text(json.dumps(scene,ensure_ascii=False),encoding="utf-8")
            b.write_text(json.dumps(params,ensure_ascii=False),encoding="utf-8")
            return self.cli("frame-recipe",op,str(a),kind,"--params",str(b),*flags)

    def test_registry_is_single_frame_only_and_old_series_command_absent(self):
        code,rows=self.cli("frame-recipe","list")
        self.assertEqual(code,0,rows)
        self.assertEqual({r["id"] for r in rows},{FOCUS,OTS})
        for ident in (FOCUS,OTS):
            code,row=self.cli("frame-recipe","show",ident)
            self.assertEqual(code,0,row)
            self.assertEqual(row["scope"],"single_frame")
        self.assertEqual(self.cli("series-recipe","list")[0],2)

    def test_focus_selects_one_target_only_and_preserves_all_else(self):
        for target in ("prop","actor"):
            scene,params=example();params["target"]=target
            code,out=self.operation(FOCUS,scene,params)
            self.assertEqual(code,0,out)
            self.assertNotIn("shots",out)
            self.assertNotIn("scenes",out)
            self.assertEqual([x["path"] for x in out["changes"]],["focus"])
            expected=deepcopy(scene);expected["fields"]["focus"]=out["scene"]["fields"]["focus"]
            self.assertEqual(expected,out["scene"])
            self.assertEqual(out["focus_target"]["binding"],"object:token" if target=="prop" else "subject:a")
            code,spec=self.operation(FOCUS,scene,params,"apply")
            self.assertEqual(code,0,spec)
            self.assertEqual(spec,out["scene"])
            self.assertNotIn("scene",spec)
            self.assertEqual(out["actual_image"],"not_inspected")

    def test_focus_independent_authored_distance_and_optical_controls(self):
        scene,params=example();params["focus_distance_m"]=2.75
        scene["fields"]["focus"]=field({"controls":{"projection":{"model":"rectilinear"}}})
        code,out=self.operation(FOCUS,scene,params)
        self.assertEqual(code,0,out)
        self.assertEqual(out["scene"]["fields"]["camera.focus_distance_m"]["value"],2.75)
        self.assertEqual(out["scene"]["fields"]["focus"]["value"]["controls"]["projection"],{"model":"rectilinear"})

    def test_focus_rejects_conflicts_unknown_bindings_hidden_and_flat_depth(self):
        for change in (lambda s,p:p.update(actor="missing"),lambda s,p:p.update(prop="missing"),
                       lambda s,p:p.update(target="both"),lambda s,p:p.update(focus_distance_m=True),
                       lambda s,p:s["fields"]["layout"]["value"]["anchors"][1].update(layer="foreground"),
                       lambda s,p:s["fields"]["framing"]["value"].update(subject_visibility={"a":{"mode":"offscreen"}}),
                       lambda s,p:s["fields"].update(focus=field({"primary":"其他目标"})),
                       lambda s,p:s["fields"].update({"camera.focus_distance_m":field(1.5)})):
            scene,params=example();change(scene,params)
            code,out=self.operation(FOCUS,scene,params)
            self.assertEqual(code,2,out)
            self.assertNotIn("scene",out)

    def test_over_shoulder_emits_one_scene_with_owned_visible_wardrobe(self):
        for near,far,edge in (("a","b","left"),("b","a","right")):
            scene,params=example(OTS);params.update(near=near,far=far,shoulder_edge=edge)
            original=deepcopy(scene)
            code,out=self.operation(OTS,scene,params)
            self.assertEqual(code,0,out)
            self.assertEqual(scene,original)
            output=out["scene"]
            for path,value in original["fields"].items():
                if path.startswith("subjects."):self.assertEqual(output["fields"][path],value)
            binding=output["fields"]["layout"]["value"]["controls"]["bindings"]
            self.assertEqual(binding["frame-near-shoulder"],"subject:"+near)
            self.assertEqual(binding["frame-far-face"],"subject:"+far)
            self.assertTrue(out["checks"])
            with tempfile.TemporaryDirectory() as tmp:
                file=Path(tmp)/"out.json";file.write_text(json.dumps(output,ensure_ascii=False),encoding="utf-8")
                for style in ("full","compact","legacy"):
                    code,compiled=self.cli("compile",str(file),"--prompt-style",style)
                    self.assertEqual(code,0,compiled)
                    prompt=compiled["prompt"]
                    self.assertEqual(out["prompt"],prompt)
                    self.assertEqual(out["prompt_style"],"unified")
                    for name in ("灰衣向导","青衣旅人"):
                        self.assertNotIn(name+"的"+name+"的",prompt)
                    self.assertIn("A-SHOULDER",prompt)
                    self.assertIn("B-SHOULDER",prompt)
                    self.assertNotIn("全身衣裙鞋",prompt)
                    self.assertNotIn("subject:a",prompt)
                    self.assertNotIn("FACE-"+near.upper(),prompt)
                    self.assertIn("FACE-"+far.upper(),prompt)
            self.assertNotIn("shots",out)

    def test_ots_requires_two_people_and_scoped_shoulders_not_full_outfit(self):
        for change in (lambda s,p:p.update(far="a"),lambda s,p:add_subject(s,"c"),
                       lambda s,p:s["fields"].pop("subjects.a.clothing_detail"),
                       lambda s,p:s["fields"]["subjects.a.clothing_detail"].update(value="整身服装文字"),
                       lambda s,p:s["fields"]["subjects.a.clothing_detail"]["value"].update(shoes="鞋子"),
                       lambda s,p:s["fields"]["subjects.a.clothing_detail"]["value"].update(full_outfit="连衣裙"),
                       lambda s,p:s["fields"]["subjects.a.pose"]["value"].pop("position")):
            scene,params=example(OTS);change(scene,params)
            code,out=self.operation(OTS,scene,params)
            self.assertEqual(code,2,out)
            self.assertNotIn("scene",out)

    def test_explicit_overrides_never_bypass_locks_or_not_applicable(self):
        scene,params=example();scene["fields"]["focus"]=field("原有焦点")
        self.assertEqual(self.operation(FOCUS,scene,params)[0],2)
        self.assertEqual(self.operation(FOCUS,scene,params,flags=("--replace","focus.description"))[0],0)
        scene["fields"]["focus"]["locked"]=True
        self.assertEqual(self.operation(FOCUS,scene,params,flags=("--replace","focus.description"))[0],2)
        scene["fields"]["focus"]=field(None,"not_applicable")
        self.assertEqual(self.operation(FOCUS,scene,params)[0],2)

    def test_ots_does_not_silently_rewrite_gaze_camera_or_reference(self):
        for change in (lambda s:s["fields"]["subjects.a.gaze"].update(value={"target":"camera:lens"}),
                       lambda s:s["fields"].update({"camera.distance":field("旧的单机位距离")}),
                       lambda s:s.update(refs=[{"id":"fixed-view","role":"camera"}])):
            scene,params=example(OTS);change(scene)
            self.assertEqual(self.operation(OTS,scene,params)[0],2)

    def test_no_implicit_multi_image_delivery_or_unused_override(self):
        scene,params=example();scene["production"]["delivery"]={"count":2,"independent":True}
        self.assertEqual(self.operation(FOCUS,scene,params)[0],2)
        scene,params=example()
        self.assertEqual(self.operation(FOCUS,scene,params,flags=("--replace","focus.description"))[0],2)

if __name__=="__main__":unittest.main()
