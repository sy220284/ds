"""Independent apparel seeds: distinct visual writes, same-round lock protection."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.assets import AssetError, apply_assets, list_assets, load_asset_catalog
from test_compiler import add_subject, field, make_scene
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "ds/asset_data/precision_wardrobe.json"
COUNTS = {"silhouette":4, "clothing_detail":7, "garment_material":26, "garment_pattern":6, "ornament":3,
          "garment_finish":5, "garment_pairing":7}
QUERIES = {"服装轮廓": "silhouette", "领肩袖": "clothing_detail", "服装材质": "garment_material",
           "纹样": "garment_pattern", "配饰": "ornament", "后整理": "garment_finish", "材质搭配": "garment_pairing"}
BUNDLE = ["pw-silhouette-a-coat", "pw-detail-raglan-seam", "pw-material-linen-slub",
          "pw-pattern-cuff-border", "pw-ornament-silver-pin", "pw-finish-calendered-line", "pw-pair-gloss-matte"]


def base(group=False):
    scene = make_scene("portrait")
    add_subject(scene, "a")
    for path, value in {
        "subjects.a.appearance": "一位虚构成年人，脸型由原人物档案指定",
        "subjects.a.clothing": "旧麻外套，腕边可见；沿用外套本色",
        "subjects.a.skin_finish": "面颊低光泽，保持固有肤质",
        "material": "台沿浅石，窗框老木",
        "texture": "台沿有细砂点，老木纵纹断续",
        "framing": {"shot": "全身", "visible": ["long_coat_hem", "a.left_hand"]},
    }.items():
        scene["fields"][path] = field(value)
    if group:
        add_subject(scene, "b")
        scene["fields"]["interaction"] = field({"participants":["a","b"],"description":"在窗下并肩站立"})
    return scene


class PrecisionWardrobeTests(unittest.TestCase):
    def test_discovery_counts_unique_options_and_no_linked_writes(self):
        catalog = load_asset_catalog(PACK)
        rows = list_assets(catalog, tag="服装精细")
        self.assertEqual(len(rows),58)
        self.assertEqual(Counter(r["dimension"] for r in rows), COUNTS)
        self.assertEqual(len({json.dumps(r["value"],sort_keys=True,ensure_ascii=False) for r in rows}),58)
        self.assertTrue(all(not r.get("patches") for r in rows))
        for query,axis in QUERIES.items():
            matches = list_assets(catalog, dimension=query)
            self.assertEqual({r["target"] for r in matches}, {f"subjects.{{subject}}.{axis}"})
            self.assertEqual(len(matches), COUNTS[axis])

    def test_all_presets_apply_and_compile_by_real_cli_one_owned_field_each(self):
        scene = base()
        catalog = load_asset_catalog(PACK)
        for row in list_assets(catalog):
            with self.subTest(asset=row["id"]):
                code, updated = run("assets", "apply", "-", row["id"], "--subject", "a", "--catalog", str(PACK),
                                    "--json", data=json.dumps(scene,ensure_ascii=False))
                self.assertEqual(code, 0, updated)
                path = row["target"].replace("{subject}", "a")
                self.assertEqual(set(updated["fields"])-set(scene["fields"]), {path})
                self.assertEqual(updated["fields"][path]["source"], f"asset:{row['id']}")
                self.assertEqual({k:updated["fields"][k] for k in scene["fields"]}, scene["fields"])
                code, compiled = run("compile", "-", "--prompt-style", "compact", "--json",
                                     data=json.dumps(updated,ensure_ascii=False))
                self.assertEqual(code, 0, compiled)
                parts = row["value"].values() if isinstance(row["value"],dict) else (row["value"],)
                for text in parts:
                    self.assertIn(text.rstrip("。"), compiled["prompt"])
                self.assertNotIn(row["id"], compiled["prompt"])

    def test_seven_compatible_layers_compose_without_global_material_or_other_actor(self):
        scene = base(group=True)
        choices = {"selections": [{"id":name,"subject":"a"} for name in BUNDLE]}
        with TemporaryDirectory() as folder:
            params = Path(folder) / "picks.json"
            params.write_text(json.dumps(choices,ensure_ascii=False),encoding="utf-8")
            code, composed = run("assets", "compose", "-", "--selections", str(params), "--catalog", str(PACK),
                                 "--json", data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(code, 0, composed)
        self.assertEqual({k:composed["fields"][k] for k in scene["fields"]}, scene["fields"])
        self.assertEqual(set(composed["fields"])-set(scene["fields"]), {f"subjects.a.{k}" for k in COUNTS})
        for fmt in ("full","compact","legacy"):
            code, compiled = run("compile", "-", "--prompt-style", fmt, "--json", data=json.dumps(composed,ensure_ascii=False))
            self.assertEqual(code, 0, compiled)
            for anchor in ("衣摆向下", "插肩缝", "纱节", "袖口", "拉丝银胸针", "面颊低光泽", "台沿浅石", "光哑反差", "轧光"):
                self.assertIn(anchor, compiled["prompt"],anchor)

    def test_parent_and_child_same_round_locks_prevent_bypass_and_are_actor_local(self):
        catalog = load_asset_catalog()
        for protect in ("locked", "coherence.fixed"):
            for identity in BUNDLE:
                scene=base(group=True)
                path="subjects.a.clothing"
                if protect == "locked":
                    scene["fields"][path]["locked"] = True
                else:
                    scene["coherence"] = {"fixed":{path:scene["fields"][path]["value"]}}
                saved = deepcopy(scene)
                with self.assertRaises(AssetError) as error:
                    apply_assets(scene,[{"id":identity,"subject":"a"}],catalog)
                self.assertEqual(error.exception.code, "asset_locked_field")
                self.assertEqual(scene,saved)
                self.assertNotEqual(apply_assets(scene,[{"id":identity,"subject":"b"}],catalog),scene)
            scene=base()
            scene["fields"]["subjects.a.clothing_detail"]=field("保留已经选定的领口结构")
            if protect == "locked":
                scene["fields"]["subjects.a.clothing_detail"]["locked"]=True
            else:
                scene["coherence"]={"fixed":{"subjects.a.clothing_detail":"保留已经选定的领口结构"}}
            saved = deepcopy(scene)
            with self.assertRaises(AssetError) as error:
                apply_assets(scene,[{"id":"pw-detail-square-neck","subject":"a"}],catalog)
            # 子轴 locked 直接拒；coherence.fixed 子轴由输出校验兜底，两路都不得改场景。
            self.assertIn(error.exception.code,("asset_locked_field","asset_invalid_output"))
            self.assertEqual(scene,saved)
            self.assertNotEqual(apply_assets(scene,[{"id":"pw-ornament-silver-pin","subject":"a"}],catalog),scene)

    def test_same_axis_conflict_and_long_hem_visibility_are_atomic(self):
        catalog = load_asset_catalog(PACK)
        scene=base()
        snapshot=deepcopy(scene)
        choices=[{"id":name,"subject":"a"} for name in ("pw-material-linen-slub","pw-material-silk-satin")]
        with self.assertRaises(AssetError) as conflict:
            apply_assets(scene,choices,catalog)
        self.assertEqual(conflict.exception.code,"asset_conflict")
        self.assertEqual(scene,snapshot)
        scene["fields"]["framing"] = field({"shot":"中景","excluded":["long_coat_hem"]})
        saved=deepcopy(scene)
        with self.assertRaises(AssetError) as missing:
            apply_assets(scene,[{"id":"pw-silhouette-long-panel","subject":"a"}],catalog)
        self.assertEqual(missing.exception.code,"asset_requirement")
        self.assertEqual(scene,saved)

    def test_fabric_construction_finish_and_pairing_are_different_fields(self):
        catalog = load_asset_catalog(PACK)
        pairs = list_assets(catalog, dimension="材质搭配")
        self.assertEqual({row["value"]["对照维度"] for row in pairs},
                         {"光哑反差", "软硬反差", "虚实反差", "粗细反差", "轻重反差", "冷暖质感反差", "平立反差"})
        self.assertTrue(all(set(row["value"]) == {"对照维度","主体部位","局部部位","交界表现"} for row in pairs))
        output = apply_assets(base(),[{"id":name,"subject":"a"} for name in
                                     ("pw-material-cotton-poplin","pw-finish-brushed-matte","pw-pair-gloss-matte")],catalog)
        face = output["fields"]
        self.assertIn("纤维或基材",face["subjects.a.garment_material"]["value"])
        self.assertIn("织物组织",face["subjects.a.garment_material"]["value"])
        self.assertNotIn("后整理工艺",face["subjects.a.garment_material"]["value"])
        self.assertIn("后整理工艺",face["subjects.a.garment_finish"]["value"])
        self.assertEqual(face["subjects.a.garment_pairing"]["value"]["对照维度"],"光哑反差")
