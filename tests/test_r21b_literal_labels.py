"""Literal carrier scope and schema-backed label aliases."""
import unittest

from ds.intent_planner import plan_intent


def scene_of(text):
    plan = plan_intent(text, _include_choices=False)
    scene = plan["candidates"][0]["scene"]
    return plan, scene, {k:v.get("value") for k,v in scene["fields"].items()}


class LiteralLabels(unittest.TestCase):
    def test_label_aliases(self):
        text = "地点：图书馆；主体：一位女生；服饰：青灰衬衫；画幅：9:16；表情：微笑。"
        plan, _, fields = scene_of(text)
        self.assertFalse(plan["questions"])
        self.assertEqual(fields["scene"], "图书馆")
        self.assertEqual(fields["subjects.a.clothing"], "青灰衬衫")
        self.assertEqual(fields["subjects.a.expression"], "微笑")

    def test_weather_and_labelled_pose(self):
        text = "场景：天台，天气：阴天，人物：女生；动作：坐着，不要站起；画幅：竖幅9:16。"
        plan, _, fields = scene_of(text)
        self.assertFalse(plan["questions"])
        self.assertEqual(fields["atmosphere"], "阴天")
        self.assertEqual(fields["subjects.a.pose"], "坐着")
        self.assertEqual(fields["negative"], "不要站起")

    def test_explicit_carriers_are_not_controls(self):
        for clause in ('海报写着“微笑”','书封面印有“微笑”','牌子内容为『微笑』'):
            text = f"女生在车站，{clause}，不要微笑。"
            plan, scene, fields = scene_of(text)
            self.assertFalse(plan["questions"], plan["questions"])
            self.assertIn(clause, fields["scene"])
            self.assertEqual(fields["negative"], "不要微笑")
            self.assertFalse(fields.get("subjects.a.expression"))
            self.assertNotEqual(scene.get("production",{}).get("delivery",{}).get("text",{}).get("mode"),"none")
            offset=text.index("微笑")
            row=next(r for r in plan["fact_receipt"]["spans"] if r["span"][0]<=offset<r["span"][1])
            self.assertEqual(row["paths"],["scene"])
            self.assertEqual(row["text"],text[slice(*row["span"])])

    def test_actual_resolution_and_quoted_ratio_are_independent(self):
        text = '一位女生在花园；比例：9:16；衣服上的字是“8:10”；构图：人物居中；分辨率：1080×1920。'
        plan, scene, fields = scene_of(text)
        self.assertFalse(plan["questions"], plan["questions"])
        self.assertEqual(fields["aspect_ratio"],"9:16")
        self.assertIn('衣服上的字是“8:10”',fields["subjects.a.clothing_detail"])
        self.assertEqual(scene["production"]["delivery"]["width_px"],1080)
        self.assertEqual(scene["production"]["delivery"]["height_px"],1920)
        self.assertNotEqual(scene["production"]["delivery"].get("text",{}).get("mode"),"none")

    def test_uncertain_literal_is_not_camera_control(self):
        for text in ('女生在车站，牌子写着“全身”后回头。','女生在车站，写着“镜头水平”。',
                     '女生在车站，海报写着“全身”。分辨率：宽度不详。'):
            plan, _, fields = scene_of(text)
            self.assertTrue(plan["questions"], text)
            self.assertFalse(fields.get("camera.angle"))
            self.assertFalse(fields.get("framing"))

    def test_resolution_only_derives_mathematical_ratio(self):
        from ds.create import create_portraits
        text = "女生在车站，输出分辨率：1024x1280。"
        plan, scene, fields = scene_of(text)
        self.assertFalse(plan["questions"])
        self.assertEqual(fields["aspect_ratio"], "4:5")
        self.assertEqual(scene["production"]["delivery"]["width_px"], 1024)
        self.assertEqual(create_portraits(text,count=1)["delivery_status"],"ready")
        offset=text.index("1024x1280")
        row=next(row for row in plan["fact_receipt"]["spans"] if row["span"][0]<=offset<row["span"][1])
        self.assertEqual(set(row["paths"]),{"production.delivery", "aspect_ratio"})

    def test_explicit_ratio_and_nonmatching_delivery_conflict(self):
        text = "女生在车站，画面比例：9:16；分辨率：1024×1280。"
        plan=plan_intent(text,_include_choices=False)
        self.assertTrue(plan["conflicts"], plan["questions"])

    def test_view_scope_retains_ambiguous_prose(self):
        for text in ('女生站在展馆（玻璃墙外，不是展馆里面），全身。',
                     '提示文字：女生在窗边，画面右侧牌子内容为『景别：特写』；人物本人全身拍摄。'):
            plan,_,fields = scene_of(text)
            self.assertTrue(plan["questions"])
            self.assertNotIn("特写",fields.get("framing") or "")
            self.assertFalse(plan["fact_receipt"]["discarded"])

    def test_explicit_scene_with_text_keeps_original_comma_list(self):
        plan,_,fields=scene_of('女生，场景：旧书店，海报写着“如果下雨就撑伞”，全身。')
        self.assertFalse(plan["questions"])
        self.assertEqual(fields["scene"],'旧书店，海报写着“如果下雨就撑伞”')
        self.assertFalse(fields.get("subjects.a.action"))
