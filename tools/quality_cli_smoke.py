"""Invoke only the installed ds executable from outside the checkout.

When run under coverage.py's subprocess patch, recorded ds code can only
come from the real child processes (this parent never imports ds).
"""
from pathlib import Path
from importlib.metadata import version
import os
import shutil
import subprocess
import tempfile


def main() -> None:
    cli = shutil.which("ds")
    if not cli:
        raise RuntimeError("installed ds executable not found")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("DS_CATALOG", None)
    with tempfile.TemporaryDirectory() as folder:
        for args in (["--version"], ["--help"], ["schema", "--json"],
                     ["method", "schema", "ds-aesthetic-tonal-scale", "--json"],
                     ["assets", "show", "mood-monumental", "--json"]):
            result = subprocess.run([str(Path(cli).resolve()), *args], cwd=folder, env=env,
                                    check=True, capture_output=True, text=True, timeout=30)
            if not result.stdout.strip():
                raise RuntimeError(f"installed ds returned no output for {args}")
            if args == ["--version"] and result.stdout.strip() != "ds " + version("ds-visual-workflow"):
                raise RuntimeError("installed CLI version differs from package metadata")
            print("installed ds", " ".join(args), "OK")
        # Exercise real parser failure in the installed entry point, not a
        # direct import or a mocked adapter.
        failure = subprocess.run([str(Path(cli).resolve()), "--json", "--not-a-command"],
                                 cwd=folder, env=env, capture_output=True, text=True, timeout=30)
        if failure.returncode != 2 or "usage_error" not in failure.stdout:
            raise RuntimeError("installed ds parser did not return its expected structured error")
        print("installed ds parser error OK")


if __name__ == "__main__":
    main()
