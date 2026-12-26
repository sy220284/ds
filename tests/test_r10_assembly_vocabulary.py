from copy import deepcopy
import unittest

from ds.assembly_vocabulary import assembly_inventory_review, covered_mood_projection, group_effect_choices
from ds.assets import apply_assets, load_asset_catalog, list_assets, AssetError
from ds.compiler import compile_scene
from ds.intent_search import discover_choices
from ds.render.render_service import prepare_render_prompt
from test_compiler import add_subject, make_scene, field


def portrait():
    scene=make_scene("portrait")
    add_subject(scene,"a")
    scene["fields"]["subjects.a.appearance"]=field("明确既有人物")
    return scene


class R10AssemblyVocabularyTests(unittest.TestCase):
    def test_all_catalog_groups_explicitly_reviewed_with_frozen_records(self):
        records=assembly_inventory_review()
        self.assertEqual(len(records),130)
        self.assertTrue(all(r and r["audit_state"]=="reviewed" for r in records.values()),
                        [key for key,r in records.items() if not r or r["audit_state"]!="reviewed"])
        self.assertEqual(sum(r["disposition"]=="family_role" for r in records.values()),22)
        self.assertEqual(sum(r["disposition"]=="reference_not_runnable" for r in records.values()),16)

    def test_grouped_mood_mechanisms_are_one_choice_but_explicit_axes_preserved(self):
        cases={"恢宏":("mood-monumental","aesthetics-scale-and-awe"),
               "孤独":("mood-solitary","aesthetics-solitude-with-world"),
               "梦幻":("mood-dreamlike","aesthetics-dream-with-anchor"),
               "神秘":("mood-mysterious","aesthetics-mystery-by-reveal"),
               "怀旧":("mood-nostalgic","aesthetics-nostalgia-through-wear"),
               "欢庆":("mood-euphoric","aesthetics-energy-with-rest"),
               "庄严":("mood-sacred","aesthetics-ritual-order"),
               "紧张":("mood-tense","aesthetics-tension-before-event")}
        for q,(mood,aesthetic) in cases.items():
            with self.subTest(q=q):
                report=discover_choices(q,kind="asset",details=False,limit=50)
                self.assertEqual([r["id"] for r in report["results"]],[mood])
                self.assertEqual(report["results"][0]["effect_family"]["other_role"]["id"],aesthetic)
                self.assertFalse(report["applied"])
                self.assertEqual(discover_choices(mood)["results"][0]["id"],mood)
                self.assertEqual(discover_choices(aesthetic)["results"][0]["id"],aesthetic)
                self.assertNotIn("effect_family",discover_choices(mood)["results"][0])
        explicit=discover_choices("怀旧",kind="asset",dimension="aesthetics")["results"]
        self.assertEqual([r["id"] for r in explicit],["aesthetics-nostalgia-through-wear"])
        self.assertNotIn("effect_family",explicit[0])

    def test_bare_mood_does_not_infer_physiology_or_second_actor(self):
        for q in ("紧张","亲近"):
            rows=discover_choices(q,kind="asset",limit=100)["results"]
            self.assertFalse(any(r.get("dimension") in ("physiology","interaction","preset") for r in rows),rows)
        self.assertTrue(discover_choices("紧张",kind="asset",dimension="physiology",limit=100)["results"])
        rows=discover_choices("超现实",kind="asset",limit=100)["results"]
        self.assertEqual({r["id"] for r in rows},{"mood-dreamlike","mood-surreal-unease"})

    def test_person_specific_aesthetics_gated_without_restricting_one_actor(self):
        for identity in ("mood-resilient","mood-meditative","aesthetics-everyday-dignity","mature-mood-melancholic-poised"):
            with self.subTest(id=identity):
                with self.assertRaises(AssetError):
                    apply_assets(make_scene("scene"),[{"id":identity}])
                self.assertTrue(compile_scene(apply_assets(portrait(),[{"id":identity}]))["ok"])

    def test_direction_does_not_seed_sweat_or_create_actors(self):
        from ds.directions import apply_direction, direction_format_issues
        from ds.workflow import WorkflowError
        summer = apply_direction({"profile":"portrait","direction":"summer-faded-film"})
        self.assertNotIn("汗水",summer["fields"]["aesthetics"]["value"])
        for profile in ("product","scene"):
            with self.assertRaises(WorkflowError) as rejected:
                apply_direction({"profile":profile,"fields":{},"direction":"cinematic-realistic-cg"})
            self.assertEqual(rejected.exception.code,"direction_portrait_required")
            configured=apply_direction({"profile":"portrait","direction":"cinematic-realistic-cg"})
            configured["profile"]=profile
            self.assertEqual(direction_format_issues(configured)[0]["code"],"DIRECTION_PORTRAIT_REQUIRED")
        self.assertEqual(apply_direction({"profile":"portrait","direction":"cinematic-realistic-cg"})["fields"]["style"]["value"]["render_medium"],"3d")

    def test_projection_retains_exact_authored_source_and_nonoverlap(self):
        scene = apply_assets(portrait(),[{"id":"mood-nostalgic"},{"id":"aesthetics-nostalgia-through-wear"}])
        before=deepcopy(scene)
        result=prepare_render_prompt(compile_scene(scene),"unified",None)
        self.assertTrue(result["ok"])
        self.assertEqual(scene,before)
        self.assertIn("回忆、时间流逝",result["prompt"])
        self.assertIn("当下行动",result["prompt"])
        self.assertEqual(result["prompt"].count("黄褐"),1)
        self.assertIn("物色差异",result["prompt"])
        trace=[row for row in result["prompt_projection"]["omitted"]
               if row["reason"]=="reviewed_shared_effect_mechanism"]
        self.assertEqual(trace[0]["value"],scene["fields"]["mood"]["value"])
        self.assertEqual(trace[0]["represented_by"],["mood","aesthetics"])
        self.assertEqual(result["scene"]["fields"]["mood"],scene["fields"]["mood"])
        # Either role selected alone still supplies original full guidance.
        single=apply_assets(portrait(),[{"id":"mood-nostalgic"}])
        self.assertIsNone(covered_mood_projection(single))
        self.assertIn("统一黄褐滤镜",prepare_render_prompt(compile_scene(single),"unified",None)["prompt"])

    def test_no_projection_for_changed_source_or_locked_author_text(self):
        scene=apply_assets(portrait(),[{"id":"mood-nostalgic"},{"id":"aesthetics-nostalgia-through-wear"}])
        for key,value in (("locked",True),("source","author:custom"),("value","作者新要求，保留具体招牌")):
            changed=deepcopy(scene)
            changed["fields"]["mood"][key]=value
            self.assertIsNone(covered_mood_projection(changed))
        changed=deepcopy(scene)
        changed["coherence"]={"fixed":{"aesthetics":changed["fields"]["aesthetics"]["value"]}}
        self.assertIsNone(covered_mood_projection(changed))

    def test_same_builtin_id_with_different_payload_not_grouped(self):
        rows=list_assets(load_asset_catalog(),query="怀旧")
        rows=[dict(row,catalog_kind="asset",next_command=["ds","assets","show",row["id"]]) for row in rows]
        self.assertEqual(len(rows),2)
        rows[0]["value"] += "不同的作者内容"
        self.assertEqual(len(group_effect_choices(rows,"怀旧")),2)
