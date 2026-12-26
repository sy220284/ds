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
                self.assertIn(after["fields"][path]["value"].rstrip("。"), compiled["prompt"])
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
