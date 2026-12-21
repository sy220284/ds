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
    camera_report = sub("camera-report", "Inspect physical lens, orientation, field of view and estimated depth of field.")
    scene_input(camera_report)
    light_report = sub("lighting-report", "Inspect an authored multi-light rig without rendering.")
    scene_input(light_report)
    layout_map = sub("layout-map", "Export authored normalized regions for a compatible generator.")
    scene_input(layout_map)
    audit_series_ = sub("audit-series", "Compare composition choices across a planned series.")
    scene_input(audit_series_, "series")
    series_plan = sub("series-plan", "Build independent scenes from a base and authored shot beats.")
    scene_input(series_plan)
    series_plan.add_argument("--beats", required=True, metavar="JSON", help="object with a beats array")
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
    listing.add_argument("--dimension", help="filter by target dimension, e.g. smile, action, camera.angle")
    method_sub("coverage", "Summarize available rules and adjustable parameters by dimension.")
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
    batch = method_sub("compose", "Apply multiple independent techniques atomically.")
    scene_input(batch)
    batch.add_argument("--selections", required=True, metavar="JSON",
                       help="object with selections array of id/subject/params/append records")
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


_DIMENSION_NAMES = {
    "pose": "静态姿势", "action": "阶段动作", "expression": "神情",
    "smile": "笑容", "gaze": "眼神视线", "appearance": "外貌",
    "hair": "发型", "clothing": "服装", "interaction": "全局人物互动",
    "subject.interaction": "主体交互",
    "composition": "构图和视觉动线", "framing": "景别与裁切",
    "layout": "主体位置和空间关系", "depth": "纵深",
    "occlusion": "遮挡", "light": "光影", "palette": "配色",
    "material": "材质", "texture": "表面纹理", "scene": "空间和环境",
    "style": "表现风格", "aesthetics": "审美与主次", "focus": "对焦和景深",
    "post": "后期控制", "aspect_ratio": "画幅", "continuity": "图间连续",
    "motion": "静态动势与镜头运动", "camera.angle": "机位",
    "camera.lens_mm": "焦距", "camera.distance": "拍摄距离", "camera.aperture": "光圈",
    "camera.sensor": "感光面", "camera.focus_distance_m": "实际对焦距离",
    "camera.orientation": "相机三轴朝向", "camera.circle_of_confusion_mm": "景深弥散圈",
}
_DIMENSION_ALIASES = {"姿势": "pose", "姿态": "pose", "动作": "action", "眼神": "gaze",
                      "视线": "gaze", "表情": "expression", "笑": "smile", "光线": "light",
                      "布光": "light", "构图": "composition", "镜头": "camera.lens_mm",
                      "镜头角度": "camera.angle", "角度": "camera.angle", "感光面尺寸": "camera.sensor"}


def _axis(path: str) -> str:
    if path.startswith("subjects.") and path.endswith(".interaction"):
        return "subject.interaction"
    return path.rsplit(".", 1)[-1] if path.startswith("subjects.") else path


def _method_command(ns: argparse.Namespace) -> Any:
    from .methods import load_methods, method_schema, render_method

    action = ns.method_action
    if action == "coverage":
        groups = {key: {"dimension": key, "label": label, "primary_rules": 0,
                        "linked_rules": 0, "parameters": set(), "options": [], "linked_options": [], "linked_parameters": set()}
                  for key, label in _DIMENSION_NAMES.items()}
        for item in load_methods().values():
            key = _axis(item["target"])
            target = groups.setdefault(key, {"dimension": key, "label": key,
                                              "primary_rules": 0, "linked_rules": 0, "parameters": set(),
                                              "options": [], "linked_options": [], "linked_parameters": set()})
            target["primary_rules"] += 1
            target["options"].append(item["id"])
            target["parameters"].update(spec.get("label", name) for name, spec in item["params"].items())
            for path, linked_write in item.get("writes", {}).items():
                other = _axis(path)
                if other != key and other in groups:
                    groups[other]["linked_rules"] += 1
                    groups[other]["linked_options"].append(item["id"])
                    if isinstance(linked_write, dict) and linked_write.get("param") in item["params"]:
                        param = linked_write["param"]
                        groups[other]["linked_parameters"].add(item["params"][param].get("label", param))
        return [{"coverage": "selectable" if v["primary_rules"] else
                            "linked" if v["linked_rules"] else
                            "structured" if v["dimension"] in {"layout", "camera.sensor",
                              "camera.focus_distance_m", "camera.orientation", "camera.circle_of_confusion_mm"}
                            else "scene_field_only",
                 **v, "parameters": sorted(v["parameters"]), "options": sorted(v["options"]),
                 "linked_options": sorted(v["linked_options"]),
                 "linked_parameters": sorted(v["linked_parameters"])}
                for v in groups.values()]
    if action == "list":
        query = ns.query.strip().casefold()
        dimension = ns.dimension.casefold() if ns.dimension else None
        if dimension is not None:
            dimension = _DIMENSION_ALIASES.get(dimension, dimension)
            dimension = next((key for key, label in _DIMENSION_NAMES.items() if label == dimension), dimension)
            if dimension not in _DIMENSION_NAMES and dimension not in {m["target"] for m in load_methods().values()}:
                raise _CommandError("unknown_dimension", "unknown dimension; use method coverage or search a name with --query",
                                    dimension=ns.dimension)
        rows = [{"id": item["id"], "name": item["name"], "category": item["category"],
                 "target": item["target"], "dimension": _axis(item["target"])}
                for item in load_methods().values()
                if (not ns.category or item["category"] == ns.category)
                and (not dimension or dimension in {_axis(item["target"]), item["target"]}
                     or any(dimension == _axis(p) for p in item.get("writes", {})))
                and (not query or query in f'{item["id"]} {item["name"]}'.casefold())]
        if dimension:
            recipe_map = load_methods()
            for row in rows:
                method = recipe_map[row["id"]]
                primary_match = dimension in {_axis(method["target"]), method["target"]}
                matched_writes = [p for p in method.get("writes", {}) if dimension in {p, _axis(p)}]
                row.update(matched_by="primary" if primary_match else "linked",
                           matched_write_paths=matched_writes)
        return sorted(rows, key=lambda row: (row["category"], row["id"]))
    if action == "schema":
        return method_schema(ns.id)
    if action == "render":
        return render_method(ns.id, _read_object(ns.params) if ns.params else None)
    if action == "compose":
        scene, selection = _read_pair(ns.scene, ns.selections)
        return _compose_methods(scene, selection, render_method)
    scene, params = (_read_pair(ns.scene, ns.params) if ns.params else (_read_object(ns.scene), None))
    result = render_method(ns.id, params)
    return _apply_method(scene, result, subject=ns.subject, append=ns.append, overrides=params)


def _compose_methods(scene: dict[str, Any], selection: dict[str, Any], render) -> dict[str, Any]:
    options = selection.get("selections")
    if set(selection) != {"selections"} or type(options) is not list or not 1 <= len(options) <= 64:
        raise _CommandError("invalid_selections", "expected selections array with 1–64 technique records")
    touched: set[str] = set()
    current = scene
    for index, choice in enumerate(options, 1):
        if (type(choice) is not dict or set(choice) - {"id", "subject", "params", "append"}
                or not isinstance(choice.get("id"), str)
                or ("subject" in choice and not isinstance(choice["subject"], str))
                or ("params" in choice and type(choice["params"]) is not dict)
                or ("append" in choice and type(choice["append"]) is not bool)):
            raise _CommandError("invalid_selection", "invalid id/subject/params/append record", selection_index=index)
        result = render(choice["id"], choice.get("params"))
        subject = choice.get("subject")
        primary = result["target"].replace("{subject}", subject or "")
        paths = {primary, *(path.replace("{subject}", subject or "") for path in result.get("writes", {}))}
        overlap = touched & paths
        if overlap - ({primary} if choice.get("append", False) else set()):
            raise _CommandError("method_compose_overlap", "more than one choice writes the same field",
                                paths=sorted(overlap), selection_index=index)
        current = _apply_method(current, result, subject=subject, append=choice.get("append", False),
                                overrides=choice.get("params"))
        touched |= paths
    return current


def _with_framing_text(current: Any, description: str) -> Any:
    if type(current) is not dict:
        return description
    prose_keys = {"shot", "shot_size", "scale", "kind", "setting", "description"}
    return {**{key: value for key, value in current.items() if key not in prose_keys},
            "description": description}


def _apply_gaze_method(fields: dict, path: str, current: Any, instruction: str,
                       rule: dict, overrides: dict | None, append: bool) -> Any:
    from .methods import render_method
    from .relations import (
        CAMERA_GAZE_TARGET, explicit_gaze_target, gaze_target_key, gaze_target_label,
    )

    target = explicit_gaze_target(fields, path)
    subjects = {key.split(".")[1] for key in fields if key.startswith("subjects.") and key.count(".") == 2}
    directive = rule.get("gaze", {})
    mode = directive.get("mode")

    def ensure_compatible(requested: str) -> None:
        if target is not None and gaze_target_key(requested, subjects) != gaze_target_key(target, subjects):
            raise _CommandError(
                "method_gaze_target_conflict",
                "technique gaze target conflicts with the declared target; revise both declarations first",
                path=path, method_id=rule["id"], declared=target, requested=requested,
            )

    if mode == "camera":
        ensure_compatible(CAMERA_GAZE_TARGET)
        target = target or CAMERA_GAZE_TARGET
    elif mode == "preserve" and target is not None:
        param = directive["param"]
        if overrides is not None and param in overrides:
            ensure_compatible(overrides[param])
        values = {**rule["parameters"], param: gaze_target_label(target, subjects)}
        instruction = render_method(rule["id"], values)["instruction"]
    elif target is not None:
        raise _CommandError(
            "method_gaze_target_unresolved",
            "technique has no verifiable target binding for this structured gaze",
            path=path, method_id=rule["id"],
        )

    structured = type(current) is dict and "target" in current
    if append and current is not None and not structured and current != CAMERA_GAZE_TARGET:
        raise _CommandError(
            "method_gaze_append_unverified",
            "replace old gaze prose or first declare a structured target before appending",
            path=path, method_id=rule["id"],
        )
    if target is None:
        return instruction
    kept = deepcopy(current) if structured else {}
    old = kept.get("description")
    if append and old:
        instruction = old + ("" if old.endswith(("。", "；", "！", "？")) else "；") + instruction
    return {**kept, "target": target, "description": instruction}


def _apply_method(scene: dict[str, Any], result: dict[str, Any], *,
                  subject: str | None, append: bool, overrides: dict | None = None) -> dict[str, Any]:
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
    actors = []
    if primary == "interaction":
        actors = [value for key, value in sorted(result.get("parameters", {}).items())
                  if re.fullmatch(r"actor_[a-z]", key)]
        subjects = {p.split(".")[1] for p in fields if p.startswith("subjects.") and p.count(".") == 2}
        if any(type(actor) is not str or actor not in subjects for actor in actors):
            raise _CommandError("method_unknown_actor", "interaction actors must be declared subjects",
                                actors=actors)
        if len(actors) != len(set(actors)):
            raise _CommandError("method_duplicate_actor", "each interaction role needs a distinct subject",
                                actors=actors)
    candidate = deepcopy(scene)
    for path, value in writes.items():
        existing = fields.get(path, {})
        if existing.get("locked"):
            raise _CommandError("locked_field", f"rule cannot change locked field {path}", path=path)
        if existing.get("status") == "not_applicable":
            raise _CommandError("not_applicable", f"rule cannot fill an inapplicable field {path}", path=path)
        source = f'method:{result["id"]}'
        current = existing.get("value")
        if path.startswith("subjects.") and path.endswith(".gaze"):
            gaze_rule = result if path == primary else {"id": result["id"]}
            value = _apply_gaze_method(
                fields, path, current, value, gaze_rule, overrides if path == primary else None,
                append and path == primary,
            )
            if append and path == primary and current is not None and existing.get("source"):
                source = existing["source"] + " + " + source
        elif path == primary == "light" and isinstance(current, dict) and "lights" in current:
            raise _CommandError("method_structured_light", "a text recipe cannot replace an authored light rig; edit the rig explicitly", path=path)
        elif path == primary == "interaction" and (actors or isinstance(current, dict)):
            value_before = deepcopy(current) if isinstance(current, dict) else {}
            declared = value_before.get("participants", [])
            if actors and declared and set(actors) != set(declared):
                raise _CommandError("method_actor_conflict", "selected actors disagree with existing interaction participants",
                                    path=path, actors=actors)
            if actors and not declared:
                value_before["participants"] = actors
            action_key = next((key for key in ("action", "description", "relation", "scene") if
                               isinstance(value_before.get(key), str)), "description")
            if append:
                old_text = current if isinstance(current, str) else value_before.get(action_key)
                if old_text:
                    value = old_text + "；" + value
                if existing.get("source"):
                    source = existing["source"] + " + " + source
            value_before[action_key] = value
            value = value_before
        elif path == primary and path in {"framing", "continuity"} and type(current) is dict:
            # Selecting a new shot can replace its old shot wording, never its must-show/protected constraints.
            previous_text = current.get("description")
            if append and isinstance(previous_text, str):
                value = previous_text + "；" + value
            if append and existing.get("source"):
                source = existing["source"] + " + " + source
            value = (_with_framing_text(current, value) if path == "framing" and not append
                     else {**current, "description": value})
        elif append and path == primary and current is not None:
            if not isinstance(current, str):
                raise _CommandError("method_append_nontext", f"append requires an existing text field: {path}", path=path)
            value = existing["value"] + "；" + value
            if existing.get("source"):
                source = existing["source"] + " + " + source
        candidate["fields"][path] = {"value": value,
                                     "status": "variable" if existing.get("status") == "variable" else "specified",
                                     "source": source}
    return _checked_scene(candidate, "method apply")


def _series_plan(base: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    from .compiler import compile_scene
    from .methods import render_method
    from .series import audit_series

    beats = spec.get("beats")
    if set(spec) != {"beats"} or type(beats) is not list or not 1 <= len(beats) <= 32:
        raise _CommandError("invalid_series_beats", "expected an object with 1–32 beats")
    indexes: set[str] = set()
    scenes, captions = [], []
    for index, beat in enumerate(beats, 1):
        if (type(beat) is not dict or set(beat) - {"id", "purpose", "selections"}
                or type(beat.get("id")) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", beat["id"])
                or beat["id"] in indexes or type(beat.get("purpose")) is not str
                or not beat["purpose"].strip() or len(beat["purpose"]) > 300
                or type(beat.get("selections")) is not list):
            raise _CommandError("invalid_series_beat", "beat needs unique id, purpose and selections",
                                beat_index=index)
        indexes.add(beat["id"])
        # Each shot starts from the same locked source, never from the previous shot.
        work = deepcopy(base)
        work["goal"] = beat["purpose"]
        if beat["selections"]:
            try:
                work = _compose_methods(work, {"selections": beat["selections"]}, render_method)
            except _CommandError as exc:
                exc.data["error"]["beat_index"] = index
                raise
            except ValueError as exc:
                raise _CommandError(
                    getattr(exc, "code", "invalid_technique"), str(exc), beat_index=index,
                    method_id=getattr(exc, "method_id", None), parameter=getattr(exc, "parameter", None),
                ) from exc
        compiled = compile_scene(work)
        if not compiled["ok"]:
            error = _CommandError("invalid_beat_output", "shot does not compile in strict mode", beat_index=index)
            error.data.update(issues=compiled["issues"], coverage=compiled["coverage"])
            raise error
        scenes.append(work)
        captions.append({"id": beat["id"], "purpose": beat["purpose"], "prompt": compiled["prompt"]})
    return {"scenes": scenes, "shots": captions, "audit": audit_series(scenes)}


def _dispatch(ns: argparse.Namespace) -> Any:
    command = ns.command
    if command == "reframe":
        from .layout import reframe_plan

        scene = _checked_scene(_read_object(ns.scene), "reframe input")
        if ns.framing is not None:
            from .workflow import revise_scene

            previous = scene.get("fields", {}).get("framing", {}).get("value")
            scene = revise_scene(scene, {"framing": _with_framing_text(previous, ns.framing)})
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
    if command == "camera-report":
        from .optics import camera_report

        scene = _checked_scene(_read_object(ns.scene), "camera-report")
        return camera_report(scene["fields"])
    if command == "lighting-report":
        from .lighting import format_light_settings, format_light_visual, is_typed_light

        scene = _checked_scene(_read_object(ns.scene), "lighting-report")
        entry = scene["fields"].get("light", {})
        value = entry.get("value")
        if entry.get("status") not in {"specified", "inherited", "variable"} or not is_typed_light(value):
            raise _CommandError("light_rig_required", "declare an active fields.light.value.lights before inspecting a rig")
        return {"rig": value, "visual": format_light_visual(value), "settings": format_light_settings(value)}
    if command == "series-plan":
        return _series_plan(*_read_pair(ns.scene, ns.beats))
    if command == "layout-map":
        scene = _checked_scene(_read_object(ns.scene), "layout-map")
        entry = scene["fields"].get("layout", {})
        if entry.get("status") not in {"specified", "inherited", "variable"}:
            raise _CommandError("layout_required", "declare fields.layout before exporting regions")
        authored = entry["value"]
        ratio = scene["fields"].get("aspect_ratio", {}).get("value")
        return {"layout_map_version": 1, "coordinate_system": "normalized xywh; top-left origin",
                "aspect_ratio": ratio,
                "regions": [{**item, "keep": item.get("keep", True)} for item in authored["anchors"]],
                "safe": authored.get("safe", {}), "reserved": authored.get("reserved", []),
                "relations": authored.get("relations", []), "attention": authored.get("attention", [])}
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
