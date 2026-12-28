"""Recommendation summaries must expose only selectable rows and real scene bindings."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_adaptive_parameters import cli, fixture
from test_visual_method_witness import scene, LEADS


class RecommendationClosure(unittest.TestCase):
    def test_limit_never_advertises_unselectable_alternatives(self):
        s = fixture("03-product.json")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            src = path / "scene.json"
            src.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            for limit in (1, 2):
                saved = path / f"report-{limit}.json"
                code, summary = cli("recommend", src, "--dimension", "composition",
                                    "--limit", str(limit), "--out", saved)
                self.assertEqual(code, 0, summary)
                self.assertEqual(len(summary["results"]), limit)
                report = json.loads(saved.read_text())
                ready = {r["id"] for r in report["results"]
                         if r.get("status") == "ready" and r.get("flow_replay")}
                offered = [x for x in [summary["preferred"], *summary["alternatives"]] if x]
                self.assertTrue(offered)
                for row in offered:
                    self.assertIn(row["id"], ready)
                    rc, result = cli("choose", saved, "--id", row["id"], "--scene", src)
                    self.assertEqual(rc, 0, result)

    def test_strict_summary_surfaces_real_binding_choices_and_can_close(self):
        s = scene()
        original = deepcopy(s)
        for mode in ("--method", "--query"):
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder)
                    source = path / "scene.json"
                    source.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
                    saved = path / "conditional.json"
                    rc, summary = cli("recommend", source, mode, LEADS, "--atlas", "--out", saved)
                    self.assertEqual(rc, 0, summary)
                    row = summary["results"][0]
                    self.assertEqual(row["status"], "conditional")
                    options = row["binding_options"]
                    line = next(o["reference"] for o in options["line_feature"]
                                if o["id"] == "gate")
                    dest = next(o["reference"] for o in options["destination"]
                                if o["id"] == "figure")
                    self.assertNotIn("figure", {o["id"] for o in options["line_feature"]})
                    self.assertNotIn("gate", {o["id"] for o in options["destination"]})
                    params = path / "bindings.json"
                    params.write_text(json.dumps({"line_feature":line, "destination":dest},
                                                  ensure_ascii=False),encoding="utf-8")
                    ready = path / "ready.json"
                    cmd = [str(params) if v=="bindings.json" else str(ready)
                           if v=="bound-recommendation.json" else v for v in row["next_command"][1:]]
                    rc, final = cli(*cmd)
                    self.assertEqual(rc, 0, final)
                    self.assertTrue(final["results"][0]["replay_ready"], final)
                    rc, after = cli("choose", ready, "--id", LEADS, "--scene", source)
                    self.assertEqual(rc, 0, after)
                    rc, compiled = cli("compile", "-", "--delivery", "--require-coordination", data=after)
                    self.assertEqual(rc, 0, compiled)
                    self.assertIn("朱红立柱的透视线", compiled["prompt"])
                    self.assertIn("人物全身", compiled["prompt"])
                    self.assertNotIn("anchor:gate", compiled["prompt"])
                    self.assertEqual(json.loads(source.read_text()), original)

    def test_offscreen_carrier_not_listed_in_summary(self):
        s = scene()
        s["fields"]["framing"] = {"status":"specified","value":{"excluded":["anchor:gate"]}}
        rc, report = cli("recommend", "-", "--method", LEADS, "--atlas", "--summary", data=s)
        self.assertEqual(rc, 0, report)
        row = report["results"][0]
        self.assertNotEqual(row["status"], "ready")
        self.assertNotIn("gate", {o["id"] for o in row.get("binding_options",{}).get("line_feature",[])})

    def test_declared_unique_line_and_primary_auto_bind_and_replay(self):
        for right in (False, True):
            with self.subTest(right=right):
                s = scene()
                layout = s["fields"]["layout"]["value"]
                layout["attention"] = ["figure"]
                if right:
                    layout["anchors"][1]["box"] = [.86,.35,.1,.55]
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder)
                    source = path / "scene.json"
                    source.write_text(json.dumps(s,ensure_ascii=False))
                    for mode in ("--method","--query"):
                        saved = path / f"bound-{mode}.json"
                        rc, report = cli("recommend",source,mode,LEADS,"--atlas","--out",saved)
                        self.assertEqual(rc,0,report)
                        row = report["results"][0]
                        self.assertTrue(row["replay_ready"], row)
                        values = row["recommended"]["parameters"]
                        self.assertEqual(values["line_feature"],"anchor:gate")
                        self.assertEqual(values["destination"],"anchor:figure")
                        self.assertEqual(values["edge_start"],"右下边缘" if right else "左下边缘")
                        self.assertEqual(row["recommended"]["sources"]["line_feature"],"scene_authored")
                        rc,after=cli("choose",saved,"--id",LEADS,"--scene",source)
                        self.assertEqual(rc,0,after)
                        rc,compiled=cli("compile","-","--delivery","--require-coordination", data=after)
                        self.assertEqual(rc,0,compiled)
                        self.assertIn("朱红立柱的透视线",compiled["prompt"])
                        self.assertIn("人物全身",compiled["prompt"])
                        self.assertNotIn("anchor:figure",compiled["prompt"])

    def test_auto_binding_never_guesses_ambiguous_or_missing_priority(self):
        from test_atlas_recommendation import with_method
        for condition in ("no-primary","two-lines","wrong-region","excluded"):
            with self.subTest(condition=condition):
                s=scene()
                layout=s["fields"]["layout"]["value"]
                if condition!="no-primary":
                    layout["attention"]=["figure"]
                if condition=="two-lines":
                    layout["anchors"].append({"id":"another","label":"铺地边线","role":"引导线",
                                              "box":[.8,.35,.16,.56]})
                elif condition=="wrong-region":
                    layout["anchors"][1]["box"]=[.4,.02,.1,.3]
                elif condition=="excluded":
                    s["fields"]["framing"]={"status":"specified","value":{"excluded":["anchor:gate"]}}
                rc,r=with_method(s,LEADS)
                self.assertEqual(rc,0,r)
                self.assertNotEqual(r["status"],"ready",r)

    def test_unexamined_inventory_has_exact_expansion_path(self):
        s = fixture("03-product.json")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            source = path / "scene.json"
            source.write_text(json.dumps(s,ensure_ascii=False))
            saved = path / "broad.json"
            rc,summary=cli("recommend",source,"--atlas","--dimension","composition","--out",saved)
            self.assertEqual(rc,0,summary)
            self.assertGreater(summary["unexamined"],0)
            report=json.loads(saved.read_text())
            unexamined=report["unexamined_candidates"]
            self.assertEqual(len(unexamined),report["unexamined"])
            self.assertTrue(all(item["status"]=="unexamined" for item in unexamined))
            known={r["id"] for key in ("results","disabled","reference_only") for r in report[key]}
            self.assertFalse(known & {r["id"] for r in unexamined})
            preview=summary["unexamined_examples"]
            self.assertTrue(preview)
            row=preview[0]
            exact=path/"expanded.json"
            command=[str(exact) if arg=="expanded-recommendation.json" else arg
                     for arg in row["next_command"][1:]]
            self.assertIn("--atlas",command)
            rc,expanded=cli(*command)
            self.assertEqual(rc,0,expanded)
            full=json.loads(exact.read_text())
            self.assertIn(row["id"],{r["id"] for key in ("results","disabled") for r in full[key]})

    def test_anchored_line_cannot_enter_from_the_opposite_side(self):
        from test_atlas_recommendation import with_method, argument
        from ds.methods import render_method
        s=scene()
        s["fields"]["layout"]["value"]["attention"]=["figure"]
        s["fields"]["layout"]["value"]["anchors"][1]["box"]=[.86,.35,.1,.55]
        wrong={"line_feature":"anchor:gate","destination":"anchor:figure","edge_start":"左下边缘"}
        rc,report=with_method(s,LEADS,wrong)
        self.assertEqual(rc,0,report)
        self.assertNotEqual(report["status"],"ready")
        self.assertIn("ATLAS_LEADING_EDGE_CONFLICT",{r["code"] for r in report["reasons"]})
        rc,after=argument(("method","apply","-",LEADS),s,"--params",wrong)
        self.assertNotEqual(rc,0,after)
        s["fields"]["composition"]={"status":"specified","source":"method:"+LEADS,
                                      "value":render_method(LEADS,wrong)["instruction"]}
        rc,compiled=cli("compile","-","--delivery","--require-coordination",data=s)
        self.assertNotEqual(rc,0,compiled)
        self.assertIn("ATLAS_LEADING_EDGE_CONFLICT",{i["code"] for i in compiled["issues"]})

    def test_bound_selector_marks_ambiguous_label_and_nonprimary_target(self):
        s=scene()
        layout=s["fields"]["layout"]["value"]
        layout["attention"]=["figure"]
        layout["anchors"].append({"id":"secondary","label":"墙面","role":"背景","box":[.6,.1,.3,.7]})
        layout["anchors"].append({"id":"another","label":"朱红立柱的透视线",
                                  "role":"引导线","box":[.86,.35,.1,.55]})
        rc,summary=cli("recommend","-","--method",LEADS,"--atlas","--summary",data=s)
        self.assertEqual(rc,0,summary)
        row=summary["results"][0]
        self.assertEqual(row["status"],"conditional")
        options=row["binding_options"]
        lines={o["id"]:o for o in options["line_feature"]}
        self.assertEqual({lines["gate"]["value"],lines["another"]["value"]},
                         {"anchor:gate","anchor:another"})
        self.assertTrue(all(o["status"]=="conditional" for o in lines.values()))
        destinations={o["id"]:o for o in options["destination"]}
        self.assertEqual(destinations["figure"]["status"],"candidate")
        self.assertEqual(destinations["figure"]["value"],"anchor:figure")
        self.assertEqual(destinations["secondary"]["status"],"conditional")
        self.assertIn("首读",destinations["secondary"]["reason"])
