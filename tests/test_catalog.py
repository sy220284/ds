from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from ds import catalog


def build_zip(path, *, extra=None, reordered=False, omit_sample=False, unknown_row=False):
    root = "synthetic"
    first = "|无影策略|夜室例|保持稳定。|检视阴影边缘。|"
    second = "|纸面倾角 [样图](../assets/samples/p-04.jpg)|纸雕例|使用 10–20 mm。|避免变形。|"
    rows = [second, first] if reordered else [first, second]
    if unknown_row:
        rows.append("|错列|没有完整方法|")
    chapter = ("### 01 纸雕构图与镜头\n\n|手法|适用|怎么做|检查与调整|\n"
               "|---|---|---|---|\n" + "\n".join(rows) + "\n")
    files = {
        f"{root}/SKILL.md": "# 合成示例\n",
        f"{root}/references/index.md": "## 手法速查 · 1 类 2 项\n",
        f"{root}/references/01.md": chapter,
        f"{root}/references/examples.md": "## 实例\n\n### 纸雕用例\n\n测试实例内容。\n",
    }
    if not omit_sample:
        # One tiny JPEG codestream used only to exercise reference preservation.
        files[f"{root}/assets/samples/p-04.jpg"] = bytes.fromhex(
            "ffd8ffc0000b080001000101011100ffd9"
        )
    files.update(extra or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for key, value in files.items():
            z.writestr(key, value)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source.zip"
        self.pack = self.base / "pack"

    def test_import_preserves_exact_rows_images_and_example(self):
        build_zip(self.source)
        manifest = catalog.import_skill(self.source, self.pack)
        self.assertEqual(manifest["counts"], {
            "categories": 1, "entries": 2, "sample_images": 1, "examples": 1, "pdfs": 0
        })
        result = catalog.load_catalog(self.pack)
        entry = result["entries"][1]
        self.assertEqual(entry["name"], "纸面倾角")
        self.assertEqual(entry["applies_to"], "纸雕例")
        self.assertEqual(entry["method"], "使用 10–20 mm。")
        self.assertEqual(entry["checks"], "避免变形。")
        self.assertTrue(entry["source_row"].startswith("|纸面倾角 [样图]"))
        self.assertEqual(entry["source"]["line"], 6)
        self.assertEqual(entry["parameters"]["status"], "source_hints")
        self.assertEqual(entry["parameters"]["hints"][0]["unit"], "mm")
        self.assertEqual(result["entries"][0]["parameters"]["status"], "unstructured")
        self.assertEqual(result["examples"][0]["body"], "测试实例内容。")
        self.assertEqual(result["categories"][0]["name"], "纸雕构图与镜头")
        self.assertIn("lens", entry["dimensions"])
        self.assertTrue((self.pack / entry["asset_paths"][0]).is_file())

    def test_search_ranks_exact_name_before_body_and_supports_chinese(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        result = catalog.load_catalog(self.pack / "catalog.json")
        self.assertEqual([e["name"] for e in catalog.search_catalog(result, "避免变形")], ["纸面倾角"])
        self.assertEqual([e["name"] for e in catalog.search_catalog(result, "纸面倾角", 1)], ["纸面倾角"])
        self.assertEqual(len(catalog.search_catalog(result, "纸雕构图与镜头")), 2)
        self.assertEqual(len(catalog.search_catalog(result, "镜头")), 2)
        self.assertEqual(catalog.search_catalog(result, "完全找不到"), [])
        self.assertEqual(catalog.search_catalog(result, "全部 虚构"), [])
        self.assertEqual(catalog.search_catalog(result, "纸面 变形")[0]["name"], "纸面倾角")
        with self.assertRaises(catalog.CatalogError):
            catalog.search_catalog(result, "纸面", -1)
        self.assertEqual(catalog.search_catalog(result, "   "), [])

    def test_show_uses_stable_id_and_never_guesses(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        result = catalog.load_catalog(self.pack)
        left = result["entries"][0]
        self.assertEqual(catalog.show_entry(result, left["id"])["name"], "无影策略")
        with self.assertRaises(KeyError):
            catalog.show_entry(result, "无影")

    def test_reordering_source_rows_does_not_change_ids(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        before = {e["name"]: e["id"] for e in catalog.load_catalog(self.pack)["entries"]}
        build_zip(self.source, reordered=True)
        other = self.base / "other"
        catalog.import_skill(self.source, other)
        after = {e["name"]: e["id"] for e in catalog.load_catalog(other)["entries"]}
        self.assertEqual(before, after)

    def test_missing_linked_image_keeps_existing_output_untouched(self):
        build_zip(self.source, omit_sample=True)
        with self.assertRaises(catalog.CatalogError):
            catalog.import_skill(self.source, self.pack)
        self.assertFalse(self.pack.exists())

    def test_malformed_method_row_cannot_be_silently_dropped(self):
        build_zip(self.source, unknown_row=True)
        with self.assertRaises(catalog.CatalogError):
            catalog.import_skill(self.source, self.pack)
        self.assertFalse(self.pack.exists())

    def test_absolute_archive_member_is_rejected_before_writing(self):
        build_zip(self.source, extra={"/unscoped.md": "# not part of the archive root"})
        with self.assertRaises(catalog.CatalogError):
            catalog.import_skill(self.source, self.pack)
        self.assertFalse(self.pack.exists())

    def test_detects_duplicate_ids_in_catalog(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        path = self.pack / "catalog.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        result["entries"][0]["id"] = result["entries"][1]["id"]
        path.write_text(json.dumps(result), encoding="utf-8")
        with self.assertRaises(catalog.CatalogError):
            catalog.load_catalog(self.pack)

    def test_detects_changed_asset_when_verify_is_enabled(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        asset = self.pack / catalog.load_catalog(self.pack)["entries"][1]["asset_paths"][0]
        asset.write_bytes(b"X" + asset.read_bytes()[1:])
        with self.assertRaises(catalog.CatalogError):
            catalog.verify_catalog(self.pack)

    def test_invalid_pdf_never_materializes_pack(self):
        build_zip(self.source)
        invalid = self.base / "not-a.pdf"
        invalid.write_text("not a PDF")
        with self.assertRaises(catalog.CatalogError):
            catalog.import_skill(self.source, self.pack, original_pdf=invalid)
        self.assertFalse(self.pack.exists())

    def test_never_overwrites_nonempty_pack(self):
        build_zip(self.source)
        self.pack.mkdir()
        token = self.pack / "existing"
        token.write_text("unchanged")
        with self.assertRaises(catalog.CatalogError):
            catalog.import_skill(self.source, self.pack)
        self.assertEqual(token.read_text(), "unchanged")
        self.assertFalse((self.pack / "catalog.json").exists())

    def test_catalog_output_is_reproducible_with_same_source_bytes(self):
        build_zip(self.source)
        catalog.import_skill(self.source, self.pack)
        other = self.base / "other"
        catalog.import_skill(self.source, other)
        self.assertEqual((self.pack / "catalog.json").read_bytes(),
                         (other / "catalog.json").read_bytes())
        self.assertEqual((self.pack / "manifest.json").read_bytes(),
                         (other / "manifest.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
