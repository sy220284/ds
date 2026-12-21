"""CLI boundary for the local visual design toolkit."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import re
import sys
import zipfile
from collections.abc import Sequence
from typing import Any


class _CommandError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 2, **details: Any):
        super().__init__(message)
        self.status = status
        self.data = {"ok": False, "error": {"code": code, "message": message, **details}}


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        raise _CommandError("usage_error", message)


def _positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected an integer greater than zero")
    return number


def _json_flag(parser: argparse.ArgumentParser) -> None:
    # Keep an already-parsed global --json when the subparser has no such flag.
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="emit machine-readable JSON (also available before the command)")


def _make_parser() -> argparse.ArgumentParser:
    root = _Parser(prog="ds", description="Local visual scene design and prompt compilation.")
    _json_flag(root)
    commands = root.add_subparsers(dest="command", required=True)

    def sub(name: str, help_: str) -> argparse.ArgumentParser:
        parser = commands.add_parser(name, help=help_, description=help_)
        _json_flag(parser)
        return parser

    def scene_input(parser: argparse.ArgumentParser, name: str = "scene") -> None:
        parser.add_argument(name, metavar=name.upper(), help="path to a JSON object (or - for stdin)")

    def catalog(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--catalog", metavar="PATH", help="catalog directory or JSON (default: DS_CATALOG)")

    search = sub("search", "Search the visual method catalog.")
    search.add_argument("query")
    search.add_argument("--limit", type=_positive_int, default=10, metavar="N")
    catalog(search)

    show = sub("show", "Show the method with an exact catalog ID.")
    show.add_argument("id")
    catalog(show)

    validate = sub("validate", "Validate scene syntax and coverage.")
    scene_input(validate)
    validate.add_argument("--strict", action="store_true", help="require complete applicable scene fields")

    compile_ = sub("compile", "Compile a complete scene into a prompt.")
    scene_input(compile_)
    compile_.add_argument("--max-chars", type=_positive_int, metavar="N",
                          help="reject a prompt over N Unicode characters; never truncate it")

    variants = sub("variants", "Generate deterministic alternatives for unlocked variable fields.")
    scene_input(variants)
    variants.add_argument("--options", required=True, metavar="PATH", help="JSON choices by field path")
    variants.add_argument("--count", type=_positive_int, default=3, metavar="N")
    variants.add_argument("--seed", type=int, default=0, metavar="N")

    diff = sub("diff", "Compare two scenes by field.")
    scene_input(diff, "before")
    scene_input(diff, "after")

    revise = sub("revise", "Apply targeted changes without losing untouched scene details.")
    scene_input(revise)
    revise.add_argument("--changes", required=True, metavar="PATH", help="JSON values by field path")
    revise.add_argument("--unlock", action="append", default=[], metavar="FIELD",
                        help="allow one change to this locked field (repeatable)")

    merge = sub("merge", "Merge scene defaults and overrides subject to the base locks.")
    scene_input(merge, "base")
    scene_input(merge, "overlay")

    import_ = sub("import-skill", "Build a catalog pack from a local visual-craft-atlas ZIP.")
    import_.add_argument("zip", metavar="ZIP")
    import_.add_argument("--out", required=True, metavar="DIR")
    import_.add_argument("--original-pdf", metavar="PATH")
    import_.add_argument("--supplement-pdf", metavar="PATH")

    reframe = sub("reframe", "Adapt a layout to a target aspect without cutting must-keep subjects.")
    scene_input(reframe)
    reframe.add_argument("--ratio", required=True, help="target width:height, for example 9:16")
    reframe.add_argument("--framing", help="explicit replacement for conflicting shot-orientation wording")
    reframe.add_argument("--plan", action="store_true", help="include viewport, warnings and resulting scene")
    audit_series_ = sub("audit-series", "Compare composition choices across a planned series.")
    scene_input(audit_series_, "series")
    sub("schema", "Print machine-readable scene schema information.")
    method = sub("method", "List and execute parameterized visual techniques without images.")
    actions = method.add_subparsers(dest="method_action", required=True)
    def method_sub(name: str, help_: str) -> argparse.ArgumentParser:
        p = actions.add_parser(name, help=help_)
        _json_flag(p)
        return p
    listing = method_sub("list", "List model-ready rendering rules.")
    listing.add_argument("--query", default="")
    listing.add_argument("--category")
    spec = method_sub("schema", "Show a rule's typed inputs, defaults and limits.")
    spec.add_argument("id")
    render = method_sub("render", "Convert a rule and its parameters to picture instructions.")
    render.add_argument("id")
    render.add_argument("--params", metavar="JSON", help="path to an override JSON object; - reads stdin")
    apply = method_sub("apply", "Apply a compiled rule to a scene without changing locked fields.")
    scene_input(apply)
    apply.add_argument("id")
    apply.add_argument("--params", metavar="JSON", help="path to an override JSON object; - reads stdin")
    apply.add_argument("--subject", metavar="ID", help="bind a subject-specific rule")
    apply.add_argument("--append", action="store_true", help="keep older plain-text field content")
    return root


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> float:
    raise ValueError(f"not a finite JSON number: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        return _reject_nonfinite(value)
    return number


def _read_json(path: str) -> Any:
    label = "stdin" if path == "-" else path
    try:
        if path == "-":
            if hasattr(sys.stdin, "buffer"):
                content = sys.stdin.buffer.read().decode("utf-8-sig")
            else:
                content = sys.stdin.read().removeprefix("\ufeff")
        else:
            content = Path(path).read_text(encoding="utf-8-sig")
        result = json.loads(content, object_pairs_hook=_unique_keys,
                            parse_constant=_reject_nonfinite, parse_float=_finite_float)
        # Reject escaped lone surrogates before a scene can produce an invalid UTF-8 prompt.
        json.dumps(result, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError) as exc:
        raise _CommandError("invalid_json", f"{label}: {exc}", source=label) from exc
    return result


def _read_object(path: str) -> dict[str, Any]:
    value = _read_json(path)
    if not isinstance(value, dict):
        label = "stdin" if path == "-" else path
        raise _CommandError("invalid_json", f"{label}: expected a JSON object", source=label)
    return value


def _read_pair(first: str, second: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if first == second == "-":
        raise _CommandError("stdin_conflict", "only one JSON document can be read from stdin")
    return _read_object(first), _read_object(second)


def _source_call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except (ValueError, zipfile.BadZipFile) as exc:
        raise _CommandError("source_error", str(exc), status=3) from exc


def _checked_scene(scene: dict[str, Any], command: str, *,
                   candidate_index: int | None = None) -> dict[str, Any]:
    from .compiler import validate_scene

    validation = validate_scene(scene, strict=False)
    if not validation["ok"]:
        output = command if candidate_index is None else f"{command} candidate {candidate_index}"
        error = _CommandError("invalid_scene_output", f"{output} would return an invalid scene")
        if candidate_index is not None:
            error.data["error"]["candidate_index"] = candidate_index
        error.data.update(issues=validation["issues"], coverage=validation["coverage"])
        raise error
    return scene


def _method_command(ns: argparse.Namespace) -> Any:
    from .methods import load_methods, method_schema, render_method

    action = ns.method_action
    if action == "list":
        query = ns.query.strip().casefold()
        rows = [{"id": item["id"], "name": item["name"], "category": item["category"],
                 "target": item["target"]} for item in load_methods().values()
                if (not ns.category or item["category"] == ns.category)
                and (not query or query in f'{item["id"]} {item["name"]}'.casefold())]
        return sorted(rows, key=lambda row: (row["category"], row["id"]))
    if action == "schema":
        return method_schema(ns.id)
    if action == "render":
        return render_method(ns.id, _read_object(ns.params) if ns.params else None)
    scene, params = (_read_pair(ns.scene, ns.params) if ns.params else (_read_object(ns.scene), None))
    result = render_method(ns.id, params)
    return _apply_method(scene, result, subject=ns.subject, append=ns.append)


def _apply_method(scene: dict[str, Any], result: dict[str, Any], *,
                  subject: str | None, append: bool) -> dict[str, Any]:
    # A draft may be incomplete, but existing hard conflicts must not be concealed.
    original = _checked_scene(scene, "method apply input")
    fields = original["fields"]
    paths = [result["target"], *result.get("writes", {})]
    needs_subject = any("{subject}" in path for path in paths)
    if needs_subject and not subject:
        raise _CommandError("method_subject_required", "pass --subject ID for this subject rule")
    if subject is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", subject):
        raise _CommandError("method_subject_invalid", "subject must be a lowercase identifier")
    if subject is not None and not needs_subject:
        raise _CommandError("method_subject_unused", "this rule does not target a subject")
    if needs_subject and not any(path.startswith(f"subjects.{subject}.") for path in fields):
        raise _CommandError("method_subject_not_found", "declare the subject in the scene first", subject=subject)
    resolve = lambda path: path.replace("{subject}", subject or "")
    primary = resolve(result["target"])
    writes = {resolve(path): value for path, value in result.get("writes", {}).items()}
    if primary in writes:
        raise _CommandError("method_duplicate_target", f"rule has two writes to {primary}")
    writes[primary] = result["instruction"]
    candidate = deepcopy(scene)
    for path, value in writes.items():
        existing = fields.get(path, {})
        if existing.get("locked"):
            raise _CommandError("locked_field", f"rule cannot change locked field {path}", path=path)
        if existing.get("status") == "not_applicable":
            raise _CommandError("not_applicable", f"rule cannot fill an inapplicable field {path}", path=path)
        source = f'method:{result["id"]}'
        if append and path == primary and existing.get("value") is not None:
            if not isinstance(existing["value"], str):
                raise _CommandError("method_append_nontext", f"append requires an existing text field: {path}", path=path)
            value = existing["value"] + "；" + value
            if existing.get("source"):
                source = existing["source"] + " + " + source
        candidate["fields"][path] = {"value": value,
                                     "status": "variable" if existing.get("status") == "variable" else "specified",
                                     "source": source}
    return _checked_scene(candidate, "method apply")


def _dispatch(ns: argparse.Namespace) -> Any:
    command = ns.command
    if command == "reframe":
        from .layout import reframe_plan

        scene = _checked_scene(_read_object(ns.scene), "reframe input")
        if ns.framing is not None:
            from .workflow import revise_scene

            scene = revise_scene(scene, {"framing": ns.framing})
        plan = reframe_plan(scene, ns.ratio)
        _checked_scene(plan["scene"], "reframe")
        if ns.plan:
            return plan
        orientation = [item for item in plan["warnings"] if item["code"] == "REFRAME_ORIENTATION_TEXT"]
        if orientation:
            failure = _CommandError(
                "reframe_orientation_text",
                "existing wording conflicts with the new ratio; inspect --plan, use --framing, "
                "or revise the conflicting field before compiling",
            )
            failure.data["issues"] = orientation
            raise failure
        return plan["scene"]
    if command == "audit-series":
        from .series import audit_series

        series = _read_json(ns.series)
        if isinstance(series, dict):
            if set(series) != {"scenes"}:
                raise _CommandError("series_invalid", "expected a scene array or an object with only a scenes array")
            series = series["scenes"]
        return audit_series(series)
    if command == "method":
        return _method_command(ns)
    if command in {"search", "show"}:
        catalog_path = ns.catalog if ns.catalog is not None else os.environ.get("DS_CATALOG")
        if not catalog_path:
            raise _CommandError("catalog_required", "pass --catalog PATH or set DS_CATALOG")
        if command == "search" and not ns.query.strip():
            raise _CommandError("invalid_query", "search query must not be blank")
        from .catalog import load_catalog

        loaded = _source_call(load_catalog, catalog_path)
        if command == "search":
            from .catalog import search_catalog

            return search_catalog(loaded, ns.query, limit=ns.limit)
        from .catalog import show_entry

        try:
            return show_entry(loaded, ns.id)
        except KeyError as exc:
            raise _CommandError("entry_not_found", f"no catalog entry: {ns.id}", id=ns.id) from exc

    if command == "import-skill":
        from .catalog import import_skill

        return _source_call(import_skill, ns.zip, ns.out,
                            original_pdf=ns.original_pdf, supplement_pdf=ns.supplement_pdf)

    if command == "schema":
        from .compiler import scene_schema

        return scene_schema()

    if command in {"validate", "compile"}:
        scene = _read_object(ns.scene)
        if command == "validate":
            from .compiler import validate_scene

            return validate_scene(scene, strict=ns.strict)
        from .compiler import compile_scene

        result = compile_scene(scene, strict=True)
        if result.get("ok") and ns.max_chars is not None:
            actual = len(result["prompt"])
            if actual > ns.max_chars:
                raise _CommandError("prompt_too_long", f"prompt has {actual} characters, limit is {ns.max_chars}",
                                    actual=actual, limit=ns.max_chars)
        return result

    if command == "variants":
        scene, options = _read_pair(ns.scene, ns.options)
        from .workflow import variants

        candidates = variants(scene, options, count=ns.count, seed=ns.seed)
        return [_checked_scene(candidate, command, candidate_index=index)
                for index, candidate in enumerate(candidates, start=1)]

    if command == "revise":
        scene, changes = _read_pair(ns.scene, ns.changes)
        from .workflow import revise_scene

        return _checked_scene(revise_scene(scene, changes, unlock=ns.unlock), command)

    if command == "diff":
        before, after = _read_pair(ns.before, ns.after)
        from .workflow import diff_scenes

        return diff_scenes(before, after)

    if command == "merge":
        base, overlay = _read_pair(ns.base, ns.overlay)
        from .workflow import merge_scenes

        return _checked_scene(merge_scenes(base, overlay), command)

    raise AssertionError(f"unhandled command: {command}")


def _emit_json(result: Any, stream) -> None:
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), file=stream)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Choose the error stream even if parsing fails before there is a namespace.
    plain_compile = bool(args and args[0] == "compile" and "--json" not in args)
    try:
        ns = _make_parser().parse_args(args)
        plain_compile = ns.command == "compile" and not getattr(ns, "json", False)
        result = _dispatch(ns)
        failure = ns.command in {"compile", "validate", "audit-series"} and not result.get("ok")
        if plain_compile and not failure:
            print(result["prompt"])
            return 0
        _emit_json(result, sys.stderr if plain_compile else sys.stdout)
        return 2 if failure else 0
    except _CommandError as exc:
        status, error = exc.status, exc.data
    except OSError as exc:
        status = 3
        error = {"ok": False, "error": {"code": "io_error", "message": str(exc)}}
    except ValueError as exc:
        status = 2
        detail = {"code": getattr(exc, "code", "invalid_input"), "message": str(exc)}
        for attribute in ("path", "method_id", "parameter", "details"):
            if getattr(exc, attribute, None) is not None:
                detail[attribute] = getattr(exc, attribute)
        error = {"ok": False, "error": detail}
    _emit_json(error, sys.stderr if plain_compile else sys.stdout)
    return status
