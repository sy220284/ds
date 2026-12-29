"""Two distinct side-owned live people are not one default portrait actor."""
import unittest
from ds.intent_planner import plan_intent


class SideActorRoster(unittest.TestCase):
    def test_same_gender_side_actors_keep_separate_identity_and_wardrobe_sources(self):
        text="在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙。"
        plan=plan_intent(text,_include_choices=False)
        self.assertEqual(plan["constraints"]["subject_count"],2)
        rows=plan["semantic_facts"]["unprojected_facts"]
        genders=[r for r in rows if r["axis"]=="identity.gender"]
        colors=[r for r in rows if r["axis"]=="wardrobe.color"]
        self.assertEqual([r["canonical"] for r in genders],["female","female"])
        self.assertEqual(len({r["owner"] for r in genders}),2)
        self.assertEqual({r["owner"]:r["canonical"] for r in colors},
                         {genders[0]["owner"]:"red",genders[1]["owner"]:"blue"})
        for r in genders+colors:
            self.assertIsNone(r["path"])
            self.assertEqual(r["binding"],"unbound_source_entity")
            self.assertEqual(text[slice(*r["span"])],r["raw"])
            self.assertEqual(text[slice(*r["entity"]["span"])],r["entity"]["raw"])
        self.assertFalse(any(c["can_apply"] for c in plan["candidates"]))

    def test_no_roster_from_ambiguous_depiction_or_same_side(self):
        for text in ("照片里，左边一位女生穿红裙，右边一位女生穿蓝裙。",
                     "在美术馆，左边一位女生穿红裙，左边一位女生穿蓝裙。",
                     "在美术馆，左边一位女生穿红裙，右边一位女生可能穿蓝裙。"):
            with self.subTest(text=text):
                rows=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
                self.assertFalse(any(r["axis"]=="wardrobe.color" and r["binding"]=="unbound_source_entity" for r in rows))

    def test_explicit_mapping_reverses_subject_ids_without_swapping_clothes(self):
        text="在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙。"
        source=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
        ids=[r["owner"] for r in source if r["axis"]=="identity.gender"]
        plan=plan_intent({"text":text,"subjects":["a","b"],
                          "subject_bindings":{ids[0]:"b",ids[1]:"a"}},_include_choices=False)
        self.assertFalse(plan["conflicts"])
        colors={r["owner"]:r["canonical"] for r in plan["semantic_facts"]["facts"] if r["axis"]=="wardrobe.color"}
        self.assertEqual(colors,{"b":"red","a":"blue"})
        # Source side is not a measured frame. Preserve the pending layout.
        self.assertTrue(any(q["path"]=="layout" and q["blocking"] for q in plan["questions"]))
        self.assertFalse(any(c["can_apply"] for c in plan["candidates"]))

    def test_explicit_same_gender_mutual_gaze_has_two_entity_targets(self):
        text="在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙，她们都看向彼此。"
        source=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
        ids=[r["owner"] for r in source if r["axis"]=="identity.gender"]
        self.assertEqual(len(ids),2)
        gaze=[r for r in source if r["axis"]=="gaze.target"]
        self.assertEqual({r["owner"]:r["canonical"] for r in gaze},{ids[0]:ids[1],ids[1]:ids[0]})
        for row in gaze:
            self.assertEqual(text[slice(*row["span"])],row["raw"])
            self.assertEqual(row["relation"]["object_raw"],"彼此")
        plan=plan_intent({"text":text,"subjects":["a","b"],
                          "subject_bindings":{ids[0]:"b",ids[1]:"a"}},_include_choices=False)
        gaze=[r for r in plan["semantic_facts"]["facts"] if r["axis"]=="gaze.target"]
        self.assertEqual({r["owner"]:r["canonical"] for r in gaze},{"b":"subject:a","a":"subject:b"})
        self.assertTrue(any(q["path"]=="layout" for q in plan["questions"]))

    def test_reciprocal_gaze_requires_affirmed_pair_scope_and_matching_pronoun(self):
        for text in ("在美术馆，左边一位女生穿红裙，右边一位男生穿蓝衣，她们都看向彼此。",
                     "在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙，她们都看向彼此吗？",
                     "在美术馆，左边一位女生穿红裙，右边一位女生穿蓝裙。她们都看向彼此。"):
            with self.subTest(text=text):
                rows=plan_intent(text,_include_choices=False)["semantic_facts"]["unprojected_facts"]
                self.assertFalse(any(r["axis"]=="gaze.target" and r["binding"]=="unbound_source_entity" for r in rows))
