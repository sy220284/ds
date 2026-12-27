"""Bounded relative artistic instructions, not generated-image assertions."""
from copy import deepcopy
import unittest

from ds.visual_director import build_visual_director


def scene(**overrides):
    base = {
        "framing": "头肩近景",
        "scene": "画边虚化花朵",
        "style": "自然写实摄影",
        "subjects.a.appearance": "一位女生",
        "subjects.a.gaze_expression": "双眼锐利有神",
        "subjects.a.pose": "慵懒姿态",
        "subjects.a.hand_gesture": "指尖轻触下唇",
        "subjects.a.hair": "发丝随风扬起",
        "subjects.a.ornament": "金属发饰",
        "subjects.a.clothing": "叠层丝绸衣襟",
        "subjects.a.skin_tone": "肤色白皙",
        "composition": "非对称构图",
        "light": "伦勃朗光从画面一侧照亮面部",
        "focus": "面部精准对焦",
        "palette": "低饱和冷调",
        "grading": "暗红雾感",
    }
    base.update(overrides)
    return {"profile": "portrait", "goal": "清冷肖像", "fields": {
        k: {"status": "specified", "value": v, "source": "intent:literal"}
        for k, v in base.items() if v is not None}}


class VisualDirectorTests(unittest.TestCase):
    def ready(self, spec):
        result = build_visual_director(spec)
        return [r for r in result["relations"] if r["status"] == "ready"]

    def test_grounded_relationships_and_no_mutation(self):
        original = scene()
        snapshot = deepcopy(original)
        plan = build_visual_director(original)
        self.assertEqual(plan, build_visual_director(original))
        self.assertEqual(original, snapshot)
        ready = self.ready(original)
        self.assertGreaterEqual(len(ready), 3)
        self.assertLessEqual(len(ready), 4)
        self.assertEqual(len({row["id"] for row in plan["relations"]}), len(plan["relations"]))
        for row in ready:
            self.assertGreaterEqual(len({w["path"] for w in row["evidence"]}), 2)
            for witness in row["evidence"]:
                if witness["path"].startswith("fields."):
                    key = witness["path"][7:-6]
                    self.assertEqual(witness["value"], original["fields"][key]["value"])
            self.assertTrue(row["observation"])
            self.assertNotRegex(row["cue"], r"subjects\.|\b[0-9]+EV|窗光|左侧|右侧|红雾在花")
        conditional = [r for r in plan["relations"] if r["status"] == "conditional"]
        self.assertTrue(conditional)
        self.assertTrue(all(r["cue"] is None for r in conditional))

    def test_primary_landmark_blocks_competing_gaze(self):
        original = scene(layout={"anchors": [
            {"id":"figure","subject":"a","label":"人物"},
            {"id":"tower","label":"灯塔","role":"地标完整可辨"}],
            "attention":["tower", "figure"]})
        self.assertEqual(build_visual_director(original)["primary"], "灯塔")
        self.assertFalse(any(r["kind"] == "focus_gesture" for r in self.ready(original)))
        original["goal"] = "第一眼看未知建筑"
        self.assertFalse(self.ready(original))

    def test_same_actor_anchor_priority_is_part_specific(self):
        anchors = [
            {"id": "hand", "subject": "a", "label": "触唇手势", "role": "手部", "box": [.55,.48,.12,.13]},
            {"id": "face", "subject": "a", "label": "面部", "role": "面部", "box": [.25,.14,.48,.42]},
            {"id": "figure", "subject": "a", "label": "人物上半身", "role": "人物上半身", "box": [.12,.1,.76,.8]},
            {"id": "ornament", "subject": "a", "label": "精致发饰", "role": "饰品", "box": [.40,.08,.15,.1]},
        ]
        for anchor_id in ("hand", "ornament"):
            spec = scene(layout={"anchors": deepcopy(anchors), "attention":[anchor_id,"face"]},
                         visual_priority={"anchor": anchor_id})
            plan = build_visual_director(spec)
            self.assertEqual(plan["primary"], next(a["label"] for a in anchors if a["id"] == anchor_id))
            self.assertFalse(any(r["kind"] in {"focus_gesture", "motion_composition", "light_material",
                                               "color_depth"} and r["status"] == "ready"
                                 for r in plan["relations"]))
        # A generic role cannot disguise a specific hand label as a face target.
        ambiguous = deepcopy(anchors)
        ambiguous[0]["role"] = "主体"
        spec = scene(layout={"anchors":ambiguous,"attention":["hand","face"]})
        self.assertFalse(self.ready(spec))
        for anchor_id in ("face","figure"):
            spec = scene(layout={"anchors":deepcopy(anchors),"attention":[anchor_id,"hand"]})
            self.assertTrue(any(r["kind"] == "focus_gesture" for r in self.ready(spec)))

    def test_same_visible_evidence_not_tiered_down(self):
        core = scene()
        core["detail_level"] = "core"
        professional = deepcopy(core)
        professional["detail_level"] = "professional"
        self.assertEqual(build_visual_director(core), build_visual_director(professional))
        self.assertTrue(self.ready(core))

    def test_edge_color_relationship_preserves_authored_accent_intensity(self):
        spec = scene(scene="画边虚化的高饱和鲜红花朵",
                     palette="低饱和冷调；高饱和鲜红花朵作为点色")
        accent = next(r for r in self.ready(spec) if r["id"] == "color.edge-depth")
        self.assertNotIn("低饱和", accent["cue"])
        self.assertIn("保留原有点色强度", accent["cue"])
        self.assertIn("虚实", accent["cue"])
        unbound = next(r for r in self.ready(scene(scene="画边虚化花朵")) if r["id"] == "color.edge-depth")
        self.assertNotIn("低饱和", unbound["cue"])
        self.assertNotIn("高饱和", unbound["cue"])
        self.assertNotIn("点色强度", unbound["cue"])

    def test_authored_loose_hair_shape_relation_without_inventing_wind(self):
        for phrase in ("浓密凌乱飘逸长发", "凌乱飘逸长发", "浓密凌乱飘逸的长发自然垂落"):
            spec = scene(**{"subjects.a.hair":phrase})
            row = next(r for r in self.ready(spec) if r["id"] == "portrait.hair-rhythm")
            self.assertIn("疏密",row["cue"])
            self.assertNotRegex(row["cue"],r"随风|风吹|动势")
            self.assertTrue(any(w["value"] == phrase for w in row["evidence"]))
            self.assertIn("发丝",row["observation"])
        for phrase in ("‘浓密凌乱飘逸长发’", "浓密凌乱飘逸长发？", "不要浓密凌乱飘逸长发",
                       "浓密凌乱飘逸长发图案", "如果浓密凌乱飘逸长发", "普通长发",
                       "浓密凌乱飘逸长发；头发静止"):
            self.assertFalse(any(r["id"] == "portrait.hair-rhythm" for r in
                                 self.ready(scene(**{"subjects.a.hair":phrase}))), phrase)
        spec=scene(**{"subjects.a.hair":"浓密凌乱飘逸长发"},negative="不要发丝；不要风吹头发")
        self.assertFalse(any(r["id"] == "portrait.hair-rhythm" for r in self.ready(spec)))

    def test_negative_crop_and_masking(self):
        hidden = scene(framing={"description":"面部特写", "excluded":["subject:a.eyes", "subject:a.hands", "subject:a.hair", "subject:a.clothing", "subject:a.accessories"]})
        self.assertFalse(any(r["kind"] in {"focus_gesture", "motion_composition", "light_material"} for r in self.ready(hidden)))
        neg = scene(negative="不要风吹头发；不要发饰；不要红雾；不要花朵")
        cue = " ".join(r["cue"] for r in self.ready(neg))
        self.assertNotRegex(cue, "发饰|金属|飘发|发丝原有的动势|红雾|花朵")
        masked = scene(**{"subjects.a.hair":"“发丝随风扬起”", "subjects.a.hand_gesture":"不要触唇", "subjects.a.pose":"是否慵懒？", "subjects.a.gaze_expression":"平静眼神", "focus":None})
        self.assertFalse(any(r["kind"] in {"focus_gesture", "motion_composition"} for r in self.ready(masked)))

    def test_sparse_multi_and_monochrome(self):
        sparse = {"profile":"portrait","goal":"女生", "fields":{"subjects.a.appearance":{"status":"specified","value":"女生"}}}
        self.assertFalse(self.ready(sparse))
        self.assertFalse(self.ready(scene(**{"subjects.b.appearance":"另一人"})))
        mono = scene(style="黑白纪实摄影", palette="纯黑白灰阶")
        self.assertFalse(any(r["kind"] == "color_depth" for r in self.ready(mono)))

    def test_ordinary_relationships_actual_support(self):
        rain = {"profile":"portrait", "goal":"雨夜街口", "fields": {
            k:{"status":"specified","value":v} for k,v in {
                "scene":"雨夜街口", "subjects.a.appearance":"女生",
                "subjects.a.action":"撑透明伞", "subjects.a.head_pose":"回头",
                "light":"霓虹反光"}.items()}}
        ready = self.ready(rain)
        self.assertEqual([r["kind"] for r in ready], ["environment"])
        self.assertIn("伞", ready[0]["cue"])
        self.assertNotIn("地面", ready[0]["cue"])
        rain["fields"]["negative"] = {"status":"specified","value":"不要透明伞"}
        self.assertFalse(self.ready(rain))

    def test_explicit_competing_focus_and_qualitative_contrast(self):
        spec = scene(focus="背景建筑精准对焦")
        self.assertNotIn("focus_gesture", [r["kind"] for r in self.ready(spec)])
        spec = scene(light="高反差明暗对比")
        material = [r for r in self.ready(spec) if r["kind"] == "light_material"]
        self.assertEqual(len(material), 1)
        self.assertNotIn("已声明的光向", material[0]["cue"])
        self.assertNotIn("同一受光方向", material[0]["cue"])

    def test_window_and_monochrome_relations(self):
        spec = scene(scene="老公寓窗边", framing="面部特写", light="小面积主光",
                     **{"subjects.a.gaze":"望向窗外", "subjects.a.head_pose":"侧脸", "focus":None})
        cue = [r["cue"] for r in self.ready(spec) if r["id"] == "environment.window-gaze"]
        self.assertEqual(len(cue), 1)
        self.assertNotIn("窗光", cue[0])  # gaze target is not a proven light source
        spec = scene(scene="混凝土建筑楼梯平台", framing="远景",
                     style="黑白纪实摄影", palette="黑白灰阶", light="斜射阳光",
                     **{"subjects.a.action":"走过平台"})
        self.assertIn("environment.stair-motion", [r["id"] for r in self.ready(spec)])
        spec["goal"] = "深夜"
        self.assertNotIn("environment.stair-motion", [r["id"] for r in self.ready(spec)])

    def test_exclusions_and_conditional_priority_are_not_rendered(self):
        spec = scene(negative="不要锐利眼神；不要触唇；不要吹动发丝；不要任何发饰；不要花朵")
        ready = self.ready(spec)
        self.assertFalse(any(r["kind"] in {"focus_gesture","motion_composition","color_depth"} for r in ready))
        self.assertNotIn("金属", " ".join(r["cue"] for r in ready))
        self.assertFalse(any(r["kind"] == "motion_composition" for r in self.ready(scene(
            **{"subjects.a.hair":"不希望发丝随风扬起"}))))
        spec = scene(visual_priority="未知物件")
        result = build_visual_director(spec)
        self.assertEqual(result["counts"]["ready"], 0)
        self.assertEqual(result["relations"][0]["status"], "conditional")
        self.assertIsNone(result["relations"][0]["cue"])

    def test_unconfirmed_goal_not_ready(self):
        original = scene()
        original["provenance"] = {"intent_review":{"goal":original["goal"],"state":"pending","questions":["待确认"]}}
        self.assertFalse(self.ready(original))


if __name__ == "__main__":
    unittest.main()
