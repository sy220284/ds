"""Single-actor body assets, including explicit blocking preconditions."""
from copy import deepcopy
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.assets import AssetError, apply_assets, list_assets, load_asset_catalog
from ds.compiler import compile_scene
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "ds/asset_data/body_motion_solo.json"
AXIS_COUNTS = {"pose":11,"action":10,"body_balance":3,"body_orientation":3,"head_pose":3,"hand_gesture":3,"footwork":3}
FIXTURES = {
    "bms-pose-seat-planted-feet": ({"seat":"seat"}, {"support":{"target":"object:seat","weight":"both"}}, []),
    "bms-action-page-turn-first-contact": ({"prop":"sheet"}, {"phase":"contact","hands":{"right":"object:sheet"}},
                                           ["a.right_hand","sheet"]),
    "bms-action-reach-before-contact": ({"prop":"cup"}, {"phase":"reach", "hands":{}}, ["a.right_hand","cup"]),
    "bms-balance-left-palm-support": ({"support":"ledge"}, {"support":{"target":"object:ledge","weight":"left"},
                                                                 "hands":{"left":"object:ledge"}},
                                     ["a.left_hand","ledge"]),
    "bms-footwork-step-up-support": ({"step":"step"}, {"phase":"step"}, []),
}


def base(identity):
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["subjects.a.appearance"] = field("虚构成年人，保留既有面貌与身形", locked=True)
    bindings, actor, visible = deepcopy(FIXTURES.get(identity, ({}, {}, [])))
    if bindings:
        scene["production"] = {"blocking":{"actors":{"a":actor},"objects":{
            "seat":{"kind":"support","label":"旧木椅"},
            "ledge":{"kind":"support","label":"石台"},
            "step":{"kind":"support","label":"上一级石阶"},
            "sheet":{"kind":"prop","label":"纸册"},
            "cup":{"kind":"prop","label":"陶杯"},
        }}}
    if visible:
        scene["fields"]["framing"] = field({"shot":"中景","visible":visible})
    selection = {"id":identity, "subject":"a"}
    if bindings:
        selection["bindings"] = bindings
    return scene, selection


class SoloBodyMotionTests(unittest.TestCase):
    def test_all_new_assets_are_distinct_pass_real_cli_apply_and_compile(self):
        catalog = load_asset_catalog(PACK)
        rows = list_assets(catalog, tag="单人肢体")
        self.assertEqual(Counter(x["target"].rsplit(".",1)[1] for x in rows), AXIS_COUNTS)
        self.assertEqual(len({x["value"] for x in rows}), 36)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bindings.json"
            for row in rows:
                with self.subTest(asset=row["id"]):
                    scene, item = base(row["id"])
                    opts = []
                    if "bindings" in item:
                        path.write_text(json.dumps(item["bindings"],ensure_ascii=False), encoding="utf-8")
                        opts = ["--bindings", str(path)]
                    code, output = run("assets","apply","-",row["id"],"--catalog",str(PACK),"--subject","a",*opts,
                                       "--json",data=json.dumps(scene,ensure_ascii=False))
                    self.assertEqual(code, 0, output)
                    written = row["target"].replace("{subject}", "a")
                    self.assertEqual({k for k in set(scene["fields"]) | set(output["fields"])
                                      if scene["fields"].get(k) != output["fields"].get(k)}, {written})
                    self.assertEqual(output.get("production"),scene.get("production"))
                    code, prompt = run("compile","-","--prompt-style","compact","--json",data=json.dumps(output,ensure_ascii=False))
                    self.assertEqual(code, 0, prompt)
                    self.assertIn(output["fields"][written]["value"].rstrip("。"), prompt["prompt"])
                    self.assertNotIn("_label}",prompt["prompt"])

    def test_axis_composition_keeps_face_hair_wardrobe_and_other_actor(self):
        catalog = load_asset_catalog(PACK)
        picks = [
            "bms-pose-stand-square", "bms-balance-rear-weight", "bms-orientation-left-rib-turn",
            "bms-head-tilt-right", "bms-hand-palm-open", "bms-footwork-front-toe-touch",
        ]
        scene,_ = base(picks[0])
        add_subject(scene, "b")
        scene["fields"]["interaction"] = field({"participants":["a","b"],"description":"在同一空间独立站立"})
        after = apply_assets(scene,[{"id":identity,"subject":"a"} for identity in picks],catalog)
        self.assertEqual({k for k in set(scene["fields"]) | set(after["fields"])
                          if scene["fields"].get(k) != after["fields"].get(k)}, set(f"subjects.a.{name}" for name in
                                                                                                AXIS_COUNTS if name != "action"))
        self.assertTrue(compile_scene(after)["ok"])
        self.assertEqual(len(list_assets(catalog, tag="撒娇可配")),2)
        self.assertEqual(len(list_assets(catalog, tag="害羞可配")),3)
        self.assertEqual(len(list_assets(catalog, tag="傲娇可配")),2)

    def test_existing_binding_contact_phase_and_visibility_are_not_faked(self):
        catalog = load_asset_catalog(PACK)
        scene, item = base("bms-action-page-turn-first-contact")
        cases = []
        bad_hand = deepcopy(scene); bad_hand["production"]["blocking"]["actors"]["a"]["hands"] = {"right":"object:cup"}
        cases.append((bad_hand, item, "asset_requirement"))
        bad_phase = deepcopy(scene); bad_phase["production"]["blocking"]["actors"]["a"]["phase"] = "release"
        cases.append((bad_phase, item, "asset_requirement"))
        hidden = deepcopy(scene); hidden["fields"]["framing"]["value"] = {"shot":"中景","visible":["sheet"],"excluded":["a.right_hand"]}
        cases.append((hidden,item,"asset_requirement"))
        wrong_kind=deepcopy(item);wrong_kind["bindings"]["prop"]="step"
        cases.append((scene,wrong_kind,"asset_invalid_binding"))
        no_prop = deepcopy(scene); del no_prop["production"]["blocking"]["actors"]["a"]["hands"]
        del no_prop["production"]["blocking"]["objects"]["sheet"]
        cases.append((no_prop,item,"asset_invalid_binding"))
        for before,selection,expected in cases:
            saved=deepcopy(before)
            with self.assertRaises(AssetError) as failed:
                apply_assets(before,[selection],catalog)
            self.assertEqual(failed.exception.code,expected)
            self.assertEqual(before,saved)
