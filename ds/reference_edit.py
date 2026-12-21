"""Optional authored source/edit rules; this module never reads images."""
from __future__ import annotations

from collections import Counter
from typing import Any

_BASE = "production.reference_edits"
_MAX_ROWS = 64
_ACTIVE = ("specified", "inherited", "variable")
_POLICIES = {"preserve": "保留", "change": "允许调整", "remove": "移除"}
_EVIDENCE = {"observed": "作者标注可见", "unknown": "未知，仅依可见参考，不补写",
             "inferred": "作者推断，未确认为可见事实"}
_KINDS = {"field": "画面或人物字段", "anchor": "布局锚点", "object": "已声明物件", "region": "该参考图的绑定区域"}


def reference_edit_schema() -> dict:
    return {"path": _BASE, "optional": True, "type": "array", "max_items": _MAX_ROWS,
            "required": ["ref_id", "target", "policy", "evidence"],
            "optional_fields": ["note"], "target_syntax": "<type>:<exact-id-or-field-path>",
            "target_types": dict(_KINDS), "policies": dict(_POLICIES), "evidence": dict(_EVIDENCE),
            "note": "只供作者记录，不进入提示词", "media_read": False}


def _map(value: Any) -> dict:
    return value if type(value) is dict else {}


def _list(value: Any) -> list:
    return value if type(value) is list else []


def _text(value: Any, limit: int = 160, *, single_line: bool = True) -> bool:
    if (type(value) is not str or not value.strip() or len(value) > limit
            or (single_line and (not value.isprintable() or value != value.strip()))):
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _value(fields: dict, path: str) -> dict:
    item = _map(fields.get(path))
    return _map(item.get("value")) if item.get("status") in _ACTIVE else {}


def _targets(scene: dict, production: dict) -> tuple[dict[str, dict], dict[str, set[str]]]:
    fields = _map(scene.get("fields"))
    anchors = {row["id"]: row for node in _list(_value(fields,"layout").get("anchors"))
               if (row := _map(node)) and _text(row.get("id"))}
    objects = _map(_map(production.get("blocking")).get("objects"))
    regions: dict[str,set[str]] = {}
    for node in _list(production.get("reference_bindings")):
        row = _map(node)
        if _text(row.get("ref_id")):
            regions.setdefault(row["ref_id"], set()).update(_map(row.get("regions")))
    return {"field": fields, "anchor": anchors, "object": objects}, regions


def _issue(code: str, path: str, message: str, **extra: str) -> dict:
    return {"severity":"error", "code":code, "path":path, "message":message, **extra}


def validate_reference_edits(scene: Any) -> list[dict]:
    scene = _map(scene)
    p = _map(scene.get("production"))
    if "reference_edits" not in p:
        return []
    rows = p["reference_edits"]
    if type(rows) is not list or len(rows) > _MAX_ROWS:
        return [_issue("REFERENCE_EDIT_INVALID_LIST", _BASE, f"需要最多 {_MAX_ROWS} 项的编辑规则数组。")]
    refs = Counter(row["id"] for node in _list(scene.get("refs"))
                   if (row := _map(node)) and _text(row.get("id")))
    targets, regions = _targets(scene,p)
    owner = {row["id"]: row["subject"] for item in _list(scene.get("refs"))
             if (row := _map(item)) and _text(row.get("id")) and _text(row.get("subject"))}
    for item in _list(p.get("reference_bindings")):
        row = _map(item)
        if _text(row.get("ref_id")) and _text(row.get("subject")):
            owner[row["ref_id"]] = row["subject"]
    fields = targets["field"]
    framing = _value(fields,"framing")
    visible, excluded = (_list(framing.get(k)) for k in ("visible","excluded"))
    fixed = _map(_map(scene.get("coherence")).get("fixed"))
    assigned, seen, issues = {}, set(), []
    for n, row in enumerate(rows):
        path = f"{_BASE}[{n}]"
        required = {"ref_id","target","policy","evidence"}
        if type(row) is not dict or not required <= row.keys() <= required | {"note"}:
            issues.append(_issue("REFERENCE_EDIT_INVALID_RECORD",path,"编辑项须声明参考、对象、策略和证据。"))
            continue
        ref, target, policy, evidence = (row[key] for key in ("ref_id","target","policy","evidence"))
        if not _text(ref) or refs[ref] != 1:
            code = "REFERENCE_EDIT_AMBIGUOUS_REF" if _text(ref) and refs[ref] > 1 else "REFERENCE_EDIT_UNKNOWN_REF"
            issues.append(_issue(code,path+".ref_id","须指向一张已声明且唯一的参考图。"))
            continue
        kind, _, ident = target.partition(":") if _text(target) else ("","","")
        known = regions.get(ref,set()) if kind == "region" else targets.get(kind,{})
        if not ident or ident not in known:
            issues.append(_issue("REFERENCE_EDIT_UNKNOWN_TARGET",path+".target","须指向现有字段、锚点、物件或该参考图的已绑定区域。"))
            continue
        actor = None
        if kind == "field" and ident.startswith("subjects.") and len(ident.split(".")) == 3:
            actor = ident.split(".")[1]
        elif kind == "field" and ident.startswith("character."):
            actor = "main"
        elif kind == "anchor":
            actor = _map(known[ident]).get("subject")
        if ref in owner and _text(actor) and actor != owner[ref]:
            issues.append(_issue("REFERENCE_EDIT_SUBJECT_CONFLICT",path+".target","不能将明确绑定给另一主体的参考应用到此目标。"))
            continue
        if not _text(policy) or policy not in _POLICIES or not _text(evidence) or evidence not in _EVIDENCE:
            issues.append(_issue("REFERENCE_EDIT_INVALID_POLICY",path,"使用已声明的编辑策略和证据状态。"))
            continue
        if "note" in row and not _text(row["note"],512,single_line=False):
            issues.append(_issue("REFERENCE_EDIT_INVALID_NOTE",path+".note","备注须为有效的非空文本（至多 512 字符）。"))
            continue
        if (ref,target,policy) in seen:
            issues.append(_issue("REFERENCE_EDIT_DUPLICATE",path,"同一来源、目标和策略不可重复。"))
            continue
        seen.add((ref,target,policy))
        key = (ref if kind == "region" else "", target)
        old = assigned.setdefault(key,(policy,path))
        if old[0] != policy:
            issues.append(_issue("REFERENCE_EDIT_POLICY_CONFLICT",path+".policy","同一明确目标的编辑策略相互冲突。",
                                 related_path=old[1]+".policy"))
        if kind == "field" and policy != "preserve" and (ident in fixed or _map(known[ident]).get("locked") is True):
            issues.append(_issue("REFERENCE_EDIT_LOCK_CONFLICT",path+".policy","已锁定的字段不能授权更改或移除。"))
        if kind in ("anchor","object"):
            tokens = [target] + ([ident] if kind == "anchor" else [])
            keep = kind == "anchor" and _map(known[ident]).get("keep") is True
            if ((policy == "remove" and (keep or any(x in visible for x in tokens)))
                    or (policy == "preserve" and any(x in excluded for x in tokens))):
                issues.append(_issue("REFERENCE_EDIT_VISIBILITY_CONFLICT",path+".policy","编辑策略与明确的入画、出画或必保声明冲突。"))
    return issues


def describe_reference_edits(scene: Any) -> list[str]:
    scene = _map(scene)
    p = _map(scene.get("production"))
    rows = _list(p.get("reference_edits"))
    if not rows or validate_reference_edits(scene):
        return []
    targets, _ = _targets(scene,p)
    ordinals = {ref["id"]:i for i, node in enumerate(_list(scene.get("refs")),1) if (ref := _map(node)) and _text(ref.get("id"))}
    from .compiler import _field_label
    result = []
    for row in rows:
        kind, ident = row["target"].split(":",1)
        node = _map(targets.get(kind,{}).get(ident))
        label = _field_label(ident) if kind == "field" else node.get("label") or ident
        result.append(f"{_POLICIES[row['policy']]}「{label}」（按声明顺序的参考图 {ordinals[row['ref_id']]}，{_EVIDENCE[row['evidence']]}）")
    return result
