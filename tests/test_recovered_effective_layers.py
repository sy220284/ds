"""Equivalent source spellings do not add new visual mechanisms."""
import unittest

from ds.composition_plan import composition_evidence, composition_checks, plan_composition
from ds.series import audit_series
from test_composition_contract_regressions import anchor, spec, layer, request, PARALLEL

class RecoveredEffectiveLayerTests(unittest.TestCase):
    def test_singleton_text_binding_and_renamed_duplicate_same_effect(self):
        source=spec(anchor("building",[.2,.2,.6,.6]))
        a=layer("one",PARALLEL,"space",bindings={"carrier":"anchor:building"})
        b=layer("two",PARALLEL,"space",bindings={"carrier":["anchor:building"]})
        first=plan_composition(source,request(a))["scene"]
        preview=plan_composition(source,request(a,b))
        second=preview["scene"]
        self.assertIn("PLAN_REDUNDANT_LAYER",{i["code"] for i in preview["warnings"]})
        self.assertEqual(len(second["fields"]["composition"]["value"]["plan"]["layers"]),2)
        self.assertEqual(len(list(composition_checks(second))),1)
        self.assertEqual(composition_evidence(first),composition_evidence(second))
        pair=audit_series([first,second])["pairs"][0]
        self.assertNotIn("plan",next(row for row in pair["evidence"] if row["dimension"]=="layout").get("changed_controls",[]))
