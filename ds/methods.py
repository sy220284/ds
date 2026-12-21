"""Typed, deterministic rendering for the bundled visual-method rules."""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from importlib import resources
import json
import math
import operator
import re
from typing import Any

from .appearance_controls import disabled_marks_instruction

__all__ = ["MethodError", "load_methods", "method_schema", "render_method"]

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
_PARAMETER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}")
_PATH = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_][a-z0-9_-]*)*")
_SUBJECT_PATH = re.compile(r"subjects\.\{subject\}\.[a-z][a-z0-9_]*")
_TOKEN = re.compile(r"\{\{|\}\}|\{([A-Za-z][A-Za-z0-9_]{0,79})\}")
_TYPES = {"string", "number", "integer", "enum", "boolean"}
_NUMERIC_TYPES = {"number", "integer"}
_COMPARISONS = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt, "gte": operator.ge}
_METHOD_KEYS = {"id", "name", "category", "target", "params", "template", "checks", "constraints", "writes", "gaze"}
_PARAM_KEYS = {"type", "default", "choices", "min", "max", "unit", "label"}


class MethodError(ValueError):
    """A stable machine code plus the technique and offending parameter, if known."""

    def __init__(
        self,
        code: str,
        message: str,
        parameter: str | None = None,
        method_id: str | None = None,
    ) -> None:
        self.code = code
        self.parameter = parameter
        self.method_id = method_id
        super().__init__(message)


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _number(value: Any) -> bool:
    return (type(value) is int and value.bit_length() <= 4096) or (
        type(value) is float and math.isfinite(value)
    )


def _path(value: Any) -> bool:
    return _text(value) and bool(_PATH.fullmatch(value) or _SUBJECT_PATH.fullmatch(value))


def _overlap(left: str, right: str) -> bool:
    return all(a == b or "{subject}" in (a, b) for a, b in zip(left.split("."), right.split(".")))


def _bad(message: str, method_id: str | None = None, param: str | None = None) -> MethodError:
    return MethodError("INVALID_METHOD_DATA", message, param, method_id)


def _scan_template(template: str, location: str, method_id: str) -> list[re.Match[str]]:
    matches = list(_TOKEN.finditer(template))
    offset = 0
    for match in matches:
        if "{" in template[offset:match.start()] or "}" in template[offset:match.start()]:
            raise _bad(f"{location} 只能使用 {{参数名}} 或成对转义花括号。", method_id)
        offset = match.end()
    if "{" in template[offset:] or "}" in template[offset:]:
        raise _bad(f"{location} 只能使用 {{参数名}} 或成对转义花括号。", method_id)
    return matches


def _check_template(template: Any, location: str, param_names: set[str], method_id: str) -> set[str]:
    if not _text(template):
        raise _bad(f"{location} 须为非空文字。", method_id)
    names = {match[1] for match in _scan_template(template, location, method_id) if match[1] is not None}
    unknown = sorted(names - param_names)
    if unknown:
        raise _bad(f"{location} 使用了未声明参数：{', '.join(unknown)}。", method_id, unknown[0])
    return names


def _validate_value(name: str, value: Any, spec: dict, method_id: str) -> None:
    kind = spec["type"]
    if kind in _NUMERIC_TYPES:
        valid = _number(value) and (kind != "integer" or type(value) is int)
    elif kind == "boolean":
        valid = type(value) is bool
    else:
        valid = _text(value)

    if not valid:
        raise MethodError("INVALID_PARAMETER_TYPE", f"{name} 须为有效的 {kind}。", name, method_id)

    if kind == "enum" and value not in spec["choices"]:
        raise MethodError(
            "INVALID_PARAMETER_CHOICE",
            f"{name} 须从 {'、'.join(spec['choices'])} 中选择。",
            name,
            method_id,
        )
    if kind in _NUMERIC_TYPES:
        low, high = spec.get("min"), spec.get("max")
        if (low is not None and value < low) or (high is not None and value > high):
            bounds = "，".join(part for part in (
                f"最小 {low}" if low is not None else "",
                f"最大 {high}" if high is not None else "",
            ) if part)
            raise MethodError(
                "PARAMETER_OUT_OF_RANGE", f"{name} 超出范围（{bounds}）。", name, method_id,
            )


def _check_param(name: str, spec: Any, method_id: str) -> None:
    if not _PARAMETER.fullmatch(name) or type(spec) is not dict:
        raise _bad("参数名须为英文字母开头的标识，定义须为对象。", method_id, name)
    if spec.keys() - _PARAM_KEYS or "default" not in spec:
        raise _bad(f"{name} 包含未知属性或缺少 default。", method_id, name)
    kind = spec.get("type")
    if type(kind) is not str or kind not in _TYPES:
        raise _bad(f"{name} 的 type 未识别。", method_id, name)
    if kind == "enum":
        choices = spec.get("choices")
        if type(choices) is not list or not choices or not all(_text(choice) for choice in choices):
            raise _bad(f"{name} 的 choices 须为非空文本数组。", method_id, name)
        if len(choices) != len(set(choices)):
            raise _bad(f"{name} 的 choices 存在重复值。", method_id, name)
    elif "choices" in spec:
        raise _bad(f"{name} 只有 enum 才能声明 choices。", method_id, name)
    for limit in ("min", "max"):
        if limit in spec and (kind not in _NUMERIC_TYPES or not _number(spec[limit])):
            raise _bad(f"{name} 的 {limit} 须为有限数值，且适用于 number/integer。", method_id, name)
    if "min" in spec and "max" in spec and spec["min"] > spec["max"]:
        raise _bad(f"{name} 的 min 不得大于 max。", method_id, name)
    for label in ("unit", "label"):
        if label in spec and not _text(spec[label]):
            raise _bad(f"{name} 的 {label} 须为非空文字。", method_id, name)
    try:
        _validate_value(name, spec["default"], spec, method_id)
    except MethodError as exc:
        raise _bad(f"默认值不合法：{exc}", method_id, name) from exc


def _validate_constraints(constraints: Any, params: dict, method_id: str) -> None:
    if type(constraints) is not list:
        raise _bad("constraints 须为数组。", method_id)
    for rule in constraints:
        if type(rule) is not dict or rule.keys() != {"left", "op", "right", "message"}:
            raise _bad("约束须明确 left、op、right 和 message。", method_id)
        left, op, right, message = (rule[name] for name in ("left", "op", "right", "message"))
        if (
            type(left) is not str or type(right) is not str or left not in params or right not in params
            or left == right or type(op) is not str or (op not in _COMPARISONS and op != "ne")
            or not _text(message)
        ):
            raise _bad("约束须比较两个已声明的不同参数，并使用有效运算及说明。", method_id)
        if op in _COMPARISONS and any(params[key]["type"] not in _NUMERIC_TYPES for key in (left, right)):
            raise _bad("大小关系只适用于数值参数。", method_id, left)


def _check_constraints(constraints: list[dict], values: dict, method_id: str) -> None:
    for rule in constraints:
        left, right, relation = rule["left"], rule["right"], rule["op"]
        a, b = values[left], values[right]
        if relation == "ne":
            result = a != b or (type(a) is not type(b) and not (_number(a) and _number(b)))
        else:
            result = _COMPARISONS[relation](a, b)
        if not result:
            raise MethodError("CONSTRAINT_FAILED", rule["message"], left, method_id)


def _check_writes(writes: Any, target: str, param_names: set[str], method_id: str) -> None:
    if type(writes) is not dict:
        raise _bad("writes 须为 SceneSpec 字段路径到标量值的映射。", method_id)
    paths = [target]
    for path, spec in writes.items():
        if not _path(path) or any(_overlap(path, claimed) for claimed in paths):
            raise _bad("writes 路径须有效，且不得与主目标或其他写入路径重叠。", method_id)
        paths.append(path)
        if type(spec) is dict:
            name = spec.get("param")
            if spec.keys() != {"param"} or type(name) is not str or name not in param_names:
                raise _bad(f"{path} 须引用已声明参数，格式为 {{\"param\": \"参数名\"}}。", method_id)
        elif not (_text(spec) or _number(spec) or type(spec) is bool):
            raise _bad(f"{path} 须写入非空文本、有限数值或布尔值。", method_id)


def _check_gaze(gaze: Any, target: str, params: dict, method_id: str) -> None:
    if target != "subjects.{subject}.gaze" or type(gaze) is not dict:
        raise _bad("gaze 元数据仅用于主体视线技法，须为对象。", method_id)
    if gaze == {"mode": "camera"}:
        return
    if gaze.keys() == {"mode", "param"} and gaze.get("mode") == "preserve":
        param = gaze.get("param")
        if type(param) is str and param in params and params[param]["type"] == "string":
            return
    raise _bad("gaze 须声明 camera，或声明 preserve 并指定一个文本目标参数。", method_id)


def _validate_record(record: Any) -> str:
    if type(record) is not dict or record.keys() - _METHOD_KEYS:
        raise _bad("每项技法须为符合方法数据约定的对象。")
    identity = record.get("id")
    if not _text(identity) or not _IDENTIFIER.fullmatch(identity):
        raise _bad("技法需要有效的稳定 id。")
    if not _text(record.get("name")) or not _text(record.get("category")) or not _path(record.get("target")):
        raise _bad("技法需要名称、类别与有效的 SceneSpec 目标路径。", identity)
    params = record.get("params")
    if type(params) is not dict or not params:
        raise _bad("每项技法须有至少一个参数定义。", identity)
    for name, spec in params.items():
        _check_param(name, spec, identity)

    param_names = set(params)
    used = _check_template(record.get("template"), "template", param_names, identity)
    unused = sorted(param_names - used)
    if unused:
        raise _bad(f"参数未参与主指令：{', '.join(unused)}。", identity, unused[0])

    checks = record.get("checks", [])
    if type(checks) is str:
        checks = [checks]
    if type(checks) is not list:
        raise _bad("checks 须为文字或文字数组。", identity)
    for index, check in enumerate(checks):
        _check_template(check, f"checks[{index}]", param_names, identity)

    constraints = record.get("constraints", [])
    _validate_constraints(constraints, params, identity)
    try:
        _check_constraints(constraints, {name: spec["default"] for name, spec in params.items()}, identity)
    except MethodError as exc:
        raise _bad(f"默认值违反约束：{exc}", identity, exc.parameter) from exc
    _check_writes(record.get("writes", {}), record["target"], param_names, identity)
    if "gaze" in record:
        _check_gaze(record["gaze"], record["target"], params, identity)
    return identity


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("方法数据存在重复对象键。")
        result[key] = value
    return result


def _invalid_constant(_: str) -> None:
    raise ValueError("方法数据存在非有限数值。")


@lru_cache(maxsize=1)
def _method_index() -> dict[str, dict]:
    package_data = resources.files("ds").joinpath("method_data")
    if not package_data.is_dir():
        raise MethodError("METHOD_DATA_UNAVAILABLE", "安装包缺少内置 method_data 目录。")
    index: dict[str, dict] = {}
    for entry in sorted(package_data.iterdir(), key=lambda item: item.name):
        if not entry.is_file() or not entry.name.endswith(".json"):
            continue
        try:
            payload = json.loads(
                entry.read_text(encoding="utf-8"),
                object_pairs_hook=_unique_pairs,
                parse_constant=_invalid_constant,
            )
        except (OSError, ValueError, RecursionError) as exc:
            raise _bad(f"方法数据无法解析：{entry.name}。") from exc
        if type(payload) is not list:
            raise _bad(f"{entry.name} 的顶层须为技法数组。")
        for record in payload:
            identity = _validate_record(record)
            if identity in index:
                raise _bad("方法数据存在重复技法 id。", identity)
            index[identity] = record
    if not index:
        raise MethodError("METHOD_DATA_UNAVAILABLE", "安装包没有可加载的内置技法。")
    return {identity: index[identity] for identity in sorted(index)}


def load_methods() -> dict[str, dict]:
    """Load validated bundled techniques keyed by stable ID."""
    return deepcopy(_method_index())


def _get(method_id: Any) -> dict:
    if not _text(method_id) or not _IDENTIFIER.fullmatch(method_id):
        raise MethodError("UNKNOWN_METHOD", "未知技法编号；请用已登记的稳定 ID。")
    result = _method_index().get(method_id)
    if result is None:
        raise MethodError("UNKNOWN_METHOD", f"未找到技法：{method_id}。", method_id=method_id)
    return result


def method_schema(method_id: str) -> dict:
    """Return one technique's machine-readable parameter and output contract."""
    return deepcopy(_get(method_id))


def _expand(text: str, values: dict) -> str:
    def substitute(match: re.Match[str]) -> str:
        name = match[1]
        if name is None:
            return match.group()[0]
        value = values[name]
        return ("是" if value else "否") if type(value) is bool else str(value)

    return _TOKEN.sub(substitute, text)


def render_method(method_id: str, params: dict | None = None) -> dict:
    """Resolve supplied values/defaults, enforce rules, and render one technique."""
    record = _get(method_id)
    schema = record["params"]
    if params is None:
        params = {}
    if type(params) is not dict or any(not _text(key) for key in params):
        raise MethodError("INVALID_PARAMETERS", "参数须为以非空文本键索引的对象。", method_id=method_id)
    unknown = sorted(params.keys() - schema.keys())
    if unknown:
        raise MethodError("UNKNOWN_PARAMETER", f"未登记参数：{', '.join(unknown)}。", unknown[0], method_id)
    values = {name: params.get(name, schema[name]["default"]) for name in sorted(schema)}
    for name, value in values.items():
        _validate_value(name, value, schema[name], method_id)
    _check_constraints(record.get("constraints", []), values, method_id)
    checks = record.get("checks", [])
    if type(checks) is str:
        checks = [checks]
    raw_writes = record.get("writes", {})
    return {
        "id": method_id,
        "name": record["name"],
        "category": record["category"],
        "target": record["target"],
        "parameters": values,
        "instruction": disabled_marks_instruction(method_id, values) or _expand(record["template"], values),
        "checks": [_expand(check, values) for check in checks],
        **({"gaze": deepcopy(record["gaze"])} if "gaze" in record else {}),
        "writes": {
            path: values[spec["param"]] if type(spec) is dict else spec
            for path, spec in sorted(raw_writes.items())
        },
    }
