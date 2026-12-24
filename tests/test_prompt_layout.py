import unittest

from ds.compiler import compile_scene


def spec(fields=None):
    return {
        "schema_version": 1, "goal": "雨后还伞", "profile": "portrait",
        "fields": {
            key: {"status": "specified", "value": value}
            for key, value in (fields or {}).items()
        },
    }


class PromptLayoutTests(unittest.TestCase):
    def test_golden_scene_action_texture_and_camera_progression(self):
        scene = spec({
            "scene": "空车站，雨水沿候车棚滴下",
            "composition": "伞柄位于对角线交点",
            "depth": {"background": "空站牌", "foreground": "湿石板", "midground": "递伞的两人"},
            "framing": "双人中景，完整入画双手",
            "interaction": "宁右手接住伞柄，晴暂不松手",
            "subjects.ning.appearance": "椭圆脸、左颊浅痣",
            "subjects.ning.hair": "深棕长发低束",
            "subjects.ning.clothing": "灰棉外套",
            "subjects.ning.gaze": "看向伞柄",
            "subjects.qing.pose": "左手托住伞沿，重心在后腿",
            "subjects.qing.expression": "嘴角放松",
            "light": {"direction": "左侧阴云漫射", "quality": "保留手部暗纹"},
            "palette": ["冷青灰", "暖杏"],
            "material": "哑光伞布与棉外套",
            "texture": "袖口露出细密织纹",
            "style": "自然纪实",
            "aspect_ratio": "3:2",
            "camera.lens_mm": 50,
            "camera.aperture": 4,
            "camera.angle": "平视",
            "negative": "不加海报字",
        })
        scene["fields"]["subjects.ning.appearance"]["locked"] = True
        result = compile_scene(scene, strict=False)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(
            result["prompt"],
            "画面：空车站，雨水沿候车棚滴下；方向：雨后还伞；构图：伞柄位于对角线交点；"
            "空间：前景：湿石板；中景：递伞的两人；背景：空站牌；景别与裁切：双人中景，完整入画双手\n"
            "人物：关系：宁右手接住伞柄，晴暂不松手。"
            "ning：椭圆脸、左颊浅痣；深棕长发低束；服装：灰棉外套；"
            "视线：看向伞柄。qing：20岁女性；披肩散发；姿态与重心：左手托住伞沿，重心在后腿；神态：嘴角放松\n"
            "光色与质感：光线：方向：左侧阴云漫射；光质：保留手部暗纹；"
            "配色：冷青灰、暖杏；材质：哑光伞布与棉外套；表面质感：袖口露出细密织纹；表现风格：自然纪实\n"
            "拍摄参数：画幅：3:2；机位：平视；焦距：50 mm；光圈：f/4\n"
            "限制：排除：不加海报字；保持不变：ning 的外貌",
        )

    def test_scene_first_and_different_intent_remains_in_direction(self):
        narrated = "雨后傍晚的玻璃花房，叶尖挂着小水珠，两位朋友隔着门槛递一封未拆的信"
        direction = "先看两只手与信封，再看眉眼"
        scene = spec({"scene": narrated, "composition": "让门槛把两人的脚位分开"})
        scene["goal"] = direction
        output = compile_scene(scene, strict=False)
        opening = output["prompt_blocks"][0]["text"]
        self.assertTrue(opening.startswith(narrated), opening)
        self.assertIn(f"方向：{direction}", opening)
        self.assertEqual(opening.count(narrated), 1)
        self.assertEqual(output["scene"], scene)

    def test_exact_opening_clause_removed_only_from_model_goal(self):
        scene = spec({"scene": "雨后玻璃花房。门边叶尖挂着水珠。", "composition": "两手交点靠近画面中线"})
        scene["goal"] = "雨后玻璃花房；先看一封未拆的信，再看眉眼。"
        output = compile_scene(scene, strict=False)
        opening = output["prompt_blocks"][0]
        self.assertEqual(opening["text"].count("雨后玻璃花房"), 1)
        self.assertIn("门边叶尖挂着水珠。", opening["text"])
        self.assertIn("方向：先看一封未拆的信，再看眉眼。", opening["text"])
        traces = {trace["path"]: trace["text"] for trace in output["sections"]}
        self.assertEqual(traces["goal"], scene["goal"])
        self.assertEqual(traces["scene"], scene["fields"]["scene"]["value"])
        self.assertEqual(opening["paths"], ["goal", "scene", "composition"])
        self.assertEqual(output["scene"], scene)

    def test_identical_complete_goal_exists_in_trace_but_not_a_second_time_in_prompt(self):
        scene = spec({"scene": "相同的暖灰色石台"})
        scene["goal"] = "相同的暖灰色石台。"
        output = compile_scene(scene, strict=False)
        self.assertEqual(output["prompt"], "画面：相同的暖灰色石台")
        self.assertEqual([s["path"] for s in output["sections"]], ["goal", "scene"])
        self.assertEqual(output["prompt_blocks"][0]["paths"], ["goal", "scene"])

    def test_lookalike_goal_is_not_fuzzily_merged_with_specific_scene_facts(self):
        scene = spec({"scene": "雨后傍晚的玻璃花房，叶尖挂着小水珠，两位朋友隔着门槛递一封未拆的信"})
        scene["goal"] = "雨停后，两位朋友在玻璃花房门口交接一封未拆的信，让手先说话。"
        text = compile_scene(scene, strict=False)["prompt"]
        self.assertIn(scene["fields"]["scene"]["value"], text)
        self.assertIn(f"方向：{scene['goal']}", text)
        self.assertLess(text.index("叶尖挂着小水珠"), text.index("让手先说话"))

    def test_quoted_punctuation_and_numbers_survive_model_prose_cleanup(self):
        scene = spec({
            "scene": "哑光木台。；玻璃标签原文是“等雨停。；再出发”。",
            "product": "黄铜灯，底座宽 12.5 cm",
            "light": {"description": "边缘受柔光。；保持灯罩内壁的暗调。"},
        })
        scene["profile"] = "product"
        scene["goal"] = "先见黄铜开关，再见底座压线。"
        output = compile_scene(scene, strict=False)
        prompt = output["prompt"]
        self.assertIn("哑光木台。玻璃标签原文是“等雨停。；再出发”。", prompt)
        self.assertIn("黄铜灯，底座宽 12.5 cm", prompt)
        self.assertIn("边缘受柔光。保持灯罩内壁的暗调。", prompt)
        self.assertEqual(output["scene"], scene)
        self.assertEqual(next(row["text"] for row in output["sections"] if row["path"]=="scene"),
                         scene["fields"]["scene"]["value"])

    def test_model_blocks_partition_machine_sections_without_repetition(self):
        scene = spec({
            "scene": "旧窗台",
            "composition": "主角在右三分线，前景留二成，不遮书角。",
            "light": {"direction": "相对主体左侧", "intensity": "阴影亮度降低 20%"},
            "focus": "焦点落在握杯的指尖，背后的窗格柔化",
            "camera.distance": "与主体间隔两米",
        })
        output = compile_scene(scene, strict=False)
        self.assertEqual(
            [block["id"] for block in output["prompt_blocks"]],
            ["visual_scene", "visual_details", "camera"],
        )
        section_paths = [item["path"] for item in output["sections"]]
        block_paths = [path for block in output["prompt_blocks"] for path in block["paths"]]
        self.assertEqual(section_paths, block_paths)
        self.assertEqual(set(section_paths), {"goal", *scene["fields"]})
        self.assertEqual(len(section_paths), len(set(section_paths)))
        for item in output["sections"]:
            self.assertEqual(output["prompt"].count(item["text"]), 1)
        self.assertIn("主角在右三分线，前景留二成，不遮书角。", output["prompt"].splitlines()[0])
        self.assertIn("焦点落在握杯的指尖", output["prompt"].splitlines()[1])

    def test_continuity_references_are_readable_and_locks_not_duplicated(self):
        scene = spec({
            "composition": "前景虚化",
            "subjects.ning.appearance": "左颊浅痣",
            "continuity": {
                "locked_fields": ["subjects.ning.appearance"],
                "varied_fields": ["composition"],
                "description": "下一张仍是同一件灰棉外套。",
            },
        })
        scene["fields"]["composition"]["status"] = "variable"
        scene["fields"]["subjects.ning.appearance"]["locked"] = True
        output = compile_scene(scene, strict=False)
        self.assertTrue(output["ok"], output["issues"])
        prompt = output["prompt"]
        self.assertTrue(prompt.splitlines()[-1].startswith("限制："))
        self.assertIn("ning 的外貌", prompt)
        self.assertIn("构图与动线", prompt)
        self.assertIn("下一张仍是同一件灰棉外套。", prompt)
        self.assertNotIn("subjects.ning.appearance", prompt)
        self.assertEqual(prompt.count("ning 的外貌"), 1)

    def test_source_and_reference_records_are_preserved_but_never_rendered(self):
        scene = spec({"scene": "空车站"})
        scene["fields"]["scene"]["source"] = "source-only-annotation"
        scene["refs"] = [{"id": "ref-1", "role": "composition", "path": "external.jpg", "note": "only-note"}]
        output = compile_scene(scene, strict=False)
        self.assertEqual(output["scene"]["refs"], scene["refs"])
        self.assertEqual(output["scene"]["fields"]["scene"]["source"], "source-only-annotation")
        for value in ("source-only-annotation", "external.jpg", "only-note", "ref-1"):
            self.assertNotIn(value, output["prompt"])
        self.assertNotIn("{", output["prompt"])

    def test_geometry_summary_opens_scene_but_exact_bounds_are_late(self):
        scene = spec({
            "subjects.ning.appearance": "左颊浅痣",
            "camera.lens_mm": 50,
            "layout": {
                "anchors": [{
                    "id": "hands", "label": "递伞的手", "role": "检查两只手", "layer": "midground",
                    "subject": "ning", "box": [0.2, 0.3, 0.25, 0.2],
                }],
                "safe": {"right": 0.1},
            },
        })
        output = compile_scene(scene, strict=False)
        self.assertTrue(output["ok"], output["issues"])
        block = output["prompt_blocks"][0]
        self.assertNotIn("layout", block["paths"])
        self.assertIn("递伞的手", block["text"])
        self.assertIn("中左", block["text"])
        self.assertNotIn("%", block["text"])
        self.assertNotIn("焦距", block["text"])
        settings = output["prompt_blocks"][-1]
        self.assertEqual(settings["id"], "camera")
        self.assertIn("layout", settings["paths"])
        self.assertIn("\n位置参数：", settings["text"])
        self.assertIn("10%", settings["text"])
        self.assertIn("中景", settings["text"])
        self.assertEqual([item["path"] for item in output["sections"]].count("layout"), 1)
        scene["fields"]["layout"]["value"]["anchors"][0]["box"][2] = 0.85
        invalid = compile_scene(scene, strict=False)
        self.assertIsNone(invalid["prompt"])
        self.assertTrue(any(issue["path"].startswith("fields.layout") for issue in invalid["issues"]))

    def test_typed_gaze_uses_visible_language_and_preserves_deduplicated_trace(self):
        scene = spec({
            "subjects.ning.appearance": "左颊浅痣",
            "subjects.ning.gaze": {"target": "subject:qing", "description": "只转动眼睛"},
            "subjects.qing.appearance": "弯眉",
            "interaction": {"gaze_targets": {"ning": "qing"}},
        })
        output = compile_scene(scene, strict=False)
        self.assertTrue(output["ok"], output["issues"])
        self.assertIn("视线：看向主体 qing", output["prompt"])
        self.assertEqual(output["prompt"].count("看向主体 qing"), 1)
        self.assertIn("只转动眼睛", output["prompt"])
        self.assertNotIn("subject:qing", output["prompt"])
        self.assertEqual([row["path"] for row in output["sections"]].count("interaction"), 1)
        self.assertIn("interaction", output["prompt_blocks"][1]["paths"])
        scene["fields"]["interaction"]["value"]["gaze_targets"]["ning"] = "书"
        invalid = compile_scene(scene, strict=False)
        self.assertTrue(any(issue["code"] == "GAZE_TARGET_CONFLICT" for issue in invalid["issues"]))

    def test_structured_sentences_do_not_create_double_punctuation(self):
        scene = spec({"light": {"description": "雨后逆光。", "quality": "柔和"}})
        output = compile_scene(scene, strict=False)
        self.assertIn("雨后逆光。光质：柔和", output["prompt"])
        self.assertNotIn("。；", output["prompt"])

    def test_invalid_scene_has_no_model_ready_blocks(self):
        output = compile_scene(spec())
        self.assertFalse(output["ok"])
        self.assertEqual(output["prompt_blocks"], [])
        self.assertIsNone(output["prompt"])


if __name__ == "__main__":
    unittest.main()
