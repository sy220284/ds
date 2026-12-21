"""Offline atlas import contracts, using authored synthetic TSV only."""
from copy import deepcopy
from importlib import import_module, util
import json
from pathlib import Path
import tempfile
import unittest


# These tiny rows are synthetic parser fixtures, not copies of a private atlas.
COLORS = (
    "C990\t测试色阶\t用于抽象背景\t#aBcDeF #123456\t测试浅色 测试暗色\n"
    "P09-90\t材质色阶\t测试表面\t明暗对照\t#654321 #FEDCBA\t\n"
    "P10-90\t环境光色\t测试薄暮\t参考场景色\t#102030 #A0B0C0\t\n"
    "T98-90\t测试色名\t测试组合\t\t#010203 #040506\t测试一 测试二\n"
)
MATERIALS = "M01\t测试材料族\t测试织物甲 测试织物乙\t两种的织纹并不相同\t补列仅有未配图的候选说明\n"
PAIRS = "B01\t测试组合 测试织物甲／测试织物乙／测试饰件\n"


def scene():
    return {
        "schema_version": 1, "goal": "测试静物旁的人物", "profile": "portrait",
        "fields": {
            "subjects.a.appearance": {"status": "specified", "value": "成年人物"},
            "subjects.a.clothing": {"status": "specified", "value": "既有外衣"},
            "light": {"status": "specified", "value": "既有白光"},
        },
    }


class AtlasImportTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(util.find_spec("ds.atlas_import"), "offline atlas importer is missing")
        module = import_module("ds.atlas_import")
        self.importer, self.Error = module.import_atlas, module.AtlasImportError

    def assert_bad(self, kind, text, line, code="atlas_invalid_tsv"):
        with self.assertRaises(self.Error) as ctx:
            self.importer(**{kind: text})
        error = ctx.exception
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.code, code)
        self.assertEqual(error.line, line)
        self.assertEqual(error.path, f"{kind}:{line}")
        self.assertIn(str(line), str(error))

    def test_catalog_is_standalone_loadable_and_chinese_searchable(self):
        from ds.assets import load_asset_catalog, list_assets, normalize_asset_catalog
        catalog = self.importer(colors=COLORS, materials=MATERIALS, pairs=PAIRS)
        self.assertEqual(set(catalog), {"schema_version", "assets", "presets"})
        self.assertEqual(catalog["schema_version"], 1)
        self.assertEqual(catalog["presets"], [])
        self.assertEqual(len(catalog["assets"]), 8)
        self.assertEqual(normalize_asset_catalog(catalog), catalog)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "atlas.json"
            path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(load_asset_catalog(path), catalog)
        self.assertTrue(list_assets(catalog, query="测试织物乙"))
        self.assertTrue(list_assets(catalog, query="补列仅有未配图"))
        self.assertTrue(list_assets(catalog, query="测试浅色"))
        self.assertTrue(all(a["provenance"]["kind"] == "local" for a in catalog["assets"]))

    def test_one_palette_per_row_and_exact_swatch_name_preservation(self):
        catalog = self.importer(colors=COLORS)
        assets = {a["id"]: a for a in catalog["assets"]}
        self.assertEqual(len(assets), 4)
        row = assets["atlas-c990"]
        self.assertEqual(row["value"]["色值"], ["#aBcDeF", "#123456"])
        self.assertEqual(row["value"]["色名"], ["测试浅色", "测试暗色"])
        self.assertEqual(row["provenance"]["source_id"], "C990")
        self.assertNotIn("色名", assets["atlas-p09-90"]["value"])
        self.assertTrue(all(not a.get("patches") for a in assets.values()))
        self.assertEqual(assets["atlas-p09-90"]["target"], "material_tone_reference")
        self.assertEqual(assets["atlas-p10-90"]["target"], "ambient_color_reference")
        self.assertNotIn("比例", json.dumps(row["value"], ensure_ascii=False))
        self.assertNotIn("region", json.dumps(row["value"]))

    def test_color_names_never_silently_zip_or_truncate_unmatched_values(self):
        row = self.importer(colors="C990\t测试色阶\t\t#010203 #040506\t只有一个名称")["assets"][0]
        self.assertEqual(row["value"]["色值"], ["#010203", "#040506"])
        self.assertEqual(row["value"]["色名"], ["只有一个名称"])
        self.assertIn("未配对", row["description"])

    def test_repeated_swatches_and_rows_keep_distinct_origin_ids(self):
        rows = "C990\t重色测试甲\t\t#123456 #123456\t\nC991\t重色测试乙\t\t#123456 #123456\t"
        result = self.importer(colors=rows)["assets"]
        self.assertEqual([x["id"] for x in result], ["atlas-c990", "atlas-c991"])
        self.assertEqual(result[0]["value"]["色值"], ["#123456", "#123456"])

    def test_environment_surface_and_person_reference_scopes_do_not_change_subjects_or_lights(self):
        from ds.assets import apply_asset
        text = COLORS + "P08-90\t人物配色\t测试人物\t只作参考\t#246810 #ABC123\t\n"
        catalog = self.importer(colors=text)
        by_id = {a["id"]: a for a in catalog["assets"]}
        for identifier, expected in (("atlas-p09-90", "材质明暗"), ("atlas-p10-90", "环境光色"),
                                     ("atlas-p08-90", "人物与服装")):
            self.assertIn(expected, by_id[identifier]["value"]["参考范围"])
            before = scene()
            before["fields"]["palette"] = {"status": "specified", "value": "原配色"}
            after = apply_asset(before, identifier, catalog=catalog)
            self.assertEqual(after["fields"]["light"], before["fields"]["light"])
            self.assertEqual(after["fields"]["subjects.a.appearance"], before["fields"]["subjects.a.appearance"])
            self.assertEqual(after["fields"]["subjects.a.clothing"], before["fields"]["subjects.a.clothing"])
            self.assertNotIn("lights", after["fields"][by_id[identifier]["target"]]["value"])
            if identifier != "atlas-p08-90":
                self.assertEqual(after["fields"]["palette"], before["fields"]["palette"])

    def test_material_category_and_individual_samples_are_separate(self):
        catalog = self.importer(materials=MATERIALS)
        by_id = {a["id"]: a for a in catalog["assets"]}
        self.assertEqual(set(by_id), {"atlas-m01-category", "atlas-m01-sample-01", "atlas-m01-sample-02"})
        family = by_id["atlas-m01-category"]
        self.assertIn("kind:material_category", family["tags"])
        self.assertIn("两种的织纹并不相同", family["description"])
        self.assertIn("补列仅有未配图", family["description"])
        self.assertNotIn("测试织物甲", json.dumps(family["value"], ensure_ascii=False))
        for index, name in ((1, "测试织物甲"), (2, "测试织物乙")):
            sample = by_id[f"atlas-m01-sample-{index:02}"]
            self.assertIn("kind:material_sample", sample["tags"])
            self.assertEqual(sample["value"]["选项"], name)
            self.assertNotIn("两种的织纹并不相同", json.dumps(sample["value"], ensure_ascii=False))
            self.assertNotIn("补列", json.dumps(sample["value"], ensure_ascii=False))

    def test_material_finish_ornament_and_structure_preserve_separate_dimensions(self):
        text = "\n".join(f"M{n:02}\t测试分类{n}\t测试选项甲 测试选项乙\t对照提示\t补充说明"
                         for n in (1, 25, 26, 27, 28, 29, 30))
        catalog = self.importer(materials=text)
        expected = {1: "garment_material", 25: "garment_material", 26: "garment_finish",
                    27: "garment_finish", 28: "ornament", 29: "ornament", 30: "clothing_detail"}
        for asset in catalog["assets"]:
            family = int(asset["provenance"]["source_id"][1:])
            self.assertEqual(asset["target"], "subjects.{subject}." + expected[family])
        from ds.assets import apply_asset
        result = apply_asset(scene(), "atlas-m26-sample-01", subject="a", catalog=catalog)
        self.assertIn("subjects.a.garment_finish", result["fields"])

    def test_pairing_is_independent_and_preserves_multiword_component(self):
        from ds.assets import apply_asset
        text = "B01\t测试并置 测试材质 A／测试织物 B／测试配件\n"
        catalog = self.importer(pairs=text)
        row = catalog["assets"][0]
        self.assertEqual(row["target"], "subjects.{subject}.garment_pairing")
        self.assertEqual(row["value"]["搭配项"], ["测试材质 A", "测试织物 B", "测试配件"])
        self.assertIn("kind:garment_pairing", row["tags"])
        result = apply_asset(scene(), row["id"], subject="a", catalog=catalog)
        self.assertIn("subjects.a.garment_pairing", result["fields"])
        self.assertNotIn("subjects.a.garment_material", result["fields"])

    def test_ids_stable_under_row_reordering_and_repeated_calls(self):
        text = COLORS + "C991\t另一测试色\t\t#AA2200\t"
        one = self.importer(colors=text)
        two = self.importer(colors="\n".join(reversed(text.splitlines())))
        self.assertEqual({a["id"]: a for a in one["assets"]}, {a["id"]: a for a in two["assets"]})
        self.assertEqual(one, self.importer(colors=text))
        one["assets"][0]["value"]["色值"].clear()
        self.assertTrue(self.importer(colors=text)["assets"][0]["value"]["色值"])

    def test_utf8_bom_crlf_and_blank_lines_keep_physical_error_lines(self):
        valid = "\ufeff\r\n" + COLORS.replace("\n", "\r\n")
        self.assertEqual(len(self.importer(colors=valid)["assets"]), 4)
        self.assert_bad("colors", "\n" + COLORS.splitlines()[0] + "\n\nC991\ttoo-short", 4)

    def test_source_text_is_literal_even_if_it_looks_like_template_or_code(self):
        from ds.assets import apply_asset
        from ds.compiler import compile_scene
        literal = "测试{subject.__class__} {subject} {{保留}} ${HOME}; echo dummy"
        catalog = self.importer(materials=f"M01\t测试族\t{literal.replace(' ', '_')}\t对照\t补列")
        before = scene()
        snapshot = deepcopy(before)
        result = apply_asset(before, "atlas-m01-sample-01", subject="a", catalog=catalog)
        self.assertEqual(result["fields"]["subjects.a.garment_material"]["value"]["选项"], literal.replace(" ", "_"))
        self.assertEqual(before, snapshot)
        compiled = compile_scene(result, strict=False)
        self.assertTrue(compiled["ok"], compiled)
        self.assertIn(literal.replace(" ", "_"), compiled["prompt"])
        self.assertNotIn("M01", compiled["prompt"])
        self.assertNotIn("atlas-m01", compiled["prompt"])

    def test_rejects_empty_nontext_and_control_inputs(self):
        with self.assertRaises(self.Error) as ctx:
            self.importer()
        self.assertEqual(ctx.exception.code, "atlas_missing_input")
        for kind in ("colors", "materials", "pairs"):
            self.assert_bad(kind, "\n \n", 1, "atlas_empty_input")
            self.assert_bad(kind, b"not text", 1, "atlas_invalid_input")
        self.assert_bad("colors", COLORS.splitlines()[0] + "\x00", 1)
        self.assert_bad("colors", "C990\t坏\t\t#000000\t\ud800", 1)

    def test_rejects_wrong_columns_ids_hex_and_missing_required_fields(self):
        cases = [
            ("colors", "C990\t只有两列"),
            ("colors", "P10-90\t五列错\t描述\t#123456\t"),
            ("colors", "X990\t测试\t\t#123456\t"),
            ("colors", "C990\t测试\t\t#12ZZ00\t"),
            ("colors", "C990\t测试\t\t#123\t"),
            ("colors", "C990\t\t\t#123456\t"),
            ("colors", "C990\t测试\t\t\t"),
            ("materials", "M01\t测试\t\t说明\t补充"),
            ("pairs", "B01\t无搭配内容"),
            ("pairs", "B01\t测试 单一项目"),
            ("pairs", "B01\t测试 第一／／第三"),
        ]
        for kind, text in cases:
            with self.subTest(kind=kind, text=text):
                self.assert_bad(kind, text, 1)

    def test_duplicate_source_id_is_reported_on_second_physical_line(self):
        row = COLORS.splitlines()[0]
        self.assert_bad("colors", row + "\n\n" + row, 3, "atlas_duplicate_id")
        self.assert_bad("materials", MATERIALS + MATERIALS, 2, "atlas_duplicate_id")
        self.assert_bad("pairs", PAIRS + PAIRS, 2, "atlas_duplicate_id")

    def test_size_bound_has_source_line_and_never_returns_partial_pack(self):
        self.assert_bad("materials", "M01\t测试\t" + " ".join(f"样{n}" for n in range(65)) + "\t观察\t补充", 1)
        self.assert_bad("colors", "C990\t测试\t\t" + " ".join("#123456" for _ in range(65)) + "\t", 1)
        self.assert_bad("pairs", "B01\t测试 " + "／".join(f"项{n}" for n in range(65)), 1)


if __name__ == "__main__":
    unittest.main()
