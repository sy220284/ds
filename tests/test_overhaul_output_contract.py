"""An explicit export destination must not silently become stdout preview."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_cli import run_cli


class OutputContractTests(unittest.TestCase):
    def test_every_json_export_refuses_empty_destination_before_processing(self):
        for command, args in (
            ("create", ("女生在花园",)),
            ("recommend", ("unused.json", "--atlas")),
            ("choose", ("unused.json", "--number", "1")),
            ("confirm-intent", ("unused.json", "--accept-prose")),
            ("plan", ("--text", "女生在花园")),
            ("apply-plan", ("unused.json", "--candidate", "literal")),
        ):
            with self.subTest(command=command):
                result = run_cli(command, *args, "--out", "", "--json")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["error"]["code"], "output_path")
                self.assertFalse(payload["ok"])
                self.assertNotIn("prompt", payload)

    def test_stdout_and_whitespace_paths_are_not_synthesized_output_files(self):
        with TemporaryDirectory() as folder:
            # Omission is still the intended stdout path.
            result = run_cli("plan", "--text", "女生在花园", "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["candidates"])
            # '-' denotes stdin elsewhere; it must not become a literal file.
            for path in ("-", "   "):
                result = run_cli("plan", "--text", "女生在花园", "--out", path, "--json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["error"]["code"], "output_path")
            target = Path(folder) / "plan.json"
            result = run_cli("plan", "--text", "女生在花园", "--out", str(target), "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(json.loads(target.read_text(encoding="utf-8"))["candidates"])


if __name__ == "__main__":
    unittest.main()
