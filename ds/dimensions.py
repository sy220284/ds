"""One dimension parser shared by method browsing, assets and discovery."""
from __future__ import annotations

from collections.abc import Iterable
from difflib import get_close_matches
import unicodedata

from .appearance_controls import APPEARANCE_ALIASES, APPEARANCE_AXES
from .facial_controls import FACE_MOTION_ALIASES
from .body_motion import BODY_MOTION_ALIASES
from .wardrobe_controls import WARDROBE_ALIASES
from .scene_precision import SCENE_PRECISION_ALIASES, VISUAL_REFERENCE_ALIASES
from .core.scene_contract import _COMMON_PATHS, _SUBJECT_ATTRS
from .core.domain_errors import OperationError
from .field_labels import INTENT_LABELS

_DIMENSION_NAMES = {
    **APPEARANCE_AXES,
    "mouth_expression": "嘴唇与嘴角状态",
    "pose": "静态姿势", "action": "阶段动作", "expression": "神情",
    "gaze": "眼神视线", "appearance": "外貌",
    "hair": "发型", "clothing": "服装", "interaction": "全局人物互动",
    "subject.interaction": "主体交互",
    "composition": "构图和视觉动线", "framing": "景别与裁切",
    "layout": "主体位置和空间关系", "depth": "纵深",
    "occlusion": "遮挡", "light": "光影", "palette": "配色",
    "material": "材质", "texture": "表面纹理", "scene": "空间和环境",
    "style": "表现风格", "aesthetics": "审美与主次", "focus": "对焦和景深",
    "post": "后期控制", "aspect_ratio": "画幅", "continuity": "图间连续",
    "motion": "静态动势与镜头运动", "camera.angle": "机位",
    "camera.lens_mm": "焦距", "camera.equivalent_focal_mm": "全画幅等效焦距", "camera.distance": "拍摄距离", "camera.aperture": "光圈",
    "camera.sensor": "感光面", "camera.focus_distance_m": "实际对焦距离",
    "camera.orientation": "相机三轴朝向", "camera.circle_of_confusion_mm": "景深弥散圈",
    "product": "物品", "negative": "排除项",
}
_DIMENSION_ALIASES = {
    **APPEARANCE_ALIASES,
    "mouth_expression": FACE_MOTION_ALIASES["mouth_expression"],
    "pose": ("姿势", "姿态", "静态姿态"), "action": ("动作", "动作阶段"),
    "expression": ("表情", "神态"), "gaze": ("视线", "目光"),
    "appearance": ("长相",), "hair": ("头发",), "clothing": ("穿搭", "服饰"),
    "interaction": ("互动", "人物互动", "全局互动"),
    "subject.interaction": ("主体互动", "人物自身互动"),
    "composition": ("构图", "视觉动线", "构图与视觉动线"),
    "framing": ("景别", "裁切", "取景范围"), "layout": ("布局", "画面布局", "空间关系"),
    "depth": ("空间纵深", "空间层次"), "occlusion": ("遮挡关系",),
    "light": ("光线", "布光", "灯光"), "palette": ("色彩", "颜色"),
    "material": ("材料",), "texture": ("纹理", "表面质感"),
    "scene": ("场景", "环境"), "style": ("风格",), "aesthetics": ("审美",),
    "focus": ("对焦", "景深", "对焦与景深"), "post": ("后期", "后期处理"),
    "aspect_ratio": ("画幅比例", "画面比例", "宽高比"),
    "continuity": ("连续性", "跨图连续性"), "motion": ("运镜", "镜头运动", "动势"),
    "camera.angle": ("镜头角度", "机位角度", "角度"), "camera.lens_mm": ("实际焦距", "物理焦距"),
    "camera.equivalent_focal_mm": ("镜头", "等效焦距", "全画幅等效", "35mm等效焦距", "35毫米等效焦距"),
    "camera.distance": ("机位距离",), "camera.aperture": ("光圈值",),
    "camera.sensor": ("感光面尺寸", "传感器尺寸"),
    "camera.focus_distance_m": ("对焦距离",), "camera.orientation": ("相机朝向", "三轴朝向"),
    "camera.circle_of_confusion_mm": ("弥散圈",), "product": ("物件",), "negative": ("排除",),
}
_AMBIGUOUS_DIMENSIONS = {
    "质感": ("texture", "material"),
    "视角": ("camera.angle", "camera.lens_mm"),
    "镜头语言": ("camera.angle", "framing", "motion", "camera.lens_mm"),
}


def _dimension_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


_METHOD_FILTERS = {
    _dimension_key(label): key
    for key, canonical_label in _DIMENSION_NAMES.items()
    for label in (key, canonical_label, *_DIMENSION_ALIASES.get(key, ()))
}


# Preserve existing asset-only labels while making shared aliases (especially
# 镜头) resolve to exactly the same canonical dimension everywhere.
ASSET_DIMENSIONS = {**_COMMON_PATHS, **{k: v for k, v in _SUBJECT_ATTRS.items() if k != "interaction"},
                    "subject.interaction": _SUBJECT_ATTRS["interaction"], "preset": "组合预设"}
_ASSET_ALIASES = {"生理": "physiology", "生理状态": "physiology", "身体反应": "physiology",
                  "情绪": "mood", "氛围": "mood", "影调": "grading", "调色": "grading",
                  "脸型": "appearance", "脸部": "appearance",
                  **{alias: axis for axis, aliases in {**APPEARANCE_ALIASES, **FACE_MOTION_ALIASES,
                      **BODY_MOTION_ALIASES, **WARDROBE_ALIASES, **SCENE_PRECISION_ALIASES,
                      **VISUAL_REFERENCE_ALIASES}.items() for alias in aliases}}
_DIMENSION_FILTERS = {**{_dimension_key(label): axis for axis, label in ASSET_DIMENSIONS.items()},
                      **{_dimension_key(k): k for k in ASSET_DIMENSIONS},
                      **{_dimension_key(k): v for k,v in _ASSET_ALIASES.items()}, **_METHOD_FILTERS,
                      **{_dimension_key(k): v for k,v in INTENT_LABELS.items()},
                      # Browsing “镜头” finds visual field-of-view methods, not a physical lens measurement.
                      "镜头": "camera.equivalent_focal_mm"}


def axis_for_path(path: str) -> str:
    if path.startswith(("subjects.", "character.")):
        attr = path.rsplit(".", 1)[-1]
        return "subject.interaction" if attr == "interaction" else attr
    return path


def resolve_dimension(raw: str, paths=()) -> str | None:
    key = _dimension_key(raw)
    return _DIMENSION_FILTERS.get(key) or (key if key in paths else None) or (
        axis_for_path(key) if axis_for_path(key) in ASSET_DIMENSIONS else None)


def resolve_method_dimension(raw: str, paths: set[str]) -> str:
    key = _dimension_key(raw)
    if resolved := resolve_dimension(raw, paths):
        return resolved
    alternatives = _AMBIGUOUS_DIMENSIONS.get(key)
    if alternatives is None:
        near = get_close_matches(key, sorted(_DIMENSION_FILTERS), n=10, cutoff=0.6)
        alternatives = tuple(dict.fromkeys(_DIMENSION_FILTERS[name] for name in near))[:3]
    raise OperationError(
        "unknown_dimension", "未识别该维度。可查看 method coverage --summary，或用 --query 按手法名查找。",
        dimension=raw,
        suggestions=[{"dimension": option, "label": _DIMENSION_NAMES.get(option, option)} for option in alternatives],
        next_command=["ds", "method", "coverage", "--summary", "--json"],
    )


def matching_write_paths(paths: Iterable[str], dimension: str) -> list[str]:
    """Filter declared write paths without inventing a primary target."""
    return [path for path in dict.fromkeys(paths) if dimension in {path, axis_for_path(path)}]


def method_dimension_match(method: dict, dimension: str) -> tuple[bool, list[str]]:
    return (dimension in {axis_for_path(method["target"]), method["target"]},
            matching_write_paths(method.get("writes", {}), dimension))
