"""039: explicit color regions, receiver tints and bound visual roles."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.create import create_portraits
from ds.portrait_cues import light_relation_atom
from test_cli import run_cli

BRIEF="女生在咖啡馆，前景有桌面，背景冷蓝色，面部暖色光，桌面红色为强调色"
ACCENT="桌面红色为强调色"


class ColorRoleTests(unittest.TestCase):
    def test_actual_cli_bound_palette_and_light_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=Path(tmp)/"create.json"
            scene=Path(tmp)/"scene.json"
            def call(*args):
                p=run_cli(*map(str,args),"--json")
                self.assertEqual(p.returncode,0,p.stdout+p.stderr)
                return json.loads(p.stdout)
            call("create", BRIEF,"--count",1,"--out",report)
            result=json.loads(report.read_text())
            self.assertEqual(result["delivery_status"],"ready",result["questions"])
            fields=result["options"][0]["scene"]["fields"]
            self.assertIn("前景有桌面",fields["depth"]["value"])
            self.assertNotIn(ACCENT,fields["scene"]["value"])
            self.assertEqual(fields["light"]["value"],"面部暖色光")
            self.assertEqual(fields["palette"]["value"]["description"],"背景冷蓝色")
            self.assertEqual(fields["palette"]["value"]["controls"]["colors"],[
                {"kind":"object","region":"桌面","color":"红色","description":"作为强调色"}])
            expected={"背景冷蓝色":"palette","面部暖色光":"light",ACCENT:"palette"}
            for phrase,path in expected.items():
                row=next(r for r in result["fact_receipt"]["spans"] if r["text"]==phrase)
                self.assertEqual(row["paths"],[path])
                self.assertEqual(BRIEF[slice(*row["span"])],phrase)
                self.assertEqual(row["state"],"structured")
            self.assertEqual(light_relation_atom("面部暖色光"),("light.receiver",{"receiver":"face","color":"warm"}))
            from ds.intent_planner import plan_intent
            facts=plan_intent(BRIEF,_include_choices=False)["semantic_facts"]["facts"]
            self.assertTrue(any(r["axis"]=="light.receiver" and r["canonical"]=={"receiver":"face","color":"warm"}
                                and r["raw"]=="面部暖色光" for r in facts))
            call("choose",report,"--number",1,"--out",scene)
            receipt=call("compile",scene,"--delivery","--require-coordination","--handoff")
            self.assertEqual(receipt["prompt"].count("背景冷蓝色"),1)
            self.assertEqual(receipt["prompt"].count("强调色"),1)
            self.assertIn("面部暖色光",receipt["prompt"])
            self.assertRegex(receipt["prompt"],r"桌面[^\n]*红色[^\n]*强调色")
            self.assertNotIn("source_light",receipt["prompt"])
            self.assertNotIn("controls",receipt["prompt"])
            stored=json.loads(scene.read_text())
            self.assertFalse(stored.get("production",{}).get("blocking",{}).get("objects"))
            projection=result["options"][0]["fact_projection"]
            self.assertTrue(any(r["text"]==ACCENT and r["state"]=="represented_by_projection"
                                and r["paths"]==["palette"] for r in projection["spans"]))
            handoff=Path(tmp)/"handoff.json"
            handoff.write_text(json.dumps(receipt,ensure_ascii=False))
            replay=call("frame-review",scene,"--handoff",handoff)
            self.assertTrue(replay["handoff_admission"]["prompt_replayed"])

    def test_missing_excluded_or_represented_carrier_does_not_become_scene_or_palette(self):
        for prefix in ("女生在咖啡馆","女生在咖啡馆，不要桌面",
                       "女生在咖啡馆，海报里画有桌面","女生在咖啡馆，前景有桌面，桌面不入画","女生在咖啡馆，前景有蓝色桌面"):
            with self.subTest(prefix=prefix):
                result=create_portraits(prefix+"，"+ACCENT,count=1)
                self.assertNotEqual(result["delivery_status"],"ready")
                fields=result["options"][0]["scene"]["fields"]
                self.assertNotIn(ACCENT,str(fields.get("scene",{})))
                self.assertNotIn("作为强调色",str(fields.get("palette",{})))
                self.assertTrue(any("桌面" in q["message"] for q in result["questions"]))
        result=create_portraits("女生在咖啡馆，配色："+ACCENT,count=1)
        self.assertNotEqual(result["delivery_status"],"ready")
        self.assertNotIn(ACCENT,str(result["options"][0]["scene"]["fields"].get("palette",{})))

    def test_order_and_labeled_scene_boundary(self):
        for brief in ("女生在咖啡馆，"+ACCENT+"，前景有桌面，面部暖色光，背景冷蓝色",
                      "女生，场景：木桌旁，背景冷蓝色，面部暖色光，"+ACCENT,
                      "女生在咖啡馆，前景有红色桌面，"+ACCENT,
                      "女生，场景：木桌旁，配色：背景冷蓝色，"+ACCENT+"，光线：面部暖色光"):
            with self.subTest(brief=brief):
                result=create_portraits(brief,count=1)
                self.assertEqual(result["delivery_status"],"ready",result["questions"])
                fields=result["options"][0]["scene"]["fields"]
                self.assertNotIn(ACCENT,str(fields["scene"]["value"]))
                self.assertNotIn("面部暖色光",str(fields["scene"]["value"]))
                self.assertEqual(fields["palette"]["value"]["controls"]["colors"][0]["region"],"桌面")

    def test_ambiguous_actor_light_and_conflicting_regional_colors_are_not_ready(self):
        for brief in ("女生在咖啡馆，背对镜头，面部暖色光",
                      "两个女生在咖啡馆，面部暖色光","两个女生在咖啡馆，光线：面部暖色光",
                      "女生在咖啡馆，面部暖色光，面部冷色光",
                      "女生在咖啡馆，前景有桌面，桌面红色为强调色，桌面蓝色为主色",
                      "女生在咖啡馆，背景冷蓝色，背景暖红色"):
            with self.subTest(brief=brief):
                from ds.intent_planner import plan_intent
                plan=plan_intent(brief,_include_choices=False)
                self.assertTrue(plan["conflicts"] or plan["questions"])
                if brief.startswith("两个"):
                    self.assertFalse(any(r["axis"]=="light.receiver" for r in plan["semantic_facts"]["facts"]))
                    self.assertTrue(any("唯一真人" in q.get("message","") or "唯一真人" in str(q)
                                        for q in plan["questions"]))

    def test_parser_owned_color_cannot_survive_removal_of_declared_carrier(self):
        from ds.validation.scene_validation import validate_scene
        spec=create_portraits(BRIEF,count=1)["options"][0]["scene"]
        self.assertTrue(validate_scene(spec)["ok"])
        for changes in (
                {"scene":"在空墙前","depth":"仅背景纯色"},
                {"negative":"不要桌面"},
                {"framing":{"description":"全身","excluded":["桌面"]}}):
            changed=deepcopy(spec)
            for path,value in changes.items():
                changed["fields"][path]={"status":"specified","value":value,"source":"author"}
            verdict=validate_scene(changed)
            self.assertFalse(verdict["ok"])
            self.assertIn("GLOBAL_LOOK_PALETTE_CARRIER_UNBOUND",{i["code"] for i in verdict["issues"]})

    def test_equivalent_hues_roles_and_word_orders_share_one_projection(self):
        brief=("女生在咖啡馆，前景有桌面，桌面红为强调色，红色桌面为点色，"
               "强调色为红色桌面，背景冷蓝，背景冷蓝色，背景冷蓝色为主色")
        result=create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"],"ready",result["questions"])
        option=result["options"][0]
        fields=option["scene"]["fields"]
        palette=fields["palette"]["value"]
        self.assertEqual(palette["description"],"背景冷蓝色为主色")
        self.assertEqual(palette["controls"]["colors"],[
            {"kind":"object","region":"桌面","color":"红色","description":"作为强调色"}])
        self.assertEqual(option["prompt"].count("强调色"),1)
        self.assertEqual(option["prompt"].count("背景冷蓝"),1)
        self.assertNotIn("强调色为红色桌面",fields["scene"]["value"])
        for row in option["fact_projection"]["spans"]:
            if row["paths"]==["palette"]:
                self.assertIn(row["state"],("literal_present","represented_by_projection"))
        for phrase in ("红色桌面为点色","强调色为红色桌面"):
            missing=create_portraits("女生在咖啡馆，"+phrase,count=1)
            self.assertNotEqual(missing["delivery_status"],"ready")
            self.assertNotIn(phrase,missing["options"][0]["scene"]["fields"]["scene"]["value"])

    def test_unqualified_background_color_is_not_invented_pigment(self):
        result=create_portraits("女生在咖啡馆，背景冷蓝色",count=1)
        self.assertEqual(result["delivery_status"],"ready")
        fields=result["options"][0]["scene"]["fields"]
        self.assertEqual(fields["palette"]["value"],"背景冷蓝色")
        self.assertNotIn("material",fields)
