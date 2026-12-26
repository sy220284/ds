"""Qualitative, actor-owned criteria for a declared layoutless head/shoulder shot.

A crop declaration sets the review scope, not a measured image box. A positive
visibility statement sets a required observable endpoint, not evidence of a
delivered image. Do not borrow geometry or defaults from the shot planner.
"""
from __future__ import annotations

import re

from .author_facts import scoped_clauses, visible_text, visual_exclusion
from .composition_policy import classify_scene
from .frame_visibility import field_frame_visible, motion_part_visible, _owners
from .scene_context import nonphotographic_medium
from .shot_semantics import exact_frame_axes

_ACTIVE = {"specified", "inherited", "variable"}
LIP_VISIBILITY = "触唇手指及其与下唇接触处清楚可见"


def _literal(fields, path, *, allow_default=False):
    row = fields.get(path, {})
    value = row.get("value")
    if (row.get("status") not in _ACTIVE or not isinstance(value, str) or not value.strip()
            or not allow_default and str(row.get("source", "")).startswith("default:")
            or visible_text(value) != value
            or any(question for _, _, question in scoped_clauses(value))):
        return None
    return value


def head_shoulders_scope(scene):
    fields = scene["fields"]
    framing = exact_frame_axes(_literal(fields, "framing"))
    style = _literal(fields, "style")
    if (scene.get("profile") != "portrait" or fields.get("layout", {}).get("status") in _ACTIVE
            or not framing or framing.body != "head_shoulders"
            or not style or nonphotographic_medium(fields)
            or not any(not question and re.fullmatch(
                r"(?:电影感肖像|电影感摄影|(?:专业)?人像摄影(?:质感)?|摄影|写实摄影|photo(?:graphy)?|portrait photography)",
                clause.strip(), re.I) for _, clause, question in scoped_clauses(style))):
        return None
    policy = classify_scene(scene)
    if (policy["role"] not in {"ordinary_portrait", "action"}
            or _owners(scene) != {policy["owner"]}
            or any(policy["facts"][fact] for fact in ("back", "offscreen", "detail", "face_crop", "nonphoto", "environment_first", "full"))):
        return None
    # The declared roster must not contradict physical-person source
    # evidence. Reuse the intent parser's existing bounded count/representation
    # guards rather than counting labels or presuming a photo subject.
    from .intent_planner import _clauses, _count
    from .mature_prompt import mature_roster
    appearance = _literal(fields, policy["prefix"] + "appearance")
    if not appearance or re.search(r"照片|画像|海报|画作|倒影|屏幕", appearance):
        return None
    if mature_roster(appearance, *_count(_clauses(appearance))) != (1, False):
        return None
    goal = scene.get("goal", "")
    count, uncertain = mature_roster(goal, *_count(_clauses(goal)))
    if uncertain or count not in (None, 1):
        return None
    return policy


def lip_visibility_declared(scene, actor):
    """A side-neutral endpoint promise, only in the same actor's explicit crop."""
    policy = head_shoulders_scope(scene)
    if not policy or policy["owner"] != actor or policy["facts"]["mask"]:
        return False
    fields = scene["fields"]
    from .frame_evidence import _LOWER_LIP_TOUCH
    gesture = _literal(fields, policy["prefix"] + "hand_gesture")
    if not gesture or not _LOWER_LIP_TOUCH.fullmatch(gesture.strip()):
        return False
    if visual_exclusion(scene, "touch", policy["prefix"]):
        return False
    if _literal(fields, "occlusion") != LIP_VISIBILITY:
        return False
    # Exact conflicting endpoint concealment cannot be overridden by the
    # positive statement. The shared body-part scope also handles typed bans.
    concealed = re.compile(r"(?:(?:不要|不拍|不显示|不出现|遮住)(?:下唇|下嘴唇|触唇手指|手指|接触点)|"
                           r"(?:下唇|下嘴唇|触唇手指|手指|接触点)(?:不入画|不清楚|不可见|被遮挡|被遮住))")
    for text in (scene.get("goal"), _literal(fields, "negative"), _literal(fields, "occlusion")):
        if any(not question and concealed.fullmatch(clause.strip())
               for _, clause, question in scoped_clauses(text)):
            return False
    return (motion_part_visible(scene, actor, "mouth")
            and any(motion_part_visible(scene, actor, part) for part in ("left_hand", "right_hand")))


def add_literal_portrait_checks(scene, source_scene, add, identify, already_covered, covered_contact_sources):
    policy = head_shoulders_scope(source_scene)
    if not policy:
        return
    fields = scene["fields"]
    actor, prefix = policy["owner"], policy["prefix"]

    def add_fact(path, kind, label, *, axis=None, allow_default=False):
        where = "fields." + path
        value = _literal(fields, path, allow_default=allow_default)
        if value is None or any(p == where or p.startswith(where + ".") for p in already_covered):
            return
        if not field_frame_visible(source_scene, path):
            return
        expected = {"declared": value, **({"actor": actor, "axis": axis} if axis else {})}
        add(identify("literal_portrait", path), kind,
            label + "；指出实际可见依据，不清楚填待确认", expected, where, evidence_required=True)

    for path, label in (
        ("scene", "背景场所及明确环境元素与声明一致"),
        ("aspect_ratio", "根据实际文件宽高和约定画幅策略核对画幅比例"),
        ("framing", "景别及头肩可见裁切范围与声明一致"),
        ("composition", "构图手法、主体位置与留白关系符合声明"),
        ("light", "可见受光、明暗转折与光线设计相符"),
        ("palette", "可见主辅色、饱和度及冷暖关系符合声明"),
        ("style", "可见媒介与风格读感符合声明"),
    ):
        add_fact(path, "portrait_visual_fact", label, allow_default=path == "aspect_ratio")
    if "fields." + prefix + "hand_gesture" in covered_contact_sources and lip_visibility_declared(source_scene, actor):
        add_fact("occlusion", "portrait_visual_fact", "触唇手指与下唇接触处各自清楚可辨，无关键遮挡")

    # Only cropped regions whose corresponding declared field is relevant.
    # No inference of full clothing, hair tips, unseen limbs or exact age.
    for axis, part, label in (
        ("appearance", "face", "人物可见外貌与声明相符（不从图像推断精确年龄或身高）"),
        ("gaze", "eyes", "可见视线方向与声明一致"),
        ("gaze_expression", "eyes", "可见眼神、眼部神情与声明一致"),
        ("hair", "hair", "入画发型及可见发丝形态符合声明"),
        ("clothing", "shoulders", "入画服装的形态及层次与声明一致"),
        ("garment_material", "shoulders", "入画衣料的可辨质感和纹理与声明一致"),
        ("ornament", "hair", "可见发饰与声明中的造型及材质相符"),
    ):
        path = prefix + axis
        if not motion_part_visible(source_scene, actor, part):
            continue
        if part in ("face", "eyes") and policy["facts"]["mask"]:
            continue
        if part == "eyes" and policy["facts"]["eyes"]:
            continue
        value = _literal(fields, path)
        if not value or any(re.match(r"^(?:不|别|勿|不要|禁止|排除|避免|无|没有)", clause.strip())
                            or re.search(r"(?:不入画|不可见|被遮住|被遮挡)$", clause.strip())
                            for _, clause, _ in scoped_clauses(value)):
            continue
        if axis == "ornament":
            if visual_exclusion(source_scene, "metal", prefix) or not any(re.search(r"发饰|头饰", clause) and not question
                                    for _, clause, question in scoped_clauses(value)):
                continue
        if axis in ("clothing", "garment_material") and not motion_part_visible(source_scene, actor, "clothing"):
            continue
        if axis == "ornament" and not motion_part_visible(source_scene, actor, "accessories"):
            continue
        add_fact(path, "portrait_appearance" if axis not in ("gaze", "gaze_expression") else "portrait_motion",
                 label, axis=axis)
