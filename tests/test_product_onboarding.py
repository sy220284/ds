"""Product first use and legacy paths through the public CLI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "03-product.json"
IDENTITY_CODE = "DELIVERY_PRODUCT_IDENTITY_REQUIRED"


def run(*args, data=None):
    cmd = [sys.executable, "-B", "-m", "ds", *map(str, args), "--json"]
    incoming = json.dumps(data, ensure_ascii=False) if data is not None else None
    cp = subprocess.run(cmd, cwd=ROOT, input=incoming, capture_output=True,
                        encoding="utf-8", timeout=20, check=False)
    return cp.returncode, json.loads(cp.stdout)


def without_product():
    legacy = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    legacy["fields"].pop("product", None)
    return legacy


class ProductOnboardingTests(unittest.TestCase):
    def test_published_product_example_drafts_and_delivers_without_subjects(self):
        code, draft = run("draft", EXAMPLE)
        self.assertEqual(code, 0, draft)
        self.assertTrue(draft["ready"], draft["next"])
        self.assertEqual(draft["next"], [])
        scene = draft["scene"]
        self.assertFalse(any(path.startswith(("subjects.", "character.")) for path in scene["fields"]))
        product = scene["fields"]["product"]["value"]
        self.assertIn("松绿", product)
        for command in ("validate", "compile"):
            with self.subTest(command=command):
                code, result = run(command, "-", "--delivery", data=scene)
                self.assertEqual(code, 0, result)
                self.assertTrue(result["ok"])
                if command == "compile":
                    self.assertIn(product, result["prompt"])

    def test_legacy_product_has_one_actionable_draft_task_and_can_be_revised(self):
        legacy = without_product()
        code, plain = run("compile", "-", data=legacy)
        self.assertEqual(code, 0, plain)
        code, strict = run("validate", "-", "--strict", data=legacy)
        self.assertEqual(code, 0, strict)
        code, delivery = run("compile", "-", "--delivery", data=legacy)
        self.assertEqual(code, 2, delivery)
        self.assertEqual([row["code"] for row in delivery["issues"]], [IDENTITY_CODE])

        code, draft = run("draft", "-", data=legacy)
        self.assertEqual(code, 0, draft)
        self.assertFalse(draft["ready"])
        self.assertEqual(draft["coverage"]["missing"], ["product"])
        self.assertEqual(len(draft["next"]), 1, draft["next"])
        task, = draft["next"]
        self.assertEqual((task["path"], task["action"], task["code"]),
                         ("product", "fill", IDENTITY_CODE))
        self.assertIn("物品名称", task["message"])
        scene = draft["scene"]
        with tempfile.TemporaryDirectory() as dirname:
            changes = Path(dirname) / "product.json"
            changes.write_text(json.dumps({"product": "实验用无字绿釉陶杯"}), encoding="utf-8")
            code, repaired = run("revise", "-", "--changes", changes, data=scene)
        self.assertEqual(code, 0, repaired)
        self.assertEqual({path for path, entry in scene["fields"].items()
                          if repaired["fields"][path] != entry}, {"product"})
        self.assertEqual(run("compile", "-", "--delivery", data=repaired)[0], 0)

    def test_filled_but_unidentified_product_reports_a_correction_not_missing_fill(self):
        scene = without_product()
        scene["fields"]["product"] = {"value": {"finish": "亮釉"}, "status": "specified"}
        code, draft = run("draft", "-", data=scene)
        self.assertEqual(code, 0, draft)
        self.assertFalse(draft["ready"])
        self.assertNotIn("product", draft["coverage"]["missing"])
        self.assertEqual(len(draft["next"]), 1, draft["next"])
        task, = draft["next"]
        self.assertEqual((task["path"], task["action"], task["code"]),
                         ("product", "resolve_issue", IDENTITY_CODE))
