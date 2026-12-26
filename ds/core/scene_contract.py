"""SceneSpec field vocabulary, state predicates, and stable presentation labels.

Only pure data and path grammar belong here; domain rules and orchestration
depend on this module, never the reverse.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TypeGuard

from .scene_types import DetailLevel, FieldStatus, Profile

# Shared ordered field axes; domain modules retain their own rules and aliases.
STATIC_APPEARANCE_AXES = {
    'ear_structure': '耳廓与耳垂结构',
    'natural_asymmetry': '局部自然不对称',
    'facial_placement': '五官相对位置',
    'brow_detail': '眉毛局部密度与毛流',
    'nose_detail': '鼻小柱与鼻翼基底',
    'lip_detail': '唇珠与唇缘细节',
    'body_proportion': '稳定身体比例',
    'hair_topology': '多发束与编结拓扑',
    'skin_region': '局部皮肤结构与色差',
}

APPEARANCE_AXES = {
    **STATIC_APPEARANCE_AXES,
    "face_shape": "脸型与骨相轮廓",
    "eye_shape": "基础眼型",
    "brow_shape": "基础眉形",
    "nose_shape": "基础鼻型",
    "lip_shape": "基础唇形",
    "iris_color": "虹膜颜色",
    "skin_tone": "肤色深浅与底调",
    "skin_finish": "皮肤微质感",
    "skin_detail": "皮肤局部标记",
    "hair_style": "发型结构",
    "hair_color": "发色",
}

BODY_MOTION_AXES = {
    "body_balance": "重心与支撑",
    "body_orientation": "躯干朝向与肩胯",
    "head_pose": "头颈姿态",
    "hand_gesture": "手势",
    "footwork": "脚步与腿部",
}

WARDROBE_AXES = {
    "silhouette": "服装轮廓与衣长",
    "clothing_detail": "服装局部结构",
    "garment_material": "服装面料与物性",
    "garment_finish": "服装表面工艺",
    "garment_pairing": "不同材质的搭配",
    "garment_palette": "服装部位配色",
    "garment_pattern": "服装纹样与位置",
    "ornament": "人物配饰",
}

SCENE_PRECISION_AXES = {
    "visual_priority": "第一视觉重心",
    "secondary_read": "第二阅读点",
    "edge_treatment": "画面边缘处理",
    "density_balance": "疏密与负形",
    "depth_organization": "空间层次组织",
    "time_of_day": "时段",
    "weather": "天气",
    "atmosphere": "空气层次",
    "story_cue": "叙事线索",
}

VISUAL_REFERENCE_AXES = {
    "material_tone_reference": "材质明暗参考",
    "ambient_color_reference": "环境光色参考",
}

FACE_MOTION_AXES = {
    "gaze_expression": "眼神表现",
    "eyelids": "眼睑状态",
    "brow_expression": "动态眉态",
    "cheek_expression": "面颊反应",
    "mouth_expression": "嘴唇与嘴角状态",
    "jaw_expression": "下颌状态",
}

_ACTIVE: tuple[FieldStatus, ...] = ("specified", "inherited", "variable")
_STATUSES: tuple[FieldStatus, ...] = (*_ACTIVE, "unknown", "not_applicable")
_PROFILES: tuple[Profile, ...] = ("portrait", "scene", "product")
_REQUIRED_TOP_KEYS = ("schema_version", "goal", "profile", "fields")
_TOP_KEYS = (*_REQUIRED_TOP_KEYS, "refs", "coherence", "production", "provenance", "detail_level")
_REF_ROLES = ("identity", "clothing", "composition", "light", "style", "material", "pose", "other",
              "body", "hair", "expression", "scene", "camera", "edit_base")
_ENTRY_KEYS = ("value", "status", "source", "locked")

# Insertion order is the presentation order, not a dependency on input order.
_SUBJECT_ATTRS = {
    "appearance": "外貌",
    **APPEARANCE_AXES,
    "hair": "发型",
    "clothing": "服装",
    **WARDROBE_AXES,
    "pose": "姿态与重心",
    **BODY_MOTION_AXES,
    "action": "动作",
    "expression": "神态",
    **FACE_MOTION_AXES,
    "physiology": "即时生理状态",
    "gaze": "视线",
    "interaction": "交互动作",
}
_REQUIRED_SUBJECT_ATTRS = {"appearance": False, "hair": True, "clothing": True, "pose": True, "expression": True, "gaze": True}
_OPTIONAL_SUBJECT_ATTRS = ("action", "physiology", *APPEARANCE_AXES, *FACE_MOTION_AXES, *BODY_MOTION_AXES, *WARDROBE_AXES)
_EARLY = {
    "product": "物品",
    "scene": "场景",
}
_DIMENSIONS = {
    "interaction": "主体关系",
    "continuity": "连续性",
    "composition": "构图与动线",
    **SCENE_PRECISION_AXES,
    "framing": "景别与裁切",
    "aspect_ratio": "画幅",
    "camera.angle": "机位角度",
    "camera.lens_mm": "焦距",
    "camera.equivalent_focal_mm": "全画幅等效焦距",
    "camera.distance": "拍摄距离",
    "camera.aperture": "光圈",
    "camera.sensor": "感光面尺寸",
    "camera.focus_distance_m": "实际对焦距离",
    "camera.orientation": "偏航、俯仰与横滚",
    "camera.circle_of_confusion_mm": "容许弥散圈",
    "depth": "空间层次",
    "occlusion": "遮挡关系",
    "focus": "对焦与景深",
    "layout": "构图锚点",
    "motion": "快门与动感",
    "light": "光线",
    "palette": "配色",
    **VISUAL_REFERENCE_AXES,
    "material": "材质",
    "texture": "表面质感",
    "style": "表现风格",
    "aesthetics": "审美目标",
    "mood": "情绪基调",
    "grading": "影调与调色",
    "post": "合成与后期",
    "negative": "排除项",
}
_BASE_REQUIRED = {
    "scene": False,
    "composition": False,
    "framing": False,
    "aspect_ratio": False,
    "palette": False,
    "style": False,
    "light": False,
    "aesthetics": True,
    "material": True,
    "texture": True,
    "camera.lens_mm": True,
    "camera.angle": True,
}
_CORE_REQUIRED = {key: False for key in ("scene", "composition", "framing", "aspect_ratio", "style")}
_COMMON_PATHS = {**_EARLY, **_DIMENSIONS}
_VISUAL_SCENE_PATHS = (
    "goal", "scene", "product", "composition", "depth", "occlusion", "framing", *SCENE_PRECISION_AXES,
)
_VISUAL_DETAIL_PATHS = (
    "light", "palette", *VISUAL_REFERENCE_AXES, "material", "texture", "style", "aesthetics", "mood", "grading", "focus", "motion", "post",
)
_TYPED_CAMERA_PATHS = ("camera.equivalent_focal_mm", "camera.sensor", "camera.focus_distance_m", "camera.orientation", "camera.circle_of_confusion_mm")
_CAMERA_PATHS = ("aspect_ratio", "camera.angle", "camera.lens_mm", "camera.distance", "camera.aperture", *_TYPED_CAMERA_PATHS)
_CONSTRAINT_PATHS = ("negative", "continuity")
_BLOCK_LABELS = {
    "visual_scene": "画面",
    "subjects": "人物",
    "visual_details": "光色与质感",
    "camera": "拍摄参数",
    "constraints": "限制",
}
_MODEL_LABELS = {
    "composition": "构图",
    "depth": "空间",
    "negative": "排除",
    "camera.angle": "机位",
}
_PROSE_KEYS = {
    key: index for index, key in enumerate((
        "description", "tone", "tonal_scale", "black_point", "white_point", "colour_treatment", "grain",
        "foreground", "midground", "background", "direction", "quality",
        "intensity", "position", "participants", "visible", "excluded", "locked_fields", "varied_fields",
    ))
}
_SUBJECT_PROMPT_LABELS = {
    **APPEARANCE_AXES,
    **FACE_MOTION_AXES,
    "physiology": "即时生理状态",
    **BODY_MOTION_AXES,
    **WARDROBE_AXES,
    "clothing": "服装", "pose": "姿态与重心", "action": "动作",
    "expression": "神态", "gaze": "视线", "interaction": "交互",
}
_SUBJECT_ID = r"[a-z0-9][a-z0-9_-]{0,47}"
_SUBJECT_RE = re.compile(rf"subjects\.({_SUBJECT_ID})\.({'|'.join(_SUBJECT_ATTRS)})")
_ALIAS_RE = re.compile(rf"character\.({'|'.join(_SUBJECT_ATTRS)})")
_ASPECT_RE = re.compile(r"[1-9][0-9]{0,5}:[1-9][0-9]{0,5}")
# 画幅数值上限：每边像素单位与宽高比的合理边界，格式合法但数值荒谬时拒绝。
_ASPECT_MAX_SIDE = 10000
_ASPECT_MAX_RATIO = 100
_KEY_LABELS = {
    "description": "画面描述",
    "tone": "读感",
    "tonal_scale": "整体影调",
    "black_point": "黑位",
    "white_point": "白位",
    "colour_treatment": "色彩处理",
    "grain": "颗粒",
    "direction": "方向",
    "quality": "光质",
    "participants": "主体",
    "intensity": "强度",
    "position": "位置",
    "foreground": "前景",
    "midground": "中景",
    "background": "背景",
    "visible": "需入画",
    "excluded": "需出画",
    "locked_fields": "固定字段",
    "varied_fields": "变化字段",
}


def _active(entry: Mapping[str, object] | None) -> bool:
    return entry is not None and entry["status"] in _ACTIVE


def _known_path(path: str) -> bool:
    return path in _COMMON_PATHS or bool(_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path))


def _field_label(path: str) -> str:
    subject = _SUBJECT_RE.fullmatch(path)
    if subject:
        return f"{subject[1]} 的{_SUBJECT_ATTRS[subject[2]]}"
    alias = _ALIAS_RE.fullmatch(path)
    if alias:
        return f"主体的{_SUBJECT_ATTRS[alias[1]]}"
    return {"goal": "画面目标", **_COMMON_PATHS}.get(path, path)


def is_field_status(value: object) -> TypeGuard[FieldStatus]:
    return type(value) is str and value in _STATUSES


def is_profile(value: object) -> TypeGuard[Profile]:
    return type(value) is str and value in _PROFILES


def is_detail_level(value: object) -> TypeGuard[DetailLevel]:
    return type(value) is str and value in ("core", "professional", "unified")
