"""A verified source-to-subject binding remains authoritative through apply and strict delivery."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import unittest

from ds.intent_planner import plan_intent,apply_plan
from ds.compiler import compile_scene


def complete_fields():
    example=json.loads(Path("examples/01-portrait.json").read_text(encoding="utf-8"))
    fields={k:v for k,v in example["fields"].items()
            if not k.startswith("subjects.") and k not in {"scene","interaction","layout","composition","framing"}}
    fields.update({"composition":{"value":"双人并列构图","status":"specified"},
                   "framing":{"value":"全身","status":"specified"},
                   "interaction":{"value":{"participants":["a","b"],"description":"两人保持各自的观看方向"},"status":"specified"}})
    return fields


class BoundActorReplay(unittest.TestCase):
    def test_applied_pair_gaze_survives_strict_compile_and_rejects_tamper(self):
        text="两人站在展厅，女孩看着男人，男人看向镜头。"
        request={"text":text,"subjects":["a","b"],"subject_bindings":{"entity:7":"b","entity:14":"a"},"fields":complete_fields()}
        report=plan_intent(request,_include_choices=False)
        self.assertFalse(report["questions"] or report["conflicts"])
        scene=apply_plan(report,"literal")
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        damaged=deepcopy(scene)
        damaged["fields"]["subjects.b.gaze"]["value"]={"target":"camera:lens","description":"看向镜头"}
        run=subprocess.run([sys.executable,"-m","ds","compile","-","--delivery","--require-coordination","--json"],
                           input=json.dumps(damaged),encoding="utf-8",capture_output=True,check=False)
        self.assertEqual(run.returncode,2,run.stdout[:300])
        self.assertFalse(json.loads(run.stdout)["ok"])
        pose=deepcopy(scene)
        pose["fields"]["subjects.b.pose"]["value"]="坐着"
        self.assertFalse(compile_scene(pose,delivery=True)["ok"])

        missing=deepcopy(scene)
        missing.pop("provenance",None)
        self.assertFalse(compile_scene(missing,delivery=True)["ok"])
        stale=deepcopy(scene)
        stale["goal"]="两人在另一处展厅"
        self.assertFalse(compile_scene(stale,delivery=True)["ok"])
        from ds.workflow import revise_scene
        revised=revise_scene(scene,{"goal":"两人在另一处展厅"})
        self.assertNotIn("author_subject_bindings",revised.get("provenance",{}))


    def test_side_roster_accepts_explicit_verified_layout_not_guessed_geometry(self):
        text="在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙，她们都看向彼此。"
        raw=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
        left,right=(r["owner"] for r in raw if r["axis"]=="identity.gender")
        fields=complete_fields()
        fields["layout"]={"status":"specified","value":{"anchors":[
            {"id":"left","role":"人物","label":"左侧人物","subject":"b","box":[.12,.15,.27,.65],"layer":"midground"},
            {"id":"right","role":"人物","label":"右侧人物","subject":"a","box":[.61,.15,.27,.65],"layer":"midground"}],
            "attention":["left","right"]}}
        report=plan_intent({"text":text,"subjects":["a","b"],"subject_bindings":{left:"b",right:"a"},"fields":fields},_include_choices=False)
        self.assertFalse(report["questions"] or report["conflicts"],report["questions"])
        scene=apply_plan(report,"literal")
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        damaged=deepcopy(scene)
        for anchor in damaged["fields"]["layout"]["value"]["anchors"]:
            anchor["subject"]="a" if anchor["subject"]=="b" else "b"
        self.assertFalse(compile_scene(damaged,delivery=True)["ok"])
        wrong_clothes=deepcopy(scene)
        wrong_clothes["fields"]["subjects.b.clothing"]["value"]="蓝裙"
        self.assertFalse(compile_scene(wrong_clothes,delivery=True)["ok"])
        provenance=scene["provenance"]["author_subject_bindings"]
        self.assertEqual(provenance["bindings"],{left:"b",right:"a"})
        for fragment in ("左边","右边"):
            self.assertTrue(any(row["text"]==fragment and "layout" in row["paths"]
                                for row in report["fact_receipt"]["spans"]))
