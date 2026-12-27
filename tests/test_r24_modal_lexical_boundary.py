"""Do not confuse comparative stative morphology with a conditional."""
import unittest

from ds.author_facts import clause_modality, scoped_matches
from ds.intent_planner import plan_intent,_clause_sources
from ds.create import create_portraits


def expression(text):
    p=plan_intent(text,_include_choices=False)
    fields=p["candidates"][0]["scene"]["fields"]
    return p,fields.get("subjects.a.expression",{}).get("value")


class ModalLexicalBoundary(unittest.TestCase):
    def test_labelled_comparative_descriptions_remain_authored(self):
        for value in ("若有所思，眉眼放松","若有所失，表情平静","若有所悟",
                      "若有若无的笑意","若隐若现的笑意","若有所思而眉眼放松","若有若无的笑意就在嘴角"):
            with self.subTest(value=value):
                brief=f"女生在海边；神情：{value}；半身；9:16。"
                p,actual=expression(brief)
                self.assertFalse(p["questions"],p["questions"])
                self.assertEqual(actual,value)
                self.assertIsNone(clause_modality("神情："+value))
                start=brief.index(value)
                end=start+len(value)
                rows=[r for r in p["fact_receipt"]["spans"] if r["span"][0]<end and start<r["span"][1]]
                self.assertTrue(rows)
                self.assertTrue(all(r["state"]=="structured" and "subjects.a.expression" in r["paths"] for r in rows))
                self.assertTrue(all(brief[slice(*r["span"])]==r["text"] for r in rows))

    def test_genuine_weak_conditional_requires_confirmation_not_assertion(self):
        for conditional in ("若下雨便撑伞","若她冷就戴手套","若有风，便收伞",
                            "若有所求，便微笑","如果她冷就戴手套","神情：若有所思便微笑",
                            "神情：若有所思，便微笑","若下雨，便撑伞"):
            with self.subTest(conditional=conditional):
                text=f"女生在海边；{conditional}。"
                p,actual=expression(text)
                self.assertTrue(p["questions"])
                self.assertFalse(actual)
                self.assertEqual(clause_modality(conditional),"conditional")
                self.assertTrue(all(h.state=="uncertain" for h in scoped_matches(text,r"撑伞|戴手套|收伞|微笑")))
                for s in _clause_sources(text):
                    self.assertEqual(text[s.offsets[0]:s.offsets[-1]+1],s.text)

    def test_unfinished_protasis_and_lexical_quote(self):
        self.assertEqual(clause_modality("若有风"),"conditional")
        self.assertEqual(clause_modality("若有所求"),"conditional")
        self.assertEqual(clause_modality("若下雨",continuation="，便撑伞"),"conditional")
        self.assertIsNone(clause_modality('海报写着“若下雨便撑伞”'))
        p,actual=expression('女生在海边；神情：若有所思；海报写着“若下雨便撑伞”。')
        self.assertFalse(p["questions"])
        self.assertEqual(actual,"若有所思")

    def test_exclusive_light_and_optional_directive_unchanged(self):
        self.assertIsNone(clause_modality("只要侧光"))
        self.assertEqual(clause_modality("只要侧光",continuation="，就微笑"),"conditional")
        self.assertEqual(clause_modality("可以抿嘴"),"optional")
        self.assertEqual(clause_modality("假如有风就收伞"),"conditional")

    def test_real_create_portrait_retains_expression(self):
        text="一位20岁女生；场景：海边白石露台的拱形窗框，透过窗框可见蔚蓝海面与粉红三角梅；服装：象牙白亚麻衬衫；视线：看向远处海面；神情：若有所思，眉眼放松；构图：框中框构图；景别：半身；机位：平视；光线：午后阳光从拱窗左侧斜照人物脸颊和肩线；画幅：9:16"
        result=create_portraits(text,count=1)
        self.assertEqual(result["delivery_status"],"ready")
        scene=result["options"][0]["scene"]
        self.assertEqual(scene["fields"]["subjects.a.expression"]["value"],"若有所思，眉眼放松")
        self.assertFalse(result.get("backend_called"))

    def test_lexical_opening_does_not_erase_later_condition(self):
        for value in ("神情：若有所思，只要听到声音就微笑",
                      "神情：若有若无的笑意只要听到声音就微笑",
                      "神情：若有若无的笑意她若听到声音就微笑"):
            with self.subTest(value=value):
                self.assertEqual(clause_modality(value),"conditional")
                p,actual=expression("女生在海边；"+value+"。")
                self.assertTrue(p["questions"])
                self.assertNotIn("微笑",actual or "")
