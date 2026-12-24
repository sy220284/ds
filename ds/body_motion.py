"""Opt-in local body choices alongside the existing pose and action fields."""

from .core import scene_contract as _scene_contract

BODY_MOTION_AXES = _scene_contract.BODY_MOTION_AXES

BODY_MOTION_ALIASES = {
    "body_balance": ("重心", "身体重心", "承重", "支撑点"),
    "body_orientation": ("身体朝向", "肩胯", "肩线", "躯干朝向"),
    "head_pose": ("头颈", "头部姿势", "头部朝向"),
    "hand_gesture": ("手部动作", "手指", "手势动作"),
    "footwork": ("脚步", "步态", "腿部动作"),
}
