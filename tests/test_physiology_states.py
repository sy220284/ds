"""Actor-local, opt-in physiological cues remain usable through the real CLI."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_compiler import add_subject, field, make_scene
from test_method_cli import run

CHANNELS = {
    "flushing", "sweat", "breathing", "swallow", "eye_redness", "tear_film",
    "pupil", "tremor", "goosebumps", "pallor", "under_eye",
}
LANDMARKS = {
    "phys-flush-cold-nose": ("flushing", "鼻尖"),
    "phys-flush-cheek-ear-spread": ("flushing", "延到同侧耳根"),
    "phys-sweat-run-temples": ("sweat", "汗珠"),
    "phys-sweat-clavicle-damp-hair": ("sweat", "发丝贴着湿点"),
    "phys-breath-relief-exhale": ("breathing", "锁骨下衣料"),
    "phys-swallow-throat-crest": ("swallow", "颈前"),
    "phys-redness-inner-corner": ("eye_redness", "近内眼角"),
    "phys-tear-wind-waterline": ("tear_film", "下睑"),
    "phys-pupil-bright-small": ("pupil", "瞳孔"),
    "phys-tremor-cold-lower-lip": ("tremor", "下唇"),
    "phys-goosebumps-cold-upper-arm": ("goosebumps", "毛囊"),
    "phys-pallor-lip-line": ("pallor", "唇缘"),
    "phys-under-eye-wake-puff": ("under_eye", "下眼睑"),
}


def _json(value):
    return json.dumps(value, ensure_ascii=False)


def base(two=False):
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["subjects.a.skin_tone"] = field("原本的自然肤色")
    scene["fields"]["subjects.a.pose"] = field("平稳坐着，肩臂放松")
    scene["fields"]["subjects.a.clothing"] = field("原来的宽松棉衫")
    if two:
        add_subject(scene, "b")
        scene["fields"]["subjects.b.appearance"] = field("另一位成年人的原有面部特征")
        scene["fields"]["interaction"] = field({
            "participants": ["a", "b"], "description": "两人在同一张长椅上各自坐稳",
        })
    return scene


def discover():
    return run("assets", "list", "--dimension", "生理状态", "--tag", "生理状态", "--json")


class PhysiologyStateCatalogTests(unittest.TestCase):
    def test_reachable_discovery_has_distinct_opt_in_channel_choices(self):
        code, rows = discover()
        self.assertEqual(code, 0, rows)
        self.assertEqual(len(rows), 44, "未注册可检索的生理状态素材")
        subjects = {row["target"] for row in rows}
        self.assertEqual(subjects, {"subjects.{subject}.physiology"})
        counts = Counter()
        cues = set()
        for row in rows:
            self.assertEqual(set(row["value"]), {"channels"})
            channels = row["value"]["channels"]
            self.assertEqual(len(channels), 1, row["id"])
            self.assertFalse(row.get("patches"), row["id"])
            name, state = next(iter(channels.items()))
            counts[name] += 1
            self.assertTrue(state["region"].strip(), row["id"])
            self.assertTrue(state["cue"].strip(), row["id"])
            self.assertIn(state["strength"], {"subtle", "moderate", "strong"})
            self.assertNotIn(state["cue"], cues, row["id"])
            cues.add(state["cue"])
        self.assertEqual(set(counts), CHANNELS)
        self.assertEqual(dict(counts),{"flushing":5,"sweat":5,"breathing":5,"swallow":4,"eye_redness":3,"tear_film":4,"pupil":3,"tremor":3,"goosebumps":4,"pallor":4,"under_eye":4})
        for label in ("冷风", "暑热", "运动后", "紧张", "刚醒", "疲劳", "释然"):
            self.assertTrue(any(label in row["tags"] for row in rows), label)

    def test_every_catalog_choice_applies_without_touching_identity_pose_or_clothes(self):
        code, rows = discover()
        self.assertEqual(code, 0, rows)
        self.assertEqual(len(rows), 44)
        scene = base()
        path = "subjects.a.physiology"
        for row in rows:
            with self.subTest(asset=row["id"]):
                code, applied = run("assets", "apply", "-", row["id"], "--subject", "a", "--json", data=_json(scene))
                self.assertEqual(code, 0, applied)
                self.assertEqual(set(applied["fields"]) - set(scene["fields"]), {path})
                self.assertEqual({k: applied["fields"][k] for k in scene["fields"]}, scene["fields"])
                entry = applied["fields"][path]
                self.assertEqual(entry["value"], row["value"])
                code, compiled = run("compile", "-", "--prompt-style", "compact", "--json", data=_json(applied))
                self.assertEqual(code, 0, compiled)
                self.assertNotIn(row["id"], compiled["prompt"])
                anchor = LANDMARKS.get(row["id"])
                if anchor:
                    self.assertIn(anchor[0], entry["value"]["channels"])
                    self.assertIn(anchor[1], compiled["prompt"])

    def test_unselected_assets_never_write_physiology_and_multi_actor_compose_stays_local(self):
        scene = base(two=True)
        snapshot = deepcopy(scene)
        code, default = run("compile", "-", "--prompt-style", "compact", "--json", data=_json(scene))
        self.assertEqual(code, 0, default)
        self.assertNotIn("汗珠", default["prompt"])
        self.assertNotIn("鼻尖", default["prompt"])
        picks = [
            {"id": "phys-sweat-run-temples", "subject": "a"},
            {"id": "phys-flush-cold-nose", "subject": "b"},
            {"id": "phys-tear-wind-waterline", "subject": "b"},
        ]
        with TemporaryDirectory() as folder:
            options = Path(folder) / "picks.json"
            options.write_text(_json({"selections": picks}), encoding="utf-8")
            code, applied = run("assets", "compose", "-", "--selections", str(options), "--json", data=_json(scene))
        self.assertEqual(code, 0, applied)
        self.assertEqual(scene, snapshot)
        self.assertEqual(set(applied["fields"]["subjects.a.physiology"]["value"]["channels"]), {"sweat"})
        self.assertEqual(set(applied["fields"]["subjects.b.physiology"]["value"]["channels"]), {"flushing", "tear_film"})
        self.assertEqual({k: applied["fields"][k] for k in scene["fields"]}, scene["fields"])
