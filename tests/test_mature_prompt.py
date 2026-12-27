"""Explicit mature-prompt route, source coverage and shared admission."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.intent_planner import plan_intent, apply_plan, PlanError

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ("人物面部特征为强制约束，小写实·•.\n"
             "3d摄影，电影感肖像，一位清发疏离的古风少女以近距离人物特写呈现，气质忧郁、慵懒、优雅，肌肤白皙如玉，五官精致清晰，双眼锐利有神，面部精准对焦，真实皮肤肌理自然可见；"
             "她姿态慵懒，正面镜头，手指轻轻放在下嘴唇上，浓密凌乱飘逸的长发自然垂落，发丝肌理真实、根根分明；"
             "头戴华丽精致发饰，金属雕花细节精巧，宝石与流苏点缀，身着层叠垂坠的华丽古风服饰，衣料褶皱繁复清晰，刺绣、裙摆层次、金属饰品高光锐利，繁花元素作为虚化点缀出现在画面边缘；"
             "伦勃朗光从画面一侧强烈照亮面部与肩颈，形成高反差明暗对比，非对称夸张视角，强透视构图，浅景深背景虚化突出人物主体；"
             "古旧冷调雾感胶片滤镜，lomo 效果，UE渲染，HDR效果，轻度局部漏光，浅色调与深色调交织，低饱和暗调，红朦雾感，局部通透高光，轻微胶片颗粒，深色压暗，亮色提亮，层次丰富写意，典雅高级情绪氛围，现场感，纯欲氛围，光影美学，精致光影，主体超清晰，局部锐化，高细节，专业人像摄影质感，\n")
SIMPLE = "一位女生，暗色摄影背景，头肩近景，非对称构图，双眼锐利有神，直视镜头，手指轻触下唇，凌乱飘逸长发，伦勃朗光，高反差明暗对比，电影感肖像"


def scene_of(p):
    return p["candidates"][0]["scene"]


def field(p, name):
    return scene_of(p)["fields"].get(name, {}).get("value")


class MaturePromptTests(unittest.TestCase):
    def test_original_exact_source_and_coverage(self):
        p = plan_intent({"text": ORIGINAL, "mode": "mature"}, _include_choices=False)
        self.assertEqual(scene_of(p)["goal"], ORIGINAL)
        self.assertEqual(p["request"]["mode"], "mature")
        self.assertIn("繁花", field(p, "scene"))
        self.assertIn("近景", field(p, "framing"))
        self.assertNotEqual(field(p, "framing"), "面部特写")
        self.assertEqual(field(p, "aspect_ratio"), "9:16")
        for path, literal in {
            "subjects.a.gaze_expression": "双眼锐利有神",
            "subjects.a.hand_gesture": "手指轻轻放在下嘴唇上",
            "subjects.a.hair": "浓密凌乱飘逸的长发自然垂落",
            "subjects.a.clothing": "层叠垂坠的华丽古风服饰",
            "composition": "非对称夸张视角",
            "light": "伦勃朗光",
            "focus": "面部精准对焦",
            "style": "电影感肖像",
        }.items():
            self.assertIn(literal, field(p, path), path)
        self.assertNotIn("refs", scene_of(p))
        rows = p["mature_coverage"]["spans"]
        for row in rows:
            a, b = row["span"]
            self.assertEqual(ORIGINAL[a:b], row["text"])
            self.assertTrue(row["next_action"])
        self.assertGreater(sum(row["state"] in {"structured", "matched_method", "matched_asset"} for row in rows), 20)
        self.assertTrue(any("伦勃朗" in r["text"] and r["catalog_id"] == "atl-05-c808a8a8d8cf" for r in rows if r["state"] == "matched_method"))
        self.assertTrue(any("面部特征为强制约束" in q.get("text", "") for q in p["questions"]))
        self.assertFalse(p["fact_receipt"]["discarded"])

    def test_replay_and_strict_preserve_intensity(self):
        p = plan_intent({"text": SIMPLE, "mode": "mature"})
        scene = apply_plan(p, "literal")
        self.assertEqual(scene, scene_of(p))
        self.assertEqual(field(p, "aspect_ratio"), "9:16")
        from ds.compiler import compile_scene
        compiled = compile_scene(scene, delivery=True)
        self.assertTrue(compiled["ok"], compiled)
        prompt = compiled["prompt"]
        for phrase in ("非对称构图", "锐利有神", "直视镜头", "手指轻触下唇", "凌乱飘逸长发", "伦勃朗光", "高反差明暗对比"):
            self.assertIn(phrase, prompt)
        self.assertNotIn("微垂眼睑", prompt)
        p["request"]["mode"] = "ordinary"
        with self.assertRaises(PlanError):
            apply_plan(p, "literal")

    def test_negation_unknown_roster_and_unproven_ref(self):
        p = plan_intent({"text": SIMPLE + "，不看镜头，不要手指触碰嘴唇", "mode": "mature"}, _include_choices=False)
        self.assertTrue(p["conflicts"])
        p = plan_intent({"text": "两位古风少女，暗色摄影背景，双眼锐利有神，电影感摄影", "mode": "mature"}, _include_choices=False)
        self.assertFalse(any(c.get("can_apply") for c in p["candidates"]))
        self.assertTrue(any("主体" in q["message"] or "人物" in q["message"] for q in p["questions"]))
        p = plan_intent({"text": "一位女生，暗色摄影背景，参考图面部特征为强制约束，电影感摄影，头肩近景，非对称构图", "mode": "mature"}, _include_choices=False)
        self.assertNotIn("refs", scene_of(p))
        self.assertFalse(p["candidates"][0]["ready"])
        self.assertFalse(p["candidates"][0]["can_apply"])
        self.assertTrue(any("参考" in q.get("text", "") for q in p["questions"]))

    def test_ordinary_entry_does_not_adopt_mature_mode(self):
        p = plan_intent({"text": SIMPLE}, _include_choices=False)
        self.assertNotIn("mature_coverage", p)
        self.assertNotIn("mode", p["request"])

    def test_composable_synonym_and_order_variants(self):
        prompt = ("一位女生，金属雕花、宝石和流苏发饰，侧上方伦勃朗光，强明暗对比，"
                  "暗色摄影背景，浓密散乱长发、发丝随风扬起，眼神凌厉直视镜头，"
                  "指尖轻触下唇，非对称构图，头肩近景，电影感肖像，横幅3:2")
        p = plan_intent({"text":prompt,"mode":"mature"},_include_choices=False)
        self.assertEqual(field(p,"aspect_ratio"),"3:2")
        self.assertEqual(field(p,"subjects.a.gaze_expression"),"眼神凌厉")
        self.assertEqual(field(p,"subjects.a.gaze"),"直视镜头")
        self.assertIn("发丝随风扬起",field(p,"subjects.a.hair"))
        self.assertIn("宝石和流苏发饰",field(p,"subjects.a.ornament"))
        self.assertIn("强明暗对比",field(p,"light"))
        self.assertIn("接触处清楚可见",field(p,"occlusion"))
        self.assertNotIn("左手",field(p,"subjects.a.hand_gesture"))
        self.assertEqual(field(p,"framing"),"头肩近景")
        self.assertFalse(p["conflicts"])
        explicit=plan_intent({"text":prompt,"mode":"mature","fields":{"occlusion":{"status":"specified","value":"保持触唇指尖可见，发丝不遮挡眼睛"}}},_include_choices=False)
        self.assertFalse(explicit["conflicts"])
        self.assertEqual(field(explicit,"occlusion"),"保持触唇指尖可见，发丝不遮挡眼睛")
        self.assertEqual(scene_of(p)["fields"]["composition"]["source"],"intent:literal + mature")

    def test_mature_literal_and_framing_ambiguity_preserved(self):
        p=plan_intent({"text":"一位女生，背景，近景，非对称构图，电影感肖像","mode":"mature"},_include_choices=False)
        self.assertIsNone(field(p,"scene"))
        self.assertFalse(p["candidates"][0]["ready"])
        p=plan_intent({"text":"照片中一位古风少女，电影感摄影","mode":"mature"},_include_choices=False)
        self.assertEqual(p["constraints"]["subject_count"],0)
        p=plan_intent({"text":"一位女生，暗色摄影背景，近距离人物特写，非对称构图，电影感肖像，'双眼锐利有神'","mode":"mature"},_include_choices=False)
        self.assertIsNone(field(p,"subjects.a.gaze_expression"))
        self.assertIn("近距离人物特写",field(p,"framing"))

    def test_mature_locked_scene_and_polarity_cannot_be_overridden(self):
        base=scene_of(plan_intent({"text":SIMPLE,"mode":"mature"},_include_choices=False))
        base["fields"]["composition"]["locked"]=True
        p=plan_intent({"text":"居中构图","mode":"mature"},scene=base,_include_choices=False)
        self.assertTrue(p["conflicts"])
        self.assertTrue(any(r["state"]=="conflict" for r in p["mature_coverage"]["spans"]))
        self.assertEqual(base["fields"]["composition"]["value"],"非对称构图")
        p=plan_intent({"text":SIMPLE+"，不看镜头","mode":"mature"},_include_choices=False)
        self.assertTrue(any(r["path"].endswith(".gaze") for r in p["conflicts"]))
        p=plan_intent({"text":SIMPLE+"，手部不入画","mode":"mature"},_include_choices=False)
        self.assertTrue(any(r["path"].endswith(".hand_gesture") for r in p["conflicts"]))

    def test_precise_background_vs_focus_and_source_conflicts(self):
        stem="一位女生，头肩近景，非对称构图，电影感肖像，"
        for background in ("背景","虚化背景","背景虚化","模糊背景","柔和背景","摄影背景"):
            with self.subTest(background=background):
                p=plan_intent({"text":stem+background,"mode":"mature"},_include_choices=False)
                self.assertIsNone(field(p,"scene"))
                self.assertFalse(p["candidates"][0]["ready"])
        for background in ("暗色摄影背景","花卉背景","纯色背景","暗色虚化背景"):
            p=plan_intent({"text":stem+background,"mode":"mature"},_include_choices=False)
            self.assertEqual(field(p,"scene"),background)
        base = "一位女生，暗色摄影背景，非对称构图，电影感肖像，"
        for tail,path in (
            ("头肩近景，头戴华丽精致发饰，不要发饰","subjects.a.ornament"),
            ("头肩近景，3D渲染，不要3D渲染","style"),
            ("面部特写，裙摆完整入画","framing"),
            ("头肩近景，左手食指轻触下唇，左手不入画","subjects.a.hand_gesture"),
        ):
            with self.subTest(tail=tail):
                p=plan_intent({"text":base+tail,"mode":"mature"},_include_choices=False)
                self.assertTrue(any(r["path"]==path for r in p["conflicts"]),p["conflicts"])
                self.assertFalse(any(c.get("can_apply") for c in p["candidates"]))
        for tail in (
            "头肩近景，头戴华丽精致发饰，不要耳饰",
            "头肩近景，3D渲染，不要油画",
            "头肩近景，头戴华丽精致发饰，‘不要发饰’",
            "全身，裙摆完整入画",
            "面部特写，裙摆层次",
            "头肩近景，左手食指轻触下唇，右手不入画",
            "头肩近景，指尖轻触下唇，左手不入画",
        ):
            p=plan_intent({"text":base+tail,"mode":"mature"},_include_choices=False)
            self.assertFalse(p["conflicts"],(tail,p["conflicts"]))

    def test_explicit_negative_field_and_edited_strict_scene(self):
        text = "一位女生，暗色摄影背景，头肩近景，非对称构图，3D渲染，头戴华丽精致发饰"
        p = plan_intent({"text":text,"mode":"mature","fields":{"negative":{"status":"specified","value":"不要发饰"}}},_include_choices=False)
        self.assertTrue(any(r["path"]=="subjects.a.ornament" for r in p["conflicts"]))
        scene=scene_of(plan_intent({"text":text,"mode":"mature"},_include_choices=False))
        from ds.compiler import compile_scene
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])
        scene["fields"]["negative"]={"status":"specified","value":"不要3D渲染"}
        result=compile_scene(scene,delivery=True)
        self.assertFalse(result["ok"])
        self.assertTrue(any(row["code"]=="INTENT_HARD_CONFLICT" for row in result["issues"]))

    def test_mature_author_affirmation_and_head_shoulder_aliases(self):
        base="一位女生，暗色摄影背景，非对称构图，电影感肖像，"
        for lead,ban in (
            ("头戴华丽发饰","不要任何发饰"),
            ("明确要求佩戴精致的古风头饰","禁止出现所有头饰"),
            ("古风发饰","要求不出现任何发饰"),
        ):
            p=plan_intent({"text":base+"近距离头肩特写，"+lead+"，"+ban,"mode":"mature"},_include_choices=False)
            self.assertTrue(any(r["path"]=="subjects.a.ornament" for r in p["conflicts"]),p["conflicts"])
        for phrase in ("要求裙摆完整入画","明确要求裙摆全部可见","必须完整呈现裙摆"):
            p=plan_intent({"text":base+"面部特写，"+phrase,"mode":"mature"},_include_choices=False)
            self.assertTrue(any(r["path"]=="framing" for r in p["conflicts"]),p["conflicts"])
        for phrase in ("近距离头肩特写","头肩特写","要求头肩近景"):
            p=plan_intent({"text":base+phrase+"，头戴华丽古风发饰，不要任何耳饰，古风装束","mode":"mature"},_include_choices=False)
            self.assertFalse(p["conflicts"],p["conflicts"])
            self.assertTrue(field(p,"framing").startswith("头肩近景"))
            self.assertIn(phrase,field(p,"framing"))
            self.assertIn("古风发饰",field(p,"subjects.a.ornament"))
            self.assertIn("古风装束",field(p,"subjects.a.clothing"))
        for tail in ("‘要求裙摆完整入画’","要求裙摆完整入画？","明确裙摆层次","完整裙摆",
                     "头戴华丽发饰，‘不要任何发饰’","头戴华丽发饰，不要任何发饰？"):
            p=plan_intent({"text":base+"面部特写，"+tail,"mode":"mature"},_include_choices=False)
            self.assertFalse(p["conflicts"],(tail,p["conflicts"]))

    def test_mature_labeled_scene_routes_exact_author_axes(self):
        text = ("一位20岁成年女性，场景：暗色古风室内，头肩近景，非对称构图，"
                "双眼锐利有神，直视镜头，手指轻触下唇，浓密凌乱飘逸长发，"
                "金属雕花宝石流苏发饰，层叠垂坠古风服饰，丝绸刺绣衣料，"
                "红花位于画面边缘并虚化，伦勃朗光，高反差明暗对比，低饱和冷调，电影感肖像，4:5")
        with tempfile.TemporaryDirectory() as temp:
            plan_path, scene_path = Path(temp)/"plan.json", Path(temp)/"scene.json"
            def run(*argv):
                result = subprocess.run([sys.executable, "-m", "ds", *argv], cwd=ROOT,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                return json.loads(result.stdout)
            p = run("plan", "--mature", "--text", text, "--out", str(plan_path), "--json")
            run("apply-plan", str(plan_path), "--candidate", "literal", "--out", str(scene_path), "--json")
            scene = json.loads(scene_path.read_text())
            self.assertEqual(scene["goal"], text)
            fields = scene["fields"]
            expected = {"scene":"暗色古风室内；红花位于画面边缘并虚化",
                        "subjects.a.garment_material":"丝绸刺绣衣料", "palette":"低饱和冷调"}
            for path, value in expected.items():
                self.assertEqual(fields[path]["value"], value)
            for phrase, path in (("场景：暗色古风室内","scene"), ("红花位于画面边缘并虚化","scene"),
                                 ("丝绸刺绣衣料","subjects.a.garment_material"), ("低饱和冷调","palette")):
                row = next(r for r in p["mature_coverage"]["spans"] if r["text"] == phrase)
                self.assertEqual(row["paths"], [path], row)
                self.assertIn(row["state"], ("structured", "matched_asset", "matched_method"))
            self.assertFalse(p["fact_receipt"]["discarded"])
            full_plan=json.loads(plan_path.read_text())
            ledger=full_plan["candidates"][0]["validation"]["dimension_coverage"]
            self.assertTrue(ledger["evaluated"])
            self.assertEqual(sum(ledger["counts"].values()), len(ledger["dimensions"]))
            self.assertFalse(full_plan["questions"])
            c = run("compile", str(scene_path), "--delivery", "--require-coordination",
                    "--prompt-style", "compact", "--handoff", "--json")
            prompt = c["prompt"]
            for phrase in ("暗色古风室内","红花位于画面边缘并虚化","丝绸刺绣衣料","低饱和冷调"):
                self.assertEqual(prompt.count(phrase), 1, prompt)
            self.assertNotRegex(prompt, r"，\s+，")
            self.assertNotIn("补充画面要求：场景：暗色古风室内", prompt)
            self.assertNotIn("随风", prompt)
            self.assertTrue(c["ok"])
            self.assertFalse(c["backend_called"])
            self.assertEqual(c["actual_image"],"not_inspected")
            hair = next(r for r in c["director_plan"]["relations"] if r["id"] == "portrait.hair-rhythm")
            self.assertEqual(hair["status"], "ready")
            self.assertIn("发丝轮廓", hair["cue"])
            self.assertNotIn("动势",hair["cue"])

    def test_mature_label_does_not_capture_mask_or_unknown_residual(self):
        for sep in ("，", ",", "，  "):
            text = sep.join(("一位女生","场景：室内","木窗","头肩近景","未知细节词","非对称构图","电影感肖像"))
            p = plan_intent({"text":text,"mode":"mature"},_include_choices=False)
            self.assertEqual(field(p,"scene"), sep.join(("室内","木窗")))
            self.assertTrue(any("未知细节词" in r.get("text","") for r in p["questions"]))
        for phrase in ("‘丝绸刺绣衣料’","低饱和冷调？","不要红花位于画面边缘并虚化","如果低饱和冷调"):
            p = plan_intent({"text":SIMPLE+"，"+phrase,"mode":"mature"},_include_choices=False)
            self.assertIsNone(field(p,"subjects.a.garment_material"))
            self.assertIsNone(field(p,"palette"))
            self.assertNotIn("红花",field(p,"scene"))
            self.assertTrue(scene_of(p)["goal"].endswith(phrase))

    def test_mature_new_phrases_do_not_reverse_negative_label_list(self):
        text=SIMPLE+"；排除项：额外发饰，丝绸刺绣衣料，低饱和冷调，红花位于画面边缘并虚化"
        p=plan_intent({"text":text,"mode":"mature"},_include_choices=False)
        self.assertIsNone(field(p,"subjects.a.garment_material"))
        self.assertIsNone(field(p,"palette"))
        self.assertNotIn("红花",field(p,"scene"))
        for word in ("丝绸刺绣衣料","低饱和冷调","红花位于画面边缘并虚化"):
            self.assertIn(word,field(p,"negative"))

    def test_cli_plan_and_apply(self):
        with tempfile.TemporaryDirectory() as temp:
            plan_path, scene_path = Path(temp)/"plan.json", Path(temp)/"scene.json"
            def run(argv):
                return subprocess.run([sys.executable, "-m", "ds", *argv], cwd=ROOT,
                                      text=True, capture_output=True)
            result = run(["plan", "--mature", "--text", SIMPLE, "--out", str(plan_path), "--json"])
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue(json.loads(result.stdout)["mature_coverage"]["spans"])
            r = run(["apply-plan", str(plan_path), "--candidate", "literal", "--out", str(scene_path), "--json"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads(scene_path.read_text())["goal"], SIMPLE)
            r = run(["compile", str(scene_path), "--delivery", "--require-coordination", "--prompt-style", "compact", "--handoff", "--json"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
