"""Historical v1 generated acting rows, no longer seeded in a sparse brief."""
from copy import deepcopy

_OLD = {
    "gaze": {"target":"offscreen:left","description":"视线自然落在画外明确方向，不直视镜头。"},
    "expression": "眉眼舒展，唇部放松微张，抓住神情刚起的一刻。",
    "pose": "肩线放松，一侧略低，躯干微转。",
    "hair_style": "发尾略有动势，少量发丝贴近面颊。",
}


def historical_acting(scene):
    """Represent a genuine saved old-default scene for lifecycle/replay tests."""
    for axis, value in _OLD.items():
        scene["fields"].setdefault("subjects.a."+axis,
                                 {"value":deepcopy(value), "status":"specified",
                                  "source":"default:atlas-quality-v1"})
    return scene
