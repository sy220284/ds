"""Compile accepted scenes into language, not ambiguous machine-owned clauses."""
import json
from pathlib import Path
import unittest

from test_compiler import field
from test_method_cli import run
from test_people_single_frame_journey import two_person_scene

ROOT = Path(__file__).resolve().parents[1]


def example(name="00-portrait-single"):
    return json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf8"))


class PromptAssemblyLanguageTests(unittest.TestCase):
    def compile_all(self, scene):
        for style in ("full", "compact", "legacy"):
            code, out = run("compile", "-", "--delivery", "--require-coordination", "--prompt-style", style,
                            "--json", data=json.dumps(scene, ensure_ascii=False))
            self.assertEqual(code, 0, out)
            self.assertEqual(scene, out["scene"])
            yield style, out["prompt"]

    def test_unnamed_typed_light_direction_and_height_have_one_readable_title(self):
        scene = example("09-camera-light")
        for style, prompt in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("主光 左前方高位：照向女性、男性", prompt)
                self.assertIn("补光 右前方高位：照向女性、男性", prompt)
                self.assertIn("轮廓光 左后方高位：照向男性", prompt)
                self.assertNotIn("光源高于受照目标", prompt)
                self.assertNotIn("高于受照目标照入", prompt)

    def test_named_cast_has_explicit_binding_to_subject_rows(self):
        scene, _ = two_person_scene()
        scene["production"]["cast"]["a"]["label"] = "小岚"
        scene["production"]["cast"]["b"]["label"] = "小林"
        for style, prompt in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("人物（小岚）：", prompt)
                self.assertIn("人物（小林）：", prompt)
                self.assertNotIn("a（小岚）：", prompt)
                self.assertNotIn("b（小林）：", prompt)
                self.assertIn("人物（小岚）：保持外貌：FACE-A", prompt)
                self.assertIn("人物（小林）：保持外貌：FACE-B", prompt)
                self.assertIn("小岚的左手握住木盒左把手", prompt)
                self.assertIn("小林的右手握住木盒右把手", prompt)
                self.assertNotIn("。；", prompt)

    def test_identical_display_names_never_merge_two_owners(self):
        scene, _ = two_person_scene()
        for record in scene["production"]["cast"].values():
            record["label"] = "旅人"
        for style, prompt in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("旅人（主体 a）的左手握住木盒左把手", prompt)
                self.assertIn("旅人（主体 b）的右手握住木盒右把手", prompt)
                self.assertNotIn("旅人右手", prompt)
                self.assertNotIn("。；", prompt)

    def test_explicit_free_hand_has_natural_actor_owned_instruction(self):
        from test_causal_coordination import wind_scene
        for style, prompt in self.compile_all(wind_scene()):
            with self.subTest(style=style):
                self.assertIn("空着的左手遮挡白衬衫", prompt)
                self.assertIn("右手持稳衣夹", prompt)
                self.assertNotIn("左手空手遮挡", prompt)

    def test_story_free_hand_state_is_not_repetitive(self):
        from test_coherent_frame import rooftop, story
        scene = rooftop()
        layout = scene["fields"]["layout"]["value"]
        layout["anchors"] = [row for row in layout["anchors"] if row["id"] != "jar"]
        layout["attention"] = ["face", "shirt", "clip"]
        del scene["production"]["blocking"]["actors"]["a"]["hands"]["left"]
        del scene["production"]["blocking"]["objects"]["jar"]
        scene["fields"]["scene"] = field({"description":"楼顶晾衣","controls":{
            "event_beat":{"event":"阵风吹起白衫","phase":"onset","evidence":"白衫鼓起"},
            "story_relations":[{**story(),"left_hand_contact":"free","right_hand_contact":"object:clip"}],
            "element_duties":[{"anchor":"face","role":"primary","reason":"表情是反应落点"},
                              {"anchor":"shirt","role":"support","reason":"触发人物反应"},
                              {"anchor":"clip","role":"support","reason":"交代收衣动作"}]}})
        for style, prompt in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertIn("左手未持物", prompt)
                self.assertNotIn("左手空手", prompt)

    def test_outer_clause_boundaries_do_not_edit_quoted_or_negative_text(self):
        scene = example()
        scene["fields"]["subjects.a.appearance"] = field("成年女性，眉眼自然，")
        scene["fields"]["subjects.a.hair"] = field("深棕发向后松束")
        scene["fields"]["material"] = field("棉布、木桌、纸页，")
        scene["fields"]["texture"] = field("木纹细致，纸页边缘可辨")
        scene["fields"]["negative"] = field("不要背景人物；纸牌原文“等等，；不要改字”不可改动")
        for style, prompt in self.compile_all(scene):
            with self.subTest(style=style):
                self.assertNotIn("眉眼自然，；", prompt)
                self.assertNotIn("纸页，；", prompt)
                self.assertIn("成年女性，眉眼自然", prompt)
                self.assertIn("木纹细致，纸页边缘可辨", prompt)
                self.assertIn("不要背景人物；纸牌原文“等等，；不要改字”不可改动", prompt)

    def test_outer_clause_join_preserves_literal_or_unfinished_quote(self):
        from ds.literal_text import _join_model_clauses
        for mark in ("，", "、", ",", "：", ":"):
            with self.subTest(mark=mark):
                self.assertEqual(_join_model_clauses(["窗光柔和" + mark, "手部清晰"]), "窗光柔和；手部清晰")
        self.assertEqual(_join_model_clauses(["文字“逗号，”", "木桌"]), "文字“逗号，”；木桌")
        self.assertEqual(_join_model_clauses(["文字“逗号，", "木桌"]), "文字“逗号，；木桌")
        self.assertEqual(_join_model_clauses(["窗光柔和，"]), "窗光柔和，")

    def test_actor_label_collision_cannot_steal_another_stable_owner(self):
        from ds.person_labels import actor_display_names
        scene, _ = two_person_scene()
        scene["production"]["cast"]["a"]["label"] = "主体 b"
        scene["production"]["cast"]["b"].pop("label")
        names = actor_display_names(scene)
        self.assertEqual(names["b"], "主体 b")
        self.assertNotEqual(names["a"], names["b"])
        self.assertNotEqual(names["a"], "人物 b")


if __name__ == "__main__":
    unittest.main()
