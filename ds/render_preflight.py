"""Offline renderer preflight for native size and opt-in structured layout."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .delivery_contract import DeliveryError, expected_manifest

__all__ = ["backend_profile_schema", "preflight_render"]

_MAX_DIMENSION = 32768
_MAX_ROWS = 256
_EVIDENCE = ("declared", "observed")
LAYOUT_FEATURES = ("regions", "geometry")
LAYOUT_POLICIES = ("required", "preferred")
_LAYOUT_MODES = ("conditioned", "prompt_only", "unsupported")
_ACTIVE = ("specified", "inherited", "variable")


def backend_profile_schema() -> dict[str, Any]:
    """A declared list is closed; observations never imply a closed capability set."""
    return {
        "required_keys": ["name", "evidence", "sizes"],
        "optional_keys": ["layout_controls"],
        "evidence": {
            "declared": "caller-provided complete native sizes for this backend and configuration",
            "observed": "caller-provided previously seen sizes, possibly incomplete",
        },
        "sizes": {"keys": ["width_px", "height_px"], "min_px": 1, "max_px": _MAX_DIMENSION,
                  "maximum_items": _MAX_ROWS},
        "layout_controls": {
            "keys": ["evidence", "features"],
            "features": {
                "regions": "adapter can receive normalized xywh anchor boxes",
                "geometry": "adapter can receive normalized xy outline/guide paths",
            },
            "modes": list(_LAYOUT_MODES),
            "evidence": {
                "declared": "caller states capability for this named backend configuration",
                "observed": "caller previously observed the named configuration accepting this input mode",
            },
            "missing_feature": "unknown",
            "scope": "input capability only; does not inspect pixels",
        },
        "layout_policy": dict.fromkeys(LAYOUT_FEATURES, list(LAYOUT_POLICIES)),
        "scope": "offline_metadata",
    }


def _issue(code: str, path: str, message: str, *, severity: str = "error") -> dict[str, str]:
    return {"severity": severity, "code": code, "path": path, "message": message}


def _name(value: Any) -> bool:
    if type(value) is not str or not value.strip() or len(value) > 160:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _pixel(value: Any) -> bool:
    return type(value) is int and 1 <= value <= _MAX_DIMENSION


def _layout_profile_issues(value: Any) -> list[dict[str, str]]:
    path = "backend.layout_controls"
    if type(value) is not dict or set(value) != {"evidence", "features"}:
        return [_issue("BACKEND_INVALID_LAYOUT_CONTROL", path, "布局能力须包含 evidence 和 features。")]
    issues = []
    if type(value["evidence"]) is not str or value["evidence"] not in _EVIDENCE:
        issues.append(_issue("BACKEND_INVALID_LAYOUT_EVIDENCE", path + ".evidence",
                             "布局能力证据须为 declared 或 observed。"))
    features = value["features"]
    if type(features) is not dict:
        return issues + [_issue("BACKEND_INVALID_LAYOUT_FEATURES", path + ".features",
                                "布局能力 features 须为对象。")]
    for name in sorted(features, key=repr):
        mode = features[name]
        if name not in LAYOUT_FEATURES or type(mode) is not str or mode not in _LAYOUT_MODES:
            issues.append(_issue("BACKEND_INVALID_LAYOUT_FEATURE", f"{path}.features.{name}",
                                 "只接受 regions 或 geometry，能力值选 conditioned、prompt_only 或 unsupported。"))
    return issues


def _backend(value: Any) -> tuple[dict | None, set[tuple[int, int]], list[dict[str, str]]]:
    if type(value) is not dict:
        return None, set(), [_issue("BACKEND_INVALID_PROFILE", "backend", "后端档案须为 JSON 对象。")]
    issues = []
    for key in sorted(set(value) - {"name", "evidence", "sizes", "layout_controls"}, key=repr):
        issues.append(_issue("BACKEND_UNKNOWN_KEY", f"backend.{key}", "后端档案含有未定义的属性。"))
    name, evidence, raw_sizes = value.get("name"), value.get("evidence"), value.get("sizes")
    if not _name(name):
        issues.append(_issue("BACKEND_INVALID_NAME", "backend.name", "后端名称须为 1 至 160 字符的有效文本。"))
    if type(evidence) is not str or evidence not in _EVIDENCE:
        issues.append(_issue("BACKEND_INVALID_EVIDENCE", "backend.evidence", "证据类型只能是 declared 或 observed。"))
    sizes = set()
    if type(raw_sizes) is not list or len(raw_sizes) > _MAX_ROWS:
        issues.append(_issue("BACKEND_INVALID_SIZES", "backend.sizes", f"sizes 须为至多 {_MAX_ROWS} 项原生像素尺寸的数组。"))
    else:
        for index, row in enumerate(raw_sizes):
            if (type(row) is not dict or set(row) != {"width_px", "height_px"}
                    or not _pixel(row["width_px"]) or not _pixel(row["height_px"])):
                issues.append(_issue(
                    "BACKEND_INVALID_SIZE", f"backend.sizes[{index}]",
                    f"原生尺寸只允许 width_px 和 height_px，均须为 1 至 {_MAX_DIMENSION} 的整数。",
                ))
            else:
                sizes.add((row["width_px"], row["height_px"]))
    if "layout_controls" in value:
        issues.extend(_layout_profile_issues(value["layout_controls"]))
    backend = {"name": name.strip(), "evidence": evidence} if not issues else None
    return backend, sizes, issues


def _size_dict(size: tuple[int, int] | None) -> dict[str, int] | None:
    return {"width_px": size[0], "height_px": size[1]} if size is not None else None


def _nearest(expected: tuple[int, int], sizes: set[tuple[int, int]]) -> tuple[int, int] | None:
    w, h = expected
    target = max(expected)
    same_ratio = (size for size in sizes if size[0] * h == size[1] * w)
    return min(same_ratio, key=lambda size: (abs(max(size) - target), -max(size)), default=None)


def _preflight_size(scene: Any, backend: Any) -> dict[str, Any]:
    """Compare an exact planned size to declared capabilities or observations.

    No service is called and no images are read. A successful status confirms
    only what the supplied evidence contains, not what a future render will do.
    """
    profile, sizes, issues = _backend(backend)
    report: dict[str, Any] = {
        "ok": False, "status": None, "scope": "offline_metadata", "automatic_resize": False,
        "backend": profile, "expected_size": None, "nearest_same_ratio": None, "issues": issues,
    }

    def finish(status: str, message: str, action: str, *, ok: bool = False) -> dict[str, Any]:
        return {**report, "ok": ok, "status": status, "message": message, "action": action}

    try:
        spec = expected_manifest(scene)["delivery"]
    except DeliveryError as error:
        details = error.details or {}
        issues.extend(details.get("issues") or [_issue(error.code, error.path, str(error))])
        return finish("invalid_delivery", "计划交付规格无效；未更改任何输出设置。", "fix_delivery")
    expected = (spec["width_px"], spec["height_px"]) if spec and "width_px" in spec else None
    report["expected_size"] = _size_dict(expected)
    if profile is None:
        return finish("invalid_backend", "后端证据档案无效；未进行能力判断。", "fix_backend_profile")
    if expected is None:
        issues.append(_issue(
            "BACKEND_EXPECTED_SIZE_REQUIRED", "production.delivery",
            "先指定像素宽高，或指定有效画幅与分辨率预设；不会从后端档案反推需要的尺寸。",
        ))
        return finish("missing_expected_size", "尚未声明待核对的输出尺寸。", "set_expected_size")

    report["nearest_same_ratio"] = _size_dict(_nearest(expected, sizes))
    evidence = profile["evidence"]
    if expected in sizes:
        if evidence == "declared":
            return finish(
                "declared_exact", "提供的能力清单声明支持此精确尺寸；不保证实际出图尺寸。",
                "verify_output_metadata", ok=True,
            )
        return finish(
            "observed_exact", "提供的记录中曾出现此精确尺寸；不保证后续出图尺寸。",
            "verify_output_metadata", ok=True,
        )
    if evidence == "declared":
        issues.append(_issue(
            "BACKEND_SIZE_NOT_DECLARED", "backend.sizes",
            "此完整声明的原生尺寸清单未包含目标像素宽高。",
        ))
        return finish(
            "declared_unavailable", "按提供的完整原生尺寸清单，当前后端不具备该精确尺寸；保留原目标，不自动缩放或降档。",
            "choose_backend_or_confirm_different_size",
        )
    issues.append(_issue(
        "BACKEND_SIZE_UNVERIFIED", "backend.sizes",
        "这些观察记录中未出现目标尺寸，不能据此认定不支持或判断上限。",
        severity="warning",
    ))
    return finish(
        "unverified", "现有观察不能确认目标尺寸，也不能证明不支持；保留原目标，不自动缩放或降档。",
        "confirm_exact_size_with_backend",
    )


def _layout_inputs(scene: Any, policy: dict, *, _frame: tuple[Any, Any] | None = None) -> tuple[dict, list[dict]]:
    """Gather only requested authored controls; no data is sent to a renderer."""
    fields = scene.get("fields", {}) if type(scene) is dict else {}
    entry = fields.get("layout", {}) if type(fields) is dict else {}
    if type(entry) is not dict or entry.get("status") not in _ACTIVE:
        return {}, []

    from .validation.scene_validation import _assess
    from .global_layout_controls import (
        _bindings, _protected, _structure, global_layout_report, layout_for_global_prompt,
    )
    from .spatial import spatial_anchor_ids

    # Check the exact normalized source again, not the already projected view.
    # Optional report capabilities and dimension ledgers cannot affect admission.
    checked, _ = _assess(scene, False)
    if not checked["ok"]:
        return {}, [row for row in checked["issues"] if row["severity"] == "error"]

    from .global_layout_controls import frame_fit_issues
    if fit := frame_fit_issues(scene):
        return {}, fit
    from .frame_visibility import project_frame

    if "regions" in policy:
        # First retain legacy explicit include/exclude conflict detection on
        # the source. A frame-local subject_visibility scope may project an
        # otherwise retained reference anchor, but explicit legacy excluded
        # lists must not bypass the established handoff conflict check.
        fields, base, by_id, blocking, _, controls = _structure(scene)
        protected, excluded = _protected(fields, base, by_id, controls, objects=blocking.get("objects"))
        fixed = spatial_anchor_ids(base) | protected | {
            name for name, anchor in by_id.items() if anchor.get("keep", True) is True}
        if conflicts := sorted(fixed & excluded):
            labels = "、".join(by_id[name]["label"] for name in conflicts)
            return {}, [{
                **_issue("LAYOUT_CONTROL_VISIBILITY_CONFLICT", "fields.framing.value.excluded",
                         f"「{labels}」同时被要求入画保留和出画。"),
                "anchor_ids": conflicts,
            }]
    scene = _frame[0] if _frame is not None else project_frame(scene)[0]
    authored = {}
    if "geometry" in policy:
        authored["geometry"] = global_layout_report(scene).get("geometry_guides", [])
    if "regions" in policy:
        fields, base, by_id, blocking, _, controls = _structure(scene)
        bindings = _bindings(by_id, controls)
        protected, excluded = _protected(fields, base, by_id, controls, objects=blocking.get("objects"))
        linked = spatial_anchor_ids(base) | protected
        authored["regions"] = [
            {**deepcopy(row), "keep": row.get("keep", True) or row["id"] in linked,
             **({"entity": bindings[row["id"]]} if row["id"] in bindings else {})}
            for row in layout_for_global_prompt(scene).get("anchors", []) if row["id"] not in excluded
        ]
    return authored, []


def preflight_render(scene: Any, backend: Any, *, layout_policy: Any = None,
                     _frame: tuple[Any, Any] | None = None) -> dict[str, Any]:
    """Check supplied evidence offline, optionally requiring structured inputs.

    A conditioned capability describes what the named adapter can receive.
    This function never invokes a backend and never verifies a rendered frame.
    """
    report = _preflight_size(scene, backend)
    if layout_policy is None or (type(layout_policy) is dict and not layout_policy):
        return report
    if type(layout_policy) is not dict or any(
            feature not in LAYOUT_FEATURES or type(setting) is not str or setting not in LAYOUT_POLICIES
            for feature, setting in layout_policy.items()):
        return {**report, "ok": False, "status": "invalid_layout_policy",
                "issues": [*report["issues"], _issue(
                    "BACKEND_INVALID_LAYOUT_POLICY", "layout_policy",
                    "布局策略由 regions 或 geometry 指定，取 required 或 preferred。")],
                "message": "布局策略无效。", "action": "fix_layout_policy"}
    # A malformed profile or delivery has its original diagnostic and cannot be
    # turned into success merely by adding a layout policy.
    if report["backend"] is None or report["expected_size"] is None:
        return report

    capability = backend.get("layout_controls", {})
    features, evidence = capability.get("features", {}), capability.get("evidence")
    inputs, problems = _layout_inputs(scene, layout_policy, _frame=_frame)
    if problems:
        report["issues"].append({
            **_issue("BACKEND_LAYOUT_INVALID_SCENE", "fields.layout", "场景有无效规格，不能导出结构化布局。"),
            "details": {"issues": problems},
        })

    items, available = {}, {}
    layout_ok = not problems
    for name in LAYOUT_FEATURES:
        if name not in layout_policy:
            continue
        policy = layout_policy[name]
        mode = features.get(name, "unknown")
        source = inputs.get(name) or []
        if problems:
            state = "invalid_scene"
        elif not source:
            state = "missing_authored_control"
        elif mode != "conditioned":
            state = "not_conditioned"
        else:
            state = "available"
            available[name] = source
        items[name] = {"policy": policy, "capability": mode, "evidence": evidence if name in features else None,
                       "authored": bool(source), "admission": state}
        if state not in ("available", "invalid_scene"):
            severity = "error" if policy == "required" else "warning"
            layout_ok = layout_ok and severity != "error"
            report["issues"].append(_issue(
                "BACKEND_LAYOUT_NOT_ADMITTED", "layout_policy." + name,
                f"{name} 缺少可投送的结构化布局输入或已知的结构化输入能力。",
                severity=severity,
            ))

    handoff = None
    if report["ok"] and layout_ok and available:
        handoff = {"version": 1, "purpose": "authored_conditioning_input",
                   "coordinate_system": "normalized, top-left origin; regions=xywh, geometry=xy paths",
                   "frame_size": dict(report["expected_size"]), **available}
    report["layout_preflight"] = {"ok": layout_ok, "size_status": report["status"], "items": items,
                                  "handoff": handoff, "backend_called": False, "actual_image": "not_inspected"}
    if report["ok"] and not layout_ok:
        report.update(ok=False, status="layout_blocked",
                      message="尺寸已核对，但结构化布局没有通过。不以文字提示词代替必需的控制输入。",
                      action="fix_layout_or_choose_conditioned_backend")
    return report
