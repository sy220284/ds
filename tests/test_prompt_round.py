"""Prompt locks apply inside the current prompt or explicitly planned series."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest

from test_compiler import add_subject, field, make_scene
from test_method_cli import run


def base():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["subjects.a.hair"]["locked"] = True
    scene["fields"]["subjects.a.hair_style"] = field({"length":"齐肩","bangs":"薄刘海"})
    scene["fields"]["style"]["locked"] = True
    scene["fields"]["continuity"] = field({
        "description":"延续上一镜的发型",
        "locked_fields":["subjects.a.hair"],
    })
    scene["coherence"] = {"fixed":{"palette":scene["fields"]["palette"]["value"]}}
    scene["production"] = {
        "cast": {"a": {"id":"character-a","revision":1,"label":"虚构人物",
                       "hair":"齐肩发","face":"椭圆面部","fixed":["hair"],"approved_changes":["face"]}},
        "timeline":{"mode":"independent"},
        "delivery":{"count":1,"independent":True},
    }
    return scene


class PromptRoundTests(unittest.TestCase):
    def do(self, scene, *args):
        return run(*args, data=json.dumps(scene, ensure_ascii=False))

    def test_separate_round_reuses_content_but_not_field_or_cast_or_style_locks(self):
        old = base()
        original = deepcopy(old)
        code,out = self.do(old,"round","-","--goal","新画面：人物在窗边准备看向室外","--json")
        self.assertEqual(code,0,out)
        self.assertEqual(old,original)
        self.assertEqual(out["goal"],"新画面：人物在窗边准备看向室外")
        self.assertFalse(any(record.get("locked") for record in out["fields"].values()))
        self.assertEqual(out["fields"]["subjects.a.hair_style"],old["fields"]["subjects.a.hair_style"])
        self.assertNotIn("continuity",out["fields"])
        self.assertNotIn("coherence",out)
        self.assertNotIn("timeline",out["production"])
        self.assertEqual(out["production"]["delivery"],old["production"]["delivery"])
        self.assertEqual(out["production"]["cast"]["a"]["hair"],old["production"]["cast"]["a"]["hair"])
        self.assertNotIn("fixed",out["production"]["cast"]["a"])
        self.assertNotIn("approved_changes",out["production"]["cast"]["a"])
        code, result = self.do(out,"compile","-","--json")
        self.assertEqual(code,0,result)
        self.assertNotIn("延续上一镜",result["prompt"])
        self.assertNotIn("保持不变：",result["prompt"])

    def test_edit_and_lock_at_round_boundary_only_new_lock_affects_future_edits(self):
        old=base()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"changes.json"
            path.write_text(json.dumps({"palette":"中性灰","subjects.a.hair_style":{"length":"及腰","bangs":"薄刘海"}},ensure_ascii=False),encoding="utf-8")
            code, blocked=self.do(old,"revise","-","--changes",str(path),"--json")
            self.assertEqual(code,2,blocked)
            cast_path=Path(folder)/"cast-decisions.json"
            cast_path.write_text(json.dumps({"a":{"hair":{"replace":"及腰长发"}}},ensure_ascii=False),encoding="utf-8")
            code, result=self.do(old,"round","-","--goal","改做一张不同造型的提示词","--changes",str(path),"--cast-decisions",str(cast_path),"--lock","palette","--json")
            self.assertEqual(code,0,result)
            self.assertEqual(result["fields"]["subjects.a.hair_style"]["value"]["length"],"及腰")
            self.assertEqual({k for k,v in result["fields"].items() if v.get("locked")},{"palette"})
            code,prompt=self.do(result,"compile","-","--json")
            self.assertEqual(code,0,prompt)
            # Unified output renders the lock at the relevant visual field.
            lock_lines=[line for line in prompt["prompt"].splitlines() if line.startswith("保持")]
            self.assertEqual(lock_lines, ["保持配色：中性灰"])
            self.assertEqual(prompt["scene"], result)
            code, next_scene=self.do(result,"round","-","--goal","不沿用前轮配色锁","--json")
            self.assertEqual(code,0,next_scene)
            self.assertNotIn("locked",next_scene["fields"]["palette"])

    def test_replacing_actor_action_in_new_round_does_not_inherit_old_phase(self):
        old=base()
        stage={"action":"umbrella_close","phase":"collapse","target":"object:umbrella"}
        old["fields"]["subjects.a.action"]=field({"description":"手正在收拢伞面","action_stage":stage})
        old["production"]["blocking"]={
            "objects":{"umbrella":{"kind":"prop","label":"雨伞"}},
            "actors":{"a":{"action_stage":stage}},
            "frame_action":{**stage,"subject":"a"},
        }
        new_action={"description":"绕上束带","action_stage":{**stage,"phase":"fasten_strap"}}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"changes.json"
            path.write_text(json.dumps({"subjects.a.action":new_action},ensure_ascii=False),encoding="utf-8")
            code,out=self.do(old,"round","-","--goal","新提示词：合伞之后再绑束带","--changes",str(path),"--json")
        self.assertEqual(code,0,out)
        self.assertNotIn("frame_action",out["production"]["blocking"])
        self.assertNotIn("a",out["production"]["blocking"]["actors"])
        self.assertEqual(out["fields"]["subjects.a.action"]["value"],new_action)
        self.assertIn("frame_action",old["production"]["blocking"])

    def test_invalid_lock_never_returns_partially_unlocked_scene(self):
        for path in ("unknown-field","continuity"):
            code,err=self.do(base(),"round","-","--goal","新的画面","--lock",path,"--json")
            self.assertEqual(code,2,err)
            self.assertIn("error",err)
            self.assertNotIn("fields",err)
        shell=base()
        shell["fields"]["camera.lens_mm"]={"status":"unknown","value":None}
        code,err=self.do(shell,"round","-","--goal","新的画面","--lock","camera.lens_mm","--json")
        self.assertEqual(code,2,err)
        self.assertEqual(err["error"]["code"],"round_lock_requires_value")

    def test_old_spec_compile_and_same_round_revision_preserve_locks(self):
        scene=base()
        code,compiled=self.do(scene,"compile","-","--json")
        self.assertEqual(code,0,compiled)
        self.assertIn("延续上一镜",compiled["prompt"])
        self.assertTrue(compiled["scene"]["fields"]["subjects.a.hair"]["locked"])
        brief={"profile":"portrait","goal":"正常新简报","subjects":["a"],"fields":{
            "subjects.a.appearance":field("虚构成年人"),
            "subjects.a.hair":{**field("短发"),"locked":True}}}
        code,new=self.do(brief,"draft","-","--scene-only","--json")
        self.assertEqual(code,0,new)
        self.assertEqual({k for k,v in new["fields"].items() if v.get("locked")},{"subjects.a.hair"})
