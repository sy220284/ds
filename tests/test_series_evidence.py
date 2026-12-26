"""Composition evidence and authored continuity are independent audit layers."""

from copy import deepcopy
import unittest

from ds.series import audit_series
from test_series import field, layout, portrait


class SeriesEvidenceTests(unittest.TestCase):
    def test_prose_paraphrases_do_not_claim_confirmed_structural_variation(self):
        a = {"fields": {
            "framing":field("双人半身"),"composition":field("双人同在画心"),
            "camera.angle":field("面向人物平拍"),
        }}
        b = {"fields": {
            "framing":field("两个主体都截在腰上"),"composition":field("把两人放到中间"),
            "camera.angle":field("相机与人物等高，正对"),
        }}
        report = audit_series([a,b])
        self.assertEqual(report["summary"]["distinct"],1)  # legacy heuristic count
        assessment = report["pairs"][0]["assessment"]
        self.assertEqual(assessment["kind"],"unconfirmed")
        self.assertEqual(set(assessment["prose_changed_axes"]),{"shot","arrangement","angle"})
        self.assertEqual(report["evidence_summary"]["confirmed_distinct"],0)

    def test_wrapping_prose_in_dict_does_not_make_it_structural(self):
        a=portrait()
        b=deepcopy(a)
        a["fields"]["composition"]=field({"arrangement":"把两人布在画面中间"})
        b["fields"]["composition"]=field({"arrangement":"画面中心摆放这两个人"})
        report=audit_series([a,b])
        self.assertEqual(report["summary"]["distinct"],1)
        self.assertEqual(report["pairs"][0]["assessment"]["kind"],"unconfirmed")
        self.assertIn("arrangement",report["pairs"][0]["assessment"]["prose_changed_axes"])

    def test_static_geometry_plus_preserved_structured_shot_is_a_firm_duplicate(self):
        a = portrait()
        b = deepcopy(a)
        b["fields"]["style"] = field("纸雕风")
        report = audit_series([a,b])
        self.assertEqual(report["evidence_summary"]["firm_duplicate"],1)

    def test_known_three_shot_layout_anchors_confirm_distinct(self):
        frames = [portrait() for _ in range(3)]
        for frame, x in zip(frames,(.10,.27,.44)):
            frame["fields"]["layout"] = field(layout(x))
        report = audit_series(frames)
        self.assertEqual(report["evidence_summary"]["confirmed_distinct"],3)
        self.assertEqual(report["evidence_summary"]["firm_duplicate"],0)
        self.assertTrue(all("layout" in p["assessment"]["structured_changed_axes"] for p in report["pairs"]))

    def test_baseline_locks_surface_falsified_hair_without_changing_geometry(self):
        base = portrait()
        base["fields"]["subjects.a.hair"] = {"value":"左鬓栗发低束","locked":True,"status":"inherited"}
        good = deepcopy(base)
        bad = deepcopy(base)
        bad["fields"]["subjects.a.hair"]["value"] = "黑短发"
        unl = deepcopy(base)
        unl["fields"]["subjects.a.hair"] = field("左鬓栗发低束")
        missing = deepcopy(base)
        del missing["fields"]["subjects.a.hair"]
        report = audit_series([good,bad,unl,missing], baseline=base)
        self.assertFalse(report["ok"])
        self.assertEqual(report["summary"]["exact"],6)
        check = report["continuity"]
        self.assertFalse(check["ok"])
        self.assertEqual(check["checked_fields"],["subjects.a.hair"])
        self.assertEqual({(v["index"],v["code"]) for v in check["violations"]},{
            (1,"fixed_value_changed"),(2,"baseline_lock_removed"),(2,"baseline_status_changed"),(3,"fixed_field_missing"),
        })

    def test_fixed_invariants_are_assertions_not_mutations_and_actors_are_not_paired_by_order(self):
        a = portrait()
        a["fields"]["subjects.a.appearance"] = field({"description":"左边角色","features":["浅痣","椭圆脸"]})
        a["fields"]["subjects.b.appearance"] = field("另一角色")
        b = deepcopy(a)
        b["fields"]["subjects.a.appearance"],b["fields"]["subjects.b.appearance"] = (
            b["fields"]["subjects.b.appearance"],b["fields"]["subjects.a.appearance"])
        before=deepcopy(b)
        expected={"features":["浅痣","椭圆脸"],"description":"左边角色"}
        report = audit_series([a,b],baseline={"fields":{},"coherence":{"fixed":{"subjects.a.appearance":expected}}})
        self.assertEqual(report["continuity"]["violations"],[
            {"index":1,"frame":2,"path":"subjects.a.appearance","code":"fixed_value_changed"},
        ])
        self.assertEqual(b,before)

    def test_policy_cannot_override_a_baseline_lock(self):
        base = portrait()
        base["fields"]["subjects.a.hair"] = {"value":"栗色长发","locked":True,"status":"specified"}
        base["coherence"]={"fixed":{"subjects.a.hair":"短发"}}
        report=audit_series([base],baseline=base)
        self.assertFalse(report["ok"])
        self.assertEqual(report["error"]["code"],"conflicting_fixed_baseline")

    def test_single_subject_alias_does_not_hide_a_missing_or_changed_fixed_value(self):
        base={"fields":{"character.hair":{"value":"长发","status":"specified","locked":True}}}
        a={"fields":{"subjects.main.hair":{"value":"长发","status":"specified","locked":True}}}
        b={"fields":{"subjects.other.hair":{"value":"长发","status":"specified","locked":True}}}
        c=audit_series([a,b],baseline=base)["continuity"]
        self.assertEqual(c["checked_fields"],["subjects.main.hair"])
        self.assertEqual(c["violations"],[{"index":1,"frame":2,"path":"subjects.main.hair","code":"fixed_field_missing"}])

    def test_skeleton_rules_are_compared_without_tracking_ids_or_prose_inflation(self):
        from ds.composition_plan import plan_composition
        base = {"fields": {"framing": field({"shot": "全景"}), "camera.angle": field({"vertical": "平视"}),
                           "composition": field({"arrangement": "框中框"}),
                           "subjects.a.appearance": field("成年人物"), "subjects.a.pose": field("站立")},
                "goal": "安静的室内", "profile": "scene", "schema_version": 1}

        def frame(method, **params):
            layer = {"id": "axis", "method": method, "role": "skeleton", "params": params}
            return plan_composition(base, {"layers": [layer]}, apply=True)

        center = frame("atl-04-82cdb3b49e65")
        left = frame("atl-04-cf9e3946d821")
        right = frame("atl-04-cf9e3946d821", subject_line="右侧纵向三分线")
        for other in (center, right):
            pair = audit_series([left, other])["pairs"][0]
            self.assertEqual(pair["kind"], "distinct")
            self.assertEqual(pair["assessment"]["kind"], "confirmed_distinct")
            self.assertEqual(pair["changed_dimensions"], ["arrangement"])
        renamed = deepcopy(left)
        layer = renamed["fields"]["composition"]["value"]["plan"]["layers"][0]
        layer["id"] = "another"
        layer["params"] = {}  # same effective defaults
        self.assertEqual(audit_series([left, renamed])["pairs"][0]["kind"], "exact")
        for other in (base, frame("atl-04-cf9e3946d821", minor_clue="窗台")):
            pair = audit_series([left, other])["pairs"][0]
            self.assertNotEqual(pair["kind"], "exact")
            self.assertEqual(pair["assessment"]["kind"], "unconfirmed")

    def test_authored_layout_ignores_equivalent_plan_tracking_ids_and_defaults(self):
        from ds.composition_plan import plan_composition
        base = portrait()
        layers = [
            {"id": "axis", "role": "skeleton", "method": "atl-04-cf9e3946d821"},
            {"id": "air", "role": "weight", "method": "atl-04-61232d8de576"},
        ]
        initial = plan_composition(base, {"layers": layers}, apply=True)
        renamed = deepcopy(initial)
        for layer in renamed["fields"]["composition"]["value"]["plan"]["layers"]:
            layer["id"] += "-renamed"
            layer["params"] = {}
        pair = audit_series([initial, renamed])["pairs"][0]
        self.assertEqual(pair["kind"], "exact", pair)
        self.assertNotIn("layout", pair["changed_dimensions"])

        changed = deepcopy(initial)
        layer = changed["fields"]["composition"]["value"]["plan"]["layers"][1]
        layer["params"]["empty_share_pct"] = 60
        pair = audit_series([initial, changed])["pairs"][0]
        self.assertEqual(pair["kind"], "near", pair)
        self.assertIn("layout", pair["changed_dimensions"])
        self.assertNotEqual(pair["assessment"]["kind"], "confirmed_distinct")
