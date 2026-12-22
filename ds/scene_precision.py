"""Independent visible composition and setting cues, not replacement geometry."""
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
SCENE_PRECISION_ALIASES = {
    "visual_priority": ("第一视觉焦点", "视觉重心", "第一眼"),
    "secondary_read": ("次焦点", "第二眼", "次级阅读"),
    "edge_treatment": ("画边", "边缘处理"),
    "density_balance": ("疏密", "负形"),
    "depth_organization": ("空间组织", "前中后景"),
    "time_of_day": ("日内时段", "时间段"),
    "weather": ("狭义气象",),
    "atmosphere": ("空气感", "空气透视", "环境颗粒"),
    "story_cue": ("情境线索", "画面线索", "故事线索"),
}

VISUAL_REFERENCE_AXES = {
    "material_tone_reference": "材质明暗参考",
    "ambient_color_reference": "环境光色参考",
}
VISUAL_REFERENCE_ALIASES = {
    "material_tone_reference": ("材质色阶", "同材质明暗"),
    "ambient_color_reference": ("环境光色", "空气反射色", "环境反射色"),
}
