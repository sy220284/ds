from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.visual_cards import (
    VisualCardError,
    get_visual_card,
    list_visual_cards,
    validate_visual_card,
)


def synthetic_card():
    return {
        "id": "test-arch",
        "title": "样例卡",
        "source": {"catalog": "test-atlas", "page": 1, "description": "合成描述"},
        "layout": {
            "kind": "single_frame", "panel_count": 1, "rows": 1, "columns": 1, "panels": []
        },
        "composition_cues": ["框沿向内收。"],
        "lighting_cues": ["框沿受光，背景较暗。"],
        "locked_axes": {"inner_frame": "保留框内外关系。"},
        "replaceable_slots": {"surface": "材料可换。"},
        "acceptance_cues": ["看得到内外。"],
        "failure_cues": ["边缘被截掉。"],
    }


class VisualCardTests(unittest.TestCase):
    def test_catalog_contains_only_valid_distinct_cards(self):
        cards = list_visual_cards()
        ids = [card["id"] for card in cards]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertGreaterEqual(len(cards), 5)
        for card in cards:
            validate_visual_card(card)
            self.assertEqual(get_visual_card(card["id"]), card)
        pages = {
            card["id"]: card["source"]["page"]
            for card in cards if card["source"]["catalog"] == "atlas-solo-refined-v1"
        }
        self.assertEqual(pages, {
            "nested-arches": 117, "circular-frame-horizon": 118, "woodland-light-shafts": 124,
            "warm-light-island": 97, "side-backlit-steam": 138,
            "foreground-midground-background": 58, "receding-scale-markers": 59,
            "atmospheric-depth-gradient": 60, "occlusion-depth-order": 61,
            "subject-luminance-separation": 62, "receding-s-curve": 63,
            "continuous-texture-gradient": 142, "ground-contact-shadow": 154,
            "small-subject-vast-setting": 143, "near-prop-distant-setting": 83,
            "station-wide-portrait": 8, "vertical-overhead": 24, "cast-shadow-band": 39,
            "foreground-focus": 67, "profile-clearance": 311,
        })

    def test_lighthouse_keeps_the_comparative_source_for_reference(self):
        lighthouse = get_visual_card("lighthouse-six-light")
        self.assertIsNone(lighthouse["source"]["page"])
        layout = lighthouse["layout"]
        self.assertEqual(layout["kind"], "comparison_panels")
        self.assertEqual((layout["rows"], layout["columns"], layout["panel_count"]), (3, 2, 6))
        self.assertEqual([p["id"] for p in layout["panels"]], [
            "daylight-fill", "doorway-split", "golden-edge", "dusk-profile",
            "slatted-stripes", "warm-practical",
        ])
        for card_id in ("nested-arches", "circular-frame-horizon"):
            self.assertEqual(get_visual_card(card_id)["layout"]["kind"], "single_frame")
            self.assertFalse(get_visual_card(card_id)["layout"]["panels"])

    def test_lighthouse_cli_only_recommends_one_light_for_the_current_frame(self):
        repo = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-m", "ds", "visual-cards", "lighthouse-six-light", "--json"],
            cwd=repo, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        card = json.loads(result.stdout)
        self.assertEqual(card, get_visual_card("lighthouse-six-light"))
        self.assertNotIn("comparison_grid", card["locked_axes"])
        self.assertNotIn("组图", card["title"])
        active_guidance = json.dumps({key: value for key, value in card.items() if key not in {"source", "layout"}},
                                     ensure_ascii=False)
        self.assertIn("本张单图只选一种光型", active_guidance)
        for retired in ("组版", "三行两列", "六格", "通栏", "逐格", "整组"):
            self.assertNotIn(retired, active_guidance)

    def test_detached_data_and_unknown_id(self):
        card = get_visual_card("nested-arches")
        card["composition_cues"].clear()
        card["source"]["page"] = 900
        self.assertEqual(get_visual_card("nested-arches")["source"]["page"], 117)
        self.assertTrue(get_visual_card("nested-arches")["composition_cues"])
        for identifier in ("missing", []):
            with self.assertRaises(VisualCardError) as cm:
                get_visual_card(identifier)
            self.assertEqual(cm.exception.code, "UNKNOWN_VISUAL_CARD")

    def test_reject_ambiguous_locks_and_malformed_text(self):
        card = synthetic_card()
        validate_visual_card(card)
        for field, value, error_path in (
            ("locked_axes", {"surface": "禁止改色。"}, "replaceable_slots"),
            ("acceptance_cues", [], "acceptance_cues"),
            ("failure_cues", ["重复", " 重复 "], "failure_cues[1]"),
            ("title", "\ud800", "title"),
            ("source", {"catalog": "file:///private", "page": 1, "description": "不当引用"}, "source.catalog"),
            ("source", {"catalog": "test-pdf", "page": True, "description": "页码坏"}, "source.page"),
        ):
            with self.subTest(field=field, error_path=error_path):
                bad_card = {**card, field: value}
                with self.assertRaises(VisualCardError) as cm:
                    validate_visual_card(bad_card)
                self.assertEqual(cm.exception.code, "INVALID_VISUAL_CARD")
                self.assertEqual(cm.exception.field, error_path)

    def test_reject_single_frame_with_inner_frames_as_panels(self):
        card = synthetic_card()
        card["layout"]["panels"] = [{"id": "opening", "cue": "几何内框"}]
        with self.assertRaises(VisualCardError) as cm:
            validate_visual_card(card)
        self.assertEqual(cm.exception.field, "layout.panels")

    def test_comparison_requires_real_slots_in_a_complete_ordered_grid(self):
        card = synthetic_card()
        card["layout"] = {
            "kind": "comparison_panels", "panel_count": 2, "rows": 1, "columns": 2,
            "panels": [
                {"id": "first", "cue": "正面亮。"}, {"id": "second", "cue": "反面亮。"}
            ],
        }
        validate_visual_card(card)
        incomplete = deepcopy(card)
        incomplete["layout"]["panels"].pop()
        duplicate = deepcopy(card)
        duplicate["layout"]["panels"][1]["id"] = "first"
        inconsistent = deepcopy(card)
        inconsistent["layout"]["columns"] = 3
        for bad_card, path in (
            (incomplete, "layout.panels"),
            (duplicate, "layout.panels[1].id"),
            (inconsistent, "layout.panel_count"),
        ):
            with self.subTest(path=path), self.assertRaises(VisualCardError) as cm:
                validate_visual_card(bad_card)
            self.assertEqual(cm.exception.field, path)
