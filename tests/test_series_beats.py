"""Atomic authored beat changes through the public series-plan CLI."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.methods import load_methods
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def load_base():
    base = json.loads((ROOT / "examples/07-layout.json").read_text(encoding="utf-8"))
    base["fields"]["camera.orientation"] = {"value":{"yaw_deg":0,"pitch_deg":0},"status":"specified"}
    base["fields"]["camera.angle"] = {"value":{"horizontal":"正面"},"status":"specified"}
    base["fields"]["subjects.a.action"] = {"value":{"phase":"接伞前"},"status":"variable"}
    base["fields"]["subjects.a.hair"]["status"] = "inherited"
    return base


def beat(key, changes=None, selections=None):
    plan = {"id":key,"purpose":f"虚构雨棚分镜：{key}"}
    if changes is not None:
        plan["changes"] = changes
    if selections is not None:
        plan["selections"] = selections
    return plan


def plan(base, beats):
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "beats.json"
        file.write_text(json.dumps({"beats":beats},ensure_ascii=False),encoding="utf-8")
        return run("series-plan","-","--beats",str(file),"--json",data=json.dumps(base,ensure_ascii=False))


class SeriesBeatChangeTests(unittest.TestCase):
    def test_typed_layout_camera_and_action_change_together_without_fading_identity(self):
        base = load_base()
        original = base["fields"]["layout"]["value"]
        close = deepcopy(original)
        close["anchors"][0]["box"][0] += .02
        moved = deepcopy(original)
        moved["anchors"][0]["box"][0] -= .11
        beats = [
            beat("base", selections=[]),
            beat("duplicate", changes={}),
            beat("near", changes={"layout":close}),
            beat("new-perspective", changes={
                "layout":moved,"camera.angle":{"horizontal":"右前方"},
                "camera.orientation":{"yaw_deg":35,"pitch_deg":-7},
                "subjects.a.action":{"phase":"手指已经托住伞柄"},
            }),
            beat("reset", selections=[]),
        ]
        code, out = plan(base,beats)
        self.assertEqual(code,0,out)
        pairs={(p["left"],p["right"]):p["kind"] for p in out["audit"]["pairs"]}
        self.assertEqual((pairs[0,1],pairs[0,2],pairs[0,3],pairs[0,4]),("exact","near","distinct","exact"))
        shot = out["scenes"][3]["fields"]
        self.assertEqual(shot["layout"]["value"],moved)
        self.assertEqual(shot["camera.orientation"]["value"],{"yaw_deg":35,"pitch_deg":-7})
        self.assertEqual(shot["subjects.a.action"],{"value":{"phase":"手指已经托住伞柄"},"status":"variable"})
        self.assertTrue(any(token in out["shots"][3]["prompt"] for token in ("35°","35 度")))
        self.assertEqual(out["scenes"][4]["fields"],base["fields"])
        for scene in out["scenes"]:
            self.assertEqual(scene["fields"]["subjects.a.hair"],base["fields"]["subjects.a.hair"])
            self.assertTrue(scene["fields"]["subjects.a.hair"]["locked"])

    def test_beat_changes_cannot_unlock_or_add_fields(self):
        for path,value,expected in (
            ("subjects.a.hair","短发","locked_field"),
            ("subjects.a.smile","闭唇浅笑","unknown_field"),
        ):
            with self.subTest(path=path):
                code,out=plan(load_base(),[beat("first",selections=[]),beat("blocked",{path:value})])
                self.assertEqual(code,2,out)
                self.assertEqual(out["error"]["code"],expected)
                self.assertEqual(out["error"]["path"],path)
                self.assertEqual(out["error"]["beat_index"],2)
                self.assertNotIn("scenes",out)
                self.assertNotIn("shots",out)

    def test_beat_changes_allow_simultaneous_valid_relation_repair_but_reject_final_contradiction(self):
        base=load_base()
        action=deepcopy(base["fields"]["interaction"]["value"])
        action["gaze_targets"]["a"]="subject:b"
        gaze={"target":"subject:b","description":"抬眼看对方"}
        code,out=plan(base,[beat("matched",{"interaction":action,"subjects.a.gaze":gaze})])
        self.assertEqual(code,0,out)
        self.assertEqual(out["scenes"][0]["fields"]["subjects.a.gaze"]["value"],gaze)
        code,out=plan(base,[beat("broken",{"interaction":action})])
        self.assertEqual(code,2,out)
        self.assertEqual(out["error"]["code"],"invalid_beat_output")
        self.assertEqual(out["error"]["beat_index"],1)
        self.assertNotIn("scenes",out)
        self.assertTrue(out["issues"])

    def test_explicit_changes_cannot_overwrite_a_rule_primary_or_linked_write(self):
        base=load_base()
        base["fields"]["camera.equivalent_focal_mm"] = {"value": 55, "status": "specified"}
        rules=load_methods()
        composition=next(record for record in rules.values() if record["target"]=="composition")
        linked=next(record for record in rules.values() if "camera.equivalent_focal_mm" in record.get("writes",{}))
        for rule,path,value in (
            (composition,"composition",{"arrangement":"左实右虚"}),
            (linked,"camera.equivalent_focal_mm",70),
        ):
            with self.subTest(path=path):
                code,out=plan(base,[beat("blocked",{path:value},[{"id":rule["id"]}])])
                self.assertEqual(code,2,out)
                self.assertEqual(out["error"]["code"],"beat_write_overlap")
                self.assertEqual(out["error"]["path"],path)
                self.assertEqual(out["error"]["beat_index"],1)
        code,out=plan(base,[beat("independent",{"camera.orientation":{"pitch_deg":15}},[{"id":composition["id"]}])])
        self.assertEqual(code,0,out)
        self.assertEqual(out["scenes"][0]["fields"]["camera.orientation"]["value"],{"pitch_deg":15})
        self.assertEqual(out["scenes"][0]["fields"]["composition"]["source"],"method:"+composition["id"])

    def test_changes_is_an_object_and_cannot_smuggle_unlock(self):
        for wrong in ([],{"unlock":["subjects.a.hair"]}):
            code,out=plan(load_base(),[beat("schema",wrong)])
            self.assertEqual(code,2,out)
            self.assertEqual(out["error"]["beat_index"],1)
            self.assertIn(out["error"]["code"],{"invalid_series_beat","unknown_field"})

    def test_top_down_recipe_validates_against_disjoint_authored_pitch(self):
        base=load_base()
        base["fields"]["camera.orientation"]["value"]={"pitch_deg":-5}
        vertical=next(record["id"] for record in load_methods().values() if record["name"]=="垂直顶拍")
        selection=[{"id":vertical}]
        code,out=plan(base,[beat("coherent",{"camera.orientation":{"pitch_deg":-90}},selection)])
        self.assertEqual(code,0,out)
        fields=out["scenes"][0]["fields"]
        self.assertEqual(fields["camera.angle"]["source"],"method:"+vertical)
        self.assertEqual(fields["camera.orientation"]["value"],{"pitch_deg":-90})
        code,out=plan(base,[beat("still-conflicting",{"camera.orientation":{"pitch_deg":-40}},selection)])
        self.assertEqual(code,2,out)
        self.assertEqual(out["issues"][0]["code"],"OPTICS_ANGLE_INTENT_CONFLICT")
        self.assertIn("-40°",out["issues"][0]["message"])
        code,out=plan(base,[beat("overlap",{"camera.angle":"垂直向下拍摄",
                                         "camera.orientation":{"pitch_deg":-90}},selection)])
        self.assertEqual(code,2,out)
        self.assertEqual(out["error"]["code"],"beat_write_overlap")
        self.assertEqual(out["error"]["path"],"camera.angle")
        shallow=next(record["id"] for record in load_methods().values() if record["name"]=="平视正面")
        reverse=load_base()
        reverse["fields"]["camera.angle"]["value"]="垂直向下拍摄"
        reverse["fields"]["camera.orientation"]["value"]={"pitch_deg":-90}
        code,out=plan(reverse,[beat("not-level",{"camera.orientation":{"pitch_deg":-5}},[{"id":shallow}])])
        self.assertEqual(code,2,out)
        self.assertEqual(out["issues"][0]["code"],"OPTICS_ANGLE_INTENT_CONFLICT")
        code,out=plan(reverse,[beat("reverse",{"camera.orientation":{"pitch_deg":0}},[{"id":shallow}])])
        self.assertEqual(code,0,out)
        reverse_fields=out["scenes"][0]["fields"]
        self.assertEqual(reverse_fields["camera.angle"]["source"],"method:"+shallow)
        self.assertEqual(reverse_fields["camera.orientation"]["value"],{"pitch_deg":0})

    def test_opposite_vertical_view_composes_atomically(self):
        base=load_base()
        base["fields"]["camera.angle"]["value"]="垂直仰拍"
        base["fields"]["camera.orientation"]={"value":{"pitch_deg":90},"status":"variable"}
        base["fields"]["continuity"]={"value":{"varied_fields":["camera.orientation"]},"status":"specified"}
        vertical=next(record["id"] for record in load_methods().values() if record["name"]=="垂直顶拍")
        code,out=plan(base,[beat("vertical-down",{"camera.orientation":{"pitch_deg":-90}},[{"id":vertical}])])
        self.assertEqual(code,0,out)
        self.assertIn("向下俯 90",out["shots"][0]["prompt"])
        self.assertEqual(out["scenes"][0]["fields"]["continuity"],base["fields"]["continuity"])

    def test_goal_is_metadata_with_or_without_method(self):
        for choices in ([], [{"id": "atl-04-cf9e3946d821"}]):
            with self.subTest(selections=choices):
                shot = beat("one", {"goal": "不同的目标"}, choices)
                code, out = plan(load_base(), [beat("first", {}), shot])
                self.assertEqual(code, 2, out)
                self.assertEqual(out["error"]["code"], "beat_goal_conflict")
                self.assertEqual(out["error"]["beat_index"], 2)
                self.assertEqual(out["error"]["path"], "changes.goal")
                self.assertNotIn("scenes", out)
                shot["changes"]["goal"] = shot["purpose"]
                code, out = plan(load_base(), [shot])
                self.assertEqual(code, 0, out)
                self.assertEqual(out["scenes"][0]["goal"], shot["purpose"])
                self.assertNotIn("goal", out["scenes"][0]["fields"])
