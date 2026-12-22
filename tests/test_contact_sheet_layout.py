"""Explicit column-by-row layouts keep six independent source frames intact."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.contact_sheet import ContactSheetError, assemble_contact_sheet, plan_contact_sheet
from test_contact_sheet import SHOT_IDS, sources

if find_spec("PIL"):
    from PIL import Image
else:
    Image = None

REPO = Path(__file__).resolve().parents[1]


def run_cli(images, *args, ratio="4:5"):
    return subprocess.run(
        [sys.executable, "-m", "ds", "contact-sheet", "-", "--ratio", ratio, "--json", *args],
        input=json.dumps(images), cwd=REPO, text=True, capture_output=True, check=False,
    )


class ContactSheetLayoutTests(unittest.TestCase):
    def test_explicit_legacy_layout_has_identical_serialized_plan(self):
        images = sources()
        for margin, gap in ((32, 16), (0, 0), (3, 7)):
            with self.subTest(margin=margin, gap=gap):
                implicit = plan_contact_sheet(images, aspect_ratio="4:5", margin_px=margin, gap_px=gap)
                explicit = plan_contact_sheet(images, aspect_ratio="4:5", layout="2x3",
                                              margin_px=margin, gap_px=gap)
                self.assertEqual(json.dumps(implicit), json.dumps(explicit))

    def test_landscape_uses_authored_row_major_order_and_smallest_whole_frame(self):
        images = sources()
        images["butterfly"].update(width_px=800, height_px=1000)
        original = deepcopy(images)
        order = tuple(reversed(SHOT_IDS))
        plan = plan_contact_sheet(images, aspect_ratio="8:10", layout="3x2", shot_order=order)
        self.assertEqual(plan["layout"], {
            "columns": 3, "rows": 2, "order": "row-major", "margin_px": 32, "gap_px": 16,
            "width_px": 2496, "height_px": 2080, "fit": "whole_image_no_crop_or_upscale",
        })
        self.assertEqual([slot["shot_id"] for slot in plan["slots"]], list(order))
        self.assertEqual([(slot["row"], slot["column"], slot["box_px"]) for slot in plan["slots"]], [
            (1, 1, [32, 32, 800, 1000]), (1, 2, [848, 32, 800, 1000]),
            (1, 3, [1664, 32, 800, 1000]), (2, 1, [32, 1048, 800, 1000]),
            (2, 2, [848, 1048, 800, 1000]), (2, 3, [1664, 1048, 800, 1000]),
        ])
        self.assertEqual(images, original)
        self.assertEqual(plan, plan_contact_sheet(dict(reversed(list(images.items()))),
                                                aspect_ratio="4:5", layout="3x2", shot_order=order))

    def test_layout_accepts_only_exact_supported_strings(self):
        for invalid in (None, True, 6, 3.2, [], {}, (3, 2), "3X2", "3×2", " 3x2", "3x2 ", "1x6", "2x2"):
            with self.subTest(layout=invalid):
                with self.assertRaises(ContactSheetError) as raised:
                    plan_contact_sheet(sources(), aspect_ratio="4:5", layout=invalid)
                self.assertEqual((raised.exception.code, raised.exception.path),
                                 ("CONTACT_SHEET_LAYOUT", "layout"))

    def test_landscape_keeps_six_distinct_single_frame_same_ratio_inputs_required(self):
        for patch, code in (
            ({"id": "fictional-file-1"}, "CONTACT_SHEET_DUPLICATE_IMAGE"),
            ({"height_px": 2001}, "CONTACT_SHEET_IMAGE_ASPECT"),
            ({"frame_count": 2}, "CONTACT_SHEET_NOT_INDEPENDENT"),
            ({"independent": False}, "CONTACT_SHEET_NOT_INDEPENDENT"),
        ):
            with self.subTest(patch=patch):
                images = sources()
                images["loop"].update(patch)
                with self.assertRaises(ContactSheetError) as raised:
                    plan_contact_sheet(images, aspect_ratio="4:5", layout="3x2")
                self.assertEqual(raised.exception.code, code)
        with self.assertRaises(ContactSheetError) as raised:
            plan_contact_sheet(sources(), aspect_ratio="4:5", layout="3x2", shot_order=SHOT_IDS[:3])
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_ORDER")

    def test_cli_plan_layout_and_default_bytes(self):
        implicit = run_cli(sources())
        explicit = run_cli(sources(), "--layout", "2x3")
        landscape = run_cli(sources(), "--layout", "3x2", "--margin", "0", "--gap", "0")
        for result in (implicit, explicit, landscape):
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(implicit.stdout, explicit.stdout)
        plan = json.loads(landscape.stdout)
        self.assertEqual((plan["layout"]["width_px"], plan["layout"]["height_px"]), (4800, 4000))
        self.assertEqual([s["box_px"][:2] for s in plan["slots"]],
                         [[0, 0], [1600, 0], [3200, 0], [0, 2000], [1600, 2000], [3200, 2000]])
        invalid = run_cli(sources(), "--layout", "2x2")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("2x3", invalid.stderr + invalid.stdout)
        self.assertIn("3x2", invalid.stderr + invalid.stdout)


@unittest.skipIf(Image is None, "requires optional Pillow extra")
class ContactSheetLayoutPixelTests(unittest.TestCase):
    COLORS = [(201, 10, 15), (12, 192, 27), (17, 22, 183),
              (193, 189, 20), (181, 20, 174), (20, 174, 173)]

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.images = sources()
        self.paths = {}
        for index, shot in enumerate(SHOT_IDS):
            width, height = (16, 20) if index == 1 else (8, 10)
            self.images[shot].update(width_px=width, height_px=height)
            path = self.folder / f"color-{index}.png"
            with Image.new("RGB", (width, height), self.COLORS[index]) as pic:
                pic.save(path)
            self.paths[shot] = str(path)
        self.map_file = self.folder / "paths.json"
        self.map_file.write_text(json.dumps(self.paths), encoding="utf-8")

    def test_real_cli_writes_both_orientations_in_user_order_without_seams(self):
        original = {path: Path(path).read_bytes() for path in self.paths.values()}
        order = list(reversed(SHOT_IDS))
        for layout, cols, rows in (("2x3", 2, 3), ("3x2", 3, 2)):
            with self.subTest(layout=layout):
                output = self.folder / f"{layout}.png"
                result = run_cli(self.images, "--layout", layout, "--order", *order,
                                 "--files", str(self.map_file), "--output", str(output),
                                 "--margin", "0", "--gap", "0")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                receipt = json.loads(result.stdout)
                self.assertEqual(receipt["status"], "written")
                self.assertEqual((receipt["output"]["width_px"], receipt["output"]["height_px"]),
                                 (8 * cols, 10 * rows))
                self.assertEqual((receipt["plan"]["layout"]["columns"], receipt["plan"]["layout"]["rows"]),
                                 (cols, rows))
                with Image.open(output) as pic:
                    self.assertEqual(pic.size, (8 * cols, 10 * rows))
                    # Every pixel, including tile seams and outer corners, must be a source color.
                    expected = [self.COLORS[SHOT_IDS.index(order[(y // 10) * cols + x // 8])]
                                for y in range(10 * rows) for x in range(8 * cols)]
                    actual = [pic.getpixel((x, y)) for y in range(10 * rows) for x in range(8 * cols)]
                    self.assertEqual(actual, expected)
                saved = output.read_bytes()
                again = run_cli(self.images, "--layout", layout, "--files", str(self.map_file),
                                "--output", str(output))
                self.assertEqual(again.returncode, 2)
                self.assertEqual(json.loads(again.stdout)["error"]["code"], "CONTACT_SHEET_OUTPUT_EXISTS")
                self.assertEqual(output.read_bytes(), saved)
        self.assertEqual({path: Path(path).read_bytes() for path in self.paths.values()}, original)

    def test_assembler_default_png_bytes_are_unchanged_by_explicit_legacy_layout(self):
        implicit, explicit = self.folder / "default.png", self.folder / "explicit.png"
        assemble_contact_sheet(self.images, self.paths, implicit, aspect_ratio="4:5")
        assemble_contact_sheet(self.images, self.paths, explicit, aspect_ratio="4:5", layout="2x3")
        self.assertEqual(implicit.read_bytes(), explicit.read_bytes())

    def test_square_landscape_cli_has_exact_three_by_two_output(self):
        for index, shot in enumerate(SHOT_IDS):
            self.images[shot].update(width_px=512, height_px=512)
            with Image.new("RGB", (512, 512), self.COLORS[index]) as pic:
                pic.save(self.paths[shot])
        output = self.folder / "square-landscape.png"
        result = run_cli(self.images, "--layout", "3x2", "--margin", "0", "--gap", "0",
                         "--files", str(self.map_file), "--output", str(output), ratio="1:1")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        with Image.open(output) as pic:
            self.assertEqual(pic.size, (1536, 1024))
            for index, (x, y) in enumerate(((0, 0), (512, 0), (1024, 0),
                                          (0, 512), (512, 512), (1024, 512))):
                for corner in ((x, y), (x + 511, y + 511)):
                    self.assertEqual(pic.getpixel(corner), self.COLORS[index])

    def test_landscape_rejects_reused_sources_and_mismatched_pixels_before_writing(self):
        output = self.folder / "rejected.png"
        paths = dict(self.paths)
        paths["rim"] = paths["front-soft"]
        with self.assertRaises(ContactSheetError) as raised:
            assemble_contact_sheet(self.images, paths, output, aspect_ratio="4:5", layout="3x2")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_REUSED_FILE")
        self.assertFalse(output.exists())
        with Image.new("RGB", (16, 20), "blue") as pic:
            pic.save(self.paths["rim"])
        with self.assertRaises(ContactSheetError) as raised:
            assemble_contact_sheet(self.images, self.paths, output, aspect_ratio="4:5", layout="3x2")
        self.assertEqual(raised.exception.code, "CONTACT_SHEET_DECODED_SIZE")
        self.assertFalse(output.exists())
