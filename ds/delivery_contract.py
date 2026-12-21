"""Planned image delivery and checks on supplied metadata, never image pixels."""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

__all__ = [
    "DeliveryError", "audit_delivery", "delivery_schema", "describe_delivery",
    "expected_manifest", "validate_delivery_manifest",
]

_PATH = "production.delivery"
_KEYS = {"count", "independent", "width_px", "height_px", "format", "alpha", "text", "quality"}
_FORMATS = ("png", "jpeg", "webp")
_QUALITIES = ("standard", "high", "maximum")
_TEXT_MODES = ("none", "exact", "unspecified")
_ACTIVE = ("specified", "inherited", "variable")
_ASPECT = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")
_MAX_COUNT = 32
_MAX_DIMENSION = 32768
_MAX_METADATA_ASSETS = 128
_MAX_TEXT = 2048
_UNVERIFIED = (
    "image_pixels", "image_text", "visual_quality", "pixel_independence",
    "transparency_contents", "reference_fidelity", "file_existence",
)


class DeliveryError(ValueError):
    """An invalid planned delivery manifest."""

    def __init__(self, code: str, message: str, path: str, *, details: dict | None = None):
        self.code = code
        self.path = path
        self.details = details
        super().__init__(message)


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def _text(value: Any, max_length: int) -> bool:
    if type(value) is not str or not value.strip() or len(value) > max_length:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _int(value: Any, maximum: int) -> bool:
    return type(value) is int and 1 <= value <= maximum


def _choice(value: Any, choices: tuple[str, ...]) -> bool:
    return type(value) is str and value in choices


def _schema_keys(value: dict, keys: set[str], path: str, code: str) -> list[dict[str, str]]:
    return [_issue(code, f"{path}.{key}", f"不支持的属性 {key!r}。")
            for key in sorted(set(value) - keys, key=repr)]


def delivery_schema() -> dict[str, Any]:
    """Advertise the opt-in contract without inferring format, size or quality."""
    return {
        "path": _PATH, "required_keys": ["count", "independent"],
        "count": {"type": "integer", "minimum": 1, "maximum": _MAX_COUNT},
        "independent": {"type": "boolean"},
        "width_px": {"type": "integer", "minimum": 1, "maximum": _MAX_DIMENSION, "paired_with": "height_px"},
        "height_px": {"type": "integer", "minimum": 1, "maximum": _MAX_DIMENSION, "paired_with": "width_px"},
        "format": list(_FORMATS), "alpha": {"type": "boolean", "jpeg_allows_alpha": False},
        "text": {"mode": list(_TEXT_MODES), "content_required_only_for": "exact", "max_chars": _MAX_TEXT},
        "quality": list(_QUALITIES),
        "aspect_rule": "declared dimensions must match active SceneSpec aspect_ratio exactly",
        "audit_scope": "provided_metadata_only",
    }


def _delivery(scene: Any) -> tuple[Any, list[dict[str, str]]]:
    if type(scene) is not dict:
        return None, [_issue("DELIVERY_INVALID_SCENE", "scene", "场景规格须为对象。")]
    if "production" not in scene:
        return None, []
    production = scene["production"]
    if type(production) is not dict:
        return None, [_issue("DELIVERY_INVALID_PRODUCTION", "production", "production 须为对象。")]
    if "delivery" not in production:
        return None, []
    if type(production["delivery"]) is not dict:
        return None, [_issue("DELIVERY_INVALID_OBJECT", _PATH, "交付规格须为对象。")]
    return production["delivery"], []


def validate_delivery_manifest(scene: Any) -> list[dict[str, str]]:
    """Check only explicitly declared delivery settings and geometric agreement."""
    spec, issues = _delivery(scene)
    if spec is None:
        return issues
    issues.extend(_schema_keys(spec, _KEYS, _PATH, "DELIVERY_UNKNOWN_KEY"))
    if not _int(spec.get("count"), _MAX_COUNT):
        issues.append(_issue("DELIVERY_COUNT", f"{_PATH}.count", f"成品数量须为 1 至 {_MAX_COUNT} 的整数。"))
    if type(spec.get("independent")) is not bool:
        issues.append(_issue("DELIVERY_INDEPENDENT", f"{_PATH}.independent", "独立画面要求须明确写 true 或 false。"))
    if "width_px" in spec or "height_px" in spec:
        dimensions = spec.get("width_px"), spec.get("height_px")
        if not all(_int(axis, _MAX_DIMENSION) for axis in dimensions):
            issues.append(_issue("DELIVERY_SIZE", _PATH, f"像素宽高须同时提供，均为 1 至 {_MAX_DIMENSION} 的整数。"))
        else:
            fields = scene.get("fields")
            ratio = fields.get("aspect_ratio") if type(fields) is dict else None
            if type(ratio) is dict and ratio.get("status") in _ACTIVE:
                content = ratio.get("value")
                match = _ASPECT.fullmatch(content) if type(content) is str else None
                if match and dimensions[0] * int(match[2]) != dimensions[1] * int(match[1]):
                    issues.append(_issue("DELIVERY_ASPECT_RATIO", _PATH, "像素宽高与已声明画幅不一致；请统一宽高和 aspect_ratio。"))
    if "format" in spec and not _choice(spec["format"], _FORMATS):
        issues.append(_issue("DELIVERY_FORMAT", f"{_PATH}.format", "成品格式仅支持 png、jpeg、webp。"))
    if "alpha" in spec and type(spec["alpha"]) is not bool:
        issues.append(_issue("DELIVERY_ALPHA", f"{_PATH}.alpha", "透明通道要求须写 true 或 false。"))
    elif spec.get("alpha") is True and spec.get("format") == "jpeg":
        issues.append(_issue("DELIVERY_ALPHA_FORMAT", f"{_PATH}.alpha", "JPEG 不支持透明通道；请选 PNG、WebP 或关闭透明要求。"))
    if "quality" in spec and not _choice(spec["quality"], _QUALITIES):
        issues.append(_issue("DELIVERY_QUALITY", f"{_PATH}.quality", "质量档位须为 standard、high 或 maximum；不替代像素尺寸。"))
    if "text" in spec:
        text = spec["text"]
        path = f"{_PATH}.text"
        if type(text) is not dict or not _choice(text.get("mode"), _TEXT_MODES):
            issues.append(_issue("DELIVERY_TEXT", path, "画面文字须明确为 none、exact 或 unspecified。"))
        else:
            issues.extend(_schema_keys(text, {"mode", "content"}, path, "DELIVERY_UNKNOWN_KEY"))
            if text["mode"] == "exact" and not _text(text.get("content"), _MAX_TEXT):
                issues.append(_issue("DELIVERY_TEXT", f"{path}.content", f"逐字文字须为 1 至 {_MAX_TEXT} 字符的原文。"))
            elif text["mode"] != "exact" and "content" in text:
                issues.append(_issue("DELIVERY_TEXT", f"{path}.content", "只有 exact 模式可以携带文字原文。"))
    return issues


def _checked(scene: Any) -> dict | None:
    issues = validate_delivery_manifest(scene)
    if issues:
        raise DeliveryError("invalid_delivery_contract", "交付规格含有互相冲突或无效的设置。",
                            _PATH, details={"issues": issues})
    return _delivery(scene)[0]


def describe_delivery(scene: Any) -> list[str]:
    """Return per-image prompt instructions, never request the series count here."""
    spec = _checked(scene)
    if spec is None:
        return []
    lines = []
    if spec["independent"]:
        lines.append("本条提示词对应一张独立画面，不拼图、不做多格排版")
    if "width_px" in spec:
        lines.append(f"画布为 {spec['width_px']}×{spec['height_px']} 像素")
    if "alpha" in spec:
        lines.append("透明背景，保留透明通道" if spec["alpha"] else "背景不透明")
    text = spec.get("text", {})
    if text.get("mode") == "none":
        lines.append("画面不出现文字")
    elif text.get("mode") == "exact":
        lines.append("画面文字按原文保留字序与换行，除此不加字：\n" + text["content"])
    return lines


def _manifest(spec: dict | None) -> dict[str, Any]:
    return {
        "manifest_version": 1, "status": "planned" if spec is not None else "unspecified",
        "scope": "plan_only", "delivery": deepcopy(spec),
        "slots": [f"image-{index:02d}" for index in range(1, spec["count"] + 1)] if spec else [],
    }


def expected_manifest(scene: Any) -> dict[str, Any]:
    """Return planned output requirements; no file or image existence is asserted."""
    return _manifest(_checked(scene))


def _asset_issues(
    asset: Any, path: str, spec: dict, seen: set[str]
) -> list[dict[str, str]]:
    if type(asset) is not dict:
        return [_issue("DELIVERY_INVALID_ASSET", path, "成品元数据须为对象。")]
    permitted = {"id", "width_px", "height_px", "format", "alpha", "frame_count", "independent"}
    issues = _schema_keys(asset, permitted, path, "DELIVERY_UNKNOWN_METADATA")
    identity = asset.get("id")
    if not _text(identity, 160) or identity.strip() != identity:
        issues.append(_issue("DELIVERY_INVALID_ASSET", f"{path}.id", "成品 ID 须为不含首尾空格的非空字符串。"))
    elif identity in seen:
        issues.append(_issue("DELIVERY_DUPLICATE_ASSET", f"{path}.id", "同一批提供的成品 ID 不能重复。"))
    else:
        seen.add(identity)

    def check(key: str, valid: bool, required: bool) -> bool:
        if key not in asset:
            if required:
                issues.append(_issue("DELIVERY_MISSING_METADATA", f"{path}.{key}", "没有提供这项必要元数据，无法核对要求。"))
            return False
        if not valid:
            issues.append(_issue("DELIVERY_INVALID_METADATA", f"{path}.{key}", "这项成品元数据的值或类型无效。"))
            return False
        return True

    valid_size = True
    for axis in ("width_px", "height_px"):
        valid_size &= check(axis, _int(asset.get(axis), _MAX_DIMENSION), axis in spec)
    if valid_size and "width_px" in spec and any(asset[axis] != spec[axis] for axis in ("width_px", "height_px")):
        issues.append(_issue("DELIVERY_SIZE_MISMATCH", path, f"像素尺寸须为 {spec['width_px']}×{spec['height_px']}。"))
    format_value = asset.get("format")
    if type(format_value) is str:
        format_value = format_value.lower()
        if format_value == "jpg":
            format_value = "jpeg"
    if check("format", _choice(format_value, _FORMATS), "format" in spec):
        if "format" in spec and format_value != spec["format"]:
            issues.append(_issue("DELIVERY_FORMAT_MISMATCH", f"{path}.format", f"成品格式须为 {spec['format']}。"))
    if check("alpha", type(asset.get("alpha")) is bool, "alpha" in spec):
        if "alpha" in spec and asset["alpha"] != spec["alpha"]:
            issues.append(_issue("DELIVERY_ALPHA_MISMATCH", f"{path}.alpha", "透明通道元数据与要求不符。"))
        elif asset["alpha"] and format_value == "jpeg":
            issues.append(_issue("DELIVERY_OBSERVED_ALPHA_FORMAT", f"{path}.alpha", "所报 JPEG 与透明通道元数据互相矛盾。"))
    frame_ok = check("frame_count", type(asset.get("frame_count")) is int and asset["frame_count"] > 0, spec["independent"])
    independent_ok = check("independent", type(asset.get("independent")) is bool, spec["independent"])
    if spec["independent"] and (
        (frame_ok and asset["frame_count"] != 1) or (independent_ok and asset["independent"] is not True)
    ):
        issues.append(_issue("DELIVERY_INDEPENDENCE_MISMATCH", path, "要求独立单帧，提供的帧数或独立画面声明不符。"))
    return issues


def audit_delivery(scene: Any, observed: Any) -> dict[str, Any]:
    """Compare user-supplied image metadata, never inspect files or infer images."""
    spec, _ = _delivery(scene)
    plan_issues = validate_delivery_manifest(scene)
    report = {
        "ok": False, "scope": "provided_metadata_only", "observed_count": None,
        "expected": _manifest(spec) if not plan_issues else None,
        "unverified": list(_UNVERIFIED), "issues": list(plan_issues),
    }
    issues = report["issues"]
    if plan_issues:
        return report
    if spec is None:
        issues.append(_issue("DELIVERY_PLAN_REQUIRED", _PATH, "请先声明要核对的交付规格。"))
        return report
    if type(observed) is not dict:
        issues.append(_issue("DELIVERY_INVALID_OBSERVED", "observed", "提供的成品元数据须包含 assets 数组。"))
        return report
    issues.extend(_schema_keys(observed, {"assets", "provenance"}, "observed", "DELIVERY_UNKNOWN_METADATA"))
    if "provenance" in observed:
        if not _text(observed["provenance"], 512):
            issues.append(_issue("DELIVERY_INVALID_METADATA", "observed.provenance", "来源说明须为 1 至 512 字符的文字。"))
        else:
            report["provenance"] = observed["provenance"]
    assets = observed.get("assets")
    if type(assets) is not list or len(assets) > _MAX_METADATA_ASSETS:
        issues.append(_issue("DELIVERY_INVALID_OBSERVED", "observed.assets", f"assets 须为至多 {_MAX_METADATA_ASSETS} 项元数据的数组。"))
        return report
    report["observed_count"] = len(assets)
    if len(assets) != spec["count"]:
        issues.append(_issue("DELIVERY_COUNT_MISMATCH", "observed.assets", f"计划 {spec['count']} 张，提供了 {len(assets)} 条成品元数据。"))
    seen: set[str] = set()
    for index, asset in enumerate(assets):
        issues.extend(_asset_issues(asset, f"observed.assets[{index}]", spec, seen))
    report["ok"] = not issues
    return report
