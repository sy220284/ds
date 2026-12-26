"""Mature source mapping is a truthful, unapplied registry discovery receipt."""
import unittest
import json
from pathlib import Path
import tempfile
from copy import deepcopy

from ds.intent_planner import plan_intent, apply_plan, PlanError
from ds.compiler import compile_scene
from test_mature_prompt import ORIGINAL, SIMPLE, scene_of
from test_method_cli import run


def options(plan):
    return {option["catalog_id"]: (row, option)
            for row in plan["mature_coverage"]["spans"]
            for option in row.get("catalog_options", [])}


class MatureCatalogMappingTests(unittest.TestCase):
    def test_original_catalog_discovery_preserves_literal_scene_and_exact_spans(self):
        plan = plan_intent({"text": ORIGINAL, "mode": "mature"}, _include_choices=False)
        source = scene_of(plan)
        self.assertEqual(source["goal"], ORIGINAL)
        found = options(plan)
        for identity in ("mature-gaze-sharp-alert", "mature-hair-dense-loose-flow",
                         "mature-hair-distinct-strands", "mature-skin-pale-natural",
                         "mature-skin-real-microtexture", "mature-pose-languid-poised",
                         "mature-contact-fingertip-lower-lip", "mature-mood-melancholic-poised"):
            row, choice = found[identity]
            self.assertEqual(choice["catalog_kind"], "asset")
            self.assertFalse(choice["applied"])
            self.assertFalse(choice["parameters_bound"])
            self.assertIn("assets show", choice["next_action"])
        for identity in ("cut-layered-ancient-drape", "fold-response-fine-drape",
                         "pattern-border-embroidery", "detail-tiered", "ornament-hair-decorative",
                         "ornament-material-carved-metal", "ornament-detail-gem-tassel",
                         "ornament-finish-sharp-specular"):
            row, choice = found[identity]
            self.assertEqual(choice["catalog_kind"], "wardrobe")
            self.assertTrue(choice["requires_confirmation"])
            self.assertFalse(choice["applied"])
        for identity in ("ds-post-retro-edge-falloff", "ds-aesthetic-contrast-latitude", "cinematic-realistic-cg"):
            self.assertEqual(found[identity][1]["relation"], "analogical")
        for identity in ("ds-post-film-edge-leak", "ds-post-local-colour-mist"):
            row, choice = found[identity]
            self.assertIn("region", choice["required_bindings"])
            self.assertNotIn("region", choice["parameter_hints"])
            self.assertEqual(row["state"], "conditional")
        rows = plan["mature_coverage"]["spans"]
        self.assertEqual(len(rows),55)
        self.assertTrue(all(ORIGINAL[a:b] == row["text"] for row in rows for a,b in [row["span"]]))
        self.assertTrue(all(a["span"][1] <= b["span"][0] for a,b in zip(rows,rows[1:])))
        self.assertEqual(apply_plan(plan,"literal"), source)
        self.assertTrue(all("asset:mature-" not in f.get("source","") for f in source["fields"].values()))

    def test_explicit_region_hints_and_analogy_without_automatic_writes(self):
        text = SIMPLE + "，画面左边缘轻度局部漏光，背景空隙暗红雾感，LOMO效果，HDR效果，UE渲染"
        plan = plan_intent({"text":text,"mode":"mature"}, _include_choices=False)
        got = options(plan)
        leak = got["ds-post-film-edge-leak"][1]
        haze = got["ds-post-local-colour-mist"][1]
        self.assertEqual(leak["parameter_hints"], {"region":"画面左边缘","strength":"轻度"})
        self.assertEqual(haze["parameter_hints"], {"region":"背景空隙","tint":"低饱和暗红"})
        self.assertFalse(leak["parameters_bound"])
        self.assertFalse(haze["parameters_bound"])
        self.assertTrue(all(not x["applied"] for _, x in got.values()))

    def test_no_quote_negation_or_ambiguous_owner_suggestions(self):
        text = "一位女生，暗色摄影背景，头肩近景，非对称构图，电影感肖像，‘眼神锐利’，不要红雾，局部漏光？"
        plan = plan_intent({"text":text,"mode":"mature"}, _include_choices=False)
        found = options(plan)
        self.assertNotIn("mature-gaze-sharp-alert",found)
        self.assertNotIn("ds-post-local-colour-mist",found)
        self.assertNotIn("ds-post-film-edge-leak",found)
        multi = plan_intent({"text":"两位女生，双眼锐利有神，指尖轻触下唇","mode":"mature"}, _include_choices=False)
        self.assertNotIn("mature-contact-fingertip-lower-lip",options(multi))
        original = plan_intent({"text":SIMPLE}, _include_choices=False)
        self.assertNotIn("mature_coverage",original)

    def test_real_cli_candidates_resolve_and_manual_selection_obeys_existing_guards(self):
        plan = plan_intent({"text":SIMPLE,"mode":"mature"}, _include_choices=False)
        scene = apply_plan(plan,"literal")
        found = options(plan)
        gaze = found["mature-gaze-sharp-alert"][1]
        self.assertTrue(gaze["existing_target_requires_review"])
        rc, shown = run("assets","show",gaze["catalog_id"],"--json")
        self.assertEqual(rc,0,shown)
        rc, blocked = run("assets","apply","-",gaze["catalog_id"],"--subject","a","--json",data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(rc,2)
        self.assertEqual(blocked["error"]["code"],"goal_context_review_required")
        # An independent scene without an existing author gaze expression
        # can explicitly choose the same real asset on its empty axis.
        no_gaze = SIMPLE.replace("双眼锐利有神，","")
        fresh = apply_plan(plan_intent({"text":no_gaze,"mode":"mature"},_include_choices=False),"literal")
        rc, selected = run("assets","apply","-",gaze["catalog_id"],"--subject","a","--json",data=json.dumps(fresh,ensure_ascii=False))
        self.assertEqual(rc,0,selected)
        self.assertEqual(selected["fields"]["subjects.a.gaze_expression"]["source"],"asset:"+gaze["catalog_id"])
        self.assertEqual(selected["fields"]["subjects.a.gaze"],fresh["fields"]["subjects.a.gaze"])
        data = json.dumps(fresh,ensure_ascii=False)
        with tempfile.TemporaryDirectory() as folder:
            params = Path(folder)/"params.json"
            rc, missing = run("method","apply","-","ds-post-film-edge-leak","--json",data=data)
            self.assertEqual(rc,2,missing)
            params.write_text(json.dumps({"region":"画面左边缘","strength":"轻度"},ensure_ascii=False))
            rc, applied = run("method","apply","-","ds-post-film-edge-leak","--params",str(params),"--json",data=data)
            self.assertEqual(rc,0,applied)
            self.assertIn("画面左边缘",applied["fields"]["post"]["value"])
            self.assertEqual(applied["goal"],fresh["goal"])
            params.write_text(json.dumps({"subject":"a","items":[{"id":"robe","kind":"garment","region":"上身","options":["cut-layered-ancient-drape","collar-layered-drape"]}]},ensure_ascii=False))
            rc, review = run("wardrobe","preview","-","--plan",str(params),"--json", data=data)
            self.assertEqual(rc,0,review)
            confirmed = Path(folder)/"review.json"
            confirmed.write_text(json.dumps(review,ensure_ascii=False))
            rc, styled = run("wardrobe","apply","-","--plan",str(params),"--confirm",str(confirmed),"--json",data=data)
            self.assertEqual(rc,0,styled)
            self.assertEqual(styled["goal"],fresh["goal"])
            self.assertTrue(styled["production"]["look"]["subjects"]["a"]["garments"])
        for source in (selected, applied, styled):
            result = compile_scene(source,delivery=True)
            self.assertTrue(result["ok"],result)

    def test_named_collar_and_side_are_not_generalized_or_auto_bound(self):
        text = SIMPLE + "，层叠垂坠衣领，衣领边缘刺绣"
        plan = plan_intent({"text":text,"mode":"mature"}, _include_choices=False)
        opts = options(plan)
        for key in ("collar-layered-drape","pattern-border-embroidery"):
            self.assertEqual(opts[key][1]["relation"],"conditional")
            self.assertIn("region_or_location",opts[key][1]["required_bindings"])
        specific = SIMPLE.replace("手指轻触下唇","左手食指轻触下唇")
        chosen = options(plan_intent({"text":specific,"mode":"mature"}, _include_choices=False))
        self.assertEqual(chosen["mature-contact-fingertip-lower-lip"][1]["relation"],"conditional")
        locked = scene_of(plan_intent({"text":SIMPLE,"mode":"mature"},_include_choices=False))
        locked["fields"]["subjects.a.gaze_expression"]["locked"]=True
        refused = plan_intent({"text":"眼神凌厉","mode":"mature"},scene=locked,_include_choices=False)
        self.assertTrue(refused["conflicts"])
        self.assertNotIn("mature-gaze-sharp-alert",options(refused))

    def test_report_tamper_refused_and_source_only_conflicts_not_confirmed(self):
        plan = plan_intent({"text":SIMPLE,"mode":"mature"}, _include_choices=False)
        tampered = deepcopy(plan)
        row = next(r for r in tampered["mature_coverage"]["spans"] if r.get("catalog_options"))
        row["catalog_options"][0]["applied"] = True
        with self.assertRaises(PlanError):
            apply_plan(tampered,"literal")
        for tail in ("画面左边缘轻度局部漏光，不要出现漏光", "红朦雾感，不要红雾"):
            conflict = plan_intent({"text":SIMPLE+"，"+tail,"mode":"mature"}, _include_choices=False)
            self.assertTrue(any(r["path"]=="post" for r in conflict["conflicts"]),conflict["conflicts"])
        explicit = plan_intent({"text":SIMPLE+"，红朦雾感","mode":"mature",
                                "fields":{"negative":{"status":"specified","value":"红雾"}}}, _include_choices=False)
        self.assertTrue(any(r["path"]=="post" for r in explicit["conflicts"]))
        valid = plan_intent({"text":SIMPLE+"，红朦雾感，不要红雾遮住眼睛","mode":"mature"}, _include_choices=False)
        self.assertFalse(valid["conflicts"])

    def test_visual_medium_and_pure_mono_source_conflicts_in_plan_and_strict(self):
        # Independently reproduced bypasses, including retained UE/colored
        # fog that used to pass after a prose-only confirmation.
        cases = (
            ("UE渲染，不要UE渲染","style"),
            ("UE渲染，不要CG","style"),
            ("3D摄影，不要3D渲染","style"),
            ("红雾，纯黑白摄影","post"),
            ("画面左边缘暗红雾感，整幅画面黑白","post"),
        )
        for tail, path in cases:
            with self.subTest(tail=tail):
                p=plan_intent({"text":SIMPLE+"，"+tail,"mode":"mature"}, _include_choices=False)
                self.assertTrue(any(r["path"]==path for r in p["conflicts"]),p["conflicts"])
                # Existing saved scenes with accepted prior prose must
                # also be checked, rather than grandfathered as valid.
                s=deepcopy(apply_plan(plan_intent({"text":SIMPLE,"mode":"mature"},_include_choices=False),"literal"))
                s["goal"] += "，"+tail
                s["provenance"]={"original_goal":s["goal"],"intent_review":{"goal":s["goal"],"questions":[tail],"state":"accepted"}}
                result=compile_scene(s,delivery=True)
                self.assertFalse(result["ok"],result)
                self.assertTrue(any(r["code"]=="INTENT_HARD_CONFLICT" for r in result["issues"]),result)

        for tail in ("UE渲染，不要UE渲染造成的塑料肤质",
                     "3D摄影，不要UE渲染",
                     "红雾，黑白摄影保留局部红色",
                     "中性灰雾感，纯黑白摄影",
                     "红雾，黑白摄影，保留局部红色",
                     "红雾，‘纯黑白摄影’",
                     "UE渲染，不要UE渲染？"):
            with self.subTest(tail=tail):
                p=plan_intent({"text":SIMPLE+"，"+tail,"mode":"mature"},_include_choices=False)
                self.assertFalse(p["conflicts"],p["conflicts"])
        typed={"status":"specified","value":{"scope":"whole_frame","color_mode":"black_and_white","description":"中性灰阶"}}
        s=plan_intent({"text":SIMPLE+"，红雾","mode":"mature","fields":{"palette":typed}},_include_choices=False)
        self.assertTrue(any(r["path"]=="post" for r in s["conflicts"]),s["conflicts"])


if __name__ == "__main__":
    unittest.main()
