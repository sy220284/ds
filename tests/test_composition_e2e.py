"""Composition workflows through the installed module using only fictional scenes."""

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


HERE = Path(__file__).resolve().parents[1]
EXAMPLES = HERE / "exercises"
ROOT = Path(os.environ.get("DS_LAYOUT_ROOT", HERE))
PORTRAIT = EXAMPLES / "portrait-prompt-golden.json"
SCENE = EXAMPLES / "scene-prompt-golden.json"
SERIES = EXAMPLES / "ten-shot-series-audit.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def field(value):
    return {"value": value, "status": "specified"}


def anchor(name, label, role, box, *, subject=None, keep=True, layer="midground"):
    result = {"id": name, "label": label, "role": role, "box": box, "keep": keep, "layer": layer}
    if subject:
        result["subject"] = subject
    return result


class CompositionE2ETests(unittest.TestCase):
    def run_cli(self, *args, data=None):
        return subprocess.run(
            [sys.executable, "-B", "-m", "ds", *map(str, args)],
            cwd=ROOT, input=None if data is None else json.dumps(data, ensure_ascii=False),
            encoding="utf-8", capture_output=True, timeout=20, check=False,
        )

    def ok(self, *args, data=None, output_json=True):
        command = self.run_cli(*args, *(("--json",) if output_json else ()), data=data)
        self.assertEqual(command.returncode, 0, command.stderr or command.stdout)
        self.assertEqual(command.stderr, "")
        return json.loads(command.stdout) if output_json else command.stdout.rstrip("\n")

    def fail_json(self, *args, data=None):
        command = self.run_cli(*args, "--json", data=data)
        self.assertNotEqual(command.returncode, 0, command.stdout)
        self.assertEqual(command.stderr, "")
        try:
            return json.loads(command.stdout)
        except json.JSONDecodeError as err:
            self.fail(f"expected machine-readable error: {command.stdout!r}; {err}")

    def test_portrait_prompt_reads_as_picture_before_camera_settings(self):
        before = read(PORTRAIT)
        result = self.ok("compile", PORTRAIT)
        self.assertEqual(result["scene"], before)
        self.assertEqual(result["scene"]["profile"], "portrait")
        self.assertEqual(
            [block["id"] for block in result["prompt_blocks"]],
            ["visual_scene", "subjects", "visual_details", "camera", "constraints"],
        )
        # Canonical trace blocks stay compatible, even though the default
        # model-facing prompt now splits several of those coarse groups.
        legacy = self.ok("compile", PORTRAIT, "--prompt-style", "legacy")
        self.assertEqual(legacy, result)
        self.assertEqual(result["prompt_style"], "unified")
        from ds.compiler import compile_scene
        from ds.render.render_service import prepare_render_prompt
        old = prepare_render_prompt(compile_scene(before, strict=True), "legacy", None, historical=True)
        self.assertEqual(old["prompt_blocks"], result["prompt_blocks"])
        for block in result["prompt_blocks"]:
            with self.subTest(block=block["id"]):
                self.assertIn(block["label"], old["prompt"])
                self.assertTrue(block["text"].strip())
        headers = [line.partition("：")[0] for line in result["prompt"].splitlines()]
        self.assertEqual(headers[0], "视觉焦点")
        for header in ("场景", "构图", "光线", "配色", "材质与纹理", "排除项", "必须遵守的精确约束"):
            self.assertIn(header, headers)
        self.assertEqual(
            Counter(path for block in result["prompt_blocks"] for path in block["paths"]),
            Counter(section["path"] for section in result["sections"]),
        )
        prompt = result["prompt"]
        fragments = (
            "临海旧邮局，窄长北窗外有潮湿的石阶",
            "桌沿从左下把目光引到中央摊开的信封",
            "绫推动信纸，岑撑住袋口",
            "窗左的漫射光扫过信封和右手指尖",
            "冷灰蓝铺底",
            "奶油白厚纸平整哑光",
            "信封压痕与手指边缘清楚",
            "3:2",
            "距信封约 2.6 m",
            "无水印",
            "镜头实际焦距50毫米",
            "光圈f/4",
        )
        offsets = [prompt.index(text) for text in fragments]
        for early, late in zip(offsets, offsets[1:]):
            self.assertLess(early, late, prompt)
        self.assertNotIn("synthetic-identity-card", prompt)
        self.assertIn("中等光圈", prompt)
        self.assertLess(prompt.index("材质与纹理："), prompt.index("拍摄参数："))
        exact = {row["path"]:row for row in result["prompt_projection"]["semantic_trace"]
                 if row["precision"] == "literal_required"}
        for path in ("camera.lens_mm", "camera.aperture"):
            record = exact[f"fields.{path}.value"]
            self.assertEqual(record["value"], before["fields"][path]["value"])
            self.assertIn(record["cue"], prompt)
        preview=self.run_cli("compile",PORTRAIT)
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertEqual(preview.stdout.rstrip("\n"),prompt)
        self.assertIn("specification_preview",preview.stderr)
        self.assertIn("--delivery --require-coordination",preview.stderr)

    def test_portrait_prompt_keeps_each_look_and_action_under_its_subject(self):
        expected = read(PORTRAIT)["fields"]
        result = self.ok("compile", PORTRAIT)
        subject_block = next(block for block in result["prompt_blocks"] if block["id"] == "subjects")
        owned = {
            person: [expected[f"subjects.{person}.{name}"]["value"] for name in
                     ("appearance", "hair", "clothing", "pose", "expression", "gaze")]
            for person in ("cen", "ling")
        }
        people = []
        for person, values in owned.items():
            positions = [subject_block["text"].index(text) for text in values]
            self.assertEqual(positions, sorted(positions))
            people.append(positions)
            for name in ("appearance", "hair", "clothing"):
                path = f"subjects.{person}.{name}"
                self.assertTrue(result["scene"]["fields"][path]["locked"])
                self.assertEqual(result["scene"]["fields"][path], expected[path])
        separated = max(people[0]) < min(people[1]) or max(people[1]) < min(people[0])
        self.assertTrue(separated, subject_block["text"])
        # The model-facing lines must also bind each visible look and action
        # to the same actor, not just the coarse internal trace block.
        lines = result["prompt"].splitlines()
        actors = []
        for person in ("cen", "ling"):
            values = {name: expected[f"subjects.{person}.{name}"]["value"] for name in
                      ("appearance", "hair", "clothing", "pose", "gaze", "expression")}
            index = next(i for i, line in enumerate(lines) if values["appearance"] in line)
            header, _, body = lines[index].partition("：")
            self.assertTrue(header.startswith("人物（"), header)
            actor = header.removeprefix("人物（").removesuffix("）")
            actors.append(actor)
            for key, caption in (("appearance", "外貌"), ("hair", "发型"), ("clothing", "服装")):
                self.assertIn(f"保持{caption}：{values[key]}", body)
            for i, (key, caption) in enumerate((("pose", "动作与接触"), ("gaze", "视线"),
                                                 ("expression", "神情")), 1):
                self.assertTrue(lines[index+i].startswith(f"{caption}（{actor}）："))
                self.assertIn(values[key], lines[index+i])
        self.assertEqual(len(set(actors)), 2)

    def test_empty_scene_omits_empty_people_block_and_keeps_story_to_settings_flow(self):
        result = self.ok("compile", SCENE)
        self.assertEqual(result["scene"], read(SCENE))
        self.assertEqual(
            [block["id"] for block in result["prompt_blocks"]],
            ["visual_scene", "visual_details", "camera", "constraints"],
        )
        prompt = result["prompt"]
        fragments = (
            "横向大远景，排水槽的近端不裁断",
            "左窗灰天柔光",
            "玻璃门呈极淡青绿",
            "21:9",
            "不出现人物",
            "镜头实际焦距28毫米",
            "光圈f/8",
        )
        indices = [prompt.index(fragment) for fragment in fragments]
        self.assertEqual(indices, sorted(indices))
        self.assertNotIn("主体 ling", prompt)
        self.assertFalse(any(line.startswith(("人物：", "人物（")) for line in prompt.splitlines()))
        self.assertLess(prompt.index("材质与纹理："), prompt.index("拍摄参数："))
        exact={row["path"]:row["value"] for row in result["prompt_projection"]["semantic_trace"]
               if row["precision"]=="literal_required"}
        self.assertEqual(exact["fields.camera.lens_mm.value"], 28)
        self.assertEqual(exact["fields.camera.aperture.value"], 8)

    def test_vertical_reframe_preserves_required_positions_and_identity_fields(self):
        source = read(PORTRAIT)
        source["fields"]["composition"] = field("信封位于两个人之间，画框中央略偏下。")
        source["fields"]["layout"] = field({
            "anchors": [
                anchor("ling-face", "绫的脸", "subject", [.40, .20, .08, .25], subject="ling"),
                anchor("cen-face", "岑的脸", "subject", [.53, .22, .06, .22], subject="cen"),
                anchor("envelope", "靛蓝邮戳信封", "focal", [.45, .57, .10, .14]),
                anchor("far-shelf", "边角的信格", "background", [.82, .06, .07, .1], keep=False, layer="background"),
            ],
            "safe": {"left": .06, "right": .06, "top": .06, "bottom": .06},
        })
        output = self.ok("reframe", "-", "--ratio", "9:16", data=source)
        self.assertEqual(output["profile"], "portrait")
        fields = output["fields"]
        self.assertEqual(fields["aspect_ratio"]["value"], "9:16")
        anchors = {item["id"]: item for item in fields["layout"]["value"]["anchors"]}
        self.assertEqual(set(anchors), {"ling-face", "cen-face", "envelope"})
        self.assertEqual([anchors[k]["subject"] for k in ("ling-face", "cen-face")], ["ling", "cen"])
        for name, item in anchors.items():
            with self.subTest(anchor=name):
                x, y, w, h = item["box"]
                self.assertGreaterEqual(x, .06 - 1e-7)
                self.assertGreaterEqual(y, .06 - 1e-7)
                self.assertLessEqual(x + w, .94 + 1e-7)
                self.assertLessEqual(y + h, .94 + 1e-7)
        self.assertGreater(anchors["envelope"]["box"][2], .10)
        for path, record in source["fields"].items():
            if path not in ("aspect_ratio", "layout"):
                self.assertEqual(fields[path], record, path)
        compiled = self.ok("compile", "-", data=output)
        self.assertIn("靛蓝邮戳信封", compiled["prompt"])
        self.assertIn("9:16", compiled["prompt"])
        blocks = {block["id"]: block for block in compiled["prompt_blocks"]}
        opening = blocks["visual_scene"]
        parameters = blocks["camera"]
        self.assertIn("靛蓝邮戳信封", opening["text"])
        self.assertNotIn("%", opening["text"])
        self.assertNotIn("画面左上角为原点", opening["text"])
        self.assertNotIn("layout", opening["paths"])
        self.assertIn("layout", parameters["paths"])
        self.assertIn("画面左上角为原点", parameters["text"])
        self.assertIn("必须保留的元素遵守安全留边", parameters["text"])
        prompt=compiled["prompt"]
        self.assertIn("\n布局与保护：", prompt)
        self.assertIn("必保元素不得侵入", prompt)
        self.assertLess(prompt.index("布局与保护："), prompt.index("拍摄参数："))
        self.assertLess(prompt.index("拍摄参数："), prompt.index("必须遵守的精确约束："))
        self.assertNotIn("边角的信格", prompt)
        trace=compiled["prompt_projection"]["semantic_trace"]
        for i, item in enumerate(fields["layout"]["value"]["anchors"]):
            path=f"fields.layout.value.anchors.{i}.box"
            rows=[row for row in trace if row["path"]==path and row["precision"]=="literal_required"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["value"], item["box"])
            self.assertIn(item["label"], rows[0]["cue"])
            self.assertIn(rows[0]["cue"], prompt)
        safe=next(row for row in trace if row["path"]=="fields.layout.value.safe"
                  and row["precision"]=="literal_required")
        self.assertEqual(safe["value"], fields["layout"]["value"]["safe"])
        self.assertIn(safe["cue"], prompt)
        self.assertEqual(len([k for k, v in fields.items() if v.get("locked")]), 6)

    def test_reframe_does_not_crop_two_separated_required_faces(self):
        source = read(PORTRAIT)
        source["fields"]["layout"] = field({
            "anchors": [
                anchor("ling-face", "绫的脸", "subject", [.02, .2, .10, .20], subject="ling"),
                anchor("cen-face", "岑的脸", "subject", [.85, .2, .10, .20], subject="cen"),
            ],
        })
        error = self.fail_json("reframe", "-", "--ratio", "9:16", data=source)
        self.assertFalse(error["ok"])
        self.assertEqual(error["error"]["code"], "REFRAME_NO_SAFE_CROP")
        self.assertNotIn("scene", error)

    def test_reframe_previews_stale_horizontal_text_and_requires_an_explicit_edit(self):
        source = read(PORTRAIT)
        source["fields"]["composition"] = field("两张脸与信封在正中央，桌沿斜向引入。")
        source["fields"]["framing"] = field("横幅双人中景，脸和信封都完整入画。")
        source["fields"]["layout"] = field({
            "anchors": [
                anchor("ling-face", "绫的脸", "subject", [.4, .2, .11, .2], subject="ling"),
                anchor("cen-face", "岑的脸", "subject", [.52, .19, .11, .2], subject="cen"),
            ],
        })
        args = ("reframe", "-", "--ratio", "9:16")
        plan = self.ok(*args, "--plan", data=source)
        self.assertTrue(any(
            warning["code"] == "REFRAME_ORIENTATION_TEXT" and warning["path"] == "fields.framing"
            for warning in plan["warnings"]
        ), plan["warnings"])
        self.assertEqual(plan["scene"]["fields"]["framing"], source["fields"]["framing"])
        refused = self.fail_json(*args, data=source)
        self.assertEqual(refused["error"]["code"], "reframe_orientation_text")
        self.assertNotIn("scene", refused)

        replacement = "竖幅双人中景，脸和信封都完整入画。"
        changed = self.ok(*args, "--framing", replacement, data=source)
        self.assertEqual(changed["fields"]["framing"]["value"], replacement)
        compiled = self.ok("compile", "-", data=changed)
        self.assertNotIn("横幅", compiled["prompt"])
        self.assertIn("9:16", compiled["prompt"])

        source["fields"]["framing"]["locked"] = True
        refused = self.fail_json(*args, "--framing", replacement, data=source)
        self.assertEqual(refused["error"]["code"], "locked_field")
        locked_plan = self.ok(*args, "--plan", data=source)
        self.assertEqual(locked_plan["scene"]["fields"]["framing"], source["fields"]["framing"])
        self.assertTrue(locked_plan["scene"]["fields"]["framing"]["locked"])

    def test_ten_shot_audit_detects_reframing_and_ignores_only_background_changes(self):
        data = read(SERIES)
        self.assertEqual(len(data), 10)
        result = self.ok("audit-series", SERIES)
        self.assertTrue(result["ok"])
        self.assertEqual(result["summary"]["total_pairs"], 45)
        self.assertEqual(len(result["pairs"]), 45)
        pairs = {(pair["left"], pair["right"]): pair for pair in result["pairs"]}
        exact = pairs[0, 1]
        self.assertEqual(exact["kind"], "exact")
        self.assertEqual(exact["confidence"], "textual_heuristic")
        self.assertNotIn("scene", exact["compared_dimensions"])
        self.assertNotIn("style", exact["compared_dimensions"])
        self.assertTrue(exact["suggested_axes"])
        relative = pairs[0, 2]
        self.assertEqual(relative["kind"], "near")
        self.assertIn("pose", relative["changed_dimensions"])
        for i in range(3, 10):
            with self.subTest(shot=i + 1):
                self.assertEqual(pairs[0, i]["kind"], "distinct")
        self.assertEqual(len({shot["fields"]["scene"]["value"] for shot in data}), 10)
        self.assertEqual(len({shot["fields"]["subjects.ling.appearance"]["value"] for shot in data}), 1)
        self.assertEqual(len({shot["fields"]["subjects.cen.hair"]["value"] for shot in data}), 1)

    def test_all_148_parameterized_methods_are_still_listed(self):
        result = self.ok("method", "list")
        original = [item for item in result if int(item["category"]) <= 20]
        self.assertEqual(len(original), 148)
        self.assertEqual(len({item["id"] for item in result}), len(result))


if __name__ == "__main__":
    unittest.main()
