"""A frozen mechanism is narrower than a blind preference for the whole design."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.decision_engine import design
import pilot_review as pilot


def selector(name, kind="frame", ids=()):
    return {"id": name, "scope": {"kind": kind, "ids": list(ids)}}


class StudyTargets(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        report=design({"techniques":["film-grain","figure-ground"],"relations":{"tone":{"grain":0.3}}})
        self.assertEqual(report["status"],"conditional")
        self.brief={"id":"A","category":"print","brief":"same print","aspect_ratio":"9:16",
                    "ds_design":report,"baseline_design":"professional design","content_equivalent":True,
                    "samples":[{"arm":a,"rep":r,"prompt":"same", "requested":{},
                                "status":"failed","path":None,"error":"zero-image preflight","attempted":False}
                               for a in ("baseline","ds") for r in (1,2)]}
        self.manifest={"frozen":"freeze.json","briefs":[self.brief]}

    def dump(self,name,data):
        path=self.root/name;path.write_text(json.dumps(data));return path

    def rows(self):
        return pilot.inspect_manifest(self.dump("manifest.json",self.manifest))

    def test_bound_target_in_conditional_report_is_observable_only_as_design(self):
        self.brief["study_target"]=selector("film-grain")
        self.dump("freeze.json",pilot._frozen_projection(self.manifest))
        rows=self.rows()
        self.assertTrue(all(r.get("study_target_binding")=="bound" for r in rows))
        self.assertTrue(all(r.get("study_target_entry_kind")=="mechanism" for r in rows))
        self.assertTrue(all(r["ds_replay_status"]=="conditional" and r["frozen_matches"] for r in rows))
        self.brief["study_target"]=selector("figure-ground")
        rows=self.rows()
        self.assertTrue(all(r.get("study_target_binding")=="conditional" for r in rows))
        self.assertTrue(all(r["content_reviewed"] and not r["frozen_matches"] for r in rows))

    def test_parameter_target_is_distinct_from_mechanism(self):
        self.brief["ds_design"]=design({"techniques":["high-angle"]})
        self.brief["study_target"]=selector("high-angle")
        self.dump("freeze.json",pilot._frozen_projection(self.manifest))
        self.assertTrue(all(r.get("study_target_entry_kind")=="parameter" for r in self.rows()))
        self.assertTrue(all(r.get("study_target_binding")=="bound" for r in self.rows()))

    def test_wrong_scope_and_tampered_receipt_cannot_establish_binding(self):
        self.brief["study_target"]=selector("film-grain","region",["unbound"])
        self.dump("freeze.json",pilot._frozen_projection(self.manifest))
        self.assertEqual(self.rows()[0].get("study_target_binding"),"not_selected_in_scope")
        self.brief["study_target"]=selector("figure-ground")
        self.brief["ds_design"]["options"][0]["technique_receipts"][0]["status"]="bound"
        self.assertEqual(self.rows()[0].get("study_target_binding"),"replay_unavailable_or_invalid")

    def test_frozen_file_preflight_needs_no_images(self):
        self.brief["study_target"]=selector("film-grain")
        frozen=self.dump("freeze.json",pilot._frozen_projection(self.manifest))
        cmd=[sys.executable,str(Path(pilot.__file__)),"--check-targets",str(frozen)]
        run=subprocess.run(cmd,text=True,capture_output=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual(json.loads(run.stdout)["briefs"][0]["study_target_binding"],"bound")
        self.assertEqual(set(self.root.iterdir()),{frozen})


    def test_exact_link_selector_distinguishes_indices_and_boolean_lookalikes(self):
        source=Path(__file__).resolve().parents[2]/"examples"/"visual-relations.json"
        brief=json.loads(source.read_text())
        link=next(i for i,item in enumerate(brief["relations"]["links"]) if item["kind"]=="leads-to")
        brief["techniques"]=[{"id":"leading-lines","scope":{"link":link}}]
        self.brief["ds_design"]=design(brief)
        for index,expected in [(link,"bound"),(link+1,"not_selected_in_scope"),(bool(link),"not_selected_in_scope")]:
            with self.subTest(index=index):
                self.brief["study_target"]=selector("leading-lines","link",[index])
                self.dump("freeze.json",pilot._frozen_projection(self.manifest))
                self.assertEqual(self.rows()[0]["study_target_binding"],expected)
