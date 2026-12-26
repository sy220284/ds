"""All selectable recommendation forms preserve the chosen witness."""
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy

from test_adaptive_parameters import cli, fixture
from test_style_presets import window_case
from test_visual_method_witness import scene, LEADS
from ds.method_application import compose_methods
from ds.methods import render_method


class RecommendationTransactionReports(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def file(self, name, value):
        p = self.root/name
        p.write_text(json.dumps(value, ensure_ascii=False))
        return p

    def run_ok(self,*args,data=None):
        rc, r = cli(*args, data=data)
        self.assertEqual(rc,0,r)
        return r

    def test_complete_scheme_report_can_be_saved_chosen_and_replayed(self):
        s = fixture("03-product.json")
        source = self.file("scene.json", s)
        scheme = self.file("choices.json", {"selections":[{"id":"atl-01-39129af7e1ef"},{"id":"atl-04-82cdb3b49e65"}]})
        out = self.root/"report.json"
        summary = self.run_ok("recommend",source,"--selections",scheme,"--out",out)
        self.assertEqual(summary["results"][0]["status"],"ready",summary)
        report = json.loads(out.read_text())
        self.assertEqual(report["results"][0]["id"], "atl-04-82cdb3b49e65")
        selected = self.run_ok("choose",out,"--number","1","--scene",source)
        self.assertEqual(selected, compose_methods(s,report["recommended"]["selection"],render_method))

    def test_ready_preset_report_can_be_saved_chosen_and_revalidated(self):
        s, request = window_case()
        source = self.file("scene.json",s)
        binding = self.file("bindings.json",request)
        out = self.root/"preset.json"
        summary = self.run_ok("recommend",source,"--preset","window-intimate","--bindings",binding,"--atlas","--out",out)
        self.assertEqual(summary["results"][0]["status"],"ready",summary)
        report=json.loads(out.read_text())
        self.assertEqual(report["results"][0]["id"],"window-intimate")
        selected=self.run_ok("choose",out,"--id","window-intimate","--scene",source)
        self.assertEqual(selected,compose_methods(s,report["recommended"]["selection"],render_method))
        # Altering the explicit original preset request must break the same
        # witnessed selection, even with unchanged source and replay result.
        changed=deepcopy(report);changed["selected"]["bindings"]["window_context_confirmed"]=False
        wrong=self.file("bad.json",changed)
        rc,error=cli("choose",wrong,"--id","window-intimate","--scene",source)
        self.assertNotEqual(rc,0,error)

    def test_conditional_scheme_binding_guidance_produces_selectable_report(self):
        s=scene()
        source=self.file("scene.json",s)
        scheme=self.file("selection.json",{"selections":[{"id":LEADS}]})
        out=self.root/"conditional.json"
        summary=self.run_ok("recommend",source,"--selections",scheme,"--atlas","--out",out)
        row=summary["results"][0]
        self.assertEqual(row["status"],"conditional")
        self.assertIn("--selections",row["next_command"])
        self.assertIn("--out",row["next_command"])
        self.assertIn(LEADS,row["binding_hint"])
        self.assertIn("line_feature",row["binding_parameters"])
        self.assertIn("destination",row["binding_parameters"])
        # Follow the actual same-form guidance after supplying declared roles.
        full=self.file("complete.json",{"selections":[{"id":LEADS,"params":{"line_feature":"anchor:gate","destination":"anchor:figure"}}]})
        ready=self.root/"ready.json"
        args=[str(full) if a=="selection.json" else str(ready) if a=="bound-recommendation.json" else a for a in row["next_command"][1:]]
        ans=self.run_ok(*args)
        self.assertTrue(ans["results"][0]["replay_ready"])
        self.run_ok("choose",ready,"--number","1","--scene",source)

    def test_report_row_id_must_match_selected_terminal_method(self):
        s=scene()
        source=self.file("scene.json",s)
        params=self.file("p.json",{"line_feature":"anchor:gate","destination":"anchor:figure"})
        report=self.run_ok("recommend",source,"--method",LEADS,"--params",params,"--atlas")
        self.assertEqual(report["status"],"ready",report)
        row=report["results"][0]
        row["id"]="atl-04-82cdb3b49e65"
        corrupt=self.file("corrupt.json",report)
        rc,err=cli("choose",corrupt,"--id",row["id"],"--scene",source)
        self.assertEqual(rc,2,err)
        self.assertEqual(err["error"]["code"],"recommendation_report")

    def test_bad_replay_envelope_and_changed_preview_return_actionable_errors(self):
        s=scene()
        source=self.file("scene.json",s)
        params=self.file("p.json",{"line_feature":"anchor:gate","destination":"anchor:figure"})
        report=self.run_ok("recommend",source,"--method",LEADS,"--params",params,"--atlas")
        for mutation in ("missing_result","bad_kind","changed_preview"):
            with self.subTest(mutation=mutation):
                altered=deepcopy(report)
                if mutation=="missing_result":
                    del altered["results"][0]["flow_replay"]["scene_sha256"]
                elif mutation=="bad_kind":
                    altered["report_kind"]=[]
                else:
                    altered["results"][0]["recommended"]["preview"]["changed_fields"]=["fabricated"]
                p=self.file(mutation+".json",altered)
                rc,error=cli("choose",p,"--number","1","--scene",source)
                self.assertEqual(rc,2,error)
                self.assertIn(error["error"]["code"],{"recommendation_report","recommendation_changed"})

    def test_style_preset_recommend_alias_can_save_same_choose_contract(self):
        s, request = window_case()
        source=self.file("scene.json",s)
        req=self.file("req.json",request)
        out=self.root/"alias.json"
        summary=self.run_ok("style-preset","recommend",source,"--preset","window-intimate","--bindings",req,"--atlas","--out",out)
        self.assertTrue(summary["results"][0]["replay_ready"])
        self.run_ok("choose",out,"--id","window-intimate","--scene",source)

    def test_pending_preset_guidance_preserves_preset_and_out(self):
        s,request=window_case()
        request["bindings"]["window_context_confirmed"]=False
        source=self.file("scene.json",s)
        req=self.file("bindings.json",request)
        out=self.root/"pending-preset.json"
        report=self.run_ok("recommend",source,"--preset","window-intimate","--bindings",req,"--atlas","--out",out)
        row=report["results"][0]
        self.assertEqual(row["status"],"conditional",row)
        self.assertIn("--preset",row["next_command"])
        self.assertIn("window-intimate",row["next_command"])
        self.assertIn("--bindings",row["next_command"])
        self.assertIn("--out",row["next_command"])


if __name__ == "__main__":
    unittest.main()
