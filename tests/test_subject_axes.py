"""Legacy portraits and independent subject dimensions stay interoperable."""

from copy import deepcopy
import re
import unittest

from ds.cli import _apply_method
from ds.actor_applicability import method_requirements
from ds.compiler import compile_scene, scene_schema
from ds.methods import load_methods, render_method
from ds.workflow import revise_scene
from test_compiler import add_subject, field, make_scene


def portrait(*identities):
    scene = make_scene("portrait")
    for identity in identities:
        add_subject(scene, identity)
    if len(identities) > 1:
        scene["fields"]["interaction"] = field("两人交换信封，各自不挡对方的脸")
    return scene


class SubjectAxesTests(unittest.TestCase):
    def test_legacy_strict_portrait_does_not_require_new_fields(self):
        scene = portrait("a")
        output = compile_scene(scene)
        self.assertTrue(output["ok"], output["issues"])
        self.assertNotIn("subjects.a.action", output["coverage"]["required"])
        self.assertNotIn("subjects.a.mouth_expression", output["coverage"]["required"])
        self.assertEqual(set(output["coverage"]["resolved"]), set(scene["fields"]))

    def test_actions_and_smiles_are_owned_by_their_subject_and_separately_rendered(self):
        scene = portrait("a", "b")
        scene["fields"].update({
            "subjects.a.pose": field("重心在左脚，肩胯略错开"),
            "subjects.a.action": field("右手向前递信封"),
            "subjects.a.expression": field("眉眼平静，注意力集中"),
            "subjects.a.mouth_expression": field("不笑，闭唇自然"),
            "subjects.a.gaze": field("看接信者的手"),
            "subjects.b.action": field("用左手去接信封"),
            "subjects.b.mouth_expression": field("轻微单边上扬，不露齿"),
        })
        output = compile_scene(scene)
        self.assertTrue(output["ok"], output["issues"])
        rows = {item["path"]: item["text"] for item in output["sections"]}
        self.assertEqual(set(rows), {"goal", *scene["fields"]})
        for path in ("subjects.a.action", "subjects.a.mouth_expression", "subjects.b.action", "subjects.b.mouth_expression"):
            self.assertEqual(rows[path], scene["fields"][path]["value"])
        subject_block = next(block for block in output["prompt_blocks"] if block["id"] == "subjects")
        text_a, text_b = subject_block["text"].split("。b：", 1)
        self.assertIn(
            "姿态与重心：重心在左脚，肩胯略错开；动作：右手向前递信封；"
            "神态：眉眼平静，注意力集中",
            text_a,
        )
        self.assertNotIn("用左手去接信封", text_a)
        self.assertIn("动作：用左手去接信封", text_b)
        self.assertIn("嘴唇与嘴角状态：轻微单边上扬，不露齿", text_b)
        self.assertIn("嘴唇与嘴角状态：不笑，闭唇自然",text_a)
        self.assertIn("视线：看接信者的手",text_a)
        self.assertNotIn("右手向前递信封", text_b)
        scene_path_count = [p for block in output["prompt_blocks"] for p in block["paths"]]
        self.assertEqual(len(scene_path_count), len(set(scene_path_count)))

    def test_optional_alias_fields_honor_status_and_schema(self):
        scene = portrait("a")
        scene["fields"] = {
            path.replace("subjects.a.", "character."): entry for path, entry in scene["fields"].items()
        }
        scene["fields"]["character.action"] = field("把杯子从窗台举到胸前")
        scene["fields"]["character.mouth_expression"] = field(None, status="not_applicable")
        output = compile_scene(scene)
        self.assertTrue(output["ok"], output["issues"])
        self.assertIn("动作：把杯子从窗台举到胸前", output["prompt"])
        self.assertNotIn("笑容", output["prompt"])
        self.assertIn("character.mouth_expression", output["coverage"]["not_applicable"])
        contract = scene_schema()
        self.assertEqual(contract["subject_attributes"]["action"], "动作")
        self.assertEqual(contract["subject_attributes"]["mouth_expression"], "嘴唇与嘴角状态")
        self.assertRegex("subjects.person-a.mouth_expression", contract["subject_path_pattern"])
        self.assertRegex("character.action", contract["single_subject_alias_pattern"])

    def test_revising_expression_or_action_never_overwrites_other_axes(self):
        scene = portrait("a")
        scene["fields"].update({
            "subjects.a.action": field("用左手扶台面"),
            "subjects.a.mouth_expression": field("浅笑", locked=True),
        })
        original = deepcopy(scene)
        revised = revise_scene(scene, {"subjects.a.action": "用右手搭住栏杆"})
        expression_revised = revise_scene(revised, {"subjects.a.expression": "眉峰抬起"})
        self.assertEqual(scene, original)
        all_axis_paths = ["pose", "action", "expression", "mouth_expression", "gaze"]
        for attr in all_axis_paths:
            path = f"subjects.a.{attr}"
            if attr not in {"action", "expression"}:
                self.assertEqual(expression_revised["fields"][path], original["fields"][path])
        result = compile_scene(expression_revised)
        self.assertTrue(result["ok"], result["issues"])
        self.assertIn("保持不变：a 的嘴唇与嘴角状态", result["prompt"])

    def test_existing_default_pose_and_expression_methods_preserve_new_dimensions(self):
        scene = portrait("a")
        scene["fields"].update({
            "subjects.a.action": field("回身末段，拇指压在纸杯边缘"),
            "subjects.a.mouth_expression": field("嘴角保持平直"),
        })
        methods = list(load_methods().values())
        for attr in ("pose", "expression"):
            selector = re.compile(rf"^subjects\.\{{subject\}}\.{attr}$")
            candidate = next(rule for rule in methods if selector.fullmatch(rule["target"])
                             and not rule.get("writes")
                             and method_requirements(rule)["min_actors"] <= 1
                             and not method_requirements(rule).get("actor_parameters"))
            with self.subTest(method=candidate["name"], attr=attr):
                method = render_method(candidate["id"])
                output_scene = _apply_method(deepcopy(scene), method, subject="a", append=False)
                modified = {key for key in scene["fields"] if output_scene["fields"][key] != scene["fields"][key]}
                self.assertEqual(modified, {f"subjects.a.{attr}"})
                self.assertTrue(compile_scene(output_scene)["ok"])


if __name__ == "__main__":
    unittest.main()
