"""Real CLI regressions for independent scene direction and visual evidence."""
import json
import unittest

from test_cli import run_cli


def call(*args, data=None):
    result = run_cli(*args, "--json", data=json.dumps(data, ensure_ascii=False) if data is not None else None)
    if result.returncode:
        raise AssertionError(result.stdout)
    return json.loads(result.stdout)


def create(text, *args):
    return call("create", text, *args)


def first(text, *args):
    return create(text, *args)["options"][0]


def fields(row):
    return row["scene"]["fields"]


class VisualDirectorContextTests(unittest.TestCase):
    def test_explicit_natural_direction_does_not_disable_scene_director(self):
        text = "女生在朱红色鸟居长廊，竖幅4:5"
        implicit = first(text)
        explicit = first(text, "--direction", "natural-snapshot")
        self.assertEqual(explicit["id"], implicit["id"])
        for path in ("composition", "depth", "light"):
            self.assertEqual(fields(explicit)[path]["value"], fields(implicit)[path]["value"])
        self.assertEqual(explicit["policy"]["composition_method"]["id"], "atl-04-82cdb3b49e65")
        self.assertEqual(fields(explicit)["style"]["source"], "direction:natural-snapshot")
        self.assertIn("style", explicit["scene"]["coherence"]["fixed"])

    def test_monochrome_stairs_keeps_style_and_uses_named_carrier(self):
        row = first("女生在混凝土建筑楼梯平台，远景，横幅16:9", "--direction", "documentary-monochrome")
        scene = fields(row)
        self.assertEqual(scene["palette"]["source"], "direction:documentary-monochrome")
        self.assertIn("纯黑白灰阶", row["prompt"])
        self.assertIsNotNone(row["policy"]["composition_method"])
        self.assertIn("楼梯", row["policy"]["composition_method"]["instruction"])
        self.assertIn("楼梯", row["prompt"])
        self.assertIn("阶面", scene["depth"]["value"])
        # No arbitrary red/blue tone is introduced by the scene plan.
        self.assertNotIn("暖铜", scene["light"]["value"])

    def test_compound_named_coast_and_viewing_platform_keeps_design(self):
        text = "女生站在海边灯塔旁的观景台，横幅16:9，远景"
        row = first(text)
        self.assertIn("depth", fields(row))
        self.assertIn("海天", fields(row)["depth"]["value"])
        self.assertIn("场地边缘", fields(row)["depth"]["value"])
        context = row["policy"]["scene_effects"]["context"]
        self.assertEqual({part["kind"] for part in context["components"]}, {"coast", "roof"})
        self.assertIn("地标", fields(row)["light"]["value"])
        self.assertEqual(fields(row)["scene"]["value"], "海边灯塔旁的观景台")
        self.assertEqual(fields(row)["subjects.a.pose"]["value"], "站在海边灯塔旁的观景台")
        self.assertEqual(row["scene"]["goal"],text)

    def test_confirmed_overcast_has_diffuse_not_sunny_rim_recipe(self):
        clear = first("女生在海边，晴天，竖幅4:5")
        cloudy = first("女生在海边，阴天，竖幅4:5")
        self.assertNotEqual(fields(cloudy)["light"]["value"], fields(clear)["light"]["value"])
        self.assertIn("漫射", fields(cloudy)["light"]["value"])
        self.assertNotIn("窄亮边", fields(cloudy)["light"]["value"])
        self.assertIn("阴天", cloudy["prompt"])

    def test_author_light_survives_explicit_style_and_weather(self):
        row = first("女生在海边，阴天，光线：窗光从左侧进入，竖幅4:5",
                    "--direction", "natural-snapshot")
        self.assertEqual(fields(row)["light"]["value"], "窗光从左侧进入")
        self.assertEqual(fields(row)["light"]["source"], "intent:literal")

    def test_night_shop_keeps_authored_neon_and_grounded_depth(self):
        row = first("雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16")
        self.assertEqual(fields(row)["light"]["value"], "霓虹反光")
        self.assertIn("depth", fields(row))
        self.assertIn("店", fields(row)["depth"]["value"])
        self.assertNotIn("玻璃", fields(row)["depth"]["value"])
        self.assertNotIn("日光", fields(row)["depth"]["value"])
        self.assertEqual(row["policy"]["scene_effects"]["context"]["kind"], "night_shop")

    def test_named_scene_structure_survives_unrelated_residual(self):
        report = create("女生在朱红色鸟居长廊中漫步，斜射阳光穿过立柱，竖幅4:5")
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        row = report["options"][0]
        self.assertIsNotNone(row["policy"]["composition_method"])
        self.assertEqual(row["policy"]["composition_method"]["id"], "atl-04-82cdb3b49e65")
        self.assertEqual(row["prompt_scope"], "draft_preview")

    def test_unconfirmed_focus_is_not_promoted_to_another_reading_order(self):
        row = first("女生站在海边灯塔旁的观景台，海天开阔，日落逆光，横幅16:9，远景")
        confirmed = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
        handoff = call("compile", "-", "--delivery", "--require-coordination",
                       "--prompt-style", "compact", "--handoff", data=confirmed)
        self.assertIn("海天开阔", handoff["prompt"])
        self.assertNotIn("视觉焦点：海天开阔", handoff["prompt"])
        self.assertIn("观画顺序：灯塔", handoff["prompt"])
        self.assertEqual(confirmed["goal"], row["scene"]["goal"])

    def test_explicit_first_read_remains_visual_focus(self):
        scene = first("女生站在海边灯塔旁，横幅16:9，远景")["scene"]
        scene["goal"] = "第一眼看灯塔，再看人物"
        prompt = call("compile", "-", "--prompt-style", "compact", data=scene)["prompt"]
        self.assertIn("视觉焦点：第一眼看灯塔", prompt)

    def test_environment_visible_body_only_gets_neutral_accessory_default(self):
        row = first("女生站在海边灯塔旁，横幅16:9，远景")
        scene = fields(row)
        self.assertIn("subjects.a.ornament", scene)
        self.assertIn("不额外添加随身包", scene["subjects.a.ornament"]["value"])
        self.assertNotIn("subjects.a.skin_finish", scene)
        self.assertNotIn("subjects.a.hand_gesture", scene)
        self.assertEqual(scene["subjects.a.pose"]["source"], "intent:literal")

    def test_negative_and_quoted_carrier_do_not_become_auto_structure(self):
        for text in ("女生，场景：海边，不出现楼梯",
                     "女生，场景：海边写有“楼梯”的牌子"):
            with self.subTest(text=text):
                row = first(text)
                self.assertFalse(row["policy"].get("composition_method"))
                self.assertNotIn("楼梯", fields(row).get("depth", {}).get("value", ""))

    def test_explicit_first_read_and_unrelated_residual_have_separate_roles(self):
        scene = first("女生站在海边灯塔旁，横幅16:9，远景")["scene"]
        scene["goal"] = "第一眼看灯塔，再看人物；远方应该像一封迟来的信"
        prompt = call("compile", "-", "--prompt-style", "compact", data=scene)["prompt"]
        focus = next(line for line in prompt.splitlines() if line.startswith("视觉焦点："))
        self.assertIn("第一眼看灯塔", focus)
        self.assertNotIn("迟来的信", focus)
        self.assertIn("补充画面要求：远方应该像一封迟来的信", prompt)

    def test_unknown_night_source_is_not_scored_as_specific_light(self):
        row = first("女生在雪地，深夜，竖幅4:5")
        self.assertEqual(row["policy"]["scene_effects"]["context"]["kind"], "night_unspecified")
        self.assertIsNone(row["ranking"]["axes"]["light_color"]["score"])
        self.assertEqual(row["ranking"]["axes"]["light_color"]["reason"], "conditional_light_source_not_scored")
        self.assertIn("不补造日光", fields(row)["light"]["value"])

    def test_overcast_without_supported_location_does_not_invent_rim(self):
        row = first("女生在图书馆，阴天，竖幅4:5")
        self.assertNotIn("发梢和肩线", fields(row)["light"]["value"])
        self.assertNotIn("窗光", fields(row)["light"]["value"])

    def test_derived_visual_plan_respects_actual_light_lock(self):
        from ds.composition_policy import classify_scene
        from ds.scene_visual_effects import propose_scene_effects
        from ds.directions import list_directions
        scene = first("女生在老公寓窗边", "--direction", "natural-snapshot")["scene"]
        baseline=next(r["fields"]["light"] for r in list_directions() if r["id"]=="natural-snapshot")
        scene["fields"]["light"] = {"status":"specified","source":"direction:natural-snapshot",
                                    "locked":True,"value":baseline}
        effects, receipt = propose_scene_effects(scene, "waist", classify_scene(scene))
        self.assertNotIn("light",effects)
        self.assertIn("light",receipt["skipped"])

    def test_visible_explicit_bag_is_not_erased_by_environment_default(self):
        row = first("女生站在海边灯塔旁，背着书包，横幅16:9，远景")
        scene = fields(row)
        self.assertNotEqual(scene.get("subjects.a.ornament",{}).get("source"),"default:atlas-quality-v1")
        self.assertIn("书包",row["prompt"])

    def test_exact_author_first_read_overrides_auto_landmark_default(self):
        row = first("女生站在海边灯塔旁，横幅16:9，远景，第一眼看人物全身")
        self.assertEqual(fields(row)["layout"]["value"]["attention"][0], "figure")
        self.assertIn("视觉焦点：第一眼看人物全身", row["prompt"])
        self.assertIn("观画顺序：人物全身 → 灯塔", row["prompt"])
        scene = call("confirm-intent", "-", "--accept-prose", data=row["scene"])
        prompt = call("compile", "-", "--delivery", "--require-coordination",
                      "--prompt-style", "compact", data=scene)["prompt"]
        self.assertIn("观画顺序：人物全身 → 灯塔", prompt)

    def test_raw_author_first_read_conflict_never_strict_ready(self):
        scene = first("女生站在海边灯塔旁，横幅16:9，远景")["scene"]
        scene["goal"] += "，第一眼看人物全身"
        result = run_cli("compile", "-", "--delivery", "--require-coordination", "--json",
                         data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(result.returncode,2,result.stdout)
        self.assertIn("HARMONY_PRIORITY_CONFLICT",result.stdout)

    def test_question_about_first_read_does_not_override_geometry(self):
        row = first("女生站在海边灯塔旁，横幅16:9，远景，第一眼看人物全身？")
        self.assertEqual(fields(row)["layout"]["value"]["attention"][0], "landmark")

    def test_unique_actor_alias_is_existing_author_reading_point(self):
        row = first("女生站在海边灯塔旁，横幅16:9，远景，第一眼看人物")
        self.assertEqual(fields(row)["layout"]["value"]["attention"][0], "figure")
        self.assertIn("观画顺序：人物全身 → 灯塔", row["prompt"])

    def test_unknown_author_first_read_keeps_geometry_but_not_second_priority(self):
        row = first("女生站在海边灯塔旁，横幅16:9，远景，第一眼看太阳")
        layout = fields(row)["layout"]["value"]
        self.assertEqual(set(a["id"] for a in layout["anchors"]), {"figure","landmark"})
        self.assertFalse(layout.get("attention"))
        self.assertIsNone(row["policy"]["landmark_plan"]["primary"])
        self.assertIn("视觉焦点：第一眼看太阳",row["prompt"])
        self.assertNotIn("观画顺序：",row["prompt"])
        self.assertNotIn("引向灯塔",row["prompt"])

    def test_raw_unbound_author_first_read_needs_coordination_review(self):
        scene = first("女生站在海边灯塔旁，横幅16:9，远景")["scene"]
        scene["goal"] += "，第一眼看太阳"
        result = run_cli("compile", "-", "--delivery", "--require-coordination", "--json",
                         data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(result.returncode,2)
        self.assertIn("HARMONY_PRIORITY_REVIEW",result.stdout)
