"""Explicit direct receivers and reflected fill have different source roles."""
import unittest
from ds.intent_planner import plan_intent, PlanError
from ds.create import create_portraits
from ds.compiler import compile_scene
from copy import deepcopy


class DirectLightTests(unittest.TestCase):
    def test_exact_source_first_direct_and_indirect_sentences_are_ready(self):
        for brief in ("女生在窗边，窗光只落在墙上，不直接照脸。",
                      "女生在窗边，窗光斜照在她的脸上。",
                      "女生在窗边，阳光只照墙面，墙面反光补亮她的脸。"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"])
                r=create_portraits(brief)
                self.assertEqual(r["delivery_status"],"ready")
                option=r["options"][0]
                if "只" in brief:
                    self.assertIn("只",option["scene"]["fields"]["light"]["value"])
                if "反光" in brief:
                    self.assertIn("墙面反光补亮她的脸",option["prompt"])
                self.assertNotIn("迎光侧颧部较亮",option["prompt"] if "只" in brief else "")

    def test_same_source_exclusive_wall_and_direct_face_conflict(self):
        for brief in ("女生在窗边，窗光只落在墙上，窗光斜照在她的脸上。",
                      "女生在窗边，窗光斜照在她的脸上，窗光只落在墙上。",
                      "女生在窗边，窗光斜照在她的脸上，不直接照脸。"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertTrue(any(r["path"]=="light" for r in p["conflicts"]))
                self.assertFalse(any(c["can_apply"] for c in p["candidates"]))
                with self.assertRaises(PlanError):
                    create_portraits(brief)

    def test_strict_compiler_rejects_later_source_conflict(self):
        scene=create_portraits("女生在窗边，窗光只落在墙上，不直接照脸。")["options"][0]["scene"]
        edited=deepcopy(scene)
        edited["fields"]["light"]["value"]+="；窗光斜照在她的脸上"
        self.assertFalse(compile_scene(edited,delivery=True)["ok"])

    def test_distinct_named_source_and_reflection_are_not_collapsed(self):
        for brief in ("女生在窗边，窗光只落在墙上，灯光照亮她的脸。",
                      "女生在窗边，阳光只照墙面，墙面反光补亮她的脸。"):
            p=plan_intent(brief,_include_choices=False)
            self.assertFalse(p["conflicts"] or p["questions"])
            self.assertEqual(create_portraits(brief)["delivery_status"],"ready")

    def test_source_specific_receiver_facts_match_exact_author_and_current_light(self):
        import json
        from pathlib import Path
        from ds.semantic_facts import candidate_value_matches
        from tools.quality_overhaul_baseline import observe_case
        from tools.quality_semantic_gate import evaluate_case
        cases=[r for r in json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())["cases"] if r["stage"]=="S3"]
        for case in cases:
            brief=case["brief"]
            with self.subTest(brief=brief):
                plan=plan_intent(brief,_include_choices=False)
                rows=[r for r in plan["semantic_facts"]["facts"] if r["axis"] in ("direct.receiver","indirect.receiver")]
                self.assertEqual({(r["owner"],r["axis"],r["canonical"],r["polarity"],r["relation"]["object_role"]) for r in rows},
                    {(r["owner"],r["predicate"],r["value"],r["polarity"],r["object_role"]) for r in case["expected"]["required"]})
                field=create_portraits(brief)["options"][0]["scene"]["fields"]["light"]
                for row in rows:
                    self.assertEqual(brief[slice(*row["span"])],row["raw"])
                    self.assertTrue(candidate_value_matches(row,field))
                    forged=deepcopy(row); forged["owner"]="fabricated_source"
                    self.assertFalse(candidate_value_matches(forged,field))
                result=evaluate_case(case,observe_case(case))
                self.assertEqual(result["counts"]["fail"],0)
                self.assertEqual(result["counts"]["unmeasured"],0)

    def test_wrong_pronoun_or_quoted_source_is_not_bound_to_live_face(self):
        for brief in ("女生在窗边，窗光斜照在他的脸上。",
                      "女生在窗边，海报写着‘窗光斜照在她的脸上’。",
                      "两位女生在窗边，窗光斜照在她的脸上。"):
            p=plan_intent(brief,_include_choices=False)
            self.assertFalse(any(r["axis"]=="direct.receiver" and r["canonical"].endswith(".face")
                                 for group in ("facts","unprojected_facts") for r in p["semantic_facts"][group]))

    def test_forged_exclusive_source_coverage_cannot_certify_absence(self):
        import json
        from pathlib import Path
        from tools.quality_overhaul_baseline import observe_case
        from tools.quality_semantic_gate import evaluate_case
        case=next(r for r in json.loads((Path(__file__).resolve().parents[1]/"evaluation/overhaul/semantic-witnesses-dev.json").read_text())["cases"] if r["id"]=="S3-LIGHT-03")
        obs=observe_case(case)
        for proof in obs["covered"]:
            if proof.get("basis")=="actual_exclusive_light_source":
                proof["field"]={**proof["field"],"value":"阳光照脸；墙面反光补亮她的脸"}
        self.assertEqual(evaluate_case(case,obs)["counts"]["unmeasured"],1)
