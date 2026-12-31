"""Versioned local portrait assets with explicit, atomic SceneSpec application."""
from __future__ import annotations

from collections.abc import Collection
from copy import deepcopy
from importlib import resources
from functools import lru_cache
import json
from pathlib import Path
import re
from string import Formatter
from typing import Any

from .appearance_controls import appearance_lock_owner
from .core.scene_contract import _COMMON_PATHS, _SUBJECT_ATTRS
from .core.json_values import _clone_json
from .validation.scene_validation import validate_scene
from .dimensions import ASSET_DIMENSIONS as _DIMENSIONS, axis_for_path as _axis, resolve_dimension
from .relations import explicit_gaze_target, gaze_target_key

__all__ = ["AssetError", "asset_schema", "load_asset_catalog", "normalize_asset_catalog",
           "list_assets", "show_asset", "expand_preset", "apply_asset", "apply_assets"]

_FILES = ("static_appearance_details.json", "portraits.json", "portrait_presets.json", "facial_structure.json", "facial_expressions.json", "body_motion_interaction.json", "body_motion_solo.json", "precision_composition.json",
          "precision_optics.json", "precision_look.json", "precision_garment_palettes.json", "precision_wardrobe.json", "physiology_states.json", "physiology_presets.json", "natural_performance.json", "dynamic_pose_bundles.json", "retrieval_states.json",
          "aesthetic_moods.json", "bound_surfaces_grading.json", "mature_portrait_details.json")
_ID = re.compile(r"[a-z0-9][a-z0-9_.-]{0,95}\Z")
_SUBJECT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_SLOT = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")
_SUBJECT = re.compile(r"subjects\.([a-z0-9][a-z0-9_-]{0,47})\.([a-z_]+)\Z")
_TARGET = re.compile(r"subjects\.\{([a-z][a-z0-9_]{0,31})\}\.([a-z_]+)\Z")
_ACTIVE = ("specified", "inherited", "variable")
_MAX_ITEMS = 2048
_MAX_SELECTIONS = 64
_RESERVED = {"subject"}
_CATALOG_KEYS = {"schema_version", "catalog_version", "assets", "presets"}
_ASSET_KEYS = {"id", "name", "target", "value", "description", "tags", "requirements", "bindings",
               "conflicts", "patches", "provenance", "write_policy", "binding_defaults"}
_PRESET_KEYS = {"id", "name", "description", "tags", "bindings", "requirements", "selections", "provenance"}
_SELECTION_KEYS = {"id", "subject", "bindings"}
_REQ_KEYS = {"min_actors", "max_actors", "visible", "visible_any", "fields", "empty_fields", "surface_materials", "garment_collar"}
_BIND_ENUMS = {
    "side": {"left": "左", "right": "右"},
    "head_turn_extent": {"part": "侧面小幅转动，停在不到正侧面的斜角", "back": "后方转过小半圈"},
    "face_side": {"both":"双侧","left":"人物自身左侧","right":"人物自身右侧","single":"一侧未指定左右"},
    "face_intensity": {"subtle":"轻微","clear":"明确"},
    "face_phase": {"held":"保持","emerging":"刚起","releasing":"回落"},
    "face_rest_phase": {"settled":"静息","releasing":"卸力回落"},
    "surprise_phase": {
        "emerging":"上眼睑明显抬起，露出更多虹膜；双唇自然分开一小截。",
        "releasing":"上睑仍留着一点惊喜时的抬高，唇缝正在回合但尚未闭紧。",
    },
    "inner_brow_side": {
        "single":"一侧内眉先抬半点，另一边保持原位",
        "both":"两侧眉头向上轻抬成浅弧",
        "left":"人物自身左内眉先抬半点，另一边保持原位",
        "right":"人物自身右内眉先抬半点，另一边保持原位",
    },
}
_BIND_TYPES = {"subject", "prop", "support", *_BIND_ENUMS}
_MISSING = object()
_PROD_PATH = re.compile(
    r"production\.(?:cast|reference_bindings|blocking|look|delivery|timeline)"
    r"(?:\.[a-z0-9_{}-]+)+\Z"
)


class AssetError(ValueError):
    def __init__(self, code: str, message: str, path: str = "", **details: Any):
        super().__init__(message)
        self.code, self.path, self.details = code, path, details


def asset_schema() -> dict:
    return {
        "schema_version": 1, "dimensions": dict(_DIMENSIONS),
        "catalog_keys": sorted(_CATALOG_KEYS), "asset_keys": sorted(_ASSET_KEYS),
        "required_asset_keys": ["id", "name", "target", "value"],
        "write_policy": {"append_hair_texture": "preserve authored hair text and source; append the selected texture once",
                         "fill_or_match": "for skin_tone or skin_finish; refuse a differing active value",
                         "fill_loose_long_hair": "fill or match hair_style only when no explicit short/tied/no-hair summary conflicts"},
        "preset_keys": sorted(_PRESET_KEYS), "selection_keys": sorted(_SELECTION_KEYS),
        "binding_types": sorted(_BIND_TYPES),
        "binding_enums": {key: dict(choices) for key, choices in _BIND_ENUMS.items()},
        "binding_defaults": "optional defaults for declared finite enum slots only; entities still require author binding",
        "requirements": {
            "min_actors": "minimum count of declared subjects",
            "max_actors": "maximum count of declared subjects",
            "visible": "exact visible identifiers in framing or kept anchor IDs; no prose inference",
            "visible_any": "one or more nonempty groups of exact visible identifiers; each group needs at least one confirmed visible alternative, never infer a side",
            "fields": "mapping from SceneSpec fields to exact, active expected values",
            "empty_fields": "fill-only: known SceneSpec fields absent or unknown before the atomic edit; locked, not-applicable and active fields are rejected",
            "garment_collar": "true requires a declared collared garment carrier for collar/shoulder framing; actorless garment products are allowed",
            "surface_materials": "map of exact final material.controls.surfaces IDs (or single bound-slot placeholders) to explicit material literals; checked after all atomic writes, not inferred from provenance or prose",
        },
        "conflicts": {"ids": "other asset IDs", "tags": "exact other asset tags",
                      "scope": "intersecting actors unless a rule writes a global field"},
        "provenance": {"kind": ["synthetic", "local"], "source_id": "optional opaque source entry"},
        "placeholder_examples": ["{subject}", "{subject_label}", "{partner}", "{prop_label}"],
    }


def _bad(path: str, message: str) -> AssetError:
    return AssetError("asset_invalid_catalog", message, path)


def _obj(value: Any) -> dict:
    return value if type(value) is dict else {}


def _text(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def _ident(value: Any) -> bool:
    return type(value) is str and bool(_ID.fullmatch(value))


def _uniq_text(value: Any, path: str) -> list[str]:
    if type(value) is not list or len(value) > _MAX_ITEMS or any(not _text(x) for x in value):
        raise _bad(path, "须为文本数组。")
    if len(set(value)) != len(value):
        raise _bad(path, "数组中有重复值。")
    return value


def _keys(value: Any, allowed: set[str], path: str, required=()) -> None:
    if type(value) is not dict or not set(required) <= value.keys() or value.keys() - allowed:
        raise _bad(path, "对象包含未定义属性，或缺少必填属性。")


def _placeholders(value: Any, path: str) -> set[str]:
    if type(value) is str:
        try:
            fields = list(Formatter().parse(value))
        except ValueError as exc:
            raise _bad(path, "花括号不是有效占位符；原样花括号请成对转义。") from exc
        if any(slot is not None and (not _SLOT.fullmatch(slot) or fmt or conv)
               for _, slot, fmt, conv in fields):
            raise _bad(path, "模板仅支持 {slot}；不支持属性读取或格式表达式。")
        return {slot for _, slot, _, _ in fields if slot is not None}
    if type(value) is dict:
        return set().union(*(_placeholders(x, path) for pair in value.items() for x in pair))
    if type(value) is list:
        return set().union(*(_placeholders(x, path) for x in value))
    return set()


def _templates(value: Any, allowed: set[str], path: str) -> None:
    missing = _placeholders(value, path) - allowed
    if missing:
        raise _bad(path, f"模板引用了未声明占位符：{', '.join(sorted(missing))}。")


def _target(path: Any, slots: dict[str, str], error_path: str) -> None:
    if type(path) is str and path in _COMMON_PATHS:
        return
    match = _TARGET.fullmatch(path) if type(path) is str else None
    if not match or match[2] not in _SUBJECT_ATTRS or slots.get(match[1]) != "subject":
        raise _bad(error_path, "目标须为已知全局字段，或按主体占位符绑定的场景字段。")


def _selection_shape(value: Any, path: str, *, definition: bool) -> None:
    if type(value) is not dict or value.keys() - _SELECTION_KEYS or not _ident(value.get("id")):
        err = _bad if definition else lambda p,m: AssetError("asset_invalid_selection", m, p)
        raise err(path, "每个选择须写明有效 id，且只能另附 subject、bindings。")
    if ("subject" in value and not _text(value["subject"])) or (
        "bindings" in value and (type(value["bindings"]) is not dict or any(
            type(k) is not str or not _SLOT.fullmatch(k) or not _text(v)
            for k, v in value["bindings"].items()
        ))
    ):
        err = _bad if definition else lambda p,m: AssetError("asset_invalid_selection", m, p)
        raise err(path, "subject 和绑定值须明确指定为文本。")


def _requirements(value: Any, slots: dict, allowed: set[str], path: str) -> None:
    _keys(value, _REQ_KEYS, path)
    bounds = {k: value[k] for k in ("min_actors", "max_actors") if k in value}
    if (any(type(n) is not int or not 0 <= n <= 64 for n in bounds.values())
            or bounds.get("min_actors", 0) > bounds.get("max_actors", 64)):
        raise _bad(path, "主体数量范围须为 0–64 的有序整数。")
    if "garment_collar" in value and value["garment_collar"] is not True:
        raise _bad(f"{path}.garment_collar", "领肩取景载体要求只能声明 true。")
    if "visible" in value:
        _uniq_text(value["visible"], f"{path}.visible")
        _templates(value["visible"], allowed, f"{path}.visible")
    if "visible_any" in value:
        groups = value["visible_any"]
        at = f"{path}.visible_any"
        if type(groups) is not list or not 1 <= len(groups) <= 16:
            raise _bad(at, "须为 1–16 个可见备选组。")
        for index, group in enumerate(groups):
            here = f"{at}.{index}"
            _uniq_text(group, here)
            if not group or len(group) > 16:
                raise _bad(here, "每组至少一个、至多 16 个可见备选标识。")
            _templates(group, allowed, here)
    if "empty_fields" in value:
        _uniq_text(value["empty_fields"], f"{path}.empty_fields")
        for field in value["empty_fields"]:
            _target(field, slots, f"{path}.empty_fields")
    if "surface_materials" in value:
        materials = value["surface_materials"]
        at = f"{path}.surface_materials"
        if type(materials) is not dict or not 1 <= len(materials) <= 24:
            raise _bad(at, "材质先决条件须为 1–24 个确切表面 ID 与材质文字的映射。")
        for surface_id, material in materials.items():
            if not isinstance(surface_id, str) or not (_SUBJECT_ID.fullmatch(surface_id)
                    or re.fullmatch(r"\{[a-z][a-z0-9_]{0,31}\}", surface_id)):
                raise _bad(at, "表面 ID 须为稳定 ID 或完整单一绑定占位符。")
            _templates(surface_id, allowed, at)
            if not _text(material) or len(material) > 400 or "{" in material or "}" in material:
                raise _bad(at, "材质须为明确非空文字，不支持占位符。")
    if "fields" in value:
        if type(value["fields"]) is not dict:
            raise _bad(f"{path}.fields", "字段要求须写成字段到明确期望值的映射。")
        for field, expected in value["fields"].items():
            if type(field) is str and _PROD_PATH.fullmatch(field):
                _templates(field, allowed, f"{path}.fields")
            else:
                _target(field, slots, f"{path}.fields")
            _templates(expected, allowed, f"{path}.fields")


def _record(record: Any, path: str, *, kind: str, default_origin: str) -> dict:
    preset = kind == "preset"
    _keys(record, _PRESET_KEYS if preset else _ASSET_KEYS, path,
          ("id", "name", "selections") if preset else ("id", "name", "target", "value"))
    if not _ident(record["id"]) or not _text(record["name"]):
        raise _bad(path, "资产/预设须有稳定的小写 ID 和可读名称。")
    if "description" in record and not _text(record["description"]):
        raise _bad(f"{path}.description", "说明须为非空文本。")
    if "tags" in record:
        _uniq_text(record["tags"], f"{path}.tags")
    origin = record.get("provenance", {"kind": default_origin})
    _keys(origin, {"kind", "source_id"}, f"{path}.provenance", ("kind",))
    if origin["kind"] not in ("synthetic", "local") or (
        "source_id" in origin and not _text(origin["source_id"])
    ):
        raise _bad(f"{path}.provenance", "来源类别须为 synthetic 或 local，源编号须为文本。")
    slots = record.get("bindings", {})
    if type(slots) is not dict or any(
        type(k) is not str or not _SLOT.fullmatch(k) or k.endswith("_label")
        or type(v) is not str or v not in _BIND_TYPES or (k in _RESERVED and v != "subject")
        for k, v in slots.items()
    ):
        raise _bad(f"{path}.bindings", "绑定须为 subject、prop、support 或已声明枚举槽位映射。")
    defaults = record.get("binding_defaults",{})
    if type(defaults) is not dict or any(
        k not in slots or slots[k] not in _BIND_ENUMS or type(v) is not str or v not in _BIND_ENUMS[slots[k]]
        for k,v in defaults.items()
    ):
        raise _bad(f"{path}.binding_defaults", "仅可给已声明有限枚举槽位登记合法默认值；人物、道具、支撑面仍须明确绑定。")
    slots = {"subject": "subject", **slots}
    allowed = set(slots) | {f"{s}_label" for s in slots}
    _requirements(record.get("requirements", {}), slots, allowed, f"{path}.requirements")
    if preset:
        selections = record["selections"]
        if type(selections) is not list or not 1 <= len(selections) <= _MAX_SELECTIONS:
            raise _bad(f"{path}.selections", "组合须有 1–64 个资产选择。")
        for i, selection in enumerate(selections):
            at = f"{path}.selections[{i}]"
            _selection_shape(selection, at, definition=True)
            _templates(selection, set(slots), at)
    else:
        _target(record["target"], slots, f"{path}.target")
        value = record["value"]
        if value is None or (type(value) in (str, dict, list) and not value) or (
            type(value) is str and not value.strip()
        ):
            raise _bad(f"{path}.value", "资产不能写入空值。")
        _templates(value, allowed, f"{path}.value")
        patches = record.get("patches", {})
        if type(patches) is not dict or record["target"] in patches:
            raise _bad(f"{path}.patches", "联动须为目标之外的字段和值。")
        policy = record.get("write_policy")
        if "write_policy" in record:
            axis = _axis(record["target"])
            if (type(policy) is not str or not isinstance(value, str) or patches
                    or not _TARGET.fullmatch(record["target"])
                    or (policy != "append_hair_texture" or axis != "hair")
                    and (policy != "fill_or_match" or axis not in {"skin_tone", "skin_finish"})
                    and (policy != "fill_loose_long_hair" or axis != "hair_style")):
                raise _bad(f"{path}.write_policy", "仅允许无联动的单主体发丝文字追加、发型或皮肤子轴的保留式写入。")
        for field, patch in patches.items():
            _target(field, slots, f"{path}.patches")
            _templates(patch, allowed, f"{path}.patches")
        conflicts = record.get("conflicts", {})
        _keys(conflicts, {"ids", "tags"}, f"{path}.conflicts")
        for key, values in conflicts.items():
            _uniq_text(values, f"{path}.conflicts.{key}")
            if key == "ids" and (record["id"] in values or any(not _ident(v) for v in values)):
                raise _bad(f"{path}.conflicts.ids", "冲突只能指向另一个有效资产 ID。")
    return {**record, "provenance": origin, "tags": record.get("tags", [])}


def normalize_asset_catalog(raw: Any, *, default_origin: str = "local") -> dict:
    """Validate a normalized pack; unknown legacy data is never silently ignored."""
    try:
        raw = _clone_json(raw)
    except ValueError as exc:
        raise _bad("catalog", str(exc)) from exc
    _keys(raw, _CATALOG_KEYS, "catalog", ("schema_version",))
    if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
        raise _bad("catalog.schema_version", "仅支持规范化资产目录版本 1。")
    if "catalog_version" in raw and not _text(raw["catalog_version"]):
        raise _bad("catalog.catalog_version", "目录版本标记须为非空文本。")
    out = {**raw, "assets": [], "presets": []}
    used: set[str] = set()
    for plural, kind in (("assets", "asset"), ("presets", "preset")):
        rows = raw.get(plural, [])
        if type(rows) is not list or len(rows) > _MAX_ITEMS:
            raise _bad(plural, "目录条目须为有界数组。")
        for i, row in enumerate(rows):
            path = f"{plural}[{i}]"
            normalized = _record(row, path, kind=kind, default_origin=default_origin)
            if normalized["id"] in used:
                raise _bad(f"{path}.id", "资产和预设 ID 不能重复。")
            used.add(normalized["id"])
            out[plural].append(normalized)
    if not used:
        raise _bad("catalog", "目录至少需要一项资产或预设。")
    atom_ids = {a["id"] for a in out["assets"]}
    for atom in out["assets"]:
        if set(atom.get("conflicts", {}).get("ids", [])) - atom_ids:
            raise _bad(f"assets.{atom['id']}.conflicts.ids", "冲突引用了目录中没有的资产。")
    for preset in out["presets"]:
        if any(x["id"] not in atom_ids for x in preset["selections"]):
            raise _bad(f"presets.{preset['id']}.selections", "组合只能引用目录中已有的原子资产。")
    return out


def _unique_pairs(pairs):
    doc = {}
    for key, value in pairs:
        if key in doc:
            raise _bad("catalog", f"对象的键重复：{key}。")
        doc[key] = value
    return doc


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise _bad("catalog", "无法将目录读取为 UTF-8 JSON。") from exc


@lru_cache(maxsize=1)
def _bundled_asset_catalog() -> dict:
    root = resources.files("ds").joinpath("asset_data")
    combined = {"schema_version": 1, "assets": [], "presets": []}
    for filename in _FILES:
        doc = _read(root.joinpath(filename))
        _keys(doc, _CATALOG_KEYS, filename, ("schema_version",))
        if type(doc["schema_version"]) is not int or doc["schema_version"] != 1:
            raise _bad(filename, "捆绑目录须使用版本 1。")
        if "catalog_version" in doc and not _text(doc["catalog_version"]):
            raise _bad(filename, "捆绑目录的版本标记须为非空文本。")
        for group in ("assets", "presets"):
            values = doc.get(group, [])
            if type(values) is not list:
                raise _bad(f"{filename}.{group}", "目录条目须为数组。")
            combined[group].extend(values)
    return normalize_asset_catalog(combined, default_origin="synthetic")


def load_asset_catalog(path: str | Path | None = None) -> dict:
    """Validate bundled resources once; never share mutable results or cache user files."""
    if path is not None:
        return normalize_asset_catalog(_read(Path(path)))
    return deepcopy(_bundled_asset_catalog())


def _dimension(key: str) -> str:
    resolved = resolve_dimension(key)
    if resolved not in _DIMENSIONS:
        raise AssetError("asset_unknown_dimension", "未知维度，请查 assets schema。", "dimension", dimension=key)
    return resolved


def _by_id(catalog: dict) -> dict:
    return {r["id"]: {**r, "kind": kind, "dimension": _axis(r["target"]) if kind == "asset" else "preset"}
            for group, kind in (("assets", "asset"), ("presets", "preset")) for r in catalog[group]}


def _asset_write_paths(record: dict, atom_by_id: dict) -> list[str]:
    """Actual atomic targets and patches, including all selected preset atoms."""
    atoms = [atom_by_id[selection["id"]] for selection in record["selections"]] if "selections" in record else [record]
    return list(dict.fromkeys(path for atom in atoms for path in (atom["target"], *atom.get("patches", {}))))


def list_assets(catalog: dict, *, dimension: str | None = None, tag: str | None = None,
                query: str | None = None) -> list[dict]:
    resolved = _dimension(dimension) if dimension is not None else None
    from .intent_search import normalize, search_rows

    axes = {"hair", "hair_style"} if resolved == "hair" else {resolved}
    records=_by_id(catalog)
    q=normalize(query or "")
    exact_id=next((identity for identity in records if q==normalize(identity)),None)
    rows = [r for identity,r in records.items()
            if (exact_id is None or identity==exact_id)
            and (resolved is None or r["dimension"] in axes)
            and (tag is None or tag in r["tags"])]
    result=search_rows(sorted(rows, key=lambda r: (r["dimension"], r["id"])),query or "", "asset")
    from .wardrobe_precision_vocabulary import precision_choice_metadata
    from .global_vocabulary import global_look_choice_metadata
    from .physiology_families import physiology_choice_metadata, physiology_search_allowed, physiology_row_is_option
    # A generic unscoped context query is not a medical/appearance request.
    # Explicit axis browsing and precise IDs remain available.
    if q and not exact_id and resolved is None:
        result=[row for row in result if not physiology_row_is_option(row) or physiology_search_allowed(row,query or "")]
    for row in result:
        if detail:=precision_choice_metadata(row):row["wardrobe_review"]=detail
        row.update(_optional_controls_view(row))
        if detail:=physiology_choice_metadata(row):row["physiology_review"]=detail
        if detail:=global_look_choice_metadata(row):row["look_review"]=detail
    return result


def show_asset(catalog: dict, asset_id: str) -> dict:
    matches = _by_id(catalog)
    if not _ident(asset_id) or asset_id not in matches:
        raise AssetError("asset_not_found", "未找到该资产或预设。", "id", id=asset_id)
    row=deepcopy(matches[asset_id])
    from .wardrobe_precision_vocabulary import precision_choice_metadata
    from .global_vocabulary import global_look_choice_metadata
    if detail:=precision_choice_metadata(row):row["wardrobe_review"]=detail
    row.update(_optional_controls_view(row))
    from .physiology_families import physiology_choice_metadata
    if detail:=physiology_choice_metadata(row):row["physiology_review"]=detail
    if detail:=global_look_choice_metadata(row):row["look_review"]=detail
    return row


def _optional_controls_view(row):
    from .expression_families import expression_family
    result={}
    if family:=expression_family(row):result["expression_family"]=family
    defaults=row.get("binding_defaults",{})
    if defaults:
        result["parameter_choices"]={
            name:{"default":value,"choices":dict(_BIND_ENUMS[row["bindings"][name]])}
            for name,value in defaults.items()
        }
        if set(defaults)==set(row["bindings"]):
            env={**defaults,**{k+"_label":_BIND_ENUMS[row["bindings"][k]][v] for k,v in defaults.items()}}
            # Only value templates without entity placeholders are eligible.
            try:
                result["default_value"]=_subst(row["value"],env,row["id"])
            except AssetError:
                pass  # A non-enum implicit entity may still need explicit binding.
    return result


def _subst(value: Any, values: dict[str, str], path: str) -> Any:
    if type(value) is str:
        try:
            return value.format_map(values)
        except KeyError as exc:
            code = "asset_missing_subject" if exc.args[0] in {"subject", "subject_label"} else "asset_invalid_binding"
            raise AssetError(code, f"缺少明确的占位符绑定：{exc.args[0]}。", path) from exc
    if type(value) is list:
        return [_subst(x, values, path) for x in value]
    if type(value) is dict:
        out = {}
        for key, item in value.items():
            mapped = _subst(key, values, path)
            if mapped in out:
                raise AssetError("asset_conflict", "绑定后对象的键重复。", path, key=mapped)
            out[mapped] = _subst(item, values, path)
        return out
    return value


def _bindings(record: dict, selection: dict, path: str) -> tuple[str | None, dict]:
    supplied = selection.get("bindings", {})
    declared = record.get("bindings", {})
    defaults = record.get("binding_defaults", {})
    allowed = declared.keys() - {"subject"}
    required = allowed - defaults.keys()
    if not required <= supplied.keys() <= allowed:
        raise AssetError("asset_invalid_binding", "绑定必须完整且只包含已声明槽位。", path,
                         required=sorted(required), supplied=sorted(supplied))
    supplied = {**defaults, **supplied}
    subject = selection.get("subject")
    if "subject" in declared and subject is None:
        raise AssetError("asset_missing_subject", "该资产需要明确选择主体。", path)
    return subject, supplied


def expand_preset(catalog: dict, asset_id: str, *, subject: str | None = None,
                  bindings: dict | None = None) -> list[dict]:
    preset = show_asset(catalog, asset_id)
    if preset["kind"] != "preset":
        raise AssetError("asset_invalid_selection", "该编号不是组合预设。", "id", id=asset_id)
    selection = {"id": asset_id, **({"subject": subject} if subject is not None else {}),
                 **({"bindings": bindings} if bindings is not None else {})}
    _selection_shape(selection, "selection", definition=False)
    selected, slots = _bindings(preset, selection, "selection.bindings")
    return _expand(preset, selected, slots, "selection")


def _expand(preset: dict, subject: str | None, bindings: dict, path: str) -> list[dict]:
    args = {**bindings, **({"subject": subject} if subject is not None else {})}
    rows = _subst(preset["selections"], args, path)
    for row in rows:
        if subject is not None and "subject" not in row:
            row["subject"] = subject
    return rows


def _subjects(scene: dict) -> set[str]:
    from .actor_applicability import scene_actor_ids
    return scene_actor_ids(scene)


def _named(records: dict, key: str, fallback: str) -> str:
    label = _obj(records.get(key)).get("label")
    return " ".join(label.split()) if _text(label) else fallback


def _context(record: dict, selection: dict, scene: dict, subjects: set[str], path: str) -> dict:
    subject, given = _bindings(record, selection, f"{path}.bindings")
    production = _obj(scene.get("production"))
    cast = _obj(production.get("cast"))
    objects = _obj(_obj(production.get("blocking")).get("objects"))
    props = {k for k, record in objects.items() if _obj(record).get("kind") == "prop"}
    props.update(_obj(_obj(production.get("timeline")).get("props")))
    supports = {k for k, record in objects.items() if _obj(record).get("kind") == "support"}
    out = {}
    if subject is not None:
        if subject not in subjects:
            raise AssetError("asset_missing_subject", "请选择已声明的主体。", f"{path}.subject", subject=subject)
        out.update(subject=subject, subject_label=_named(cast, subject, "主体" if subject == "main" else f"主体 {subject}"))
    for slot, kind in record.get("bindings", {}).items():
        if slot == "subject":
            continue
        bound = given[slot]
        if kind in _BIND_ENUMS:
            if bound not in _BIND_ENUMS[kind]:
                raise AssetError("asset_invalid_binding", "枚举绑定须为已声明选项。",
                                 f"{path}.bindings.{slot}", choices=sorted(_BIND_ENUMS[kind]))
            out[slot] = bound
            out[f"{slot}_label"] = _BIND_ENUMS[kind][bound]
            continue
        allowed = {"subject": subjects, "prop": props, "support": supports}[kind]
        if bound not in allowed or (kind == "subject" and slot == "partner" and bound == subject):
            raise AssetError("asset_invalid_binding", "绑定须指向已声明的不同人物或已有道具。",
                             f"{path}.bindings.{slot}", binding=bound, binding_type=kind)
        out[slot] = bound
        out[f"{slot}_label"] = (_named(cast, bound, f"主体 {bound}") if kind == "subject"
                                else _named(objects, bound, f"道具 {bound}"))
    return out


def _concrete(template: str, env: dict, fields: dict, at: str) -> str:
    from .actor_applicability import stored_actor_path
    return stored_actor_path(fields, _subst(template, env, at))


def _same(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        return False
    if type(a) is list:
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return a.keys() == b.keys() and all(_same(v, b[k]) for k, v in a.items())
    return a == b


def _usable(entry: dict) -> Any:
    return entry.get("value") if entry.get("status") in _ACTIVE else None


_TRANSIENT_ENDPOINTS = {
    "gaze": ("left_eye", "right_eye"),
    "gaze_expression": ("left_eye", "right_eye"),
    "eyelids": ("left_eye", "right_eye"),
    "mouth_expression": ("mouth",),
    "brow_expression": ("brows",),
    "hand_gesture": ("left_hand", "right_hand"),
    "footwork": ("left_foot", "right_foot"),
    "expression": ("left_eye", "right_eye", "brows", "nose", "mouth"),
}


def _requires(record: dict, env: dict, scene: dict, subjects: set[str], at: str, *,
              final_visibility: bool = False) -> None:
    req = record.get("requirements", {})
    n = len(subjects)
    from .actor_applicability import actor_count_matches
    if not actor_count_matches(subjects, req):
        raise AssetError("asset_requirement", "已声明的主体数量不满足该资产。", at, actual_actors=n)
    fields = scene["fields"]
    if not final_visibility:
        for template in req.get("empty_fields", []):
            path = _concrete(template, env, fields, at)
            old = _obj(fields.get(path))
            owner = appearance_lock_owner(scene, path)
            if owner or old.get("locked") is True:
                raise AssetError("asset_locked_field", "该填空字段受锁定保护。", path, owner=owner or path)
            if old.get("status") == "not_applicable":
                raise AssetError("asset_not_applicable", "该填空字段明确不适用。", path)
            if old.get("status") in _ACTIVE:
                raise AssetError("asset_requirement", "填空素材不能替换现有作者内容。", at,
                                 field=path, actual_status=old["status"])
    framing = _obj(_usable(_obj(fields.get("framing"))))
    from .frame_visibility import _lists, excluded_anchor_ids, motion_part_visible
    from .global_layout_controls import _bindings, _structure
    visibility = {x for x in _lists(framing, "visible") if type(x) is str}
    excluded = {x for x in _lists(framing, "excluded") if type(x) is str}
    _, _, anchors, _, _, controls = _structure(scene)
    bindings = _bindings(anchors, controls)
    hidden = excluded_anchor_ids(scene)
    excluded |= hidden | {"anchor:" + key for key in hidden}
    for identity, row in anchors.items():
        if row.get("keep", True) is True and identity not in hidden and bindings.get(identity) not in excluded:
            visibility.update((identity, "anchor:" + identity))
            if identity in bindings:
                visibility.add(bindings[identity])
    for label in req.get("visible", []):
        resolved = _subst(label, env, at)
        if resolved in excluded or (final_visibility and resolved not in visibility):
            raise AssetError("asset_requirement", "该资产需要已明确保留的可见锚点。", at, required_visible=resolved)
    if req.get("visible_any"):
        # Unlike the existing conjunctive anchor contract, alternatives
        # allow a contact with an unspecified side. Only explicit visible
        # tokens (or their actual known body aliases) qualify, not shot prose.
        from .frame_visibility import _token, _covers
        # An arbitrarily named layout anchor is not body ownership proof.
        # For body parts use only typed framing tokens or actual bindings;
        # non-body IDs retain the existing exact-anchor semantics.
        body_tokens = {token for token in _lists(framing, "visible") if isinstance(token, str)}
        body_tokens.update(target for identity, target in bindings.items()
                           if identity in visibility and target in visibility)
        decoded = [part for label in body_tokens if (part := _token(label, subjects))]
        def admitted(label):
            part = _token(label, subjects)
            if part is None or part[1] is None:
                return label in visibility and label not in excluded
            actor, endpoint = part
            return (motion_part_visible(scene, actor, endpoint)
                    and any(owner == actor and region and _covers([region], endpoint)
                            for owner, region in decoded))
        for group in req["visible_any"]:
            resolved_group = [_subst(label, env, at) for label in group]
            if final_visibility and not any(admitted(label) for label in resolved_group):
                raise AssetError("asset_requirement", "该资产每组至少需要一个已明确保留的可见端点。", at,
                                 required_visible_any=resolved_group)
    if final_visibility:
        from .body_vocabulary import reviewed_asset_hidden_parts
        if record.get("kind","asset")=="asset" and (missing:=reviewed_asset_hidden_parts(scene,record,env)):
            raise AssetError("asset_requirement","所选动作的必要可见部位被当前画面排除。",at,missing_parts=missing)
    if final_visibility and record.get("kind")=="asset":
        # These newly selected transient axes need at least one observable
        # endpoint. Do not impose this new-write gate on old retained fields,
        # identity axes, or an unclassified/unknown shot.
        from .actor_applicability import actor_path_parts
        for template in (record["target"], *record.get("patches",{})):
            path = _concrete(template, env, fields, at)
            owner = actor_path_parts(path)
            if owner is None:
                continue
            actor, axis = owner
            endpoints = _TRANSIENT_ENDPOINTS.get(axis)
            if endpoints and not any(motion_part_visible(scene,actor,part) for part in endpoints):
                raise AssetError("asset_requirement", "该新选瞬时素材的必要可见部位被当前画面排除；请另选素材或调整取景。",
                                 path, required_visible_any=list(endpoints))
    if final_visibility and req.get("garment_collar"):
        from .wardrobe_precision_vocabulary import garment_collar_carrier
        if not garment_collar_carrier(scene):
            raise AssetError("asset_requirement", "领肩局部取景需要已有明确衣领和肩部衣装载体；请先声明实际衣装或服装商品。",
                             at, required_carrier="garment_collar")
    if final_visibility and env.get("subject") and record.get("kind")=="asset":
        from .wardrobe_precision_vocabulary import precision_asset_visible
        if not precision_asset_visible(scene,env["subject"],record):
            raise AssetError("asset_requirement","该服装细节的必要部位明确不在画内；选择可见部位或重新规划取景。",at)
    if final_visibility and req.get("surface_materials"):
        # Resolve the actual same surface after all selected writes. A batch
        # may create the material before texture, regardless of input order.
        # No comparison with provenance, other surfaces, or descriptive prose.
        surfaces = _obj(_obj(_usable(_obj(fields.get("material")))).get("controls")).get("surfaces", [])
        surfaces = surfaces if type(surfaces) is list else []
        for template, expected in req["surface_materials"].items():
            surface_id = _subst(template, env, at)
            matches = [row for row in surfaces if _obj(row).get("id") == surface_id]
            path = "fields.material.value.controls.surfaces"
            if len(matches) != 1:
                raise AssetError("asset_invalid_output", "纹理需要同镜唯一明确的材质表面 ID。", path,
                                 surface_id=surface_id, expected_material=expected, actual_material=None)
            actual = matches[0].get("material")
            if not _same(actual, expected):
                raise AssetError("asset_requirement", "所绑定表面的明确材质与素材要求不同或未确认；请选择匹配材质的纹理，不改写已有材质。", path,
                                 surface_id=surface_id, expected_material=expected, actual_material=actual)
    for template, wanted in req.get("fields", {}).items():
        path = _concrete(template, env, fields, at)
        if path.startswith("production."):
            found: Any = scene
            for key in path.split("."):
                found = _obj(found).get(key, _MISSING)
            hand = re.fullmatch(r"production\.blocking\.actors\.([a-z0-9_-]+)\.hands(?:\.(left|right))?", path)
            if hand:
                from .body_contacts import contact_hand_targets
                actor = _obj(_obj(_obj(scene.get("production")).get("blocking")).get("actors")).get(hand[1], {})
                actor = _obj(actor)
                resolved_hands = contact_hand_targets(actor)
                if "hands" in actor or resolved_hands or actor.get("contacts") == []:
                    found = resolved_hands.get(hand[2], _MISSING) if hand[2] else resolved_hands
        else:
            entry = _obj(fields.get(path))
            found = entry.get("value", _MISSING) if entry.get("status") in _ACTIVE else _MISSING
        expected = _subst(wanted, env, at)
        if found is _MISSING or not _same(found, expected):
            hint = "请核对该字段的明确值；资产不会替你改写已有事实。"
            if path.startswith("production.blocking.actors.") and (".hands." in path or path.endswith(".hands")):
                hint = ("可在 contacts 声明该手的 part/target/mode，或使用原有 hands 目标；"
                        "二者任选一种，不必重复填写，已有声明不一致时先修正。")
            raise AssetError("asset_requirement", "已有说明与资产要求的明确字段不一致。", path,
                             expected=expected, actual=None if found is _MISSING else found,
                             missing=found is _MISSING, hint=hint)


def _overlap_scope(left: set | None, right: set | None) -> bool:
    return left is None or right is None or bool(left & right)


def _scope(paths) -> set | None:
    out = set()
    for path in paths:
        if path.startswith("character."):
            out.add("main")
        elif (found := _SUBJECT.fullmatch(path)):
            out.add(found[1])
        else:
            return None
    return out


def _is_conflict(left: dict, right: dict) -> bool:
    for one, other in ((left, right), (right, left)):
        rule = one.get("conflicts", {})
        if other["id"] in rule.get("ids", ()) or set(other["tags"]).intersection(rule.get("tags", ())):
            return True
    return False


def _checked_scene(scene: Any, code: str, *, defer_linked_context: bool = False) -> None:
    checked = validate_scene(scene, strict=False)
    from .linked_method_contract import LINKED_REVIEW_CODES
    remaining = [i for i in checked["issues"] if i["severity"] == "error"
                 and not (defer_linked_context and i["code"] in LINKED_REVIEW_CODES)]
    if not checked["ok"] and remaining:
        raise AssetError(code, "场景包含明确矛盾或无效规格，未应用任何资产。",
                         "scene", issues=checked["issues"])


def _preserve_structured_look(scene: dict, path: str, value: Any) -> None:
    look = _obj(_obj(scene.get("production")).get("look"))
    if path in {"time_of_day", "weather"}:
        axis = "time" if path == "time_of_day" else "weather"
        existing = _obj(look.get("environment")).get(axis)
        if existing is not None and not _same(existing, value):
            raise AssetError("asset_conflict", "已有结构化时段或天气，请在该制作字段直接调整。", path,
                             owner=f"production.look.environment.{axis}")
    if not path.endswith(".garment_palette"):
        return
    match = _SUBJECT.fullmatch(path)
    actor = match[1] if match else "main"
    garments = _obj(_obj(look.get("subjects")).get(actor)).get("garments", [])
    swatches = _obj(value).get("colors")
    if not isinstance(swatches, list):
        return  # The field validator reports malformed palettes without losing the exact field.
    selectors = {item["region"].strip() for item in swatches
                 if isinstance(item, dict) and isinstance(item.get("region"), str)}
    for garment in garments:
        colors = _obj(garment.get("colors"))
        if colors and (garment.get("region") in selectors or colors.keys() & selectors):
            raise AssetError("asset_conflict", "同一服装部位已有结构化色板绑定；请沿用或在原字段更新。", path,
                             owner=f"production.look.subjects.{actor}.garments")


def _preserving_text_selection(entry: dict, path: str, old: dict, chosen: str, fields: dict) -> tuple[str, str]:
    """Only explicitly opted-in portrait leaf assets use preservation semantics."""
    from .author_facts import scoped_matches
    policy = entry["write_policy"]
    previous = _usable(old)
    existing_source = old.get("source")
    sources = (existing_source.split(" + ") if previous is not None and
               isinstance(existing_source, str) and existing_source else [])
    selected_source = f"asset:{entry['id']}"
    source = " + ".join(dict.fromkeys([*sources, selected_source]))

    if policy in {"fill_or_match", "fill_loose_long_hair"} and previous is not None and previous != chosen:
        raise AssetError("asset_conflict", "该局部素材不能覆盖已有明确选值；请先在原字段确认组合或修改。", path)
    if policy in {"append_hair_texture", "fill_loose_long_hair"}:
        prefix = path.rsplit(".", 1)[0] + "."
        # An explicit shaved/no-hair descriptor is not a carrier for new
        # strand texture. The selected loose-long style also cannot silently
        # contradict an existing short/tied summary. Respect local polarity.
        invalid = ("光头|秃头|剃光(?:头发)?|没有头发|无头发" if policy == "append_hair_texture"
                   else "光头|秃头|剃光(?:头发)?|没有头发|无头发|寸头|短发|马尾|发髻|盘发|辫子")
        for axis in ("hair", "hair_style", "hair_topology"):
            literal = _usable(_obj(fields.get(prefix + axis)))
            if isinstance(literal, str) and any(
                    span.state == "affirmed" for span in scoped_matches(literal, re.compile(invalid), physical_owner=True)):
                raise AssetError("asset_conflict", "既有发型与所选发丝或散发素材可能冲突；请明确发型后再选。", path,
                                 related_path=prefix + axis)
    if policy == "append_hair_texture" and previous is not None:
        if not isinstance(previous, str) or not previous.strip() or (
                isinstance(existing_source, str) and existing_source.startswith("default:")):
            raise AssetError("asset_conflict", "先明确或确认现有发型；不将默认或结构化发型改写为发丝纹理。", path)
        # The previous literal (and its punctuation) survives byte-for-byte.
        # Match the complete selected component, including when another
        # author-approved detail was subsequently appended after it.
        if chosen in re.split(r"[；;]", previous):
            return previous, source
        return previous + "；" + chosen, source
    return chosen, source


def _safe_value(path: str, old: Any, value: Any, subjects: set[str], fields: dict) -> Any:
    if path.endswith(".gaze"):
        target = explicit_gaze_target(fields, path)
        if target is not None:
            if type(value) is not dict or "target" not in value or (
                gaze_target_key(target, subjects) != gaze_target_key(value["target"], subjects)
            ):
                raise AssetError("asset_conflict", "资产不能用未经验证的描述替换已有的明确视线。", path)
            return {**_obj(old), **value, "target": target}
    if path == "grading" and isinstance(value, dict) and set(value) == {"grain"}:
        from .camera_look import marker, merge_independent_grain
        from .core.domain_errors import OperationError
        if marker(old) is not None:
            try:
                return merge_independent_grain(old, value["grain"])
            except OperationError as exc:
                raise AssetError("asset_conflict", str(exc), "grading.grain") from exc
    from .typed_field_policy import lost_typed_keys
    if lost := lost_typed_keys(path, old, value):
        raise AssetError("asset_conflict", "素材不能隐式移除或改写已有结构化控制；请在原字段明确调整。",
                         path, protected_keys=lost)
    if (path in ("framing", "interaction") or path.endswith(".interaction")) and type(old) is dict:
        aliases = ("description", "shot", "shot_size", "scale", "kind", "setting") if path == "framing" else (
            "description", "action", "relation", "scene")
        if type(value) is str:
            value = {"description": value}
        if type(value) is dict:
            explicit_prose = any(k in value for k in aliases)
            out = {**{k: v for k, v in old.items() if not explicit_prose or k not in aliases}, **value}
            if path == "framing":
                for name in ("visible", "excluded"):
                    before, after = old.get(name), value.get(name)
                    if type(before) is list and type(after) is list and all(type(x) is str for x in before+after):
                        out[name] = list(dict.fromkeys(before+after))
            else:
                before, after = old.get("participants"), value.get("participants")
                if type(before) is list and type(after) is list and (
                    any(type(x) is not str for x in after) or set(before) != set(after)
                ):
                    raise AssetError("asset_conflict", "该资产不能改写原有明确交互主体。", path)
                before, after = old.get("gaze_targets"), value.get("gaze_targets")
                if type(before) is dict and type(after) is dict:
                    if any(gaze_target_key(before[k], subjects) != gaze_target_key(after[k], subjects)
                           for k in before.keys() & after.keys()):
                        raise AssetError("asset_conflict", "该资产不能改写原有明确的交互视线。", path)
                    out["gaze_targets"] = {**before, **after}
            return out
    return value

_PHYS_SOURCE = "physiology-assets:"


def _phys_source_map(entry: dict) -> dict[str, str]:
    channels = _obj(_obj(_usable(entry)).get("channels"))
    source = entry.get("source")
    if not isinstance(source, str) or not channels:
        return {}
    if source.startswith(_PHYS_SOURCE):
        try:
            origins = _obj(json.loads(source[len(_PHYS_SOURCE):]))
        except (ValueError, RecursionError):
            return {}
        return {key: origins[key] for key in channels if _ident(origins.get(key))}
    if source.startswith("asset:") and _ident(origin := source.removeprefix("asset:")):
        return dict.fromkeys(channels, origin)
    return {}


def _merge_phys_assets(path: str, chosen: Any, current: Any, written: set[str]) -> tuple[dict, set[str]]:
    from .physiology import physiology_value_problem

    if not isinstance(chosen, dict) or physiology_value_problem(chosen):
        raise AssetError("asset_invalid_catalog", "生理预设应声明明确的结构化通道。", path)
    if current is not None and not isinstance(current, dict):
        raise AssetError("asset_conflict", "已有手写生理描述；请先按通道拆分，再叠加素材。", path)
    incoming = chosen["channels"]
    if repeated := written.intersection(incoming):
        raise AssetError("asset_conflict", "同批选择不能重复写同一生理通道。", path,
                         channels=sorted(repeated))
    previous = current["channels"] if current is not None else {}
    return {"channels": {**previous, **incoming}}, set(incoming)



def apply_assets(scene: Any, selections: Any, catalog: dict | None = None, *,
                 forbidden_paths: Collection[str] = (), _goal_decision: str | None = None) -> dict:
    """Apply one explicit batch or preset to a copy; errors never commit partial writes."""
    return _apply_asset_steps(scene, selections, catalog, forbidden_paths=forbidden_paths, _goal_decision=_goal_decision)


def _apply_asset_steps(scene: Any, selections: Any, catalog: dict | None = None, *,
                       forbidden_paths: Collection[str] = (), _goal_decision: str | None = None,
                       defer_linked_context: bool = False) -> dict:
    """Internal beat prefix; only linked-context validation may be deferred."""
    catalog = load_asset_catalog() if catalog is None else catalog
    indexed = _by_id(catalog)
    _checked_scene(scene, "asset_invalid_input", defer_linked_context=defer_linked_context)
    if type(selections) is not list or not 1 <= len(selections) <= _MAX_SELECTIONS:
        raise AssetError("asset_invalid_selection", "请提供 1–64 项明确的资产选择。", "selections")
    subjects = _subjects(scene)
    prepared, gates = [], []
    queue = []
    for i, selection in enumerate(selections):
        at = f"selections[{i}]"
        _selection_shape(selection, at, definition=False)
        entry = indexed.get(selection["id"])
        if entry is None:
            raise AssetError("asset_not_found", "目录里没有该资产或预设。", at, id=selection["id"])
        if entry["kind"] == "preset":
            env = _context(entry, selection, scene, subjects, at)
            _requires(entry, env, scene, subjects, at)
            gates.append((entry, env, at))
            queue.extend((f"{at}.selections[{n}]", row) for n, row in enumerate(
                _expand(entry, selection.get("subject"), selection.get("bindings", {}), at)))
        else:
            queue.append((at, selection))
        if len(queue) > _MAX_SELECTIONS:
            raise AssetError("asset_invalid_selection", "展开后最多允许 64 个原子资产。", at)
    from .palette_relations import relation_only, merge_palette_relations
    from .core.domain_errors import OperationError
    # Colour palettes precede relation controls regardless of selection order.
    # Two base palettes remain mutually exclusive; different sparse relation
    # controls are additive in the same atomic transaction.
    queue.sort(key=lambda pair:(relation_only(indexed[pair[1]["id"]]), pair[1]["id"] if relation_only(indexed[pair[1]["id"]]) else ""))
    fields = scene["fields"]
    all_writes = {}
    physiology_writes: dict[str, dict[str, str]] = {}
    preserving_sources: dict[str, str] = {}
    for at, selected in queue:
        _selection_shape(selected, at, definition=False)
        entry = indexed[selected["id"]]
        env = _context(entry, selected, scene, subjects, at)
        _requires(entry, env, scene, subjects, at)
        gates.append((entry, env, at))
        edits = {}
        for field, raw in ((entry["target"], entry["value"]), *entry.get("patches", {}).items()):
            path = _concrete(field, env, fields, at)
            overlap = next((p for p in sorted(forbidden_paths)
                            if p == path or p.startswith(path + ".") or path.startswith(p + ".")), None)
            if overlap is not None:
                raise AssetError("asset_conflict", "资产的写入与同一操作中其他字段编辑相交。", path,
                                 related_path=overlap, requested=entry["id"])
            palette_relation=path=="palette" and relation_only(entry)
            if path in all_writes and not path.endswith(".physiology") and not palette_relation:
                raise AssetError("asset_conflict", "同批选择不能重复写同一个字段。", path,
                                 existing=all_writes[path][0], requested=entry["id"])
            old = _obj(fields.get(path))
            owner = appearance_lock_owner(scene, path)
            if owner or old.get("locked") is True:
                raise AssetError("asset_locked_field", "该字段受锁定保护。", path, owner=owner or path)
            if old.get("status") == "not_applicable":
                raise AssetError("asset_not_applicable", "该字段已明确不适用。", path)
            chosen = _subst(raw, env, at)
            _preserve_structured_look(scene, path, chosen)
            if path.endswith((".brow_expression",".cheek_expression",".jaw_expression")) and isinstance(chosen,dict) and "state" in chosen:
                from .local_facial_controls import local_control_visible
                match=_SUBJECT.fullmatch(path);actor=match[1] if match else "main"
                if not local_control_visible(scene,actor,path.rsplit(".",1)[1]):
                    raise AssetError("asset_requirements","该局部动态需要相应面部部位可见；请调整取景或另选素材。",path)
            if path.endswith(".eyelids") and isinstance(chosen,dict) and "asymmetry" in chosen:
                from .frame_visibility import motion_part_visible
                match = _SUBJECT.fullmatch(path)
                actor = match[1] if match else "main"
                if not all(motion_part_visible(scene,actor,part) for part in ("left_eye","right_eye")):
                    raise AssetError("asset_requirements","眼睑不对称比较需要双眼可见；请改选单眼适用的眼睑状态。",path)
            if path.endswith(".physiology"):
                from .physiology import physiology_channel_visible, physiology_value_problem
                match = _SUBJECT.fullmatch(path)
                actor = match[1] if match else "main"
                if isinstance(chosen,dict) and not physiology_value_problem(chosen):
                    hidden=[channel for channel,row in chosen["channels"].items()
                            if not physiology_channel_visible(scene,actor,channel,row)]
                    if hidden:
                        raise AssetError("asset_requirements", "该生理线索需要相应部位可见；请调整景别或另选素材。",path,channels=hidden)
                sources = physiology_writes.setdefault(path, {})
                prior = all_writes[path][1] if path in all_writes else _usable(old)
                value, added = _merge_phys_assets(path, chosen, prior, set(sources))
                sources.update(dict.fromkeys(added, entry["id"]))
            elif palette_relation:
                prior=all_writes[path][1] if path in all_writes else _usable(old)
                try:value=merge_palette_relations(prior,chosen)
                except OperationError as exc:
                    details=exc.data["error"];raise AssetError(details["code"],str(exc),path) from exc
                if path not in all_writes and value==prior:continue
                prefix=preserving_sources.get(path)
                if prefix is None:
                    prefix=f"asset:{all_writes[path][0]}" if path in all_writes else old.get("source")
                sources=prefix.split(" + ") if isinstance(prefix,str) and prefix else []
                preserving_sources[path]=" + ".join(dict.fromkeys([*sources,f"asset:{entry['id']}"]))
            elif "write_policy" in entry:
                value, preserving_sources[path] = _preserving_text_selection(entry, path, old, chosen, fields)
            else:
                value = _safe_value(path, _usable(old), chosen, subjects, fields)
            edits[path] = value
            all_writes[path] = (entry["id"], value)
        prepared.append((at, entry, _scope(edits)))
    active = {}
    for path, raw in fields.items():
        source = raw.get("source") if type(raw) is dict else None
        if path.endswith(".physiology"):
            overwritten = physiology_writes.get(path, {})
            for channel, identity in _phys_source_map(raw).items():
                if channel not in overwritten and identity in indexed and indexed[identity]["kind"] == "asset":
                    active.setdefault(identity, []).append(path)
        elif (path not in all_writes or path in preserving_sources) and type(source) is str and _usable(raw) is not None:
            tokens = source.split(" + ")
            # Preserve old conflict checks for ordinary assets. Only new
            # opt-in preserving text selections use composite source tokens.
            if path not in preserving_sources and not any(
                    token.startswith("asset:") and indexed.get(token.removeprefix("asset:"), {}).get("write_policy")
                    for token in tokens):
                tokens = [source]
            for token in tokens:
                if not token.startswith("asset:"):
                    continue
                identity = token.removeprefix("asset:")
                if identity in indexed and indexed[identity]["kind"] == "asset":
                    active.setdefault(identity, []).append(path)
    related = [(f"fields.{path}", indexed[identity], _scope(paths))
               for identity, paths in active.items() for path in paths[:1]]
    for at, entry, scope in prepared:
        for earlier, other, other_scope in related:
            if _overlap_scope(scope, other_scope) and _is_conflict(entry, other):
                raise AssetError("asset_conflict", "这两项资产的明确冲突条件相交。", at,
                                 asset=entry["id"], other_asset=other["id"], related_path=earlier)
        related.append((at, entry, scope))
    result = deepcopy(scene)
    for path, (identity, value) in all_writes.items():
        source = preserving_sources.get(path, f"asset:{identity}")
        if path in physiology_writes:
            origins = {**_phys_source_map(_obj(fields.get(path))), **physiology_writes[path]}
            source = _PHYS_SOURCE + json.dumps(origins, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        result["fields"][path] = {"value": deepcopy(value), "source": source,
                                  "status": "variable" if _obj(fields.get(path)).get("status") == "variable" else "specified"}
    from .person_defaults import discard_default_hair
    discard_default_hair(result["fields"], result)
    from .default_lifecycle import reconcile_default_lifecycle, require_atlas_reframe
    from .workflow import WorkflowError
    try:
        require_atlas_reframe(scene, result)
    except WorkflowError as exc:
        raise AssetError(exc.code, str(exc), exc.path or "aspect_ratio", **(exc.details or {})) from exc
    reconcile_default_lifecycle(scene, result, explicit_paths=all_writes)
    for entry, env, at in gates:
        _requires(entry, env, result, subjects, at, final_visibility=True)
    _checked_scene(result, "asset_invalid_output")
    from .goal_semantics import goal_literal_issues
    before_pose = {i["code"] for i in goal_literal_issues(scene) if i["code"] in ("PORTRAIT_POSE", "PORTRAIT_CROP")}
    new_pose = [i for i in goal_literal_issues(result) if i["code"] in ("PORTRAIT_POSE", "PORTRAIT_CROP") and i["code"] not in before_pose]
    if new_pose:
        raise AssetError("asset_pose_reframe_required", "所选姿态与现有构图框不相容；先依据新姿态重新规划取景，再应用。", "layout", issues=new_pose)
    from .scene_context import GOAL_LITERAL_REVIEW_MESSAGE, goal_literal_review, scene_replacement_review
    if review := goal_literal_review(scene, result):
        raise AssetError("goal_context_review_required", GOAL_LITERAL_REVIEW_MESSAGE, "goal", **review)
    if review := scene_replacement_review(scene,result,goal_decision=_goal_decision,catalog=True):
        raise AssetError("goal_context_review_required",
                         "场景更换需要明确目标决策；请用 ds revise 同时修订 goal 与场景，或用 relocate。",
                         "goal", **review)
    return result


def apply_asset(scene: Any, asset_id: str, *, subject: str | None = None,
                bindings: dict | None = None, catalog: dict | None = None) -> dict:
    selection = {"id": asset_id, **({"subject": subject} if subject is not None else {}),
                 **({"bindings": bindings} if bindings is not None else {})}
    return apply_assets(scene, [selection], catalog)


def asset_coverage(catalog: dict) -> dict:
    """Inventory selectable options without mistaking a value for a render guarantee."""
    from collections import Counter
    from .methods import load_methods

    assets = Counter(_axis(row["target"]) for row in catalog["assets"])
    bound = Counter(_axis(row["target"]) for row in catalog["assets"]
                    if any(name != "subject" and name not in row.get("binding_defaults", {}) for name in row.get("bindings", {}))
                    or bool(row.get("requirements")))
    method_records = load_methods()
    methods = Counter(_axis(row["target"]) for row in method_records.values())
    structured = {
        "aspect_ratio", "framing", "composition", "depth", "layout", "focus", "light",
        "interaction", "subject.interaction", "gaze", "eyelids", "mouth_expression", "action", "physiology",
        "continuity", "camera.lens_mm", "camera.aperture", "camera.sensor", "camera.focus_distance_m",
        "camera.orientation", "camera.circle_of_confusion_mm",
    }
    rows = [{
        "dimension": dimension, "label": label,
        "assets": len(catalog["presets"]) if dimension == "preset" else assets[dimension],
        "conditional_assets": bound[dimension], "primary_methods": methods[dimension],
        "structured": dimension in structured,
        **({"manual_specification": True} if not assets[dimension] and not methods[dimension]
           and dimension != "preset" and dimension not in structured else {}),
    } for dimension, label in _DIMENSIONS.items()]
    report = {"scope":"specification_only", "dimensions": rows, "catalog_assets":len(catalog["assets"]),
            "catalog_presets":len(catalog["presets"]),
            "manual_production_domains":["cast", "reference_bindings", "blocking", "look", "capture", "delivery", "timeline"]}

    from .coverage_inventory import enrich_asset_coverage
    return enrich_asset_coverage(report, catalog, method_records)
