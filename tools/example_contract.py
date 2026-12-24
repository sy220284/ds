"""Validate the example inventory and run declared offline workflows through CLI."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys


MANIFEST = "docs/examples-manifest.json"
KINDS = {"scene-complete", "scene-base", "brief", "variant-options", "field-patch",
         "field-overlay", "series-beats", "art-plan-request", "composition-plan",
         "intent-request", "asset-bindings", "asset-selection", "template-parameters",
         "python-demo", "reference-markdown"}
COMMANDS = {"ds": ["-m", "ds"], "python": [], "compare": ["-m", "ds.compare"]}


def load_manifest(root: Path) -> dict:
    return json.loads((root / MANIFEST).read_text(encoding="utf-8"))


def validate_manifest(root: Path, manifest: dict) -> list[str]:
    errors = []
    entries = manifest.get("entries")
    workflows = manifest.get("workflows")
    if manifest.get("schema_version") != 1 or not isinstance(entries, list) or not isinstance(workflows, dict):
        return ["manifest requires version 1, entries and workflows"]
    actual = {p.relative_to(root).as_posix() for p in (root / "examples").rglob("*")
              if p.is_file() and "__pycache__" not in p.parts}
    declared = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"path", "kind", "workflow", "expected", "requires"}:
            errors.append(f"invalid entry {entry!r}")
            continue
        path, kind, workflow = entry["path"], entry["kind"], entry["workflow"]
        if not isinstance(path, str) or not path.startswith("examples/") or ".." in PurePosixPath(path).parts:
            errors.append(f"invalid example path {path!r}")
            continue
        if path in declared:
            errors.append(f"duplicate example {path}")
        declared.add(path)
        if (not isinstance(kind, str) or kind not in KINDS or not isinstance(workflow, str)
                or workflow not in workflows or not isinstance(entry["expected"], str) or not entry["expected"]):
            errors.append(f"invalid role/workflow/expected status for {path}")
        if not isinstance(entry["requires"], list) or any(not isinstance(p, str) or p not in actual for p in entry["requires"]):
            errors.append(f"unknown prerequisite for {path}")
        sample = root / path
        if path not in actual:
            continue
        if sample.suffix == ".json":
            try:
                value = json.loads(sample.read_text(encoding="utf-8"))
            except ValueError as exc:
                errors.append(f"invalid JSON {path}: {exc}")
                continue
            has_scene_shape = (isinstance(value, dict) and value.get("schema_version") == 1
                               and {"goal", "profile", "fields"} <= value.keys())
            if has_scene_shape != (kind in {"scene-complete", "scene-base"}):
                errors.append(f"SceneSpec role mismatch for {path}")
            if kind in {"python-demo", "reference-markdown"}:
                errors.append(f"JSON example cannot have non-JSON role {path}")
        elif (sample.suffix, kind) not in {(".py", "python-demo"), (".md", "reference-markdown")}:
            errors.append(f"unexpected file/role {path}: {kind}")
    for path in sorted(actual - declared):
        errors.append(f"unlisted example: {path}")
    for path in sorted(declared - actual):
        errors.append(f"missing example: {path}")
    for name, workflow in workflows.items():
        if not isinstance(workflow, dict) or not isinstance(workflow.get("steps"), list) or not workflow["steps"]:
            errors.append(f"missing workflow steps: {name}")
            continue
        using = [entry for entry in entries if isinstance(entry, dict) and entry.get("workflow") == name]
        if not using:
            errors.append(f"unreferenced workflow: {name}")
        for step in workflow["steps"]:
            if (type(step) is not dict or step.get("command") not in COMMANDS or
                    not isinstance(step.get("args"), list) or type(step.get("exit")) is not int):
                errors.append(f"invalid command step in {name}")
        for entry in using:
            path = entry["path"]
            # A row is not covered just because it points at some workflow:
            # the file must be used as an input (or contained in the declared
            # synthetic archive directory).
            def arguments(step):
                return [a.replace("{example}", path) if workflow.get("for_each_entry") else a
                        for a in step.get("args", []) if isinstance(a, str)]
            step_args = [(step, arguments(step)) for step in workflow["steps"] if isinstance(step, dict)]
            consumed = any(path in args for _, args in step_args)
            if entry["kind"] == "reference-markdown":
                consumed = consumed or any(path.startswith(arg.rstrip("/") + "/")
                                           for _, args in step_args for arg in args if arg.startswith("examples/"))
            if not consumed:
                errors.append(f"workflow {name} does not consume {path}")

            def gate(command, flags, status):
                return any(step.get("command") == "ds" and args and args[0] == command
                           and path in args and all(flag in args for flag in flags)
                           and step.get("exit") == status for step, args in step_args)

            if entry["kind"] == "scene-complete" and not (
                gate("validate", {"--strict"}, 0)
                and gate("compile", {"--delivery", "--require-coordination"}, 0)
            ):
                errors.append(f"complete scene {path} lacks strict and delivery/coordination gates")
            if entry["kind"] == "scene-base" and not gate("validate", {"--strict"}, 2):
                errors.append(f"incomplete base {path} lacks its expected strict rejection")
    return errors


def _get(value, path):
    for item in path:
        value = value[item]
    return value


def _assertions(value, assertions, resolve_reference):
    errors = []
    for check in assertions:
        path = check.get("path", [])
        try:
            actual = _get(value, path)
        except (KeyError, IndexError, TypeError):
            errors.append(f"missing output at {path}")
            continue
        if "equals" in check and actual != check["equals"]:
            errors.append(f"{path} expected {check['equals']!r}; got {repr(actual)[:200]}")
        if "length" in check and (not isinstance(actual, (dict, list, str)) or len(actual) != check["length"]):
            errors.append(f"{path} expected length {check['length']}; got {repr(actual)[:200]}")
        if check.get("nonempty") and not actual:
            errors.append(f"{path} expected a nonempty result")
        if "contains" in check and (not isinstance(actual, (str, list, dict)) or check["contains"] not in actual):
            errors.append(f"{path} expected to contain {check['contains']!r}")
        for operation in ("equals_from", "not_equals_from"):
            if operation in check:
                reference = check[operation]
                try:
                    expected = resolve_reference(reference)
                except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                    errors.append(f"{path} could not read expectation {reference}: {exc}")
                    continue
                if (actual == expected) != (operation == "equals_from"):
                    errors.append(f"{path} {operation} {reference} failed; got {repr(actual)[:200]}")
    return errors


def _variant_contract(candidates, base, options, *, preserve_goal=False):
    """Verify distinct selected value-tuples; metadata alone is not a variation."""
    if not isinstance(candidates, list) or not candidates:
        return ["expected a nonempty list of variant SceneSpecs"]
    fields = base["fields"]
    axes = sorted(options)
    baseline = tuple(fields[path]["value"] for path in axes)
    seen = set()
    errors = []
    for index, candidate in enumerate(candidates, 1):
        try:
            if (candidate["schema_version"] != base["schema_version"]
                    or candidate["profile"] != base["profile"]):
                errors.append(f"variant {index} changed scene version or profile")
            authored = candidate["fields"]
            chosen = tuple(authored[path]["value"] for path in axes)
        except (KeyError, TypeError):
            errors.append(f"variant {index} is missing its SceneSpec or selected field")
            continue
        if set(authored) != set(fields) or any(authored.get(path) != fields[path] for path in fields if path not in options):
            errors.append(f"variant {index} modified fields outside the declared choices")
        # Goal/provenance may synchronize an exact literal with a chosen value
        # in other workflows. Here the example explicitly promises no such edit.
        editable_root = {"fields"} if preserve_goal else {"fields", "goal", "provenance"}
        if ({k: v for k, v in candidate.items() if k not in editable_root}
                != {k: v for k, v in base.items() if k not in editable_root}):
            errors.append(f"variant {index} changed unrelated scene metadata")
        for path, value in zip(axes, chosen):
            if value not in options[path]:
                errors.append(f"variant {index} {path} is not an explicitly selected option")
        if chosen == baseline:
            errors.append(f"variant {index} repeats the unchanged baseline")
        signature = json.dumps(chosen, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if signature in seen:
            errors.append(f"variant {index} repeats a previously selected value tuple")
        seen.add(signature)
    return errors


def execute_workflow(root: Path, workflow: dict, temporary: Path, *, example: str = "") -> list[str]:
    """Use argument arrays, never shell commands; write only to a temp directory."""
    temporary = temporary.resolve()
    env = dict(os.environ)
    env.pop("DS_CATALOG", None)

    def text_arg(value):
        if isinstance(value, str):
            return value.replace("{tmp}", str(temporary)).replace("{example}", example)
        return str(resolve_reference(value))

    def read_json_file(path):
        path = root / text_arg(path)
        return json.loads(path.read_text(encoding="utf-8"))

    def resolve_reference(reference):
        return _get(read_json_file(reference["from"]), reference["path"])

    def validate_variants(candidates, contract):
        errors = _variant_contract(candidates, read_json_file(contract["base"]), read_json_file(contract["options"]),
                                   preserve_goal=contract.get("preserve_goal", False))
        if errors:
            return errors
        for index, candidate in enumerate(candidates, 1):
            args = [sys.executable, "-m", "ds", "validate", "-", "--strict", "--json"]
            try:
                process = subprocess.run(args, cwd=root, env=env, input=json.dumps(candidate, ensure_ascii=False),
                                         capture_output=True, text=True, encoding="utf-8", timeout=90, check=False)
            except subprocess.TimeoutExpired:
                return [f"variant {index} strict validation timed out"]
            try:
                valid = json.loads(process.stdout).get("ok") is True
            except (ValueError, AttributeError):
                valid = False
            if process.returncode != 0 or not valid:
                return [f"variant {index} failed strict validation: {process.stdout[-1000:]} {process.stderr[-1000:]}"]
        return []

    for index, step in enumerate(workflow["steps"], 1):
        args = [sys.executable, *COMMANDS[step["command"]], *(text_arg(a) for a in step["args"])]
        if step["command"] in {"ds", "compare"}:
            args.append("--json")
        data = (json.dumps(step["stdin_json"], ensure_ascii=False) if "stdin_json" in step else
                Path(text_arg(step["stdin"])).read_text(encoding="utf-8") if "stdin" in step else None)
        try:
            process = subprocess.run(args, cwd=root, env=env, input=data, capture_output=True,
                                     text=True, encoding="utf-8", timeout=90, check=False)
        except subprocess.TimeoutExpired:
            return [f"step {index} timed out: {args[1:]}"]
        if process.returncode != step["exit"]:
            return [f"step {index} {args[1:]} expected exit {step['exit']}, got {process.returncode}: "
                    f"{process.stdout[-2000:]} {process.stderr[-1000:]}"]
        if step.get("json", True):
            try:
                value = json.loads(process.stdout)
            except ValueError as exc:
                return [f"step {index} did not produce JSON: {exc}, {process.stdout[:200]}"]
            errors = _assertions(value, step.get("assertions", []), resolve_reference)
            if not errors and "variant_contract" in step:
                errors = validate_variants(value, step["variant_contract"])
            if errors:
                return [f"step {index} {args[1:]}: {error}" for error in errors]
        if "output" in step:
            target = Path(text_arg(step["output"])).resolve()
            if not target.is_relative_to(temporary):
                return [f"step {index} output must stay in the temporary directory"]
            target.write_text(process.stdout, encoding="utf-8")
    return []
