"""Validate only explicitly authored timeline state; do not infer shot events."""
from __future__ import annotations

import math
import re
from typing import Any

__all__ = ["audit_timeline", "describe_timeline", "timeline_schema", "validate_timeline"]

_BASE = "production.timeline"
_ABSENT = object()
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_SUBJECT = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[a-z_]+\Z")
_CHARACTER = re.compile(r"character\.[a-z_]+\Z")
_ALLOWED = {"mode", "step", "instant", "props", "actors", "transitions", "time", "lighting"}
_MAX_NUMBER = 2**53 - 1
_MAX_ENTRIES = 128


def timeline_schema() -> dict[str, Any]:
    return {
        "optional": True,
        "path": _BASE,
        "modes": ["independent", "sequence"],
        "default_mode": "independent",
        "sequence_clock": {
            "exclusive": ["step", "instant"],
            "step": "positive integer; starts at 1 and advances consecutively",
            "instant": "nonnegative authored number; starts at 0 and strictly increases",
            "baseline": "optional prior sequence snapshot, not a reset or inferred previous shot",
        },
        "props": "object prop_id -> {holder: declared subject ID or null, state?: text}; in_hand/手持 requires a holder even without blocking",
        "actors": "object declared subject ID -> {phase?: text, state?: text}",
        "transitions": "sequence only; array of {type:'transfer',prop,from: holder ID or null,to: holder ID or null}",
        "time": "optional authored text; no time-of-day inference",
        "lighting": "optional authored text; no rendering inference",
    }


def _timeline(scene: Any) -> Any:
    if type(scene) is dict and type(scene.get("production")) is dict:
        return scene["production"].get("timeline", _ABSENT)
    return _ABSENT


def _id(value: Any) -> bool:
    return type(value) is str and bool(_ID.fullmatch(value))


def _text(value: Any) -> bool:
    if type(value) is not str or not value.strip() or len(value) > 256:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _actors(scene: Any) -> set[str]:
    fields = scene.get("fields") if type(scene) is dict else None
    if type(fields) is not dict:
        return set()
    out = set()
    for key in fields:
        if type(key) is str:
            match = _SUBJECT.fullmatch(key)
            if match:
                out.add(match[1])
            elif _CHARACTER.fullmatch(key):
                out.add("main")
    return out


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _unknown(value: dict, allowed: set[str], path: str) -> list[dict[str, str]]:
    return [_issue("TIMELINE_UNKNOWN_KEY", path, f"未定义属性：{key!r}。")
            for key in sorted(value.keys() - allowed, key=repr)]


def _clock(timeline: dict) -> dict:
    return {key: timeline[key] for key in ("step", "instant") if key in timeline}


def _valid_instant(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= _MAX_NUMBER and math.isfinite(value)


def validate_timeline(scene: Any) -> list[dict[str, str]]:
    """Validate one optional authored record and its exact subject references."""
    value = _timeline(scene)
    if value is _ABSENT:
        return []
    if type(value) is not dict:
        return [_issue("TIMELINE_INVALID", _BASE, "时间线须为对象。")]
    issues = _unknown(value, _ALLOWED, _BASE)

    def add(code: str, path: str, msg: str) -> None:
        issues.append(_issue(code, path, msg))

    def is_holder(holder: Any, path: str) -> bool:
        if holder is None:
            return True
        if not _id(holder) or holder not in actors:
            add("TIMELINE_UNKNOWN_ACTOR", path, "持有者须是已声明的主体 ID，或以 null 表示无人持有。")
            return False
        return True

    actors = _actors(scene)
    mode = value.get("mode", "independent")
    if mode not in ("independent", "sequence"):
        add("TIMELINE_MODE_INVALID", f"{_BASE}.mode", "模式须为 independent 或 sequence。")
    clock = _clock(value)
    if not clock and mode == "sequence":
        add("TIMELINE_CLOCK_REQUIRED", _BASE, "连续镜头须明确 step 或 instant。")
    if len(clock) > 1:
        add("TIMELINE_CLOCK_INVALID", _BASE, "step 与 instant 只能选一个。")
    if "step" in clock and (type(clock["step"]) is not int or not 1 <= clock["step"] <= _MAX_NUMBER):
        add("TIMELINE_CLOCK_INVALID", f"{_BASE}.step", "step 须为正整数。")
    if "instant" in clock and not _valid_instant(clock["instant"]):
        add("TIMELINE_CLOCK_INVALID", f"{_BASE}.instant", "instant 须为有限非负数。")
    for key in ("time", "lighting"):
        if key in value and not _text(value[key]):
            add("TIMELINE_TEXT_INVALID", f"{_BASE}.{key}", "须为非空的简短作者说明。")

    props = value.get("props", {})
    if type(props) is not dict or len(props) > _MAX_ENTRIES:
        add("TIMELINE_PROPS_INVALID", f"{_BASE}.props", "道具须为按 ID 索引的对象。")
        props = {}
    for prop, record in props.items():
        path = f"{_BASE}.props"
        if not _id(prop):
            add("TIMELINE_PROP_ID_INVALID", path, "道具须使用小写英文、数字、短横线或下划线组成的 ID。")
            continue
        path += f".{prop}"
        if type(record) is not dict or "holder" not in record:
            add("TIMELINE_PROP_INVALID", path, "道具须为含 holder 的对象。")
            continue
        issues.extend(_unknown(record, {"holder", "state"}, path))
        is_holder(record["holder"], f"{path}.holder")
        # These two exact states require a holder even for a timeline-only
        # prop. No blocking, visibility or contact evidence is needed to
        # disprove an explicitly null holder.
        if record["holder"] is None and record.get("state") in ("in_hand", "手持"):
            add("PRODUCTION_HOLDER_CONTACT_CONFLICT", f"{path}.holder",
                "道具已声明手持，但同时声明无人持有；请填写实际持有者。")
        if "state" in record and not _text(record["state"]):
            add("TIMELINE_TEXT_INVALID", f"{path}.state", "道具状态须为非空的简短作者说明。")

    actor_states = value.get("actors", {})
    if type(actor_states) is not dict or len(actor_states) > _MAX_ENTRIES:
        add("TIMELINE_ACTORS_INVALID", f"{_BASE}.actors", "人物状态须为按 ID 索引的对象。")
        actor_states = {}
    for actor, record in actor_states.items():
        path = f"{_BASE}.actors"
        if not _id(actor) or actor not in actors:
            add("TIMELINE_UNKNOWN_ACTOR", path, "人物状态的键须为已声明的主体 ID。")
            continue
        path += f".{actor}"
        if type(record) is not dict or not record:
            add("TIMELINE_ACTOR_INVALID", path, "人物状态须为包含 phase 或 state 的对象。")
            continue
        issues.extend(_unknown(record, {"phase", "state"}, path))
        for key in ("phase", "state"):
            if key in record and not _text(record[key]):
                add("TIMELINE_TEXT_INVALID", f"{path}.{key}", "人物状态须为非空的简短作者说明。")

    events = value.get("transitions", [])
    if type(events) is not list or len(events) > _MAX_ENTRIES:
        add("TIMELINE_TRANSITIONS_INVALID", f"{_BASE}.transitions", "转移须为对象数组。")
        events = []
    if events and mode == "independent":
        add("TIMELINE_INDEPENDENT_TRANSITION", f"{_BASE}.transitions", "独立尝试没有前一帧，不能声明跨镜转移。")
    seen = set()
    for i, event in enumerate(events):
        path = f"{_BASE}.transitions[{i}]"
        if type(event) is not dict or event.keys() != {"type", "prop", "from", "to"} or event.get("type") != "transfer":
            add("TIMELINE_TRANSFER_INVALID", path, "转移须为 {type:'transfer',prop,from,to}。")
            continue
        prop = event["prop"]
        if not _id(prop):
            add("TIMELINE_PROP_ID_INVALID", f"{path}.prop", "转移须指定一个有效道具 ID。")
            continue
        if prop in seen:
            add("TIMELINE_DUPLICATE_TRANSFER", path, "一个镜头内同一道具只能声明一次跨镜转移。")
        seen.add(prop)
        start_ok = is_holder(event["from"], f"{path}.from")
        end_ok = is_holder(event["to"], f"{path}.to")
        if start_ok and end_ok and event["from"] == event["to"]:
            add("TIMELINE_TRANSFER_INVALID", path, "转移的起点和终点不能相同。")
        current = props.get(prop)
        if type(current) is not dict or "holder" not in current:
            add("TIMELINE_TRANSFER_PROP_MISSING", f"{path}.prop", "本镜须声明被转移道具的当前持有者。")
        elif end_ok and event["to"] != current["holder"]:
            add("TIMELINE_TRANSFER_TO_MISMATCH", f"{path}.to", "转移终点与本镜中的持有者不同。")
    return sorted(issues, key=lambda i: (i["path"], i["code"], i["message"]))


def _object(value: Any) -> dict:
    return value if type(value) is dict else {}


def _label(records: dict, identity: str, fallback: str) -> str:
    name = _object(records.get(identity)).get("label")
    return " ".join(name.split()) if _text(name) else fallback


def _holder(value: str | None, cast: dict) -> str:
    return "无人持有" if value is None else _label(cast, value, f"主体 {value}")


def describe_timeline(scene: Any) -> list[str]:
    """Describe supplied state and events, not inferred framing or actions."""
    value = _timeline(scene)
    if value is _ABSENT or validate_timeline(scene):
        return []
    production = _object(scene.get("production"))
    blocking = _object(production.get("blocking"))
    objects, cast = _object(blocking.get("objects")), _object(production.get("cast"))
    text = []
    if "time" in value:
        text.append(f"时段：{value['time']}")
    if "lighting" in value:
        text.append(f"光线说明：{value['lighting']}")
    for prop, record in sorted(value.get("props", {}).items()):
        holder = record["holder"]
        name = _label(objects, prop, f"道具 {prop}")
        detail = name + (f"由{_holder(holder, cast)}持有" if holder is not None else "无人持有")
        if record.get("state"):
            detail += f"（{record['state']}）"
        text.append(detail)
    for actor, record in sorted(value.get("actors", {}).items()):
        values = "、".join(record[key] for key in ("phase", "state") if key in record)
        text.append(f"{_holder(actor, cast)}：{values}")
    for event in value.get("transitions", []):
        name = _label(objects, event["prop"], f"道具 {event['prop']}")
        text.append(f"{name}的跨镜持有关系：{_holder(event['from'], cast)} → {_holder(event['to'], cast)}")
    return text


def audit_timeline(scenes: Any, baseline: dict | None = None) -> dict[str, Any]:
    """Check explicit sequence runs without carrying across independent attempts."""
    issues: list[dict[str, str]] = []
    shots: list[dict[str, Any]] = []
    summary = {"sequence": 0, "independent": 0, "runs": 0, "transfers": 0}
    if type(scenes) is not list:
        return {"ok": False, "shots": [], "summary": summary,
                "issues": [_issue("TIMELINE_SCENES_INVALID", "scenes", "时间线审计需要镜头数组。")]}

    def append(issue: dict, prefix: str) -> None:
        issues.append({**issue, "path": prefix + "." + issue["path"]})

    def add(code: str, path: str, message: str) -> None:
        issues.append(_issue(code, path, message))

    baseline_issues = validate_timeline(baseline)
    for issue in baseline_issues:
        append(issue, "baseline")
    anchor = _timeline(baseline)
    prior = anchor if not baseline_issues and type(anchor) is dict and anchor.get("mode") == "sequence" else None
    baseline_pending = prior is not None
    chain_clock_valid = True

    for index, scene in enumerate(scenes):
        prefix = f"scenes[{index}]"
        loc = f"{prefix}.{_BASE}"
        value = _timeline(scene)
        local_issues = validate_timeline(scene)
        row: dict[str, Any] = {"index": index + 1, "mode": "independent", "clock": {},
                               "starts_sequence": False, "continued_from_baseline": False,
                               "introduced_props": [], "transfers": []}
        shots.append(row)
        if type(scene) is not dict:
            add("TIMELINE_SCENE_INVALID", prefix, "镜头须为对象。")
            prior, baseline_pending = None, False
            continue
        if local_issues:
            for issue in local_issues:
                append(issue, prefix)
            row["mode"] = "invalid"
            prior, baseline_pending = None, False
            continue
        if value is _ABSENT or value.get("mode", "independent") == "independent":
            if value is not _ABSENT:
                row["clock"] = _clock(value)
            summary["independent"] += 1
            prior, baseline_pending = None, False
            chain_clock_valid = True
            continue

        summary["sequence"] += 1
        row.update(mode="sequence", clock=_clock(value))
        clock, now = next(iter(row["clock"].items()))
        props = value.get("props", {})
        events = {event["prop"]: event for event in value.get("transitions", [])}
        if prior is None:
            summary["runs"] += 1
            row["starts_sequence"] = True
            chain_clock_valid = now == (1 if clock == "step" else 0)
            if not chain_clock_valid:
                add("TIMELINE_SEQUENCE_START", f"{loc}.{clock}",
                    "没有同一连续段的前镜；step 必须从 1 开始，instant 必须从 0 开始。")
            if events:
                add("TIMELINE_TRANSITION_WITHOUT_PRIOR", f"{loc}.transitions",
                    "新连续段没有前镜，无法验证这些跨镜转移。")
        else:
            if baseline_pending:
                row["continued_from_baseline"] = True
                summary["runs"] += 1
            past_clock, past_time = next(iter(_clock(prior).items()))
            if past_clock != clock:
                chain_clock_valid = False
                add("TIMELINE_CLOCK_AXIS", f"{loc}.{clock}", "同一连续段不能切换 step 和 instant。")
            elif now <= past_time:
                chain_clock_valid = False
                add("TIMELINE_CLOCK_NOT_FORWARD", f"{loc}.{clock}", "同一连续段的时间标记必须严格向前。")
            elif clock == "step" and now != past_time + 1:
                chain_clock_valid = False
                add("TIMELINE_STEP_GAP", f"{loc}.step", "step 不可跳号；如需不等间隔，请从开始使用 instant。")
            past_props = prior.get("props", {})
            row["introduced_props"] = sorted(set(props) - set(past_props))
            for prop in sorted(set(past_props) - set(props)):
                add("TIMELINE_PROP_MISSING", f"{loc}.props.{prop}",
                    "连续段中已追踪的道具须继续声明；无人持有时可明确写 null。")
            for prop in sorted(set(props) & set(past_props)):
                before = past_props[prop]["holder"]
                current = props[prop]["holder"]
                if before != current and prop not in events:
                    add("TIMELINE_PROP_TRANSFER_REQUIRED", f"{loc}.props.{prop}.holder",
                        "持有者发生变化，但没有写明跨镜转移。")
            for prop, event in sorted(events.items()):
                if prop not in past_props:
                    add("TIMELINE_TRANSFER_PROP_NOT_TRACKED", f"{loc}.props.{prop}",
                        "前镜没有该道具的持有状态，无法验证转移。")
                elif past_props[prop]["holder"] != event["from"]:
                    add("TIMELINE_TRANSFER_FROM_MISMATCH", f"{loc}.props.{prop}",
                        "转移起点与前镜声明的持有者不同。")
                elif chain_clock_valid:
                    row["transfers"].append(dict(event))
                    summary["transfers"] += 1
        prior, baseline_pending = value, False

    return {"ok": not issues, "issues": issues, "shots": shots, "summary": summary}
