"""Keep one concrete model-facing witness for the same automatic relation."""
from copy import deepcopy
import unittest
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.render.render_service import prepare_render_prompt

class PromptRoleProjectionTests(unittest.TestCase):
    def test_generated_position_and_clearance_are_not_duplicate_rows(self):
        for brief in ("女生在车站","女生在花园","女生在唱片店","女生在海边灯塔旁，全身，人物为主"):
            row=create_portraits(brief,count=1)["options"][0]
            scene=row["scene"]; f=scene["fields"]
            raw=f["composition"]["value"]
            self.assertTrue(raw.startswith("人物位于"))
            prefix=raw.split("，")[0].split("。")[0]
            self.assertNotIn(prefix,row["prompt"],brief)
            self.assertIn("布局与保护：",row["prompt"])
            self.assertIn("从头到脚入画",row["prompt"])
            self.assertNotIn("画面边缘避开关节",row["prompt"])
            out=prepare_render_prompt(compile_scene(scene,delivery=True),"compact",None)
            self.assertEqual(out["prompt"],row["prompt"])
            self.assertEqual(out["scene"]["fields"]["composition"],f["composition"])
            self.assertTrue(any(t.get("reason")=="generated_position_already_rendered" and t.get("value")==prefix
                               for t in out["prompt_projection"]["omitted"]),brief)
            if brief=="女生在车站":
                self.assertIn("人物轮廓与相邻背景分开",row["prompt"])
                self.assertNotIn("轮廓与背景分离",row["prompt"])

    def test_authored_composition_preserved(self):
        row=create_portraits("女生在车站",count=1)["options"][0]
        scene=deepcopy(row["scene"]); original=scene["fields"]["composition"]["value"]
        scene["fields"]["composition"].update(source="author",locked=True)
        out=prepare_render_prompt(compile_scene(scene,delivery=True),"compact",None)
        self.assertIn(original,out["prompt"])
        self.assertFalse(any(t.get("reason")=="generated_position_already_rendered"
                            for t in out["prompt_projection"]["omitted"]))

    def test_director_preserves_actor_and_wardrobe_cues_in_separate_roles(self):
        row=create_portraits("女生在车站",count=1)["options"][0]
        out=prepare_render_prompt(compile_scene(row["scene"],delivery=True),"compact",None)
        cues={r["id"]:r["cue"] for r in out["director_plan"]["relations"] if r["status"]=="ready"}
        for identity,label in (("portrait.context-attention","动作与接触："),("portrait.context-wardrobe","服装：")):
            cue=cues[identity]
            self.assertEqual(out["prompt"].count(cue),1)
            self.assertTrue(any(line.startswith(label) and cue in line for line in out["prompt"].splitlines()))
            self.assertFalse(any(line.startswith("人物：") and cue in line for line in out["prompt"].splitlines()))
