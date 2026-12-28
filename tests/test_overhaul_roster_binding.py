"""Declared IDs alone do not authorize mapping a physical roster by order."""
from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent, apply_plan, PlanError


BRIEF="展厅里有一位女生和一位男人。"


class RosterBindingTests(unittest.TestCase):
    def test_unbound_explicit_ids_do_not_create_wrong_default_identity(self):
        p=plan_intent({"text":BRIEF,"subjects":["a","b"]},_include_choices=False)
        self.assertTrue(any(q["path"]=="subjects" and q["blocking"] for q in p["questions"]))
        self.assertFalse(any(c["can_apply"] for c in p["candidates"]))
        from tools.quality_semantic_facts import _resolved_subject_count
        self.assertEqual(_resolved_subject_count(p),2)
        s=p["candidates"][0]["scene"]
        for actor in ("a","b"):
            self.assertEqual(s["fields"][f"subjects.{actor}.appearance"]["status"],"unknown")
        self.assertEqual({r["owner"] for r in p["semantic_facts"]["unprojected_facts"]},
                         {"entity:4","entity:9"})

    def test_explicit_mapping_not_order_controls_scene_identity(self):
        request={"text":BRIEF,"subjects":["a","b"],"subject_bindings":{"entity:4":"b","entity:9":"a"}}
        p=plan_intent(request,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        rows=[r for r in p["semantic_facts"]["facts"] if r["axis"]=="identity.gender"]
        self.assertEqual({(r["owner"],r["canonical"],r["entity"]["span"][0]) for r in rows},
                         {("b","female",4),("a","male",9)})
        s=apply_plan(p,"literal")
        self.assertIn("男人",s["fields"]["subjects.a.appearance"]["value"])
        self.assertIn("女生",s["fields"]["subjects.b.appearance"]["value"])
        self.assertEqual(s["goal"],BRIEF)

    def test_bad_bindings_are_rejected_not_partially_applied(self):
        for mapping in ({"entity:4":"a"},{"entity:4":"a","entity:9":"a"},
                        {"entity:4":"a","entity:10":"b"},{"entity:4":"a","entity:9":"c"}):
            with self.subTest(mapping=mapping):
                p=plan_intent({"text":BRIEF,"subjects":["a","b"],"subject_bindings":mapping},_include_choices=False)
                self.assertTrue(p["conflicts"] or any(q["blocking"] for q in p["questions"]))
                self.assertFalse(any(c["can_apply"] for c in p["candidates"]))

    def test_quoted_and_depicted_lists_do_not_authorize_binding(self):
        for text in ("照片里有一位女生和一位男人。","展厅里写着‘有一位女生和一位男人’。", "展厅里有一位女生和一位男人？"):
            with self.subTest(text=text):
                p=plan_intent({"text":text,"subjects":["a","b"],
                               "subject_bindings":{"entity:4":"a","entity:9":"b"}},_include_choices=False)
                self.assertFalse(any(c["can_apply"] for c in p["candidates"]))

    def test_edited_or_locked_identity_is_never_overwritten(self):
        request={"text":BRIEF,"subjects":["a","b"],"subject_bindings":{"entity:4":"b","entity:9":"a"}}
        p=plan_intent(request,_include_choices=False)
        scene=apply_plan(p,"literal")
        scene["fields"]["subjects.a.appearance"]={"status":"specified","value":"30岁女性","locked":True}
        revised=plan_intent(request,scene=scene,_include_choices=False)
        self.assertFalse(any(c["can_apply"] for c in revised["candidates"]))
        tampered=deepcopy(p)
        tampered["semantic_facts"]["facts"][0]["owner"]="a"
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")

    def test_three_person_roster_respects_explicit_mapping_and_local_age(self):
        text="展厅里有一位30岁女生和一位40岁男人和一位女生。"
        source=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
        ids=[r["owner"] for r in source if r["axis"]=="identity.gender"]
        self.assertEqual(len(ids),3)
        p=plan_intent({"text":text,"subjects":["a","b","c"],
                       "subject_bindings":dict(zip(ids,["c","a","b"]))},_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        s=apply_plan(p,"literal")
        self.assertIn("30岁",s["fields"]["subjects.c.appearance"]["value"])
        self.assertIn("40岁",s["fields"]["subjects.a.appearance"]["value"])
        self.assertIn("20岁",s["fields"]["subjects.b.appearance"]["value"])

    def test_cli_plan_apply_with_explicit_source_binding(self):
        import json, subprocess, sys, tempfile
        from pathlib import Path
        request={"text":BRIEF,"subjects":["a","b"],"subject_bindings":{"entity:4":"b","entity:9":"a"}}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); req=root/"request.json"; plan=root/"plan.json"; scene=root/"scene.json"
            req.write_text(json.dumps(request,ensure_ascii=False),encoding="utf-8")
            r=subprocess.run([sys.executable,"-m","ds","plan",str(req),"--json"],capture_output=True,check=True)
            plan.write_bytes(r.stdout)
            p=json.loads(r.stdout)
            self.assertTrue(p["candidates"][0]["can_apply"])
            subprocess.run([sys.executable,"-m","ds","apply-plan",str(plan),"--candidate","literal","--out",str(scene)],
                           capture_output=True,check=True)
            s=json.loads(scene.read_text(encoding="utf-8"))
            self.assertIn("男人",s["fields"]["subjects.a.appearance"]["value"])
            self.assertIn("女生",s["fields"]["subjects.b.appearance"]["value"])
