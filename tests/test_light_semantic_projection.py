from copy import deepcopy
import unittest

from ds.intent_planner import plan_intent
from ds.semantic_facts import supports_fact
from tools.quality_semantic_facts import evaluate_plan
from tests.test_quality_semantic_facts import claim,sample,get


class LightSemanticProjection(unittest.TestCase):
    def test_key_and_fill_direction_become_separate_frame_facts(self):
        brief="女生在窗边，主光从右后方来，补光从左前方来"
        rows=plan_intent(brief,_include_choices=False)["semantic_facts"]["facts"]
        rows=[f for f in rows if f["axis"]=="light.direction"]
        self.assertEqual([f["canonical"] for f in rows],
                         [{"kind":"key","direction":"right_rear"},{"kind":"fill","direction":"left_front"}])
        for f in rows:
            self.assertEqual(brief[slice(*f["span"])],f["raw"])
            self.assertEqual((f["owner"],f["path"]),("frame","light"))
            self.assertTrue(supports_fact(f["owner"],f["axis"],f["canonical"],f["polarity"],f["modality"]))

    def test_actual_receivers_and_source_paths_not_invented(self):
        for raw,axis,canonical in (
                ("伦勃朗主光照亮右颊","light.source",{"kind":"key","pattern":"rembrandt","receiver":"right_cheek"}),
                ("面部暗侧保持负补光","light.source",{"kind":"negative_fill","receiver":"shadow_face"}),
                ("脸由灰墙反光轻轻提亮","light.source",{"kind":"reflected_fill","source":"灰墙","receiver":"face","strength":"weak"}),
                ("脸依靠环境反射光有细节","light.source",{"kind":"reflected_fill","receiver":"face"}),
                ("脸由门内暖光照亮","light.receiver",{"receiver":"face","source":"门内","color":"warm"}),
                ("小片树影落在衣服上","shadow",{"occluder":"树","receiver":"garment"})):
            with self.subTest(raw=raw):
                rows=plan_intent("女生在窗边，"+raw,_include_choices=False)["semantic_facts"]["facts"]
                self.assertEqual([r["canonical"] for r in rows if r["axis"]==axis],[canonical])

    def test_semantic_evaluator_requires_actual_source_and_receiver(self):
        brief="女生在窗边，脸由门内暖光照亮"
        plan=plan_intent(brief,_include_choices=False)
        fact=claim(brief,"脸由门内暖光照亮",owner="frame",axis="light.receiver")
        fact["canonical"]={"receiver":"face","source":"门内","color":"warm"}
        self.assertEqual(get(evaluate_plan(sample(brief,[fact]),plan),"semantic_fact")[0]["status"],"pass")
        wrong=deepcopy(plan)
        wrong["candidates"][0]["scene"]["fields"]["light"]["value"]="肩部由门内暖光照亮"
        self.assertEqual(get(evaluate_plan(sample(brief,[fact]),wrong),"semantic_fact")[0]["status"],"fail")

    def test_quoted_or_conditional_light_not_asserted(self):
        for raw in ("如果下雨主光从左后方来","海报写着‘脸由门内暖光照亮’","主光可能从右后方来"):
            p=plan_intent("女生在窗边，"+raw,_include_choices=False)
            self.assertFalse(any(f["axis"].startswith("light.") or f["axis"]=="shadow" for f in p["semantic_facts"]["facts"]))
