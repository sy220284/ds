"""Test bounded lower-frame contradictions with authored scenes and the actual CLI."""
from copy import deepcopy
import json
import subprocess
import sys
import unittest

from ds.compiler import compile_scene
from test_compiler import field
from test_composition_guards import portrait

CROP = "COHERENCE_CROP_VISIBILITY_CONFLICT"
RISK = "COHERENCE_CROP_READABILITY_WARNING"


def guard_issues(spec):
    return [issue for issue in compile_scene(spec)["issues"] if issue["code"] in (CROP, RISK)]


def tight(spec):
    spec["fields"]["framing"] = field("胸上中近景，关键动作和手保留")
    return spec


def anchor(identity, **extra):
    return {"id": identity, "label": "虚构锚点", "role": "prop", "box": [.1, .2, .1, .1], **extra}


class LowerFrameGuards(unittest.TestCase):
    def test_reproduce_coat_and_crosswalk_examples_as_advisories(self):
        for goal, composition, pose, evidence in (
            ("一位成年人刚把外套下摆拉平，让剪裁自己说明质感",
             "人物偏右，左侧留出落地衣摆的展开空间，不做商品海报。",
             "身体微转，左手捏住衣摆前缘", "composition"),
            ("过街前重新确认方向，纸折痕还翘着",
             "路面斜线从画边指向人物脚下，地图轮廓压住一处纯色。",
             "单脚停在路沿内侧，双手折合地图", "subjects.a.pose"),
        ):
            with self.subTest(goal=goal):
                spec = tight(portrait())
                spec["goal"] = goal
                spec["fields"].update(composition=field(composition), **{"subjects.a.pose": field(pose)})
                result = compile_scene(spec)
                self.assertTrue(result["ok"], result["issues"])
                issues = guard_issues(spec)
                self.assertEqual([(row["code"], row["severity"]) for row in issues], [(RISK,"warning")])
                self.assertIn(evidence, issues[0]["related_paths"])

    def test_explicit_lower_body_and_long_garment_requirements_block(self):
        for identity in ("long_coat_hem", "full_long_garment_length", "subjects.a.feet", "foot_ground_contact", "curb_contact"):
            with self.subTest(identity=identity):
                spec = tight(portrait())
                spec["fields"]["subjects.a.clothing"] = field({"description": "灰色长外套", "must_show": [identity]})
                before = deepcopy(spec)
                result = compile_scene(spec)
                self.assertFalse(result["ok"])
                self.assertIsNone(result["prompt"])
                issue = next(row for row in result["issues"] if row["code"] == CROP)
                self.assertIn("subjects.a.clothing.must_show", issue["related_paths"])
                self.assertEqual(spec, before)

    def test_typed_upper_body_shot_no_feet_but_unqualified_hem_only_warns(self):
        spec = portrait()
        spec["fields"]["framing"] = field({"shot":"upper_body", "visible":["full_garment_length"]})
        self.assertEqual([i["code"] for i in guard_issues(spec)], [RISK])
        spec["fields"]["framing"]["value"]["visible"] = ["road_curb", "map-at-chest"]
        self.assertEqual(guard_issues(spec), [])
        spec["fields"]["framing"]["value"]["visible"].append("left-foot")
        self.assertEqual([i["code"] for i in guard_issues(spec)], [CROP])

    def test_exact_excluded_prop_and_explicit_anchor_keep_attention(self):
        for source in ("must_show", "keep", "attention"):
            with self.subTest(source=source):
                spec = portrait()
                spec["fields"]["framing"] = field({"shot":"中景", "excluded":["map-fold"]})
                if source == "must_show":
                    spec["fields"]["composition"] = field({"description":"地图折痕", "must_show":["map-fold"]})
                elif source == "keep":
                    spec["fields"]["layout"] = field({"anchors":[anchor("map-fold", keep=True)]})
                else:
                    spec["fields"]["layout"] = field({"anchors":[anchor("map-fold", keep=False)], "attention":["map-fold"]})
                result=compile_scene(spec)
                expected = CROP if source == "must_show" else "FRAMING_LAYOUT_CONFLICT"
                self.assertIn(expected,[i["code"] for i in result["issues"]])
                self.assertFalse(result["ok"])
                spec["fields"]["framing"]["value"]["excluded"]=["map"]
                self.assertEqual(guard_issues(spec),[])

    def test_literal_crop_and_body_scope_do_not_match_other_actor_or_side(self):
        spec=portrait()
        spec["fields"]["subjects.a.pose"] = field({"description":"踩在地上","must_show":["left-foot"]})
        for excluded in (["subjects.b.left_foot"], ["subjects.a.right_foot"]):
            spec["fields"]["framing"]=field({"excluded":excluded})
            self.assertEqual(guard_issues(spec),[])
        spec["fields"]["framing"]=field("中景")
        spec["fields"]["negative"]=field("裁掉左脚。")
        self.assertEqual([i["code"] for i in guard_issues(spec)],[CROP])

    def test_explicit_short_clause_matches_only_closed_vocabulary(self):
        spec=tight(portrait())
        spec["fields"]["composition"]=field("落地衣摆必须入画。")
        self.assertEqual([i["code"] for i in guard_issues(spec)],[CROP])
        spec["fields"]["composition"]=field("海报上写『落地衣摆必须入画。』")
        self.assertEqual(guard_issues(spec),[])

    def test_ambiguous_or_non_required_text_does_not_claim_physical_conflict(self):
        for framing, composition in (
            ("中近景", "落地衣摆必须入画"),
            ("胸上中近景", "背景里有远处路沿、路面和街灯"),
            ("胸上中近景", "招牌写『路面斜线从画边指向人物脚下』"),
            ("胸上中近景", "如果路面斜线从画边指向人物脚下，则更换角度"),
            ("先胸上中近景再切全身", "双脚必须入画"),
            ("胸上中近景？", "双脚必须入画"),
            ("宽画幅3:2", "落地衣摆必须入画"),
        ):
            with self.subTest(framing=framing, composition=composition):
                spec=portrait()
                spec["fields"].update(framing=field(framing),composition=field(composition))
                self.assertEqual(guard_issues(spec),[])

    def test_legacy_layout_contract_keeps_its_own_existing_error(self):
        spec=portrait()
        spec["fields"]["layout"] = field({"anchors":[anchor("pavement-distant")]})
        spec["fields"]["framing"] = field({"shot":"胸上中近景","excluded":["pavement-distant"]})
        result = compile_scene(spec)
        self.assertEqual([row["code"] for row in result["issues"]], ["FRAMING_LAYOUT_CONFLICT"])

    def test_actual_cli_blocks_authored_conflict_and_warns_for_hint(self):
        spec=tight(portrait())
        for composition, status, code in (
            ("路面斜线从画边指向人物脚下，地图轮廓压住一处纯色。",0,RISK),
            ({"description":"脚接地","must_show":["foot-ground-contact"]},2,CROP),
        ):
            spec["fields"]["composition"]=field(composition)
            run=subprocess.run([sys.executable,"-m","ds","compile","-","--json"],input=json.dumps(spec),
                               text=True,capture_output=True)
            self.assertEqual(run.returncode,status,run.stderr)
            result=json.loads(run.stdout)
            self.assertIn(code,[row["code"] for row in result["issues"]])
            self.assertEqual(result["prompt"] is None, bool(status))

    def test_chinese_typed_prop_matches_exactly_without_paraphrase(self):
        spec=portrait()
        spec["fields"]["composition"]=field({"description":"纸地图边缘","must_show":["地图折痕"]})
        spec["fields"]["framing"]=field({"excluded":["地图"]})
        self.assertEqual(guard_issues(spec),[])
        spec["fields"]["framing"]["value"]["excluded"]=["地图折痕"]
        self.assertEqual([i["code"] for i in guard_issues(spec)],[CROP])

    def test_upper_body_token_exact_alias_and_bound_foot_anchor(self):
        spec=portrait()
        spec["fields"]["framing"]=field({"shot":"chest-up"})
        spec["fields"]["layout"]=field({"anchors":[anchor("a-left-foot",keep=True,subject="a")]})
        issues=guard_issues(spec)
        self.assertEqual([i["code"] for i in issues],[CROP])
        self.assertIn("layout.anchors[0]",issues[0]["related_paths"])
        spec["fields"]["layout"]["value"]["anchors"][0]["id"]="map-fold"
        self.assertEqual(guard_issues(spec),[])

    def test_unknown_records_and_text_focus_with_wider_framing_are_unaffected(self):
        spec=tight(portrait())
        spec["fields"]["composition"]=field({"must_show":["long_coat_hem"],"description":"左侧留出落地衣摆的展开空间"},"unknown")
        self.assertEqual(guard_issues(spec),[])
        spec["fields"]["composition"]["status"]="specified"
        spec["fields"]["framing"]=field("全身")
        self.assertEqual(guard_issues(spec),[])
