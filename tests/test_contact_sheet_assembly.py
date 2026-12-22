"""The optional PNG writer uses only explicit, verified local source paths."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ds.contact_sheet as sheets
from test_contact_sheet import SHOT_IDS

if find_spec("PIL"):
    from PIL import Image, PngImagePlugin
else:
    Image = None


@unittest.skipIf(Image is None, "requires optional Pillow extra")
class ContactSheetAssemblyTests(unittest.TestCase):
    COLORS = [(24, 48, 96), (112, 40, 20), (64, 90, 130),
              (228, 210, 60), (140, 88, 155), (50, 130, 100)]

    def setUp(self):
        self.assertTrue(hasattr(sheets, "assemble_contact_sheet"), "optional PNG writer is missing")
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(folder)
        self.output = self.folder / "comparison.png"
        self.sources = {}
        self.paths = {}
        for index, shot in enumerate(SHOT_IDS):
            width, height = (16, 20) if index == 1 else (8, 10)
            path = self.folder / f"fixture-{index}.png"
            with Image.new("RGB", (width, height), self.COLORS[index]) as image:
                image.putpixel((1 if width == 16 else 0, 1 if height == 20 else 0), (1, 2, 3))
                image.save(path)
            self.sources[shot] = {"id": f"synthetic-{index}", "width_px": width, "height_px": height,
                                  "frame_count": 1, "independent": True}
            self.paths[shot] = path

    def test_png_uses_explicit_order_exact_colors_and_full_tile_bounds(self):
        original_images = {shot: path.read_bytes() for shot, path in self.paths.items()}
        order = tuple(reversed(SHOT_IDS))
        result = sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5",
                                               shot_order=order)
        self.assertEqual(result["status"], "written")
        self.assertEqual(result["output"]["format"], "png")
        with Image.open(self.output) as image:
            self.assertEqual((image.format, image.size), ("PNG", (96, 126)))
            for index, point in enumerate(((36, 37), (60, 37), (36, 63), (60, 63), (36, 89), (60, 89))):
                self.assertEqual(image.getpixel(point), self.COLORS[-1 - index])
            self.assertEqual(image.getpixel((32, 32)), (1, 2, 3))
            self.assertEqual(image.getpixel((32, 84)), (1, 2, 3))  # A whole 16×20 tile downsampled to 8×10.
        second = self.folder / "second.png"
        sheets.assemble_contact_sheet(self.sources, self.paths, second, aspect_ratio="4:5", shot_order=order)
        self.assertEqual(second.read_bytes(), self.output.read_bytes())
        self.assertEqual({shot: path.read_bytes() for shot, path in self.paths.items()}, original_images)

    def test_preexisting_output_is_never_touched(self):
        self.output.write_bytes(b"keep these bytes")
        self.paths["front-soft"] = self.folder / "missing.png"
        with self.assertRaises(sheets.ContactSheetError) as raised:
            sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_OUTPUT_EXISTS")
        self.assertEqual(self.output.read_bytes(), b"keep these bytes")

    def test_zero_spacing_png_has_no_background_at_tile_edges(self):
        for index, shot in enumerate(SHOT_IDS):
            self.sources[shot].update(width_px=10, height_px=10)
            with Image.new("RGB", (10, 10), self.COLORS[index]) as image:
                image.save(self.paths[shot])
        sheets.assemble_contact_sheet(self.sources, self.paths, self.output,
                                      aspect_ratio="1:1", margin_px=0, gap_px=0)
        with Image.open(self.output) as image:
            self.assertEqual(image.size, (20, 30))
            for index, (x, y) in enumerate(((0, 0), (10, 0), (0, 10), (10, 10), (0, 20), (10, 20))):
                self.assertEqual(image.getpixel((x, y)), self.COLORS[index])
                self.assertEqual(image.getpixel((x + 9, y + 9)), self.COLORS[index])

    def test_same_ratio_wrong_decoded_size_or_reused_file_never_writes(self):
        with Image.new("RGB", (16, 20)) as wrong:
            wrong.save(self.paths["front-soft"])
        with self.assertRaises(sheets.ContactSheetError) as raised:
            sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_DECODED_SIZE")
        self.assertFalse(self.output.exists())

        self.paths["front-soft"] = self.paths["loop"]
        self.sources["front-soft"].update(width_px=16, height_px=20)
        with self.assertRaises(sheets.ContactSheetError) as raised:
            sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_REUSED_FILE")
        self.assertFalse(self.output.exists())

    def test_mixed_color_metadata_and_animated_files_are_rejected(self):
        info = PngImagePlugin.PngInfo()
        info.add(b"sRGB", b"\x00")
        with Image.new("RGB", (8, 10)) as source:
            source.save(self.paths["rim"], pnginfo=info)
        with self.assertRaises(sheets.ContactSheetError) as raised:
            sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_COLOR_MISMATCH")
        self.assertFalse(self.output.exists())

        with Image.new("RGB", (8, 10), "red") as frame, Image.new("RGB", (8, 10), "blue") as other:
            frame.save(self.paths["rim"], save_all=True, append_images=[other], duration=100)
        with self.assertRaises(sheets.ContactSheetError) as raised:
            sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_DECODED_FRAMES")
        self.assertFalse(self.output.exists())

    def test_common_color_metadata_survives_png_assembly(self):
        info = PngImagePlugin.PngInfo()
        info.add(b"sRGB", b"\x00")
        for shot, path in self.paths.items():
            with Image.new("RGB", (self.sources[shot]["width_px"], self.sources[shot]["height_px"])) as image:
                image.save(path, pnginfo=info)
        sheets.assemble_contact_sheet(self.sources, self.paths, self.output, aspect_ratio="4:5")
        with Image.open(self.output) as image:
            self.assertEqual(image.info.get("srgb"), 0)

    def test_metadata_plan_never_opens_a_file(self):
        with patch("builtins.open", side_effect=AssertionError("metadata-only planning tried to open a file")):
            self.assertEqual(sheets.plan_contact_sheet(self.sources, aspect_ratio="4:5")["status"], "planned")
