"""Planned image delivery and checks on supplied metadata, never image pixels."""

from __future__ import annotations

from copy import deepcopy
from math import gcd
import re
from typing import Any
from .field_labels import DELIVERY_LABELS

__all__ = [
    "DeliveryError", "audit_delivery", "delivery_schema", "describe_delivery",
    "expected_manifest", "resolution_presets", "validate_delivery_manifest",
]

_PATH = "production.delivery"
_KEYS = {
    "count", "independent", "width_px", "height_px", "format", "alpha", "text",
    "quality", "resolution_preset", "source",
}
_PRESETS = {"2k": 2048, "4k": 3840, "8k": 7680}
DEFAULT_PORTRAIT_ASPECT = "9:16"
_PORTRAIT_CANVASES = {(9,16): (1080,1920), (4,5): (1024,1280)}


def portrait_canvas_size(aspect_ratio: Any) -> tuple[int, int] | None:
    """Default planned output sizes, not a backend capability claim."""
    return _PORTRAIT_CANVASES.get(_reduced_aspect(aspect_ratio))


def owned_portrait_canvas(width: Any, height: Any) -> bool:
    return type(width) is int and type(height) is int and (width, height) in _PORTRAIT_CANVASES.values()

_PRESET_PATH = f"{_PATH}.resolution_preset"
_MAX_PRESET_OVERSHOOT_PERCENT = 5
_FORMATS = ("png", "jpeg", "webp")
_QUALITIES = ("standard", "high", "maximum")
_TEXT_MODES = ("none", "exact", "unspecified")
_ACTIVE = ("specified", "inherited", "variable")
_ASPECT = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")
_MAX_COUNT = 32
_MAX_DIMENSION = 32768
# One exact delivery quantity grammar for intake and strict scene validation.
# A prefix establishes the canvas, not the dimensions of an in-frame object.
_PIXEL_LABELS = tuple(sorted((*DELIVERY_LABELS, "画布尺寸", "输出像素", "输出尺寸", "画布", "尺寸"), key=len, reverse=True))
_PIXEL_CLAIM = re.compile(
    r"(?:(?:但|并且|并|且)?(?:要求|设定|设置)?(?P<label>" + "|".join(_PIXEL_LABELS) + r")\s*(?:明确为|明确是|为|是|[:：])?\s*)?"
    r"(?P<size>(?P<w>[1-9][0-9]{0,5})\s*[×xX*乘]\s*(?P<h>[1-9][0-9]{0,5})(?:\s*(?P<unit>px|像素))?)")


def delivery_pixel_claim(text: Any, *, allow_bare: bool = False) -> re.Match[str] | None:
    if not isinstance(text, str):
        return None
    claim = _PIXEL_CLAIM.fullmatch(text)
    return claim if claim and (claim["label"] or claim["unit"] or allow_bare) else None


def delivery_pixel_dimensions(claim: re.Match[str]) -> dict[str, int] | None:
    w, h = int(claim["w"]), int(claim["h"])
    return {"width_px": w, "height_px": h} if 1 <= w <= _MAX_DIMENSION and 1 <= h <= _MAX_DIMENSION else None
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
        "resolution_preset": {
            "choices": list(_PRESETS), "case_insensitive": True,
            "target_long_edge_px": dict(_PRESETS),
            "active_aspect_required": True,
            "rounding": "smallest exact aspect-ratio dimensions at or above target long edge",
            "maximum_overshoot_percent": _MAX_PRESET_OVERSHOOT_PERCENT,
            "explicit_dimensions": "optional pair must match the calculated dimensions",
        },
        "source": {"optional": True, "choices": ["default:atlas-quality-v1"], "scope": "generated 1080×1920 or 1024×1280 size and/or no-text policy only"},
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


def _reduced_aspect(value: Any) -> tuple[int, int] | None:
    match = _ASPECT.fullmatch(value) if type(value) is str else None
    if not match:
        return None
    width, height = int(match[1]), int(match[2])
    divisor = gcd(width, height)
    return width // divisor, height // divisor


def _preset_pixels(ratio: tuple[int, int], preset: str) -> tuple[int, int]:
    target = _PRESETS[preset]
    long_unit = max(ratio)
    multiple = (target + long_unit - 1) // long_unit
    width, height = ratio[0] * multiple, ratio[1] * multiple
    long_edge = max(width, height)
    if (long_edge > _MAX_DIMENSION
            or long_edge * 100 > target * (100 + _MAX_PRESET_OVERSHOOT_PERCENT)):
        limit = (f"超过 {_MAX_DIMENSION} 像素上限" if long_edge > _MAX_DIMENSION
                 else f"比目标长边大逾 {_MAX_PRESET_OVERSHOOT_PERCENT}%")
        raise DeliveryError(
            "DELIVERY_PRESET_LIMIT",
            f"按精确画幅推算为 {width}×{height}，{limit}；"
            "请移除预设并手动填写与画幅一致的宽高，必要时调整画幅。",
            _PRESET_PATH,
            details={"width_px": width, "height_px": height, "target_long_edge_px": target},
        )
    return width, height


def resolution_presets(aspect_ratio: str) -> list[dict[str, Any]]:
    """Preview three planned sizes in tier order, with no image inspection."""
    ratio = _reduced_aspect(aspect_ratio)
    if ratio is None:
        raise DeliveryError("invalid_aspect_ratio", "画幅须为两个正整数，例如 9:16。", "fields.aspect_ratio.value")
    rows = []
    for preset, target in _PRESETS.items():
        row: dict[str, Any] = {"resolution_preset": preset, "target_long_edge_px": target}
        try:
            width, height = _preset_pixels(ratio, preset)
        except DeliveryError as error:
            row.update(available=False, width_px=None, height_px=None, long_edge_px=None,
                       error={"code": error.code, "message": str(error)})
        else:
            row.update(available=True, width_px=width, height_px=height, long_edge_px=max(width, height))
        rows.append(row)
    return rows


def _active_aspect(scene: dict) -> tuple[int, int] | None:
    fields = scene.get("fields")
    ratio = fields.get("aspect_ratio") if type(fields) is dict else None
    if type(ratio) is dict and ratio.get("status") in _ACTIVE:
        return _reduced_aspect(ratio.get("value"))
    return None


def _preset_size(scene: dict, spec: dict) -> tuple[str, int, int] | None:
    if "resolution_preset" not in spec:
        return None
    value = spec["resolution_preset"]
    preset = value.lower() if type(value) is str else ""
    if preset not in _PRESETS:
        raise DeliveryError("DELIVERY_RESOLUTION_PRESET", "分辨率预设须为 2K、4K 或 8K。", _PRESET_PATH)
    ratio = _active_aspect(scene)
    if ratio is None:
        raise DeliveryError(
            "DELIVERY_PRESET_ASPECT_REQUIRED",
            "先填写有效的 aspect_ratio，才能按画幅推算预设尺寸；"
            "如不使用预设，可移除它并手动填写像素宽高。",
            _PRESET_PATH,
        )
    width, height = _preset_pixels(ratio, preset)
    return preset, width, height


def _effective(scene: dict, spec: dict | None) -> dict | None:
    if spec is None:
        return None
    values = _preset_size(scene, spec)
    if values is None:
        return spec
    preset, width, height = values
    return {**spec, "resolution_preset": preset, "width_px": width, "height_px": height}


def _authored_pixel_issues(scene: Any, actual: tuple[Any, Any]) -> list[dict[str, str]]:
    # Literal exact dimensions must survive removal, same-aspect edits and
    # delivery replay. A represented/uncertain pixel pair is not a contract.
    from .author_facts import scoped_clauses
    goal = scene.get("goal", "") if isinstance(scene, dict) else None
    if isinstance(goal, str):
        for start, word, uncertain in scoped_clauses(goal):
            if uncertain or word != goal[start:start+len(word)]:
                continue
            claim = delivery_pixel_claim(word.strip())
            if claim and (wanted := delivery_pixel_dimensions(claim)) and actual != (wanted["width_px"], wanted["height_px"]):
                return [_issue("DELIVERY_AUTHORED_SIZE_MISMATCH", _PATH,
                               "明确交付像素宽高与当前规格不一致；请同步修改创作要求和交付规格。")]
    return []


def validate_delivery_manifest(scene: Any) -> list[dict[str, str]]:
    """Check only explicitly declared delivery settings and geometric agreement."""
    spec, issues = _delivery(scene)
    if spec is None:
        return issues or _authored_pixel_issues(scene, (None, None))
    issues.extend(_schema_keys(spec, _KEYS, _PATH, "DELIVERY_UNKNOWN_KEY"))
    if "source" in spec:
        size = (spec.get("width_px"), spec.get("height_px"))
        if (spec["source"] != "default:atlas-quality-v1"
                or (size != (None, None) and not owned_portrait_canvas(*size))
                or ("text" in spec and spec["text"] != {"mode": "none"})
                or (size == (None, None) and "text" not in spec) or "resolution_preset" in spec):
            issues.append(_issue("DELIVERY_SOURCE", f"{_PATH}.source",
                                 "Atlas 缺省来源只标注未经修改的 1080×1920、1024×1280 和/或无字计划；作者修订须去掉来源。"))
    if not _int(spec.get("count"), _MAX_COUNT):
        issues.append(_issue("DELIVERY_COUNT", f"{_PATH}.count", f"成品数量须为 1 至 {_MAX_COUNT} 的整数。"))
    if type(spec.get("independent")) is not bool:
        issues.append(_issue("DELIVERY_INDEPENDENT", f"{_PATH}.independent", "独立画面要求须明确写 true 或 false。"))
    derived = None
    try:
        derived = _preset_size(scene, spec)
    except DeliveryError as error:
        issues.append(_issue(error.code, error.path, str(error)))
    if "width_px" in spec or "height_px" in spec:
        dimensions = spec.get("width_px"), spec.get("height_px")
        if not all(_int(axis, _MAX_DIMENSION) for axis in dimensions):
            issues.append(_issue("DELIVERY_SIZE", _PATH, f"像素宽高须同时提供，均为 1 至 {_MAX_DIMENSION} 的整数。"))
        elif derived:
            if dimensions != derived[1:]:
                issues.append(_issue(
                    "DELIVERY_PRESET_SIZE_MISMATCH", _PATH,
                    f"指定预设与画幅推算为 {derived[1]}×{derived[2]}；"
                    "请移除手填宽高以采用预设，或移除预设以使用自定尺寸。",
                ))
        elif "resolution_preset" not in spec:
            ratio = _active_aspect(scene)
            if ratio and dimensions[0] * ratio[1] != dimensions[1] * ratio[0]:
                issues.append(_issue("DELIVERY_ASPECT_RATIO", _PATH, "像素宽高与已声明画幅不一致；请统一宽高和 aspect_ratio。"))
    actual = (spec.get("width_px"), spec.get("height_px"))
    if actual == (None, None) and derived:
        actual = (derived[1], derived[2])
    issues.extend(_authored_pixel_issues(scene, actual))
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
    return _effective(scene, _delivery(scene)[0])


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
        "scope": "plan_only", "delivery": {k: deepcopy(v) for k,v in spec.items() if k != "source"} if spec is not None else None,
        "slots": [f"image-{index:02d}" for index in range(1, spec["count"] + 1)] if spec else [],
        **({"reason": {"code": "delivery_unspecified", "path": "production.delivery",
                       "message": "未设置交付规格，无法列出成品槽位；不表示场景校验失败。",
                       "next_commands": ["ds schema --section production.delivery --json", "ds draft --help"]}}
           if spec is None else {}),
    }


def expected_manifest(scene: Any) -> dict[str, Any]:
    """Return planned output requirements; no file or image existence is asserted."""
    return _manifest(_checked(scene))



def geometry_mismatch(spec: dict, aspect: tuple[int, int] | None, width: int, height: int,
                      *, pixel_rounding: bool = False) -> str | None:
    """Exact by default; optionally allow rounding only the short edge to a pixel.

    Explicit authored pixel dimensions never use the rounding tolerance.
    Integer arithmetic avoids a broad relative-aspect epsilon.
    """
    if 'width_px' in spec:
        return 'size' if (width, height) != (spec['width_px'], spec['height_px']) else None
    if aspect is not None:
        w, h = aspect
        delta = abs(width * h - height * w)
        if delta and not (pixel_rounding and 2 * delta <= max(w, h)):
            return 'aspect'
    return None

def _asset_issues(
    asset: Any, path: str, spec: dict, seen: set[str], aspect: tuple[int, int] | None = None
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
        valid_size &= check(axis, _int(asset.get(axis), _MAX_DIMENSION), axis in spec or aspect is not None)
    if valid_size:
        mismatch = geometry_mismatch(spec, aspect, asset['width_px'], asset['height_px'])
        if mismatch == 'size':
            issues.append(_issue("DELIVERY_SIZE_MISMATCH", path, f"像素尺寸须为 {spec['width_px']}×{spec['height_px']}。"))
        elif mismatch == 'aspect':
            issues.append(_issue("DELIVERY_ASPECT_MISMATCH", path, f"文件画幅须为 {aspect[0]}:{aspect[1]}。"))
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
    if not plan_issues:
        spec = _effective(scene, spec)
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
        issues.extend(_asset_issues(asset, f"observed.assets[{index}]", spec, seen, _active_aspect(scene)))
    report["ok"] = not issues
    return report
