"""Converged director relations: bounded, source-prioritized and concrete."""
import unittest
from test_visual_director_flow import fixture, compile_style
from ds.visual_director import build_visual_director


def ready(spec):
    return [r for r in build_visual_director(spec)["relations"] if r["status"] == "ready"]


class ConvergenceDirectorTests(unittest.TestCase):
    def test_explicit_goal_beats_registration_order_in_real_delivery(self):
        spec = fixture(scene="窗边，画边虚化花朵", light="窗光，侧光",
                       **{"subjects.a.action": "阅读"})
        spec["goal"] = "窗边阅读，窗光"
        relations = ready(spec)
        self.assertEqual(len(relations), 4)
        self.assertIn("environment.window-reading", {r["id"] for r in relations})
        self.assertEqual(relations[0]["id"], "environment.window-reading")
        receipt = compile_style(spec)
        self.assertEqual(receipt["director_plan"], build_visual_director(spec))
        self.assertIn(relations[0]["cue"], receipt["prompt"])
        self.assertIn("阅读", receipt["prompt"])

    def test_typed_light_owns_only_bound_material_receivers(self):
        spec = fixture(light={"lights": [
            {"id":"key", "role":"key", "target":{"kind":"subject","id":"a"},
             "azimuth_deg":-45,"elevation_deg":30,"quality":"soft"},
            {"id":"bg", "role":"background", "target":{"kind":"background"},
             "azimuth_deg":90,"elevation_deg":0,"quality":"hard"}]})
        relation = next(r for r in ready(spec) if r["id"] == "portrait.light-material")
        self.assertIn("画面左", relation["cue"])
        self.assertIn("金属", relation["cue"])
        self.assertIn("丝绸", relation["cue"])
        self.assertNotIn("背景光", relation["cue"])
        receipt = compile_style(spec)
        self.assertIn(relation["cue"], receipt["prompt"])
        spec["fields"]["light"]["value"]["lights"].pop(0)
        self.assertNotIn("portrait.light-material", {r["id"] for r in ready(spec)})

    def test_redundant_hair_touch_instruction_has_one_owner(self):
        rows = ready(fixture())
        hair = next(r["cue"] for r in rows if r["id"] == "portrait.hair-rhythm")
        self.assertNotIn("触唇接触点", hair)
        spec = fixture(focus=None, **{"subjects.a.gaze_expression":None})
        hair = next(r["cue"] for r in ready(spec) if r["id"] == "portrait.hair-rhythm")
        self.assertIn("触唇接触点", hair)

    def test_candidate_registration_order_does_not_change_selection(self):
        from copy import deepcopy
        from unittest.mock import patch
        from ds.visual_director import _select_relations
        spec = fixture(scene="窗边，画边虚化花朵", light="窗光，侧光",
                       **{"subjects.a.action": "阅读"})
        spec["goal"] = "窗边阅读，窗光"
        regular = build_visual_director(spec)
        def reverse_candidates(result, scene):
            self.assertGreater(sum(r["status"]=="ready" for r in result["relations"]), 4)
            result["relations"].reverse()
            return _select_relations(result, scene)
        with patch("ds.visual_director._select_relations", reverse_candidates):
            self.assertEqual(build_visual_director(deepcopy(spec)), regular)

    def test_unified_local_relation_projection_keeps_author_values(self):
        spec = fixture()
        receipt = compile_style(spec, "unified")
        cue_by_id = {r["id"]: r["cue"] for r in ready(spec)}
        lines = receipt["prompt"].splitlines()
        for caption, identity in (("眼神表现：", "portrait.focus-gesture"),
                                  ("光线：", "portrait.light-material"),
                                  ("场景：", "color.edge-depth"),
                                  ("构图：", "portrait.hair-rhythm")):
            line = next(r for r in lines if r.startswith(caption))
            self.assertIn(cue_by_id[identity], line)
            self.assertEqual(receipt["prompt"].count(cue_by_id[identity]), 1)
        self.assertIn("光线：伦勃朗光从画面一侧照亮面部", receipt["prompt"])
        self.assertNotIn("画面关系：", receipt["prompt"])

    def test_plain_implicit_creation_does_not_invent_generic_texture(self):
        from test_visual_director_context import first
        row = first("女生在花园，半身近景，竖幅4:5")
        self.assertNotIn("保留真实材质和自然明暗过渡，避免过度锐化", row["prompt"])
        self.assertIn("20岁", row["prompt"])
        self.assertIn("披肩散发", row["prompt"])
        self.assertIn("不主动新增局部标记", row["prompt"])

    def test_strong_author_color_does_not_inherit_muting_defaults(self):
        from test_visual_director_context import first
        row = first("女生，场景：花园，后期：浓烈红雾，画边虚化鲜红花朵，半身近景")
        prompt = row["prompt"]
        self.assertIn("浓烈红雾", prompt)
        self.assertIn("鲜红花朵", prompt)
        self.assertNotIn("主色低到中饱和", prompt)
        self.assertNotIn("后期克制", prompt)
        self.assertNotIn("特效不抢主体", prompt)

    def test_exact_figure_requirement_emitted_once_with_author_text_intact(self):
        from test_visual_director_context import first
        goal = "一名25岁女性，场景：海边的旋梯上，内外雕花栏杆，4:5，全身，明显斜俯拍，人物全身占画高55%"
        row = first(goal)
        self.assertEqual(row["scene"]["goal"], goal)
        self.assertEqual(row["prompt"].count("人物全身占画高55%"), 1)
        self.assertIn("必须遵守的精确约束：人物全身占画高55%", row["prompt"])
        self.assertIn("海边的旋梯上", row["prompt"])

    def test_geometry_cleanup_never_erases_quoted_or_dependent_author_text(self):
        from ds.prompt_goal import _exact_figure_goal_projection
        claim = "人物全身占画高55%"
        rendered = "必须遵守的精确约束：" + claim
        for goal in ('招牌写着“'+claim+'”', claim+"，以此突出主体", claim+"？", claim+"，"+claim):
            self.assertEqual(_exact_figure_goal_projection(goal,[claim],rendered),(goal,[]))

    def test_rank_does_not_count_automatic_or_unsourced_records_as_explicit_author_weight(self):
        from ds.visual_director import _select_relations
        spec = {"goal":"", "fields": {
            "a":{"value":"甲", "source":"shot:waist-left:auto"},
            "b":{"value":"乙"},
            "c":{"value":"丙","locked":True},
            "d":{"value":"丁","source":"intent:literal"},
            "e":{"value":"戊"},
        }}
        def relation(name, paths):
            return {"id":"environment."+name,"kind":"environment","status":"ready",
                    "cue":name,"observation":name,
                    "evidence":[{"path":"fields."+p+".value","value":spec["fields"][p]["value"]} for p in paths]}
        rows=[relation("a-auto",["a","b","e"]), relation("z-locked",["c","e"]),
              relation("y-author",["d","e"])]
        plan=_select_relations({"primary":None,"relations":rows},spec)
        self.assertEqual([row["id"] for row in plan["relations"]],
                         ["environment.z-locked","environment.y-author","environment.a-auto"])
