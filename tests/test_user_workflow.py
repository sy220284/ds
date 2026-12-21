"""Offline user journeys against the public process interface, using synthetic scenes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(os.environ.get("DS_TEST_ROOT", Path(__file__).resolve().parents[1]))

COMPOSITIONS = (
    "公交站立柱在画面左侧，前景栏杆斜向引到人",
    "透过车窗形成双层框景，人物在里层窗沿下方",
    "屋檐横线压低上边界，右侧留出沿街纵深",
    "湿地倒影主导前景，人物轮廓靠近画面中轴",
    "人物在画面右侧，人行道消失点在左上侧",
)
POSES = (
    "右手接伞柄，身体半转向站台内侧",
    "左脚承重，抬右袖擦掉伞缘落下的水珠",
    "前倾侧身探出遮雨棚，左手将伞贴在肩后",
)
LOCKED = {
    "subjects.ning.appearance": "椭圆脸、左眉尾一点棕色小痣",
    "subjects.ning.hair": "低束深栗色长发，右耳前一绺松散发丝",
    "subjects.ning.clothing": "杏色棉斜纹外套，右衣袋露出靛蓝包边",
}
SECOND = {
    "appearance": "方脸、右颊有浅酒窝",
    "hair": "黑色长直发，银色发卡别在左侧",
    "clothing": "墨绿防水夹克，袖口有一圈灰边",
    "pose": "晴左手托伞面，腕部稍屈",
    "expression": "晴眉尖上提，嘴唇微张",
    "gaze": "晴看着宁的食指和伞柄接触点",
}


def field(value, status="specified", **extra):
    return {"value": value, "status": status, **extra}


def portrait():
    fields = {
        "scene": field("夏末雨后的临街公交站"),
        "composition": field(COMPOSITIONS[0], "variable"),
        "framing": field("中景，双手和伞柄都在画内"),
        "aspect_ratio": field("3:2"),
        "palette": field("冷灰占大面，杏色只落在衣领与袖口"),
        "style": field("细颗粒自然纪实摄影"),
        "light": field("左上阴天天光照亮伞沿，右脸留自然暗面"),
        "aesthetics": field("克制的纪实感，保留雨后街面的层次"),
        "material": field("棉斜纹吸光，半湿尼龙伞面有窄亮斑"),
        "texture": field("看清袖口交织纹与倒影边缘的细小水纹"),
        "camera.lens_mm": field(50),
        "camera.angle": field("机位略低于人物视线，水平不倾斜"),
        "subjects.ning.pose": field(POSES[0], "variable"),
        "subjects.ning.expression": field("嘴角略抬，眉间放松"),
        "subjects.ning.gaze": field("视线落在伞柄而非相机"),
    }
    for path, value in LOCKED.items():
        fields[path] = field(value, locked=True, source="synthetic.identity-card")
    return {
        "schema_version": 1,
        "goal": "让观者先看到交伞动作，再注意雨后车窗的反光",
        "profile": "portrait",
        "fields": fields,
    }


class CLIUserWorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="ds-user-flow-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write(self, name, data):
        file = self.directory / name
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return file

    def cli(self, *args, hash_seed="301"):
        return subprocess.run(
            [sys.executable, "-B", "-m", "ds", *map(str, args)],
            cwd=PROJECT_ROOT,
            env={**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONUTF8": "1"},
            encoding="utf-8",
            capture_output=True,
            timeout=15,
            check=False,
        )

    def good(self, *args, **kwargs):
        result = self.cli(*args, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result

    def bad(self, *args):
        result = self.cli(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr + result.stdout)
        return result

    def bad_json(self, *args):
        result = self.bad(*args, "--json")
        self.assertEqual(result.stderr, "", result.stderr)
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"expected a JSON error object: {result.stdout!r} ({exc})")

    def test_missing_lighting_blocks_strict_validate_and_prompt(self):
        spec = portrait()
        del spec["fields"]["light"]
        scene = self.write("missing-light.json", spec)
        for args in (("validate", scene, "--strict"), ("compile", scene)):
            with self.subTest(command=args[0]):
                payload = self.bad_json(*args)
                self.assertFalse(payload["ok"])
                self.assertIn("light", payload["coverage"]["missing"])
                self.assertTrue(
                    any(issue["path"] == "light" and issue["severity"] == "error"
                        for issue in payload["issues"])
                )
                self.assertFalse(payload.get("prompt"))

    def test_ten_distinct_standalone_prompts_preserve_identity_and_details(self):
        spec = portrait()
        scene = self.write("rainy-station.json", spec)
        options = self.write(
            "options.json",
            {"composition": list(COMPOSITIONS) + [COMPOSITIONS[0]], "subjects.ning.pose": list(POSES)},
        )
        args = ("variants", scene, "--options", options, "--count", 10, "--seed", 813, "--json")
        result = self.good(*args)
        items = json.loads(result.stdout)
        self.assertEqual(len(items), 10)
        choices = set()
        prompts = set()
        for index, item in enumerate(items):
            fields = item["fields"]
            for path in LOCKED:
                self.assertEqual(fields[path], spec["fields"][path], path)
            composition = fields["composition"]["value"]
            pose = fields["subjects.ning.pose"]["value"]
            self.assertIn(composition, COMPOSITIONS)
            self.assertIn(pose, POSES)
            choices.add((composition, pose))
            standalone = self.write(f"shot-{index}.json", item)
            exported = json.loads(self.good("compile", standalone, "--json").stdout)
            self.assertTrue(exported["ok"])
            prompt = exported["prompt"]
            for detail in [
                spec["goal"], composition, pose, *LOCKED.values(), "50",
                *(spec["fields"][key]["value"] for key in (
                    "scene", "framing", "aspect_ratio", "palette", "style", "light", "aesthetics",
                    "material", "texture", "camera.angle", "subjects.ning.expression",
                    "subjects.ning.gaze",
                )),
            ]:
                self.assertIn(detail, prompt)
            if index == 0:
                self.assertEqual(self.good("compile", standalone).stdout.rstrip("\n"), prompt)
            prompts.add(prompt)
        self.assertEqual(len(choices), 10)
        self.assertEqual(len(prompts), 10)
        self.assertNotIn((COMPOSITIONS[0], POSES[0]), choices)
        self.assertGreaterEqual(len({c for c, _ in choices}), 4)
        self.assertEqual(len({p for _, p in choices}), 3)
        self.assertEqual(json.loads(scene.read_text(encoding="utf-8")), spec)

    def test_seeded_order_is_reproducible_across_processes_and_option_key_order(self):
        scene = self.write("scene.json", portrait())
        options = {"composition": list(COMPOSITIONS), "subjects.ning.pose": list(POSES)}
        ordered = self.write("options.json", options)
        reversed_order = self.write("reversed.json", dict(reversed(list(options.items()))))

        def generate(path, process_seed):
            return self.good(
                "variants", scene, "--options", path, "--count", 10, "--seed", 813,
                "--json", hash_seed=process_seed,
            ).stdout

        self.assertEqual(generate(ordered, "331"), generate(reversed_order, "271"))

    def test_locked_identity_hair_and_wardrobe_reject_batch_patch(self):
        spec = portrait()
        scene = self.write("locked.json", spec)
        for path in LOCKED:
            with self.subTest(path=path):
                changes = self.write("changes.json", {"composition": COMPOSITIONS[1], path: "误改"})
                error = self.bad_json("revise", scene, "--changes", changes)["error"]
                self.assertEqual(error["code"], "locked_field")
                self.assertEqual(error["path"], path)
                self.assertEqual(json.loads(scene.read_text(encoding="utf-8")), spec)

    def test_declared_continuity_lock_cannot_contradict_editable_field(self):
        spec = portrait()
        spec["fields"]["continuity"] = field({"locked_fields": ["composition"]})
        scene = self.write("contradictory-continuity.json", spec)
        payload = self.bad_json("validate", scene, "--strict")
        self.assertTrue(
            any(issue["path"] == "continuity" and issue["severity"] == "error"
                for issue in payload["issues"])
        )

    def test_series_options_cannot_modify_a_lock(self):
        scene = self.write("locked.json", portrait())
        options = self.write("bad-options.json", {"subjects.ning.hair": ["寸头"]})
        error = self.bad_json(
            "variants", scene, "--options", options, "--count", 1, "--seed", 813,
        )["error"]
        self.assertEqual(error["code"], "non_variable_axis")
        self.assertEqual(error["path"], "subjects.ning.hair")

    def test_reference_metadata_is_preserved_without_becoming_prompt_or_file_access(self):
        spec = portrait()
        missing_image = self.directory / "synthetic-image-not-present.jpg"
        spec["refs"] = [{
            "id": "synthetic-identity",
            "role": "identity",
            "subject": "ning",
            "path": str(missing_image),
            "note": "机器端独立传给生图工具",
        }]
        source = self.write("reference-metadata.json", spec)
        compiled = json.loads(self.good("compile", source, "--json").stdout)
        self.assertEqual(compiled["scene"]["refs"], spec["refs"])
        self.assertNotIn(str(missing_image), compiled["prompt"])
        self.assertNotIn(spec["refs"][0]["note"], compiled["prompt"])
        self.assertFalse(missing_image.exists())

    def test_prompt_limit_errors_without_returning_a_truncated_prompt(self):
        expected_ending = "保留湿伞柄顶端极窄的水线"
        spec = portrait()
        spec["fields"]["post"] = field("保留横向木纹和湿气层次。" * 300 + expected_ending)
        scene = self.write("detail.json", spec)
        full = self.good("compile", scene).stdout.rstrip("\n")
        self.assertIn(expected_ending, full)
        self.assertGreater(len(full), 3000)
        diagnostic = self.bad_json("compile", scene, "--max-chars", 3000)
        self.assertFalse(diagnostic.get("prompt"))
        self.assertEqual(diagnostic["error"]["code"], "prompt_too_long")
        self.assertEqual(diagnostic["error"]["actual"], len(full))

    def test_numeric_subject_id_can_compile_then_revise(self):
        spec = portrait()
        spec["fields"] = {
            path.replace("subjects.ning.", "subjects.01."): entry
            for path, entry in spec["fields"].items()
        }
        scene = self.write("numeric-subject-id.json", spec)
        changes = self.write("pose-edit.json", {"subjects.01.pose": POSES[1]})
        compiled = json.loads(self.good("compile", scene, "--json").stdout)
        self.assertIn(LOCKED["subjects.ning.appearance"], compiled["prompt"])
        revised = json.loads(self.good("revise", scene, "--changes", changes, "--json").stdout)
        self.assertEqual(revised["fields"]["subjects.01.pose"]["value"], POSES[1])
        self.assertEqual(revised["fields"]["subjects.01.hair"], spec["fields"]["subjects.01.hair"])

    def test_diff_shows_only_the_intended_edit(self):
        spec = portrait()
        scene = self.write("original.json", spec)
        changes = self.write("changes.json", {"composition": COMPOSITIONS[1]})
        revised = json.loads(self.good("revise", scene, "--changes", changes, "--json").stdout)
        revised_file = self.write("revised.json", revised)
        result = json.loads(self.good("diff", scene, revised_file, "--json").stdout)
        self.assertEqual(result, [{
            "path": "composition",
            "before": field(COMPOSITIONS[0], "variable"),
            "after": field(COMPOSITIONS[1], "variable"),
        }])

    def test_dual_subject_values_are_scoped_to_the_right_person(self):
        spec = portrait()
        for attr, value in SECOND.items():
            spec["fields"][f"subjects.qing.{attr}"] = field(value)
        spec["fields"]["interaction"] = field({
            "participants": ["qing", "ning"],
            "description": "晴托住伞上缘，宁右手接住伞柄，两人尚未松手",
        })
        dual = self.write("dual.json", spec)
        payload = json.loads(self.good("compile", dual, "--json").stdout)
        sections = {section["path"]: section for section in payload["sections"]}
        for attr, qing_value in SECOND.items():
            qing_path = f"subjects.qing.{attr}"
            ning_path = f"subjects.ning.{attr}"
            ning_value = spec["fields"][ning_path]["value"]
            self.assertIn(qing_value, sections[qing_path]["text"])
            self.assertNotIn(ning_value, sections[qing_path]["text"])
            self.assertIn(ning_value, sections[ning_path]["text"])
            self.assertNotIn(qing_value, sections[ning_path]["text"])
            self.assertIn(qing_value, payload["prompt"])
        self.assertIn("晴托住伞上缘，宁右手接住伞柄，两人尚未松手", payload["prompt"])

    def test_dual_subject_cannot_compile_with_unbound_participant(self):
        spec = portrait()
        for attr, value in SECOND.items():
            spec["fields"][f"subjects.qing.{attr}"] = field(value)
        spec["fields"]["interaction"] = field({
            "participants": ["ning", "not_in_scene"],
            "description": "交换雨伞",
        })
        errors = self.bad_json("compile", self.write("unbound.json", spec))["issues"]
        self.assertTrue(any(issue["path"] == "interaction" for issue in errors))

    def test_malformed_json_and_wrong_root_fail_without_traceback(self):
        truncated = self.directory / "truncated.json"
        truncated.write_text('{"schema_version": 1, "fields":', encoding="utf-8")
        wrong_root = self.write("array.json", [portrait()])
        for case in (truncated, wrong_root):
            with self.subTest(case=case.name):
                payload = self.bad_json("compile", case)
                self.assertFalse(payload["ok"])
                self.assertFalse(payload.get("prompt"))
                self.assertEqual(payload["error"]["code"], "invalid_json")


if __name__ == "__main__":
    unittest.main()
