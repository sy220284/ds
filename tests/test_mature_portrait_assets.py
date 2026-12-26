"""Explicit mature portrait details; no automatic outfit, side or identity."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.assets import AssetError, apply_assets, load_asset_catalog, normalize_asset_catalog, show_asset
from ds.frame_review import frame_review_plan
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

DETAILS = {
    "mature-gaze-sharp-alert": "gaze_expression",
    "mature-hair-dense-loose-flow": "hair_style",
    "mature-hair-distinct-strands": "hair",
    "mature-skin-pale-natural": "skin_tone",
    "mature-skin-real-microtexture": "skin_finish",
    "mature-pose-languid-poised": "body_orientation",
    "mature-contact-fingertip-lower-lip": "hand_gesture",
}


def scene():
    result = make_scene("portrait")
    add_subject(result, "a")
    result["fields"].update({
        "subjects.a.appearance": field("成年人物，保持现有五官", locked=True),
        "subjects.a.hair": field("长发"),
        "subjects.a.clothing": field("层叠衣装"),
        "subjects.a.pose": field("上身保持自然姿态"),
        "subjects.a.gaze": field({"target": "camera:lens", "description": "直视成像镜头"}),
        "framing": field({"shot": "胸上近景", "visible": ["a.mouth", "a.right_hand"]}),
    })
    return result


def cli_apply(source, identity, *args):
    return run("assets", "apply", "-", identity, "--subject", "a", *args, "--json",
               data=json.dumps(source, ensure_ascii=False))


def wardrobe(source, items):
    with tempfile.TemporaryDirectory() as folder:
        plan = Path(folder) / "items.json"
        plan.write_text(json.dumps({"subject": "a", "items": items}, ensure_ascii=False), encoding="utf-8")
        return run("wardrobe", "apply", "-", "--plan", str(plan), "--json",
                   data=json.dumps(source, ensure_ascii=False))


class MaturePortraitAssetsTests(unittest.TestCase):
    def test_real_cli_asset_discovery_and_independent_writes(self):
        catalog = load_asset_catalog()
        for identity, axis in DETAILS.items():
            with self.subTest(identity=identity):
                self.assertEqual(show_asset(catalog, identity)["target"], "subjects.{subject}." + axis)
                base = scene()
                if axis in ("skin_tone", "skin_finish"):
                    # The face lock is intentionally not overridden. Select
                    # surface controls before a broad appearance lock.
                    base["fields"]["subjects.a.appearance"].pop("locked")
                code, after = cli_apply(base, identity)
                self.assertEqual(code, 0, after)
                path = "subjects.a." + axis
                self.assertEqual(after["fields"][path]["source"], "asset:" + identity)
                self.assertEqual(after["fields"]["subjects.a.gaze"], base["fields"]["subjects.a.gaze"])
                self.assertEqual(after["fields"]["subjects.a.appearance"], base["fields"]["subjects.a.appearance"])
                code, compiled = run("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--json",
                                     data=json.dumps(after, ensure_ascii=False))
                self.assertEqual(code, 0, compiled)
                value=after["fields"][path]["value"]
                if axis=="gaze_expression":
                    self.assertEqual(value["attention"],"sharp")
                    self.assertIn("眼神锐利、集中而有神",compiled["prompt"])
                    self.assertIn(value["description"].rstrip("。"),compiled["prompt"])
                else:self.assertIn(value.rstrip("。"),compiled["prompt"])
                self.assertNotIn(identity, compiled["prompt"])
        code, data = run("assets", "list", "--query", "锐利", "--json")
        self.assertEqual(code, 0, data)
        self.assertIn("mature-gaze-sharp-alert", str(data))
        code, _ = cli_apply(scene(), "mature-mood-melancholic-poised")
        self.assertEqual(code, 0)

    def test_contact_requires_actual_lip_and_one_visible_hand_not_both_or_assumed_side(self):
        contact = "mature-contact-fingertip-lower-lip"
        for hand in ("a.left_hand", "a.right_hand", "subject:a.left_hand", "a.hands"):
            base = scene()
            base["fields"]["framing"]["value"]["visible"] = ["a.mouth", hand]
            code, after = cli_apply(base, contact)
            self.assertEqual(code, 0, after)
            self.assertNotIn("左手", after["fields"]["subjects.a.hand_gesture"]["value"])
            self.assertNotIn("右手", after["fields"]["subjects.a.hand_gesture"]["value"])
            self.assertNotIn("production", after)
            plan = frame_review_plan(after)
            self.assertIn("framing.visible:a.mouth", [x["id"] for x in plan["requirements"]])
            self.assertIn("framing.visible:" + hand.replace(":", "%3A"), [x["id"] for x in plan["requirements"]])
        for visible in (["a.mouth"], ["a.right_hand"], ["a.mouth", "b.right_hand"]):
            base = scene()
            base["fields"]["framing"]["value"]["visible"] = visible
            if "b.right_hand" in visible:
                add_subject(base, "b")
            code, output = cli_apply(base, contact)
            self.assertEqual(code, 2, output)
            self.assertIn("asset_", output["error"]["code"])
        base = scene()
        base["fields"]["framing"]["value"]["excluded"] = ["a.right_hand"]
        code, result = cli_apply(base, contact)
        self.assertEqual(code, 2, result)

    def test_hair_texture_preserves_generic_and_independent_facts_and_reapply(self):
        base = scene()
        base["fields"]["subjects.a.hair"] = field("深棕色中分长卷发", source="intent:literal")
        base["fields"]["subjects.a.hair_color"] = field("深棕色")
        base["fields"]["subjects.a.hair_style"] = field("长卷发，中分")
        identity = "mature-hair-distinct-strands"
        code, after = cli_apply(base, identity)
        self.assertEqual(code, 0, after)
        row = after["fields"]["subjects.a.hair"]
        self.assertTrue(row["value"].startswith("深棕色中分长卷发"), row)
        self.assertIn("intent:literal", row["source"])
        self.assertIn("asset:" + identity, row["source"])
        self.assertEqual(after["fields"]["subjects.a.hair_color"], base["fields"]["subjects.a.hair_color"])
        self.assertEqual(after["fields"]["subjects.a.hair_style"], base["fields"]["subjects.a.hair_style"])
        code, again = cli_apply(after, identity)
        self.assertEqual(code, 0, again)
        self.assertEqual(after, again)
        extended = deepcopy(after)
        extended["fields"]["subjects.a.hair"]["value"] += "；发束边缘可辨"
        code, again_extended = cli_apply(extended, identity)
        self.assertEqual(code, 0, again_extended)
        self.assertEqual(again_extended, extended)
        code, prompt = run("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--json",
                           data=json.dumps(again, ensure_ascii=False))
        self.assertEqual(code, 0, prompt)
        self.assertIn("深棕色中分长卷发", prompt["prompt"])
        self.assertEqual(prompt["prompt"].count("可见发束保留自然细丝肌理"), 1)
        before = scene()
        before["fields"].pop("subjects.a.hair")
        before["fields"]["subjects.a.hair_style"] = field("长卷发")
        code, after = cli_apply(before, identity)
        self.assertEqual(code, 0, after)
        self.assertEqual(after["fields"]["subjects.a.hair_style"], before["fields"]["subjects.a.hair_style"])
        for old in (field("光头"), field("深棕色长发", locked=True), field("披肩散发", source="default:person")):
            base = scene()
            base["fields"]["subjects.a.hair"] = old
            code, after = cli_apply(base, identity)
            self.assertEqual(code, 2, after)
            self.assertIn(after["error"]["code"], ("asset_conflict", "asset_locked_field"))

    def test_other_mature_partial_axes_do_not_erase_existing_explicit_details(self):
        for identity, axis, previous in (
            ("mature-hair-dense-loose-flow", "hair_style", "短直发，中分"),
            ("mature-skin-pale-natural", "skin_tone", "暖桃底调"),
            ("mature-skin-real-microtexture", "skin_finish", "偏湿润的局部肤质"),
        ):
            with self.subTest(identity=identity):
                base = scene()
                base["fields"]["subjects.a.appearance"].pop("locked")
                base["fields"]["subjects.a." + axis] = field(previous)
                code, out = cli_apply(base, identity)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["error"]["code"], "asset_conflict")
                base["fields"].pop("subjects.a." + axis)
                code, after = cli_apply(base, identity)
                self.assertEqual(code, 0, after)
                code, again = cli_apply(after, identity)
                self.assertEqual(code, 0, again)
                self.assertEqual(after, again)
        base = scene()
        base["fields"]["subjects.a.hair"] = field("寸头")
        code, after = cli_apply(base, "mature-hair-dense-loose-flow")
        self.assertEqual(code, 2, after)

    def test_hand_lip_contact_has_distinct_manual_evidence_and_not_only_visibility(self):
        from ds.frame_review import review_frame
        base = scene()
        code, after = cli_apply(base, "mature-contact-fingertip-lower-lip")
        self.assertEqual(code, 0, after)
        code, plan = run("frame-review", "-", "--json", data=json.dumps(after, ensure_ascii=False))
        self.assertEqual(code, 0, plan)
        checks = [x for x in plan["requirements"] if x["kind"] == "contact" and "下唇" in x["label"]]
        self.assertEqual(len(checks), 1, plan["requirements"])
        req = checks[0]
        self.assertTrue(req["required"])
        self.assertTrue(req["evidence_required"])
        self.assertNotIn("hand", req["expected"])
        observation = {"plan_id": plan["plan_id"], "items": [
            {"id": row["id"], "state": "pass", **({"note": "合成软件测试：可见证据"} if row["id"] != req["id"] and row.get("evidence_required") else {})}
            for row in plan["requirements"]
        ]}
        with tempfile.TemporaryDirectory() as folder:
            receipt = Path(folder) / "observed.json"
            receipt.write_text(json.dumps(observation, ensure_ascii=False), encoding="utf-8")
            code, reviewed = run("frame-review", "-", "--observed", str(receipt), "--strict-production", "--json",
                                 data=json.dumps(after, ensure_ascii=False))
            self.assertEqual(code, 2, reviewed)
            self.assertFalse(reviewed["production_ready"])
            self.assertEqual(next(x for x in reviewed["results"] if x["id"] == req["id"])["state"], "unknown")
        observation["items"] = [x for x in observation["items"] if x["id"] != req["id"]] + [
            {"id": req["id"], "state": "pass", "note": "合成测试：指尖和下唇形成明确轻触点，指位可见。"}
        ]
        checked = review_frame(after, observation)
        self.assertEqual(next(x for x in checked["results"] if x["id"] == req["id"])["state"], "pass")
        hidden = deepcopy(after)
        hidden["fields"]["framing"]["value"] = {"shot": "面部特写", "visible": ["a.mouth"], "excluded": ["a.hands"]}
        from ds.frame_review import FrameReviewError
        from ds.compiler import compile_scene
        self.assertIn("BODY_ASSET_VISIBILITY_CONFLICT", {x["code"] for x in compile_scene(hidden,delivery=True)["issues"]})
        with self.assertRaises(FrameReviewError):
            frame_review_plan(hidden)
        literal = scene()
        literal["fields"]["subjects.a.hand_gesture"] = field("手指轻轻放在下嘴唇上")
        self.assertTrue(any(x["kind"] == "contact" and "下唇" in x["label"] for x in frame_review_plan(literal)["requirements"]))
        unsupported=deepcopy(literal)
        unsupported["fields"]["framing"] = field({"shot": "面部特写", "visible": ["a.mouth"]})
        unbound_plan=frame_review_plan(unsupported)
        self.assertFalse(any(row["kind"]=="contact" and "下唇" in row["label"] for row in unbound_plan["requirements"]))
        self.assertFalse(unbound_plan["coverage"]["coverage_complete"])
        self.assertTrue(any(e["path"]=="fields.subjects.a.hand_gesture" for e in unbound_plan["coverage"]["uncovered_evidence"]))
        literal["fields"]["subjects.a.hand_gesture"] = field("不把手指放在下嘴唇上")
        self.assertFalse(any(x["kind"] == "contact" and "下唇" in x["label"] for x in frame_review_plan(literal)["requirements"]))

    def test_visible_alternatives_require_nonempty_bounded_groups(self):
        raw = {"schema_version": 1, "assets": [{
            "id": "example", "name": "手势", "target": "subjects.{subject}.hand_gesture",
            "value": "可见手势", "requirements": {"visible_any": []},
        }]}
        for bad in ([], [""], [[]], [["a"], []], [["a", "a"]], [["{unknown}"]]):
            raw["assets"][0]["requirements"]["visible_any"] = bad
            with self.subTest(bad=bad), self.assertRaises(AssetError):
                normalize_asset_catalog(raw)
        raw["assets"][0]["requirements"]["visible_any"] = [["{subject}.mouth"], ["{subject}.left_hand", "{subject}.right_hand"]]
        self.assertEqual(len(normalize_asset_catalog(raw)["assets"]), 1)

    def test_actor_scope_and_lock(self):
        base = scene()
        add_subject(base, "b")
        base["fields"]["subjects.a.gaze_expression"] = field("保持既有眼神", locked=True)
        saved = deepcopy(base)
        catalog = load_asset_catalog()
        with self.assertRaises(AssetError):
            apply_assets(base, [{"id": "mature-gaze-sharp-alert", "subject": "a"}], catalog)
        self.assertEqual(base, saved)
        result = apply_assets(base, [{"id": "mature-gaze-sharp-alert", "subject": "b"}], catalog)
        self.assertEqual(result["fields"]["subjects.a.gaze_expression"], base["fields"]["subjects.a.gaze_expression"])
        with self.assertRaises(AssetError):
            apply_assets(base, [{"id": "mature-gaze-sharp-alert", "subject": "ghost"}], catalog)
        for identity in ("mature-skin-pale-natural", "mature-skin-real-microtexture"):
            with self.assertRaises(AssetError) as error:
                apply_assets(base, [{"id": identity, "subject": "a"}], catalog)
            self.assertEqual(error.exception.code, "asset_locked_field")

    def test_item_scoped_ancient_wardrobe_and_accessory_frame_review(self):
        base = scene()
        base["fields"]["framing"] = field({"shot": "面部特写", "visible": ["a.neck", "a.hair"]})
        items = [
            {"id": "collar", "kind": "garment", "region": "领口",
             "options": ["cut-layered-ancient-drape", "collar-layered-drape", "pattern-border-embroidery", "fold-response-fine-drape"]},
            {"id": "skirt", "kind": "garment", "region": "下身", "options": ["detail-tiered"]},
            {"id": "hairorn", "kind": "accessory", "location": "hair_right",
             "options": ["ornament-hair-decorative", "ornament-material-carved-metal",
                         "ornament-detail-gem-tassel", "ornament-finish-sharp-specular"]},
        ]
        code, after = wardrobe(base, items)
        self.assertEqual(code, 0, after)
        owner = after["production"]["look"]["subjects"]["a"]
        self.assertEqual(owner["accessories"][0]["location"], "hair_right")
        self.assertEqual(len(owner["garments"]), 2)
        self.assertEqual(after["fields"], base["fields"])
        for style in ("compact", "full"):
            code, compiled = run("compile", "-", "--delivery", "--require-coordination", "--prompt-style", style, "--json", data=json.dumps(after, ensure_ascii=False))
            self.assertEqual(code, 0, compiled)
            self.assertIn("古风层叠衣装", compiled["prompt"])
            self.assertIn("叠领", compiled["prompt"])
            self.assertIn("刺绣", compiled["prompt"])
            self.assertIn("雕花", compiled["prompt"])
            self.assertIn("宝石", compiled["prompt"])
            self.assertIn("流苏", compiled["prompt"])
            self.assertNotIn("横向分层接缝", compiled["prompt"])
            self.assertNotIn("金色", compiled["prompt"])
        review = frame_review_plan(after)
        paths = [x["source"] for x in review["requirements"]]
        for leaf in ("cut", "construction.collar", "pattern", "fold_response"):
            self.assertTrue(any("garments.collar." + leaf in p for p in paths), paths)
        for leaf in ("material", "shape", "finish"):
            self.assertTrue(any("accessories.hairorn." + leaf in p for p in paths), paths)
        self.assertFalse(any("garments.skirt." in p for p in paths), paths)
        hidden = deepcopy(after)
        hidden["fields"]["framing"] = field({"shot": "面部特写", "excluded": ["a.hair"]})
        review = frame_review_plan(hidden)
        self.assertFalse(any("accessories.hairorn." in x["source"] for x in review["requirements"]))
        locked = scene()
        locked["fields"]["subjects.a.clothing"]["locked"] = True
        code, result = wardrobe(locked, [items[0]])
        self.assertEqual(code, 2, result)
        self.assertEqual(result["error"]["code"], "wardrobe_locked")
        invalid = deepcopy(items[-1])
        invalid["location"] = "chest"
        code, result = wardrobe(scene(), [invalid])
        self.assertEqual(code, 2, result)


if __name__ == "__main__":
    unittest.main()
