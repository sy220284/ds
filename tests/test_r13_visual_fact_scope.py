"""R13 exact author conflicts and visual witness scope at final delivery."""
import json
import unittest
from test_cli import run_cli
from test_visual_director import scene
from ds.visual_director import build_visual_director
from ds.create import create_portraits
from ds.compiler import compile_scene


def f(value):
    return {"status":"specified","value":value,"source":"intent:literal"}


class R13VisualFacts(unittest.TestCase):
    cases = (
        ("subjects.a.hand_gesture","右手食指轻触下唇","不要指尖触碰嘴唇","触唇"),
        ("subjects.a.ornament","精致雕花金属发饰","不佩戴任何头饰","金属饰品"),
        ("subjects.a.hair","发丝随风扬起","不要风吹动头发","原有发丝动势"),
        ("scene","画边虚化花朵","不要鲜花入画","画边繁花"),
    )

    def test_direct_fields_and_explicit_exclusion_require_decision(self):
        for path,value,negative,cue in self.cases:
            with self.subTest(path=path):
                s=create_portraits("女生在海边，半身")["options"][0]["scene"]
                s["fields"][path]=f(value)
                s["fields"]["negative"]=f(negative)
                r=run_cli("compile","-","--delivery","--json",data=json.dumps(s,ensure_ascii=False))
                self.assertEqual(r.returncode,2,r.stdout)
                self.assertIn("GOAL_LITERAL_CONFLICT",r.stdout)
                self.assertEqual(s["fields"][path]["value"],value)

    def test_planning_exact_contradictions_and_owner_scope(self):
        from ds.intent_planner import plan_intent
        from ds.author_facts import visual_fact_conflicts
        labels=("手势","饰品","头发","场景")
        for (path,value,negative,_),label in zip(self.cases,labels):
            with self.subTest(path=path):
                report=plan_intent({"text":f"女生在海边，{label}：{value}，排除项：{negative}"},_include_choices=False)
                self.assertTrue(any(row["path"]==path for row in report["conflicts"]))
        fields={"subjects.a.appearance":f("女生"),"subjects.b.appearance":f("女生"),
                "subjects.a.ornament":f("金属发饰"),"negative":f("b：不要发饰")}
        prefixes=["subjects.a.","subjects.b."]
        self.assertFalse(visual_fact_conflicts(fields,"两位人物",prefixes))
        fields["negative"]=f("a：不要发饰")
        self.assertEqual(visual_fact_conflicts(fields,"两位人物",prefixes)[0]["path"],"subjects.a.ornament")

    def test_distinct_hand_and_subject_flower_exclusion(self):
        from ds.author_facts import visual_fact_conflicts
        fields={"subjects.a.appearance":f("女生"),"subjects.a.hand_gesture":f("右手食指轻触下唇"),
                "scene":f("背景有花朵"),"negative":f("不要左手触碰嘴唇；女生不佩戴花朵")}
        self.assertFalse(visual_fact_conflicts(fields,"女生",["subjects.a."]))
        fields["negative"]=f("不要花朵入画")
        self.assertEqual(visual_fact_conflicts(fields,"女生",["subjects.a."])[0]["path"],"scene")

    def test_director_withholds_contradictory_cues(self):
        for path,value,negative,cue in self.cases:
            with self.subTest(path=path):
                s=scene(**{path:value,"negative":negative})
                plan=build_visual_director(s)
                self.assertNotIn(cue," ".join(r["cue"] or "" for r in plan["relations"]))

    def test_nonpersonal_and_hypothetical_do_not_establish_fact(self):
        for path,value,negative,cue in self.cases:
            for prefix in ("照片中的人物","背景中的另一位女生","如果需要就"):
                with self.subTest(path=path,prefix=prefix):
                    s=create_portraits("女生在海边，半身")["options"][0]["scene"]
                    s["fields"][path]=f(prefix+value)
                    s["fields"]["negative"]=f(negative)
                    r=compile_scene(s,delivery=True)
                    self.assertFalse(any(i.get("code")=="GOAL_LITERAL_CONFLICT" for i in r.get("issues",[])),r)

    def test_unrelated_scoped_negative_preserves_positive(self):
        for negative in ("背景人物不要发饰","照片上的人物不要发饰","如果需要就不要发饰","不要“发饰”字样"):
            with self.subTest(negative=negative):
                s=scene(negative=negative)
                self.assertIn("金属饰品"," ".join(r["cue"] or "" for r in build_visual_director(s)["relations"]))


class R13SceneGrounding(unittest.TestCase):
    def test_named_site_contexts_have_distinct_near_wide_spatial_effects(self):
        cases=(("图书馆","书架"),("咖啡馆","桌面"),("清晨花房","植被"),
               ("湖边","湖面"),("草原","草地"),("沙漠","地形"))
        for place,carrier in cases:
            for crop in ("半身","远景"):
                with self.subTest(place=place,crop=crop):
                    row=create_portraits(f"女生，场景：{place}，{crop}")["options"][0]
                    fields=row["scene"]["fields"]
                    self.assertIn(carrier,fields.get("depth",{}).get("value",""))
                    self.assertIn(carrier,fields["light"]["value"])
                    self.assertEqual(row["policy"]["scene_effects"]["actual_image"],"not_inspected")

    def test_raw_exclusion_retires_existing_flower_garden_recipe(self):
        s=create_portraits("女生，场景：花园，半身")["options"][0]["scene"]
        self.assertIn("花朵",s["fields"]["depth"]["value"])
        s["fields"]["negative"]=f("不要鲜花入画")
        r=run_cli("compile","-","--delivery","--json",data=json.dumps(s,ensure_ascii=False))
        self.assertEqual(r.returncode,2,r.stdout)
        self.assertIn("SHOT_AUTO_EFFECT_FACT_CONFLICT",r.stdout)
        # A newly authored exclusion can still use the actual garden's
        # vegetation, without reintroducing any affirmative flower cue.
        fresh=create_portraits("女生，场景：花园，半身，不要鲜花入画")["options"][0]["scene"]
        self.assertIn("植被",fresh["fields"]["depth"]["value"])
        self.assertNotIn("花朵",fresh["fields"]["depth"]["value"])

    def test_rain_and_night_are_not_proof_of_reflections_or_lamps(self):
        rain=create_portraits("女生，场景：雨后街角，远景")["options"][0]["scene"]["fields"]
        self.assertIn("若",rain["depth"]["value"])
        self.assertIn("若",rain["light"]["value"])
        night=create_portraits("女生，场景：山城江边观景台夜景，远景")["options"][0]["scene"]["fields"]
        self.assertIn("若",night["depth"]["value"])
        self.assertIn("若",night["light"]["value"])
