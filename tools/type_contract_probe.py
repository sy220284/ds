"""Run real mypy positive/negative probes of the declared typed boundaries."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

POSITIVE = '''
from ds.json_values import JSONValue, _clone_json
from ds.scene_types import CompileResult, FieldRecord, HandoffReceipt, Issue, SceneSpec, ValidationResult
from ds.compiler import compile_scene, validate_scene
from ds.scene_validation import _field_entry, checked_scene
from ds.handoff_receipt import handoff_receipt
from ds.render_service import prepare_render_prompt

def json_roundtrip(raw: object) -> JSONValue:
    return _clone_json(raw)

def typed_record(raw: object) -> FieldRecord | None:
    return _field_entry("mood", raw, [])

def inactive_value(record: FieldRecord) -> None:
    if record["status"] == "unknown":
        value: None = record["value"]

def mutable_source(source: dict[str, str]) -> dict[str, str]:
    return checked_scene(source, "example")

def public_results(raw: object) -> tuple[CompileResult, ValidationResult]:
    return compile_scene(raw), validate_scene(raw)

def core_receipt(source: SceneSpec) -> HandoffReceipt:
    return handoff_receipt(compile_scene(source), source, prompt_style="legacy",
                           delivery=True, require_coordination=False)

def styled_receipt(source: SceneSpec) -> HandoffReceipt:
    compiled = prepare_render_prompt(compile_scene(source), "compact", None)
    return handoff_receipt(compiled, source, prompt_style="compact",
                           delivery=True, require_coordination=False)

value: JSONValue = {"nested": [False, None, {"z": 1}]}
issue: Issue = {"severity": "error", "code": "X", "path": "scene", "message": "x"}
'''
NEGATIVE = '''
from ds.json_values import JSONValue
from ds.scene_types import VariableField, Issue

def unvalidated(raw: object) -> JSONValue:
    return raw

field: VariableField = {"status": "variable", "value": "x", "locked": True}
issue: Issue = {"severity": "error", "code": "X", "message": "x"}
'''

def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "mypy", "--strict", "--no-incremental", "--no-warn-unused-configs", str(path)],
                          cwd=ROOT, capture_output=True, text=True, check=False)


def main() -> None:
    with TemporaryDirectory() as tmp:
        positive = Path(tmp, "positive.py")
        negative = Path(tmp, "negative.py")
        positive.write_text(POSITIVE, encoding="utf-8")
        negative.write_text(NEGATIVE, encoding="utf-8")
        valid = run(positive)
        if valid.returncode != 0:
            raise SystemExit("Positive type probe failed:\n" + valid.stdout + valid.stderr)
        invalid = run(negative)
        text = invalid.stdout + invalid.stderr
        # Reject the expected three type mistakes, not missing checker/import
        # infrastructure or any arbitrary nonzero process result.
        for line in (6, 8, 9):
            if f"negative.py:{line}: error:" not in text:
                raise SystemExit("Missing expected type diagnostic:\n" + text)
        if invalid.returncode != 1 or "Found 3 errors in 1 file" not in text:
            raise SystemExit("Unexpected negative probe result:\n" + text)
        print("Positive type probe accepted; all three negative cases rejected.")
        print(text.strip())


if __name__ == "__main__":
    main()
