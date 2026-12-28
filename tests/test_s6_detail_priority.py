"""Source-grounded detail tiers and reading-order projection, using real CLI."""
from copy import deepcopy
import json
import unittest

from tests.test_s6_projection_cleanup import cli


def candidate(brief):
    report = cli("create", brief, "--count", "1")
    return report["options"][0]


class DetailAndPriority(unittest.TestCase):
    def test_skin_detail_is_proportional_to_visible_subject_scope(self):
        whole = candidate("女生在车站，全身")
        thigh = candidate("女生在车站，人物七分身")
        waist = candidate("女生在车站，半身")
        close = candidate("女生在车站，面部特写")
        head = candidate("女生在车站，头肩近景")
        for option in (whole, thigh, waist, close, head):
            field = option["scene"]["fields"]["subjects.a.skin_finish"]
            self.assertEqual(field["source"], "default:atlas-quality-v1")
            self.assertIn("肤色均匀", field["value"])
            self.assertIn("不主动新增局部标记", field["value"])
            self.assertIn(field["value"], option["prompt"])
        self.assertNotIn("毛孔", whole["prompt"])
        for option in (thigh, waist):
            self.assertNotIn("毛孔", option["prompt"])
            self.assertIn("低反差的自然肤质纹理", option["prompt"])
            self.assertIn("不磨皮", option["prompt"])
        self.assertIn("细小毛孔低反差可辨", close["prompt"])
        self.assertIn("细小毛孔低反差可辨", head["prompt"])
        self.assertNotIn("肤质纹理", candidate("女生在海边灯塔旁，远景，人物占画高15%")["prompt"])

    def test_author_skin_detail_not_replaced(self):
        option = candidate("女生在车站，半身")
        scene = deepcopy(option["scene"])
        scene["fields"]["subjects.a.skin_finish"] = {
            "status":"specified", "source":"user", "locked":True,
            "value":"面颊的自然毛孔和鼻梁皮肤细纹清楚可辨"
        }
        result = cli("compile", "-", "--delivery", data=json.dumps(scene, ensure_ascii=False))
        self.assertIn("保持皮肤微质感：面颊的自然毛孔和鼻梁皮肤细纹清楚可辨", result["prompt"])
        self.assertEqual(result["scene"]["fields"]["subjects.a.skin_finish"],
                         scene["fields"]["subjects.a.skin_finish"])

    def test_explicit_shot_revision_retires_only_stale_automatic_skin_detail(self):
        from test_atlas_default_lifecycle import edits
        original = candidate("女生在车站，面部特写")["scene"]
        waist = candidate("女生在车站，半身")["scene"]
        changes = {"goal": waist["goal"], "framing": waist["fields"]["framing"]["value"],
                   "layout": waist["fields"]["layout"]["value"]}
        key = "subjects.a.skin_finish"
        code, revised = edits(original, changes=changes)
        self.assertEqual(code, 0, revised)
        self.assertNotIn(key, revised["fields"])
        self.assertIn("细小毛孔", original["fields"][key]["value"])
        # The exact same high-detail instruction is valid as an author's
        # declared choice, never retired solely because the shot changes.
        locked = deepcopy(original)
        locked["fields"][key]["locked"] = True
        code, revised = edits(locked, changes=changes)
        self.assertEqual(code, 0, revised)
        self.assertEqual(revised["fields"][key], locked["fields"][key])

    def test_layout_description_matches_actual_first_read_without_rewriting_indices(self):
        environment = candidate("女生在海边灯塔旁，远景，人物占画高15%")
        portrait = candidate("女生在海边灯塔旁，全身，人物为主")
        for option, priority, other in ((environment,"灯塔","人物全身"),(portrait,"人物全身","灯塔")):
            scene = option["scene"]
            layout = scene["fields"]["layout"]["value"]
            names = {anchor["id"]:anchor["label"] for anchor in layout["anchors"]}
            self.assertEqual(names[layout["attention"][0]], priority)
            result = cli("compile", "-", "--delivery", data=json.dumps(scene, ensure_ascii=False))
            self.assertEqual(result["scene"]["fields"]["layout"], scene["fields"]["layout"])
            row = next(line for line in result["prompt"].splitlines() if line.startswith("布局与保护："))
            self.assertTrue(row.startswith("布局与保护："+priority+"："), row)
            self.assertIn(other+"：", row)
            self.assertIn("人物全身和灯塔轮廓不重叠", row)
            traces = {r["path"]:r["value"] for r in result["prompt_projection"]["semantic_trace"]}
            for index, anchor in enumerate(layout["anchors"]):
                self.assertEqual(traces[f"fields.layout.value.anchors.{index}.box"], anchor["box"])
            self.assertEqual(option["prompt"], result["prompt"])
        self.assertIn("人物占画高15%", environment["prompt"])

    def test_only_redundant_secondary_margin_comparator_is_omitted(self):
        option = candidate("女生在海边灯塔旁，远景，人物占画高15%")
        scene = option["scene"]
        prompt = option["prompt"]
        row = next(line for line in prompt.splitlines() if line.startswith("布局与保护："))
        primary, secondary = row.split("；人物全身：", 1)
        self.assertIn("上方少量空间、下方较宽空间，上方留边少于下方", primary)
        self.assertIn("上方大面积留空、下方较宽空间", secondary)
        self.assertNotIn("上方留边多于下方", secondary)
        # Manual layout is a hard contract: no compacting its margin details.
        authored = deepcopy(scene)
        authored["fields"]["layout"]["source"] = "user"
        rendered = cli("compile", "-", "--delivery", data=json.dumps(authored, ensure_ascii=False))
        self.assertIn("上方留边多于下方", rendered["prompt"])
        self.assertIn("人物占画高15%", rendered["prompt"])

    def test_reordered_prompt_still_replays_admitted_layout(self):
        from ds.frame_review import frame_review_plan
        scene = candidate("女生在海边灯塔旁，远景，人物占画高15%")["scene"]
        receipt=cli("compile","-","--delivery","--handoff",data=json.dumps(scene,ensure_ascii=False))
        review=frame_review_plan(scene,handoff=receipt)
        self.assertTrue(review["handoff_admission"]["prompt_replayed"])
        self.assertEqual(receipt["actual_image"], "not_inspected")
