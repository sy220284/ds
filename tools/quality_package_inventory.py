"""Compare tracked ds Python/JSON inventory to a wheel and installed package.

A stale flat module in build/lib can be hidden by Python's package precedence,
so a successful import alone is not an artifact integrity check.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def _is_package_source(name: str) -> bool:
    return name.startswith("ds/") and name.endswith((".py", ".json"))


def tracked_inventory(root: Path) -> dict[str, str]:
    """Use git's tracked paths, never recurse through build/ or untracked files."""
    result = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "ds"],
                            capture_output=True, check=True)
    names = result.stdout.decode("utf-8").split("\0")
    return {name: sha256((root / name).read_bytes()).hexdigest()
            for name in names if _is_package_source(name)}


def _inventory_counts(inventory: dict[str, str]) -> dict[str, int]:
    return {"python": sum(name.endswith(".py") for name in inventory),
            "json": sum(name.endswith(".json") for name in inventory)}


def wheel_inventory(wheel: Path) -> dict[str, str]:
    """Inspect actual ZIP entries; duplicate package entries cannot be hidden."""
    result: dict[str, str] = {}
    with ZipFile(wheel) as archive:
        for entry in archive.infolist():
            name = entry.filename
            if not _is_package_source(name):
                continue
            if name in result:
                raise ValueError(f"duplicate wheel entry: {name}")
            result[name] = sha256(archive.read(entry)).hexdigest()
    return result


def directory_inventory(package: Path) -> dict[str, str]:
    """Read the actual unpacked installed tree, not just distribution RECORD."""
    if not package.is_dir():
        raise ValueError(f"installed package directory is absent: {package}")
    return {f"ds/{path.relative_to(package).as_posix()}": sha256(path.read_bytes()).hexdigest()
            for path in package.rglob("*")
            if path.is_file() and path.suffix in (".py", ".json")}


def installed_package(python: Path) -> Path:
    # Isolated child resolves the installed distribution independently of the
    # checkout, and does not import ds. Inspect the actual filesystem afterwards.
    snippet = (
        "from importlib.metadata import distribution; "
        "print(distribution('ds-visual-workflow').locate_file('ds'))"
    )
    with TemporaryDirectory() as directory:
        result = subprocess.run([str(python.absolute()), "-I", "-c", snippet],
                                cwd=directory, capture_output=True, text=True, check=True)
    return Path(result.stdout.strip()).resolve()


def compare_inventories(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    """Require identical path sets and exact bytes (SHA-256)."""
    return ([f"missing: {name}" for name in sorted(expected.keys() - actual.keys())]
            + [f"unexpected: {name}" for name in sorted(actual.keys() - expected.keys())]
            + [f"changed: {name}" for name in sorted(expected.keys() & actual.keys())
               if expected[name] != actual[name]])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--installed-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--wheel-only", action="store_true")
    args = parser.parse_args()
    if args.wheel_only and args.wheel is None:
        parser.error("--wheel-only requires --wheel")
    expected = tracked_inventory(args.source_root.resolve())
    if not expected or not any(name.endswith(".py") for name in expected):
        raise ValueError("tracked ds source inventory is empty")
    report: dict = {"expected": _inventory_counts(expected)}
    errors = []
    if args.wheel is not None:
        actual = wheel_inventory(args.wheel)
        report["wheel"] = _inventory_counts(actual)
        errors.extend(f"wheel {error}" for error in compare_inventories(expected, actual))
    if not args.wheel_only:
        package = installed_package(args.installed_python)
        actual = directory_inventory(package)
        report["installed"] = {"path": str(package), **_inventory_counts(actual)}
        errors.extend(f"installed {error}" for error in compare_inventories(expected, actual))
    report["ok"] = not errors
    report["errors"] = errors
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
