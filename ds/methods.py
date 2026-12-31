"""Typed, deterministic rendering for the bundled visual-method rules."""

from __future__ import annotations

from .core.json_values import _nonempty_text as _text

from copy import deepcopy
from functools import lru_cache
from importlib import resources
import json
import math
import operator
import re
from typing import Any

from .appearance_controls import APPEARANCE_AXES, disabled_marks_instruction
from .actor_applicability import method_requirements

__all__ = ["MethodError", "load_methods", "method_schema", "render_method", "merge_sparse_appearance"]

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
_PARAMETER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}")
_PATH = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_][a-z0-9_-]*)*")
_SUBJECT_PATH = re.compile(r"subjects\.\{subject\}\.[a-z][a-z0-9_]*")
_TOKEN = re.compile(r"\{\{|\}\}|\{([A-Za-z][A-Za-z0-9_]{0,79})\}")
_TYPES = {"string", "number", "integer", "enum", "boolean"}
_NUMERIC_TYPES = {"number", "integer"}
_COMPARISONS = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt, "gte": operator.ge}
_METHOD_KEYS = {"id", "name", "category", "target", "params", "template", "checks", "constraints", "writes", "gaze", "parameter_policy", "aesthetic_effect", "moods", "impact", "requirements", "camera_look"}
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


def numeric_parameter_domain(name: str, spec: dict, method_id: str = "") -> tuple[Any, Any, bool, bool]:
    """Hard mathematical/technical domain, independent of design suggestions.

    Registry min/max continue to describe useful defaults. Only calibrated
    scales, physical values, normalized geometry and finite construction
    budgets may reject an explicitly selected design value.
    """
    unit = spec.get("unit")
    label = str(spec.get("label", ""))
    lo, hi = spec.get("min"), spec.get("max")
    if (unit or "").startswith("DS 创作意图档") or name == "shadow_detail":
        return lo, hi, True, True
    if name in ("aperture", "focal_mm", "speed") or "焦距" in label or unit in ("f", "K", "倍"):
        return 0, None, False, True
    if unit == "%":
        relative = (name in {"shift_pct","nose_shadow_pct","far_scale_pct","far_pct","far_contrast_pct",
                             "near_travel_pct","far_travel_pct","gain","contrast","cap","amount"}
                    or hi is not None and hi > 100 or "增加比例" in label or "相对前端" in label)
        positive = name == "visible_pct" and "保留轮廓" in label
        return 0, None if relative else 100, not positive, True
    if unit in ("°","度") or name.endswith("_deg"):
        if name in {"source_span_deg","open_deg","half_span_deg","split_deg","max_gap_deg","tolerance_deg"}:
            return 0, 360, name in {"tolerance_deg","split_deg"}, True
        if (name in {"elevation_deg","height_deg"} and "灯" in label) or (name == "height_deg" and "光" in label):
            return -90, 90, True, True
        if name == "flexion" or "夹角" in label and "水平" not in label:
            return 0, 180, True, True
        return None, None, True, True
    if unit == "EV":
        return None, None, True, True
    if unit in ("mm","毫米","cm","m","米","px","秒","毫秒"):
        signed = lo is not None and lo < 0 or "上正下负" in label or "相对耳廓" in label
        positive = (name in {"shutter", "speed", "far", "near", "camera_distance_m", "distance_m",
                             "start_distance_m","far_distance_m","near_m","middle_m","far_m"}
                    or "镜头至" in label or "离机位" in label or "曝光时长" in label or "间隔" in label)
        return (None if signed else 0), None, not positive, True
    if unit in ("个","组","层","条","处","缕","版","档"):
        return (0 if lo == 0 else 1), None, True, True
    if method_id.startswith("pattern-"):
        if name in ("split_x","split_y","junction_level"):
            return 0, 1, False, False
        if name in ("center_x","center_y","junction","vertex"):
            return 0, 1, True, True
        if name in ("width","height","inner_ratio"):
            return 0, 1, False, name != "inner_ratio"
        if name in ("start_scale","end_scale","spacing_power"):
            return 0, None, False, True
        if name in ("jitter","scale_jitter","min_gap"):
            return 0, 1, True, True
        if name == "amplitude":
            return 0, .5, False, True
        if name in ("tilt","offset"):
            return -1, 1, True, True
        if name == "seed":
            return None,None,True,True
        if name in ("count","rows","columns","rings","branches","steps","cycles","teeth"):
            # Construction uses finite node arrays; these are resource limits,
            # not claims about what a photograph can represent.
            minimum = 3 if name == "count" and method_id == "pattern-odd" else 2 if name in ("rows","columns","rings","branches","steps","count") else 1
            maximum = 256 if method_id == "pattern-scatter" else 256 if name == "cycles" else 128 if name == "rings" else 2048 if name == "teeth" else 4096
            return minimum, maximum, True, True
    if name in ("dark_ceiling","light_floor"):
        return 0,100,True,True
    if name in ("jaw_ratio","body_rough","glaze_rough","coverage","near_size","far_size",
                "max_occlusion","opening","overlap","margin","contrast","scale_change","scale","offset",
                "padding","outside_gap","group_gap","focal_gap","axis_length"):
        if name == "scale" and "微缩比例分母" in label:
            return 0,None,False,True
        return 0,1,True,True
    if name in ("length_ratio","gap","min_weight","max_weight","depth_scale"):
        return 0,None,False,True
    if spec.get("type") == "integer" and lo is not None and lo >= 0:
        return (0 if lo == 0 else 1),None,True,True
    # Unknown custom definitions keep their explicitly authored ranges.
    return lo,hi,True,True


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
        low, high, closed_low, closed_high = numeric_parameter_domain(name, spec, method_id)
        if (low is not None and (value < low or value == low and not closed_low)) or (high is not None and (value > high or value == high and not closed_high)):
            bounds = "，".join(part for part in (
                f"{'最小' if closed_low else '大于'} {low}" if low is not None else "",
                f"{'最大' if closed_high else '小于'} {high}" if high is not None else "",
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


def _validate_requirements(record: dict, method_id: str) -> None:
    req = record.get("requirements", {})
    if (type(req) is not dict or req.keys() - {"min_actors", "max_actors", "actor_parameters", "min_actors_by_choice"}
            or any(type(req[key]) is not int or not 0 <= req[key] <= 64
                   for key in ("min_actors", "max_actors") if key in req)
            or req.get("min_actors", 0) > req.get("max_actors", 64)):
        raise _bad("requirements 人数范围须为有效的 0–64 整数。", method_id)
    keys = req.get("actor_parameters", [])
    if (type(keys) is not list or any(type(k) is not str or k not in record["params"]
                                     or record["params"][k]["type"] != "string" for k in keys)
            or len(keys) != len(set(keys))):
        raise _bad("actor_parameters 须引用不同的已登记文字参数。", method_id)
    by_choice = req.get("min_actors_by_choice", {})
    if type(by_choice) is not dict or any(
        name not in record["params"] or record["params"][name]["type"] != "enum"
        or type(counts) is not dict or not counts
        or any(choice not in record["params"][name]["choices"]
               or type(minimum) is not int or not 0 <= minimum <= req.get("max_actors", 64)
               for choice, minimum in counts.items())
        for name, counts in by_choice.items()
    ):
        raise _bad("min_actors_by_choice 须为已登记枚举选择到人数下限的映射。", method_id)
    effective = method_requirements(record)
    if effective["min_actors"] > effective.get("max_actors", 64):
        raise _bad("角色数超出 requirements 允许的人数。", method_id)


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

    _validate_requirements(record, identity)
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
    if "aesthetic_effect" in record and not _text(record["aesthetic_effect"]):
        raise _bad("aesthetic_effect 须为非空可见读感说明。", identity)
    if "moods" in record:
        moods = record["moods"]
        if type(moods) is not list or not moods or any(not _text(item) for item in moods) or len(set(moods)) != len(moods):
            raise _bad("moods 须为不重复的非空候选读感数组。", identity)
    if "impact" in record and record["impact"] not in {"含蓄", "平衡", "强烈", "极致"}:
        raise _bad("impact 只能是 含蓄、平衡、强烈、极致。", identity)
    try:
        _check_constraints(constraints, {name: spec["default"] for name, spec in params.items()}, identity)
    except MethodError as exc:
        raise _bad(f"默认值违反约束：{exc}", identity, exc.parameter) from exc
    _check_writes(record.get("writes", {}), record["target"], param_names, identity)
    if "gaze" in record:
        _check_gaze(record["gaze"], record["target"], params, identity)
    if "parameter_policy" in record:
        allowed = APPEARANCE_AXES.keys() - {"skin_detail"}
        if (record["parameter_policy"] != "explicit"
                or record["target"] not in {"subjects.{subject}." + axis for axis in allowed}
                or record.get("constraints") or record.get("writes") or "gaze" in record):
            raise _bad("explicit 参数策略仅适用于无联动写入的独立外貌维度。", identity)
        labels = [spec.get("label") for spec in params.values()]
        if not all(_text(label) for label in labels) or len(set(labels)) != len(labels):
            raise _bad("explicit 参数需要唯一中文 label。", identity)
    from .camera_look import validate_method_metadata
    try:
        validate_method_metadata(record)
    except ValueError as exc:
        raise _bad(str(exc), identity) from exc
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


def _expand_catalog_payload(payload: Any, filename: str) -> list[dict]:
    """Resolve shared family schema once; methods may override defaults only."""
    if type(payload) is list:return payload
    if (type(payload) is not dict or set(payload)!={"schema_version", "family_id", "shared_params", "methods"}
            or type(payload["schema_version"]) is not int or payload["schema_version"]!=2
            or not _text(payload["family_id"]) or not _IDENTIFIER.fullmatch(payload["family_id"])
            or type(payload["shared_params"]) is not dict or not payload["shared_params"]
            or type(payload["methods"]) is not list or not payload["methods"]):
        raise _bad(f"{filename} 须为技法数组或有效的共享参数族。")
    shared=payload["shared_params"]
    if any(not _text(k) or not _PARAMETER.fullmatch(k) or type(v) is not dict for k,v in shared.items()):
        raise _bad(f"{filename} 的共享参数定义无效。")
    records=[]
    for row in payload["methods"]:
        if type(row) is not dict or type(row.get("params")) is not dict:
            raise _bad(f"{filename} 的族成员缺少局部参数映射。")
        if set(shared)&set(row["params"]):raise _bad(f"{filename} 的族成员不能重复声明共享参数。",row.get("id"))
        defaults=row.get("parameter_defaults",{})
        if type(defaults) is not dict or set(defaults)-set(shared):
            raise _bad(f"{filename} 的默认值覆盖须指向已声明共享参数。",row.get("id"))
        params=deepcopy(shared)
        for key,value in defaults.items():params[key]["default"]=deepcopy(value)
        params.update(deepcopy(row["params"]))
        records.append({**{k:deepcopy(v) for k,v in row.items() if k not in ("params","parameter_defaults")},"params":params})
    return records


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
        for record in _expand_catalog_payload(payload,entry.name):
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
    from .coverage_inventory import method_applicability

    result = deepcopy(_get(method_id))
    result["applicability"] = method_applicability(result)
    result["requirements"] = method_requirements(result)
    for name, spec in result["params"].items():
        if spec["type"] in _NUMERIC_TYPES:
            lo, hi, lc, hc = numeric_parameter_domain(name, spec, method_id)
            spec["range_kind"] = "recommended" if (lo,hi,lc,hc) != (spec.get("min"),spec.get("max"),True,True) else "validation"
            spec["validation_domain"] = {"min":lo,"max":hi,"min_inclusive":lc,"max_inclusive":hc}
    from .method_family_view import family_details
    result.update(family_details(result))
    return result


def _expand(text: str, values: dict) -> str:
    def substitute(match: re.Match[str]) -> str:
        name = match[1]
        if name is None:
            return match.group()[0]
        value = values[name]
        return ("是" if value else "否") if type(value) is bool else str(value)

    return _TOKEN.sub(substitute, text)


def render_method(method_id: str, params: dict | None = None, *, bundle: bool = False) -> dict:
    """Render explicit portrait knobs, or legacy/full-bundle recipe defaults."""
    record = _get(method_id)
    schema = record["params"]
    sparse = record.get("parameter_policy") == "explicit"
    if type(bundle) is not bool:
        raise MethodError("INVALID_BUNDLE", "bundle 须为布尔值。", method_id=method_id)
    if bundle and not sparse:
        raise MethodError("BUNDLE_UNAVAILABLE", "此方法沿用原有默认配方，无独立外貌 bundle。", method_id=method_id)
    if params is None:
        params = {}
    if type(params) is not dict or any(not _text(key) for key in params):
        raise MethodError("INVALID_PARAMETERS", "参数须为以非空文本键索引的对象。", method_id=method_id)
    unknown = sorted(params.keys() - schema.keys())
    if unknown:
        raise MethodError("UNKNOWN_PARAMETER", f"未登记参数：{', '.join(unknown)}。", unknown[0], method_id)
    values = {name: params.get(name, schema[name]["default"]) for name in sorted(schema)
              if not sparse or bundle or name in params}
    for name, value in values.items():
        _validate_value(name, value, schema[name], method_id)
    # An off switch is not a rendering operation on any skin location/size.
    # Complete receipt replays still carry catalog defaults, so reject only
    # an effective override of an inactive parameter, not unchanged values.
    if method_id == "atl-24-c3831e358467" and values.get("pattern") == "无":
        inactive = next((key for key in ("placement", "spread", "contrast")
                         if values[key] != schema[key]["default"]), None)
        if inactive:
            raise MethodError("INACTIVE_PARAMETER", "未选择自然毛孔时，该参数没有可见作用；先选择自然毛孔。",
                              inactive, method_id)
    if method_id=="atl-24-6d090877b7a4":
        medium,direction=values["medium"],values["direction"]
        if ((medium=="稀疏小雨" and direction=="向上缓慢扩散") or
                (medium in ("近地湿雾","放晴后逆光中少量水汽") and direction=="几乎垂直下落")):
            raise MethodError("CONSTRAINT_FAILED","该介质与移动方向的配方不相容：降雨须体现落势，雾汽采用飘散方向。",
                              "direction",method_id)
    _check_constraints(record.get("constraints", []), values, method_id)
    from .spatial_perception import validate_parameters, construction_plan
    validate_parameters(method_id, values)
    checks = record.get("checks", [])
    if type(checks) is str:
        checks = [checks]
    if sparse:
        # Empty selection is a no-op, not permission to select a whole appearance.
        instruction = (
            _expand(record["template"], values) if bundle else
            "；".join(f"{schema[name]['label']}：{values[name]}" for name in schema if name in values)
        )
        return {
            "id": method_id, "name": record["name"], "category": record["category"],
            "target": record["target"], "parameters": values,
            "requirements": method_requirements(record, values),
            **({key: deepcopy(record[key]) for key in ("aesthetic_effect", "moods", "impact") if key in record}),
            "parameter_mode": "bundle" if bundle else "sparse",
            "parameter_sources": {name: "explicit" if name in params else "bundle_default" for name in values},
            "field_values": {schema[name]["label"]: values[name] for name in schema if name in values},
            "instruction": instruction or f"{record['name']}：未选择参数，保留原有设定。",
            "checks": [_expand(check, values) for check in checks
                       if all(match[1] in values for match in _scan_template(check, "checks", method_id)
                              if match[1] is not None)],
            "writes": {},
        }
    raw_writes = record.get("writes", {})
    from .shape_rhythm_patterns import scaffold, prompt_scaffold, prompt_values
    pattern = scaffold(method_id, values)
    plan = construction_plan(method_id, values)
    from .method_optics import technique_controls
    controls = technique_controls(method_id, values)
    return {
        "id": method_id,
        "name": record["name"],
        "category": record["category"],
        "target": record["target"],
        "requirements": method_requirements(record, values),
        **({key: deepcopy(record[key]) for key in ("aesthetic_effect", "moods", "impact") if key in record}),
        **({"camera_look": deepcopy(record["camera_look"])} if "camera_look" in record else {}),
        "parameter_sources": {name: "explicit" if name in params else "catalog_default" for name in values},
        "parameters": values,
        "instruction": (disabled_marks_instruction(method_id, values) or _expand(record["template"], prompt_values(method_id, values))) + (" " + prompt_scaffold(pattern) if pattern else ""),
        **({"scaffold": pattern} if pattern else {}),
        **({"construction_plan": plan} if plan is not None else {}),
        **({"scene_controls": controls} if controls else {}),
        "checks": [_expand(check, values) for check in checks],
        **({"gaze": deepcopy(record["gaze"])} if "gaze" in record else {}),
        "writes": {
            path: values[spec["param"]] if type(spec) is dict else spec
            for path, spec in sorted(raw_writes.items())
        },
    }


def _legacy_appearance_values(record: dict, entry: dict) -> dict | None:
    """Recognize only exact old compiler output, never infer arbitrary prose."""
    if entry.get("source") != "method:" + record["id"] or type(entry.get("value")) is not str:
        return None
    template = record["template"]
    chunks, offset = [], 0
    for match in _scan_template(template, "template", record["id"]):
        chunks.append(re.escape(template[offset:match.start()]))
        name = match[1]
        if name is None:
            chunks.append(re.escape(match.group()[0]))
        else:
            choices = record["params"][name].get("choices", [])
            if not choices:
                return None
            chunks.append("(?P<" + name + ">" + "|".join(re.escape(v) for v in sorted(choices, key=len, reverse=True)) + ")")
        offset = match.end()
    chunks.append(re.escape(template[offset:]))
    matched = re.fullmatch("".join(chunks), entry["value"])
    return matched.groupdict() if matched else None


def merge_sparse_appearance(entry: dict, result: dict) -> tuple[dict, str]:
    """Merge explicit subparameters, retaining unselected authored content and its source.

    Values use human labels so no method IDs or provenance appear in model text.
    Provenance remains in SceneSpec's existing source field (JSON after ';').
    """
    identity = result["id"]
    record = _get(identity)
    schema = record["params"]
    current = entry.get("value")
    origin = "authored:" + entry.get("source", "scene")
    old_trace, old_extras = {}, {}
    prefix = "method:" + identity + ";"
    if isinstance(entry.get("source"), str) and entry["source"].startswith(prefix):
        try:
            parsed = json.loads(entry["source"][len(prefix):])
            if type(parsed) is dict and type(parsed.get("parameters")) is dict:
                old_trace = {key: value for key, value in parsed["parameters"].items()
                             if key in schema and type(value) is str}
            if type(parsed) is dict and type(parsed.get("retained_fields")) is dict:
                old_extras = {key: value for key, value in parsed["retained_fields"].items() if type(value) is str}
        except (ValueError, RecursionError):
            pass
        origin = "authored:scene"
    if current is None:
        kept = {}
    elif type(current) is dict:
        kept = deepcopy(current)
    else:
        kept = _legacy_appearance_values(record, entry)
        if kept is None:
            raise MethodError(
                "APPEARANCE_TEXT_REQUIRES_STRUCTURE",
                "该维度已有自由文本，先将其拆成 method schema 中的参数键或中文 label 再调整；不会覆盖或猜测未选内容。",
                method_id=identity,
            )
        origin = "legacy_method:" + identity
    provenance = {}
    for name, spec in schema.items():
        label = spec["label"]
        if name in kept:
            if label in kept and kept[name] != kept[label]:
                raise MethodError("APPEARANCE_PARAMETER_ALIAS_CONFLICT", "同一参数的英文键和中文 label 值冲突。", name, identity)
            kept[label] = kept.pop(name)
        if label in kept:
            provenance[name] = old_trace.get(name, origin)
    known_labels = {spec["label"] for spec in schema.values()}
    retained = {key: old_extras.get(key, origin) for key in kept if key not in known_labels}
    preserved = sorted(set(provenance) - result["parameters"].keys())
    kept.update(deepcopy(result["field_values"]))
    provenance.update(result["parameter_sources"])
    trace = {
        "mode": result["parameter_mode"],
        "explicit": sorted(key for key, source in result["parameter_sources"].items() if source == "explicit"),
        "bundle_defaults": sorted(key for key, source in result["parameter_sources"].items() if source == "bundle_default"),
        "preserved": preserved,
        "parameters": provenance,
        **({"retained_fields": retained} if retained else {}),
    }
    return kept, prefix + json.dumps(trace, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
