"""Scene-owned auto effects cannot survive a different confirmed physical site."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli


class StaleSceneEffectTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="ds-scene-effect-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def cli(self, *args, code=0):
        out = run_cli(*map(str, args), "--json")
        self.assertEqual(out.returncode, code, out.stdout[:1400] + out.stderr[:300])
        return json.loads(out.stdout)

    def source(self, brief="女生在车站"):
        return self.cli("create", brief, "--scene-only")

    def strict(self, source, code=0):
        return self.cli("compile", self.write("strict.json", source), "--delivery",
                        "--require-coordination", "--handoff", code=code)

    def test_relocate_partial_update_cannot_deliver_old_station_light_and_depth(self):
        source = self.source()
        path = self.write("source.json", source)
        req = self.cli("relocate", path)["required"]
        plan = {"goal": "女生在海边", "scene": "在海边",
                "decisions": {row["path"]: "keep" for row in req}}
        plan["decisions"]["palette"] = {"replace": "海面蓝灰与自然肤色"}
        result = self.cli("relocate", path, "--plan", self.write("plan.json", plan), code=2)
        self.assertEqual(result["error"]["code"], "relocation_invalid_result")
        self.assertEqual({i["path"] for i in result["error"]["details"]["issues"]
                          if i["code"] == "SHOT_AUTO_EFFECT_FACT_CONFLICT"},
                         {"fields.light", "fields.depth"})
        plan["decisions"].update({"light": {"replace": "海边已有柔和侧光"},
                                  "depth": {"replace": "海岸线与远处水面形成纵深"}})
        fixed = self.cli("relocate", path, "--plan", self.write("plan.json", plan))
        self.assertEqual(fixed["fields"]["layout"], source["fields"]["layout"])
        self.assertEqual(fixed["fields"]["aspect_ratio"], source["fields"]["aspect_ratio"])
        self.assertNotIn("车站", self.strict(fixed)["prompt"])

    def test_raw_scene_change_checks_all_owned_components_not_just_palette(self):
        for old, new in (("车站", "海边"), ("海边", "花园"), ("花园", "图书馆")):
            with self.subTest(old=old, new=new):
                scene = self.source("女生在" + old)
                scene["goal"] = "女生在" + new
                scene["fields"]["scene"] = {"status": "specified", "value": "在" + new}
                scene["fields"]["palette"] = {"status": "specified", "value": "自然中性色"}
                blocked = self.strict(scene, code=2)
                self.assertIsNone(blocked["prompt"])
                self.assertEqual({i["path"] for i in blocked["issues"]
                                  if i["code"] == "SHOT_AUTO_EFFECT_FACT_CONFLICT"},
                                 {"fields.light", "fields.depth"})

    def test_existing_same_site_or_qualified_mixed_site_can_keep_exact_auto_effect(self):
        source = self.source()
        for site in ("在海边的车站", "在站台"):
            with self.subTest(site=site):
                changed = deepcopy(source)
                changed["goal"] = "女生" + site
                changed["fields"]["scene"] = {"status": "specified", "value": site}
                changed["fields"]["palette"] = {"status": "specified", "value": "自然中性色"}
                self.assertTrue(self.strict(changed)["ok"])

    def test_mixed_depth_exposes_only_lost_support_not_valid_coastal_light(self):
        source = self.source("女生在海边的车站")
        self.assertIn("车站", source["fields"]["depth"]["value"])
        self.assertIn("海岸线", source["fields"]["depth"]["value"])
        self.assertIn("海面", source["fields"]["light"]["value"])
        source["goal"] = "女生在海边"
        source["fields"]["scene"] = {"status": "specified", "value": "在海边"}
        source["fields"]["palette"] = {"status": "specified", "value": "自然中性色"}
        blocked = self.strict(source, code=2)
        self.assertEqual({i["path"] for i in blocked["issues"]
                          if i["code"] == "SHOT_AUTO_EFFECT_FACT_CONFLICT"}, {"fields.depth"})
        coastal = self.source("女生在海边")["fields"]["depth"]
        source["fields"]["depth"] = coastal
        accepted = self.strict(source)
        self.assertIn("海面", accepted["prompt"])
        self.assertNotIn("车站", accepted["prompt"])

    def test_explicitly_claimed_old_effect_not_retired_or_mislabelled_as_automatic(self):
        source = self.source()
        source["goal"] = "女生在海边"
        source["fields"]["scene"] = {"status": "specified", "value": "在海边"}
        source["fields"]["palette"] = {"status": "specified", "value": "自然中性色"}
        for path in ("light", "depth"):
            source["fields"][path]["source"] = "author"
        result = self.cli("validate", self.write("explicit.json", source))
        self.assertFalse(any(i["code"] == "SHOT_AUTO_EFFECT_FACT_CONFLICT" for i in result["issues"]))


if __name__ == "__main__":
    unittest.main()
