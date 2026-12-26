"""Content-bound coverage of the complete early Atlas method group."""
from copy import deepcopy
import unittest

from ds.early_method_review import _digest, _ledger, early_method_review_rows, early_retired_registrations
from ds.methods import load_methods, render_method


def rendered_digest(r):
    return _digest({k:r[k] for k in ("instruction","parameters","writes","checks","requirements")})


class EarlyMethodReviewTests(unittest.TestCase):
    def test_every_early_method_parameter_and_retained_enum_witness_matches_registry(self):
        methods = {m:r for m,r in load_methods().items() if 1<=int(r["category"])<=20}
        records = _ledger()["reviewed_methods"]
        self.assertEqual(set(methods),set(records))
        self.assertEqual(len(methods),148)
        self.assertEqual(sum(len(m["params"]) for m in methods.values()),541)
        self.assertEqual(sum(len(p.get("choices",[])) for m in methods.values() for p in m["params"].values()),575)
        rows=early_method_review_rows(methods)
        for identity, m in methods.items():
            record=records[identity]
            self.assertTrue(record["review_note"])
            self.assertEqual(_digest(m),record["definition_sha256"])
            self.assertEqual(rendered_digest(render_method(identity)),record["default_render_sha256"])
            self.assertEqual(set(m["params"]),set(record["parameters"]))
            for name,param in m["params"].items():
                review=record["parameters"][name]
                self.assertEqual(_digest(param),review["definition_sha256"])
                for index, choice in enumerate(param.get("choices",[])):
                    w=review["choices"][index]
                    self.assertEqual(w["value"],choice)
                    self.assertEqual(w["status"],"rendered")
                    self.assertEqual(rendered_digest(render_method(identity,{name:choice,**w.get("co_parameters",{})})),
                                     w["render_sha256"])
                for limit, w in review.get("bounds",{}).items():
                    self.assertEqual(w["status"],"rendered")
                    self.assertEqual(rendered_digest(render_method(identity,{name:param[limit],**w.get("co_parameters",{})})),
                                     w["render_sha256"])
        pending=[k for k,v in rows.items() if v["audit_state"]=="pending_runtime_contract"]
        self.assertEqual(len(pending),10)
        reviewed=[k for k,v in rows.items() if v["audit_state"]=="reviewed"]
        self.assertEqual(len(reviewed),148+541+575-10)

    def test_changed_method_does_not_inherit_review_and_retirements_are_audit_only(self):
        methods=load_methods()
        changed=deepcopy(methods)
        identity='atl-02-48403ac293d7'
        changed[identity]["params"]["side_margin_pct"]["default"]=9
        rows=early_method_review_rows(changed)
        self.assertEqual(rows[("method",identity)]["audit_state"],"changed_needs_review")
        self.assertEqual(rows[("method_param",identity+":side_margin_pct")]["audit_state"],"changed_needs_review")
        self.assertEqual(len(early_retired_registrations()),5)
        self.assertTrue(all(r["audit_state"]=="reviewed_retirement" for r in early_retired_registrations()))


if __name__=="__main__":
    unittest.main()
