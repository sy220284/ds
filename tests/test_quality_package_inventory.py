"""Actual packaging inventory must not accept stale source from build/lib."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import subprocess
import unittest
import warnings

from tools.quality_package_inventory import (
    compare_inventories, directory_inventory, tracked_inventory, wheel_inventory,
)


def digest(data):
    return sha256(data).hexdigest()


class PackageInventoryTests(unittest.TestCase):
    def test_wheel_rejects_stale_flat_cli_even_when_package_exists(self):
        with TemporaryDirectory() as tmp:
            wheel = Path(tmp, "sample.whl")
            expected = {"ds/cli/__init__.py": digest(b"main"),
                        "ds/asset_data/sample.json": digest(b"{}")}
            with ZipFile(wheel, "w") as z:
                z.writestr("ds/cli/__init__.py", b"main")
                z.writestr("ds/cli.py", b"stale")
                z.writestr("ds/asset_data/sample.json", b"{}")
                z.writestr("sample.dist-info/METADATA", b"metadata")
            self.assertIn("unexpected: ds/cli.py", compare_inventories(expected, wheel_inventory(wheel)))

    def test_duplicate_wheel_paths_do_not_silently_overwrite(self):
        with TemporaryDirectory() as tmp:
            wheel = Path(tmp, "sample.whl")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with ZipFile(wheel, "w") as z:
                    z.writestr("ds/cli/__init__.py", b"main")
                    z.writestr("ds/cli/__init__.py", b"shadowed")
            with self.assertRaisesRegex(ValueError, "duplicate wheel entry"):
                wheel_inventory(wheel)

    def test_directory_exact_content_and_missing_file(self):
        with TemporaryDirectory() as tmp:
            package = Path(tmp, "ds")
            (package / "cli").mkdir(parents=True)
            (package / "cli" / "__init__.py").write_bytes(b"main")
            (package / "cli.py").write_bytes(b"stale")
            (package / "cli" / "__pycache__").mkdir()
            (package / "cli" / "__pycache__/main.pyc").write_bytes(b"cache")
            expected = {"ds/cli/__init__.py": digest(b"different"),
                        "ds/asset_data/missing.json": digest(b"{}")}
            self.assertEqual(compare_inventories(expected, directory_inventory(package)), [
                "missing: ds/asset_data/missing.json",
                "unexpected: ds/cli.py",
                "changed: ds/cli/__init__.py",
            ])

    def test_tracked_inventory_does_not_count_build_or_untracked_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "ds").mkdir()
            (root / "ds/__init__.py").write_bytes(b"tracked")
            (root / "ds/cli.py").write_bytes(b"untracked")
            (root / "build/lib/ds").mkdir(parents=True)
            (root / "build/lib/ds/cli.py").write_bytes(b"stale")
            subprocess.run(["git", "-C", str(root), "add", "ds/__init__.py"], check=True)
            self.assertEqual(tracked_inventory(root), {"ds/__init__.py": digest(b"tracked")})

    def test_clean_wheel_and_install_tree_agree(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "ds"
            package.mkdir()
            (package / "__init__.py").write_bytes(b"main")
            wheel = root / "sample.whl"
            with ZipFile(wheel, "w") as z:
                z.writestr("ds/__init__.py", b"main")
            expected = {"ds/__init__.py": digest(b"main")}
            self.assertEqual(compare_inventories(expected, wheel_inventory(wheel)), [])
            self.assertEqual(compare_inventories(expected, directory_inventory(package)), [])
