"""Compare a planned target with caller-supplied native-size evidence offline."""

from __future__ import annotations

from typing import Any

from .delivery_contract import DeliveryError, expected_manifest

__all__ = ["backend_profile_schema", "preflight_render"]

_MAX_DIMENSION = 32768
_MAX_ROWS = 256
_EVIDENCE = ("declared", "observed")


def backend_profile_schema() -> dict[str, Any]:
    """A declared list is closed; observations never imply a closed capability set."""
    return {
        "required_keys": ["name", "evidence", "sizes"],
        "evidence": {
            "declared": "caller-provided complete native sizes for this backend and configuration",
            "observed": "caller-provided previously seen sizes, possibly incomplete",
        },
        "sizes": {"keys": ["width_px", "height_px"], "min_px": 1, "max_px": _MAX_DIMENSION,
                  "maximum_items": _MAX_ROWS},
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


def _backend(value: Any) -> tuple[dict | None, set[tuple[int, int]], list[dict[str, str]]]:
    if type(value) is not dict:
        return None, set(), [_issue("BACKEND_INVALID_PROFILE", "backend", "后端档案须为 JSON 对象。")]
    issues = []
    for key in sorted(set(value) - {"name", "evidence", "sizes"}, key=repr):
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
    backend = {"name": name.strip(), "evidence": evidence} if not issues else None
    return backend, sizes, issues


def _size_dict(size: tuple[int, int] | None) -> dict[str, int] | None:
    return {"width_px": size[0], "height_px": size[1]} if size is not None else None


def _nearest(expected: tuple[int, int], sizes: set[tuple[int, int]]) -> tuple[int, int] | None:
    w, h = expected
    target = max(expected)
    same_ratio = (size for size in sizes if size[0] * h == size[1] * w)
    return min(same_ratio, key=lambda size: (abs(max(size) - target), -max(size)), default=None)


def preflight_render(scene: Any, backend: Any) -> dict[str, Any]:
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
