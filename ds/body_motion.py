"""Opt-in local body choices alongside the existing pose and action fields."""
BODY_MOTION_AXES = {
    "body_balance": "重心与支撑",
    "body_orientation": "躯干朝向与肩胯",
    "head_pose": "头颈姿态",
    "hand_gesture": "手势",
    "footwork": "脚步与腿部",
}
BODY_MOTION_ALIASES = {
    "body_balance": ("重心", "身体重心", "承重", "支撑点"),
    "body_orientation": ("身体朝向", "肩胯", "肩线", "躯干朝向"),
    "head_pose": ("头颈", "头部姿势", "头部朝向"),
    "hand_gesture": ("手部动作", "手指", "手势动作"),
    "footwork": ("脚步", "步态", "腿部动作"),
}
