"""Opt-in media, independent shot choices, and broader authored portrait assets."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from ds.assets import AssetError, apply_assets, load_asset_catalog, list_assets, show_asset
from ds.directions import apply_direction, list_directions
from ds.workflow import WorkflowError
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
NEW_DIRECTIONS = {
    "hard-light-low-key", "graphic-high-chroma", "documentary-monochrome", "eastern-ink-space"
}
AESTHETIC_DIRECTIONS = {
    "film-35mm", "polaroid-memento", "polaroid-framed", "summer-faded-film", "cinematic-teal-orange",
    "noir-neon", "symmetrical-pastel", "saturated-green-red", "flat-memphis",
    "retro-screenprint-poster", "pixel-narrative", "low-poly-cinematic", "isometric-diorama",
    "dream-overexposed", "dream-mist-layers", "vaporwave-dream", "epic-widescreen",
}
MATURE_DIRECTIONS = {"cinematic-realistic-cg"}
SHOTS = {
    "shot-environment-long", "shot-back-view", "shot-narrative-detail", "shot-high-angle",
    "shot-low-angle", "shot-foreground-frame", "shot-over-shoulder-context",
}
ORIGINAL_DIRECTIONS = "f524512ea820c5794979e94ee1841601941da878a5a2b45bb909b92ad9f71cda"

# Intentional product-safety metadata additions to the original 114 entries.
# Values are the exact pre-existing requirements (None means no key existed).
# Do not exclude requirements wholesale: visibility and every other original
# field must still participate in the unchanged historical digest below.
ORIGINAL_ACTOR_GUARDS = {
    "angle-oblique-eye-level": None,
    "angle-front-selfie-elevated": None,
    "angle-low-near-ground": None,
    "angle-step-side-elevated": None,
    "framing-waist-up": None,
    "framing-chest-up-headroom": None,
    "framing-environment-fullbody": None,
    "light-diffuse-window": None,
    "light-side-back-strand": None,
    "light-table-lamp-local": None,
    "light-screen-gentle-spill": None,
    "palette-warm-grey-tone": None,
    "focus-near-eye-crisp": {"visible": ["near-eye"]},
    "focus-prop-contact": {"visible": ["{prop}"]},
    "focus-face-hand-separated": None,
    "depth-rim-near-interior": None,
    "depth-blank-floor-distance": None,
    "depth-oblique-table-plane": None,
    "depth-soft-rear-plants": None,
}


def scene():
    value = make_scene("portrait")
    add_subject(value, "a")
    value["fields"]["subjects.a.appearance"] = field("已选虚构成年人，外貌按原设定")
    value["production"] = {"blocking": {"actors": {}, "objects": {
        "item": {"kind": "prop", "label": "已声明的道具"}}}}
    return value


class VisualDiversityTests(unittest.TestCase):
    def test_original_portrait_entries_are_preserved_word_for_word(self):
        entries = json.loads((ROOT / "ds/asset_data/portraits.json").read_text())["assets"]
        # 服装条目已按意图清理待重做；已下架三个主动增添非必要局部标记的条目；原样保留基线覆盖其余原始精编条目。
        retired = {"marks-tiny-bridge-freckles", "marks-actor-right-cheek-spot", "marks-actor-left-brow-trace"}
        self.assertFalse(retired & {e["id"] for e in entries})
        originals = deepcopy([e for e in entries[:111] if not e["id"].startswith("clothing-")])
        restored_guards = set()
        for entry in originals:
            if entry["id"] not in ORIGINAL_ACTOR_GUARDS:
                continue
            previous = ORIGINAL_ACTOR_GUARDS[entry["id"]]
            self.assertEqual(entry.get("requirements"), {**(previous or {}), "min_actors": 1},
                             f"Unexpected applicability change for {entry['id']}")
            if previous is None:
                del entry["requirements"]
            else:
                entry["requirements"] = deepcopy(previous)
            restored_guards.add(entry["id"])
        self.assertEqual(restored_guards, set(ORIGINAL_ACTOR_GUARDS))
        digest = hashlib.sha256(json.dumps(originals, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(digest, "c33e816c4a5ef3258c1486ded935ee037d57da1fdfca66791e400f202568f150")
        self.assertGreater(len(entries), 114)

    def test_original_photo_directions_remain_exactly_compatible(self):
        original = [x for x in list_directions() if x["id"] not in NEW_DIRECTIONS | AESTHETIC_DIRECTIONS | MATURE_DIRECTIONS]
        self.assertEqual(hashlib.sha256(json.dumps(original, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                         ORIGINAL_DIRECTIONS)

    def test_directions_preserve_person_defaults_and_seed_no_shot(self):
        brief = {"profile": "portrait", "goal": "呈现一个明确的行动", "subjects": ["a"]}
        unchanged = deepcopy(brief)
        self.assertEqual(apply_direction(brief), unchanged)
        choices = {x["id"]: x for x in list_directions()}
        self.assertTrue(NEW_DIRECTIONS <= choices.keys())
        for identity in sorted(NEW_DIRECTIONS):
            with self.subTest(direction=identity):
                code, result = run("draft", "-", "--json", data=json.dumps({**brief, "direction": identity}))
                self.assertEqual(code, 0, result)
                actual = result["scene"]
                active = {p for p, v in actual["fields"].items() if v["status"] == "specified"}
                self.assertEqual(active, {"style", "aesthetics", "light", "palette", "subjects.a.appearance", "subjects.a.hair"} |
                                 ({"material", "texture"} if identity in {"graphic-high-chroma", "eastern-ink-space"} else set()))
                self.assertEqual(choices[identity]["fixed_paths"], ["style", "aesthetics", "palette"])
                self.assertNotIn("light", actual["coherence"]["fixed"])

    def test_new_palette_baseline_rejects_silent_colour_mix_but_light_remains_adjustable(self):
        for identity in NEW_DIRECTIONS:
            with self.subTest(direction=identity):
                with self.assertRaises(WorkflowError) as caught:
                    apply_direction({"direction": identity, "fields": {"palette": field("不匹配的其它色板")}})
                self.assertEqual(caught.exception.code, "direction_field_conflict")
                self.assertEqual(caught.exception.path, "palette")
                authored = apply_direction({"direction": identity, "fields": {"light": field("主光改从右后方")}})
                self.assertEqual(authored["fields"]["light"]["value"], "主光改从右后方")

    def test_shot_choices_do_not_set_people_media_palette_scene_or_optics(self):
        catalog = load_asset_catalog()
        for identity in sorted(SHOTS):
            with self.subTest(shot=identity):
                record = show_asset(catalog, identity)
                self.assertIn(record["target"], {"camera.angle", "framing", "depth"})
                self.assertFalse(record.get("patches"))
                before = scene()
                after = apply_assets(before, [{"id": identity}], catalog)
                touched = {p for p in set(before["fields"]) | set(after["fields"])
                           if before["fields"].get(p) != after["fields"].get(p)}
                self.assertEqual(touched, {record["target"]})
                self.assertEqual(before["production"], after["production"])

    def test_all_new_assets_are_valid_independent_choices_and_compile(self):
        catalog = load_asset_catalog()
        records = [x for x in list_assets(catalog) if x["provenance"].get("source_id") == "curated-diversity-v1"]
        # 服装条目已清理，diversity 源计数随之 47→41。
        self.assertEqual(len(records), 41)
        for record in records:
            with self.subTest(asset=record["id"]):
                before = scene()
                selection = {"id": record["id"]}
                if "{subject}" in record.get("target", ""):
                    selection["subject"] = "a"
                if "prop" in record.get("bindings", {}):
                    selection["bindings"] = {"prop": "item"}
                target = record["target"].replace("{subject}", "a")
                if target == "scene":
                    # The registry smoke must not silently relocate a scene
                    # whose authored goal is 窗边观察. The independent choice
                    # remains usable when that setting is genuinely unknown.
                    original = deepcopy(before)
                    with self.assertRaises(AssetError) as caught:
                        apply_assets(before, [selection], catalog)
                    self.assertEqual(caught.exception.code, "goal_context_review_required")
                    self.assertEqual(before, original)
                    before["goal"] = "人物观察，具体地点待选择"
                    before["fields"]["scene"] = field(None, "unknown")
                after = apply_assets(before, [selection], catalog)
                touched = {p for p in set(before["fields"]) | set(after["fields"])
                           if before["fields"].get(p) != after["fields"].get(p)}
                self.assertEqual(touched, {target})
                code, compiled = run("compile", "-", "--json", data=json.dumps(after))
                self.assertEqual(code, 0, compiled)
                self.assertNotIn("{prop_label}", compiled["prompt"])
                self.assertNotIn("{subject}", compiled["prompt"])

    def test_age_body_hair_clothing_scene_action_categories_are_discoverable(self):
        code, result = run("assets", "list", "--tag", "diversity", "--json")
        self.assertEqual(code, 0, result)
        categories = {tag for x in result for tag in x["tags"]}
        # 服装素材已清理待重做，暂不要求该类目。
        self.assertTrue({"成年年龄", "体型", "发型", "发色", "公共空间", "户外", "工作", "具体行动"} <= categories)
        self.assertEqual(len(result), 42)

    def test_back_and_detail_cannot_choose_eye_focus_or_camera_gaze_in_same_batch(self):
        catalog = load_asset_catalog()
        for shot in ("shot-back-view", "shot-narrative-detail"):
            for other in ("gaze-camera", "focus-near-eye-crisp"):
                with self.subTest(shot=shot, other=other):
                    with self.assertRaises(AssetError) as caught:
                        apply_assets(scene(), [{"id": shot}, {"id": other, "subject": "a"}], catalog)
                    self.assertEqual(caught.exception.code, "asset_conflict")

    def test_action_prop_binding_does_not_invent_a_prop(self):
        with self.assertRaises(AssetError) as caught:
            apply_assets(scene(), [{"id": "action-map-fold", "subject": "a", "bindings": {"prop": "ghost"}}])
        self.assertEqual(caught.exception.code, "asset_invalid_binding")

    def test_age_and_body_candidates_are_alternatives_not_silent_partial_merges(self):
        with self.assertRaises(AssetError) as caught:
            apply_assets(scene(), [{"id": "adult-age-65-80", "subject": "a"},
                                   {"id": "body-broad-soft", "subject": "a"}])
        self.assertEqual(caught.exception.code, "asset_conflict")

    def test_new_directions_with_authored_scene_compile_in_all_styles(self):
        for identity in sorted(NEW_DIRECTIONS):
            with self.subTest(direction=identity):
                authored = scene()
                for path in ("style", "aesthetics", "light", "palette"):
                    del authored["fields"][path]
                draft = apply_direction({"direction": identity, "fields": authored["fields"]})
                authored["fields"], authored["coherence"] = draft["fields"], draft["coherence"]
                if identity in {"graphic-high-chroma", "eastern-ink-space"}:
                    authored["fields"]["camera.lens_mm"] = field(None, "not_applicable")
                code, result = run("compile", "-", "--json", data=json.dumps(authored))
                self.assertEqual(code, 0, result)
                self.assertIn(authored["fields"]["palette"]["value"], result["prompt"])
