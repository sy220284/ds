"""Atlas default lifecycle exercised through the actual edit/plan CLI."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli
from ds.composition_policy import propose_defaults
from ds.default_lifecycle import SOURCE


def record(value, **extra):
    return {"status":"specified", "value":value, **extra}


def fresh():
    # Test the lifecycle of a saved prior v1 scene, including historical
    # acting rows no longer emitted for sparse scenes. Keep current neutral
    # safety defaults and exact old provenance for replay/lock tests.
    s={"schema_version":1,"profile":"portrait","detail_level":"core","goal":"女生在海边",
       "fields":{"scene":record("海边"),"composition":record("中近景人像，人物偏右"),
                 "framing":record("半身"),"aspect_ratio":record("4:5",source=SOURCE),
                 "style":record("自然摄影"),
                 "subjects.a.appearance":record("20岁女性",source="default:person"),
                 "subjects.a.hair":record("披肩散发",source="default:person")}}
    updates,delivery,_=propose_defaults(s,candidate_family="waist")
    s["fields"].update(updates)
    from legacy_atlas_acting import historical_acting
    historical_acting(s)
    s["production"]={"delivery":delivery}
    assert s["fields"]["subjects.a.hand_gesture"]["source"]==SOURCE
    assert s["production"]["delivery"]["source"]==SOURCE
    return s


def call(*args, data=None):
    p=run_cli(*args,"--json",data=json.dumps(data,ensure_ascii=False) if data is not None else None)
    return p.returncode,json.loads(p.stdout)


def edits(s, command="revise", *, changes=None, overlay=None, production=None, flags=()):
    with TemporaryDirectory() as folder:
        files={}
        for name,value in (("changes",changes),("overlay",overlay),("production",production)):
            if value is not None:
                file=Path(folder)/f"{name}.json"
                file.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")
                files[name]=str(file)
        if command=="merge":
            args=["merge","-",files["overlay"]]
        else:
            args=[command,"-"]
            for name in ("changes","production"):
                if name in files:
                    args.extend(["--"+name,files[name]])
        return call(*args,*flags,data=s)


class AtlasDefaultLifecycle(unittest.TestCase):
    def assert_edit(self, s, *args, **kwargs):
        before=deepcopy(s)
        code,out=edits(s,*args,**kwargs)
        self.assertEqual(code,0,out)
        self.assertEqual(s,before)
        return out

    def assert_compiles(self, s):
        code,out=call("compile","-","--delivery","--require-coordination","--prompt-style","compact",data=s)
        self.assertEqual(code,0,out)
        self.assertEqual(out["scene"],s)
        return out["prompt"]

    def test_typed_held_object_retires_only_disposable_empty_hand_default(self):
        s=fresh()
        blocking={"objects":{"basket":{"kind":"prop","label":"花篮"}},
                  "actors":{"a":{"hands":{"right":"object:basket"}}}}
        out=self.assert_edit(s,production={"blocking":blocking})
        self.assertEqual(out["production"]["blocking"],blocking)
        self.assertNotIn("subjects.a.hand_gesture",out["fields"])
        self.assertEqual(out["fields"]["subjects.a.appearance"],s["fields"]["subjects.a.appearance"])
        self.assertIn("花篮",self.assert_compiles(out))
        self.assertNotIn("双手自然放松、空着",self.assert_compiles(out))

    def test_goal_eye_mask_and_offscreen_conditions(self):
        for goal,retired in (
                ("女生在海边，双目紧闭",("gaze","expression","physiology")),
                ("女生在海边，戴口罩",("expression","physiology","skin_finish")),
                ("海边空镜，人物在画外",("expression","gaze","hand_gesture"))):
            with self.subTest(goal=goal):
                s=fresh()
                out=self.assert_edit(s,changes={"goal":goal})
                self.assertEqual(out["goal"],goal)
                for axis in retired:
                    self.assertNotIn("subjects.a."+axis,out["fields"])
                self.assertEqual(out["fields"]["subjects.a.hair"],s["fields"]["subjects.a.hair"])
        for framing in ({"subject_visibility":{"a":{"mode":"offscreen"}}},
                        {"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}}):
            s=fresh()
            out=self.assert_edit(s,changes={"framing":framing})
            self.assertEqual(out["fields"]["framing"]["value"],framing)
            self.assertNotIn("subjects.a.expression",out["fields"])
            self.assertNotIn("subjects.a.gaze",out["fields"])

    def test_printed_garment_and_ratio_retire_independent_delivery_leaves(self):
        s=fresh()
        out=self.assert_edit(s,"merge",overlay={"fields":{"subjects.a.clothing":record("穿印有HELLO的T恤")}})
        self.assertNotIn("text",out["production"]["delivery"])
        self.assertEqual(out["production"]["delivery"]["width_px"],1024)
        self.assertEqual(out["production"]["delivery"]["source"],SOURCE)
        text=self.assert_compiles(out)
        self.assertIn("HELLO",text)
        self.assertNotIn("画面不出现文字",text)
        out=self.assert_edit(out,changes={"aspect_ratio":"16:9"})
        self.assertEqual(out["production"]["delivery"],{"count":1,"independent":True})
        self.assertEqual(out["fields"]["aspect_ratio"],record("16:9"))
        self.assert_compiles(out)

    def test_atomic_explicit_delivery_claim_sets_new_size_and_preserves_author_options(self):
        s=fresh()
        authored={**s["production"]["delivery"],"width_px":1600,"height_px":1200,"format":"jpeg"}
        out=self.assert_edit(s,changes={"aspect_ratio":"4:3"},production={"delivery":authored})
        self.assertEqual(out["production"]["delivery"],{k:v for k,v in authored.items() if k!="source"})
        self.assert_compiles(out)
        # An exact copy of the default is now an explicit author delivery.
        exact=self.assert_edit(s,production={"delivery":s["production"]["delivery"]})
        self.assertNotIn("source",exact["production"]["delivery"])
        code,error=edits(exact,changes={"aspect_ratio":"16:9"})
        self.assertNotEqual(code,0,error)
        # A user-owned size is never revoked just to make a new ratio pass.
        self.assertEqual(exact["production"]["delivery"]["width_px"],1024)

    def test_same_value_claim_by_revise_merge_and_existing_plan(self):
        s=fresh()
        path="subjects.a.hand_gesture"
        same=s["fields"][path]["value"]
        a=self.assert_edit(s,changes={path:same})
        self.assertNotIn("source",a["fields"][path])
        receipt=self.assert_edit(s,changes={path:same},flags=("--receipt",))
        self.assertIn(path,receipt["receipt"]["default_lifecycle"]["claimed"])
        b=self.assert_edit(s,"merge",overlay={"fields":{path:record(same)}})
        self.assertNotIn("source",b["fields"][path])
        with TemporaryDirectory() as folder:
            request=Path(folder)/"request.json";base=Path(folder)/"base.json"
            plan_path=Path(folder)/"plan.json";output=Path(folder)/"out.json"
            request.write_text(json.dumps({"goal":s["goal"],"fields":{path:record(same)}},ensure_ascii=False))
            base.write_text(json.dumps(s,ensure_ascii=False))
            code,plan=call("plan",str(request),"--scene",str(base),"--verbose")
            self.assertEqual(code,0,plan);self.assertFalse(plan["conflicts"],plan)
            candidate=plan["candidates"][0]
            self.assertNotIn("source",candidate["scene"]["fields"][path])
            plan_path.write_text(json.dumps(plan,ensure_ascii=False))
            code,_=call("apply-plan",str(plan_path),"--candidate","literal","--scene",str(base),"--out",str(output))
            self.assertEqual(code,0)
            chosen=json.loads(output.read_text())
            self.assertEqual(chosen,candidate["scene"])
            # An explicitly adopted equal value may be locked by the caller.
            request.write_text(json.dumps({"goal":s["goal"],"fields":{path:record(same,locked=True)}},ensure_ascii=False))
            code,locked=call("plan",str(request),"--scene",str(base),"--verbose")
            self.assertEqual(code,0,locked)
            adopted_and_locked=locked["candidates"][0]["scene"]["fields"][path]
            self.assertEqual(adopted_and_locked,record(same,locked=True))
        # Later context can only revoke a still system-owned field, not an explicit
        # same-value author adoption. Canonical conflict handling is independent.
        for adopted in (a,b,chosen):
            out=self.assert_edit(adopted,changes={"goal":"女生在海边，手持花篮"})
            self.assertEqual(out["fields"][path]["value"],same)
            self.assertNotIn("source",out["fields"][path])

    def test_existing_plan_goal_revision_removal_has_replay_and_receipt(self):
        s=fresh()
        with TemporaryDirectory() as folder:
            request=Path(folder)/"request.json";base=Path(folder)/"base.json";plan_path=Path(folder)/"plan.json"
            request.write_text(json.dumps({"goal":"女生在海边，双目紧闭","goal_mode":"replace"},ensure_ascii=False))
            base.write_text(json.dumps(s,ensure_ascii=False))
            code,plan=call("plan",str(request),"--scene",str(base),"--verbose")
            self.assertEqual(code,0,plan)
            candidate=plan["candidates"][0]
            self.assertNotIn("subjects.a.gaze",candidate["scene"]["fields"])
            self.assertTrue(any(p["path"]=="subjects.a.gaze" and p["after"] is None for p in candidate["patch"]))
            self.assertIn({"path":"subjects.a.gaze","reason":"author_eye_state"},candidate["default_lifecycle"]["retired"])
            plan_path.write_text(json.dumps(plan,ensure_ascii=False))
            code,summary=call("plan",str(request),"--scene",str(base),"--out",str(Path(folder)/"saved.json"))
            self.assertEqual(code,0,summary)
            self.assertTrue(summary["candidates"][0]["default_reconciled"])
            output=Path(folder)/"out.json"
            code,_=call("apply-plan",str(plan_path),"--candidate","literal","--scene",str(base),"--out",str(output))
            self.assertEqual(code,0)
            self.assertEqual(json.loads(output.read_text()),candidate["scene"])

    def test_locked_or_fixed_default_is_not_silently_removed(self):
        for lock in ("locked","fixed"):
            s=fresh();path="subjects.a.pose";old=deepcopy(s["fields"][path])
            if lock=="locked":
                s["fields"][path]["locked"]=True
            else:
                s["coherence"]={"fixed":{path:old["value"]}}
            out=self.assert_edit(s,changes={"goal":"女生在海边，手持花篮"})
            self.assertEqual(out["fields"][path],s["fields"][path])
            self.assertNotIn("subjects.a.hand_gesture",out["fields"])

    def test_manual_marker_value_reference_lock_and_na_are_not_retired(self):
        s=fresh();path="subjects.a.hand_gesture"
        s["fields"][path]=record("作者手动改成垂手姿势",source=SOURCE)
        out=self.assert_edit(s,changes={"goal":"女生在海边，手持花篮"})
        self.assertEqual(out["fields"][path],s["fields"][path])
        # An N/A is an explicit decision, never a disposable active default.
        s["fields"][path]={"status":"not_applicable","value":None,"source":SOURCE}
        out=self.assert_edit(s,changes={"goal":"女生在海边，手持花篮"})
        self.assertEqual(out["fields"][path],s["fields"][path])
        s=fresh();s["fields"]["subjects.a.appearance"]["locked"]=True
        s["refs"]=[{"id":"identity-ref","role":"identity","subject":"a"}]
        s["production"]["reference_bindings"]=[{"ref_id":"identity-ref","subject":"a","parts":["skin"]}]
        path="subjects.a.skin_finish"
        out=self.assert_edit(s,changes={"goal":"女生在海边，戴口罩"})
        self.assertEqual(out["fields"][path],s["fields"][path])
        self.assertEqual(out["refs"],s["refs"])
        self.assertEqual(out["production"]["reference_bindings"],s["production"]["reference_bindings"])

    def test_locked_same_value_plan_preserves_existing_provenance(self):
        s=fresh();path="subjects.a.pose"
        s["fields"][path]["locked"]=True
        with TemporaryDirectory() as folder:
            req=Path(folder)/"request.json";base=Path(folder)/"base.json"
            req.write_text(json.dumps({"goal":s["goal"],"fields":{path:record(s["fields"][path]["value"])}},ensure_ascii=False))
            base.write_text(json.dumps(s,ensure_ascii=False))
            code,plan=call("plan",str(req),"--scene",str(base),"--verbose")
            self.assertEqual(code,0,plan)
            self.assertEqual(plan["candidates"][0]["scene"]["fields"][path],s["fields"][path])

    def test_explicit_assets_and_final_method_transaction_retire_stale_defaults(self):
        s=fresh()
        code,out=call("assets","apply","-","eyelid-motion-gentle-closed","--subject","a",data=s)
        self.assertEqual(code,0,out)
        self.assertEqual(out["fields"]["subjects.a.eyelids"]["value"]["state"],"closed")
        self.assertNotIn("subjects.a.gaze",out["fields"])
        self.assertNotIn("subjects.a.expression",out["fields"])
        self.assert_compiles(out)
        # A chosen ratio method has an actual registered aspect-ratio write.
        # Its matching size must retire in the same transaction, not after
        # the legacy canonical delivery gate.
        code,direct=call("method","apply","-","atl-14-096e73f3b19e",data=s)
        self.assertEqual(code,0,direct)
        self.assertEqual(direct["fields"]["aspect_ratio"]["value"],"16:9")
        self.assertNotIn("width_px",direct["production"]["delivery"])
        self.assert_compiles(direct)
        with TemporaryDirectory() as folder:
            selection=Path(folder)/"selection.json"
            selection.write_text(json.dumps({"selections":[{"id":"atl-14-096e73f3b19e"}]}))
            code,composed=call("method","compose","-","--selections",str(selection),data=s)
            self.assertEqual(code,0,composed)
            self.assertEqual(composed,direct)

    def test_reframe_crops_keep_anchor_and_retires_generated_size_only(self):
        s=fresh()
        s["fields"]["layout"]=record({"anchors":[{"id":"portrait","label":"人物半身","role":"半身",
                                                    "subject":"a","box":[.30,.07,.4,.80],"keep":True}]},
                                     source="shot:waist-middle")
        before=deepcopy(s)
        code,plan=call("reframe","-","--ratio","9:16","--plan",data=s)
        self.assertEqual(code,0,plan)
        self.assertEqual(s,before)
        out=plan["scene"]
        self.assertEqual(out["fields"]["aspect_ratio"]["value"],"9:16")
        self.assertNotIn("width_px",out["production"]["delivery"])
        self.assertNotIn("height_px",out["production"]["delivery"])
        self.assertEqual(out["production"]["delivery"]["source"],SOURCE)
        self.assertEqual(out["production"]["delivery"]["text"],{"mode":"none"})
        self.assertEqual(plan["clipped_anchor_ids"],[])
        self.assertEqual(plan["dropped_anchor_ids"],[])
        self.assertTrue(out["fields"]["layout"]["value"]["anchors"][0]["keep"])
        self.assert_compiles(out)
        # A direct ratio edit must not reinterpret the original authored shot box.
        code,error=edits(s,changes={"aspect_ratio":"9:16"})
        self.assertEqual(code,2,error)
        self.assertEqual(error["error"]["code"],"atlas_reframe_required")
        # If the caller adopts the original size, reframe cannot erase it.
        authored=self.assert_edit(s,production={"delivery":s["production"]["delivery"]})
        code,error=call("reframe","-","--ratio","9:16","--plan",data=authored)
        self.assertEqual(code,2,error)
        self.assertEqual(authored["production"]["delivery"]["width_px"],1024)
        self.assertNotIn("scene",error)

    def test_create_reframe_and_final_ratio_selections_require_real_geometry(self):
        code,s=call("create","女生在海边，半身，4:5","--scene-only")
        self.assertEqual(code,0,s)
        self.assertEqual(s["fields"]["aspect_ratio"],record("4:5",source="intent:literal"))
        # Saved prior portrait: its 4:5 was a generated canvas rather than
        # a literal goal lock. Preserve the original compatibility test.
        s["goal"]="女生在海边"
        s["fields"]["aspect_ratio"]=record("4:5",source=SOURCE)
        self.assertTrue(s["fields"]["layout"]["value"]["anchors"][0]["keep"])
        before=deepcopy(s)
        code,plan=call("reframe","-","--ratio","9:16","--plan",data=s)
        self.assertEqual(code,0,plan)
        self.assertEqual(plan["clipped_anchor_ids"],[])
        self.assertEqual(plan["dropped_anchor_ids"],[])
        self.assertEqual(plan["default_reconciled"],{"production.delivery.size":"author_aspect_changed"})
        cropped=plan["scene"]
        self.assertEqual(cropped["production"]["delivery"],{"count":1,"independent":True,
                         "text":{"mode":"none"},"source":SOURCE})
        self.assert_compiles(cropped)
        command=("method","apply","-","atl-14-4018e701c2ae")
        code,out=call(*command,data=s)
        self.assertEqual(code,2,out)
        self.assertEqual(out["error"]["code"],"atlas_reframe_required")
        with TemporaryDirectory() as folder:
            file=Path(folder)/"selection.json"
            file.write_text(json.dumps({"selections":[{"id":"atl-14-4018e701c2ae"}]}))
            code,out=call("method","compose","-","--selections",str(file),data=s)
            self.assertEqual(code,2,out)
            self.assertEqual(out["error"]["code"],"atlas_reframe_required")
            code,scheme=call("recommend","-","--selections",str(file),data=s)
            self.assertEqual(code,0,scheme)
            self.assertEqual(scheme["status"],"conditional")
            self.assertTrue(any(r["code"]=="atlas_reframe_required" for r in scheme["reasons"]),scheme)
            self.assertIsNone(scheme["recommended"])
            # A local author asset can explicitly carry the new aspect and a
            # recomputed layout from the same safe crop. Only ratio-only is blocked.
            catalog=Path(folder)/"catalog.json"
            same=s["fields"]["layout"]["value"];new=cropped["fields"]["layout"]["value"]
            catalog.write_text(json.dumps({"schema_version":1,"assets":[
                {"id":"ratio-only","name":"ratio-only","target":"aspect_ratio","value":"9:16"},
                {"id":"ratio-identical-box","name":"ratio-identical-box","target":"aspect_ratio","value":"9:16","patches":{"layout":same}},
                {"id":"ratio-recomputed-box","name":"ratio-recomputed-box","target":"aspect_ratio","value":"9:16","patches":{"layout":new}}
            ]},ensure_ascii=False))
            for selected in ("ratio-only","ratio-identical-box"):
                code,out=call("assets","apply","-",selected,"--catalog",str(catalog),data=s)
                self.assertEqual(code,2,out)
                self.assertEqual(out["error"]["code"],"atlas_reframe_required")
            code,out=call("assets","apply","-","ratio-recomputed-box","--catalog",str(catalog),data=s)
            self.assertEqual(code,0,out)
            self.assertEqual(out["fields"]["layout"]["value"],new)
            self.assertNotIn("width_px",out["production"]["delivery"])
            self.assert_compiles(out)
        code,advice=call("recommend","-","--method","atl-14-4018e701c2ae",data=s)
        self.assertEqual(code,0,advice)
        self.assertEqual(advice["status"],"conditional",advice)
        self.assertTrue(any(r["code"]=="atlas_reframe_required" for r in advice["reasons"]),advice)
        # A solver prefix is not a complete recommendation. With only the
        # no-text delivery leaf present, it may inspect unchanged geometry
        # before the final recipe supplies the new box.
        from ds.method_application import _compose_method_steps, compose_methods
        from ds.methods import render_method
        prefix_input=deepcopy(s)
        for key in ("width_px","height_px"):
            prefix_input["production"]["delivery"].pop(key)
        selection={"selections":[{"id":"atl-14-4018e701c2ae"}]}
        prefix=_compose_method_steps(prefix_input,selection,render_method)
        self.assertEqual(prefix["fields"]["layout"]["value"],same)
        def with_recomputed_layout(identity, params):
            rendered=render_method(identity,params)
            return {**rendered,"writes":{**rendered["writes"],"layout":new}}
        complete=compose_methods(s,selection,with_recomputed_layout)
        self.assertEqual(complete["fields"]["layout"]["value"],new)
        self.assertNotIn("width_px",complete["production"]["delivery"])
        self.assert_compiles(complete)
        self.assertEqual(s,before)

    def test_nine_sixteen_complete_frame_retires_only_incompatible_owned_canvas(self):
        code,s=call("create","女生在海边","--scene-only")
        self.assertEqual(code,0,s)
        self.assertEqual(s["fields"]["aspect_ratio"],record("9:16",source=SOURCE))
        self.assertEqual(s["production"]["delivery"]["width_px"],1080)
        self.assertEqual(s["production"]["delivery"]["height_px"],1920)
        self.assertEqual(s["fields"]["layout"]["value"]["anchors"][0]["role"],"人物全身")
        code,blocked=call("reframe","-","--ratio","4:5","--plan",data=s)
        self.assertEqual(code,2,blocked)
        self.assertEqual(blocked["error"]["code"],"REFRAME_NO_SAFE_CROP")
        code,plan=call("reframe","-","--ratio","3:5","--plan",data=s)
        self.assertEqual(code,0,plan)
        self.assertEqual(plan["clipped_anchor_ids"],[])
        self.assertEqual(plan["dropped_anchor_ids"],[])
        self.assertEqual(plan["default_reconciled"],{"production.delivery.size":"author_aspect_changed"})
        self.assertNotIn("width_px",plan["scene"]["production"]["delivery"])
        self.assert_compiles(plan["scene"])

    def test_round_variant_and_series_recheck_new_frame_without_touching_base(self):
        s=fresh()
        out=self.assert_edit(s,"round",flags=("--goal","女生在海边，双目紧闭"))
        self.assertNotIn("subjects.a.gaze",out["fields"])
        original=deepcopy(s)
        s["fields"]["subjects.a.clothing"]={"status":"variable","value":"蓝色衬衣"}
        with TemporaryDirectory() as folder:
            options=Path(folder)/"options.json"
            options.write_text(json.dumps({"subjects.a.clothing":["穿印有HELLO的T恤"]},ensure_ascii=False))
            code,variants=call("variants","-","--options",str(options),"--count","1",data=s)
            self.assertEqual(code,0,variants)
            self.assertNotIn("text",variants[0]["production"]["delivery"])
            self.assertEqual(s["production"],original["production"])
            beats=Path(folder)/"beats.json"
            beats.write_text(json.dumps({"beats":[{"id":"eye","purpose":"女生在海边，双目紧闭","changes":{}}]},ensure_ascii=False))
            code,series=call("series-plan","-","--beats",str(beats),"--delivery","--prompt-style","compact",data=original)
            self.assertEqual(code,0,series)
            self.assertNotIn("subjects.a.gaze",series["scenes"][0]["fields"])
            self.assertNotIn("不直视镜头",series["shots"][0]["prompt"])


if __name__=="__main__":
    unittest.main()
