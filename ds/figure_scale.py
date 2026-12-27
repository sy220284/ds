"""Shared full-figure targets for visible layout prose and manual review."""
import re

from .core.literal_text import _unquoted_characters

# A finite footwear edge requirement belongs to visible feet, not clothing
# appearance or an independently measured shoe. Scope remains actor-bound.
FOOTWEAR_FRAME_REQUIREMENT = re.compile(r"(?:保留(?:完整)?鞋尖|鞋尖(?:完整)?入画)")

# Never infer body size from a face, a prop or a partial crop.
def full_figure(anchor):
    return bool(anchor.get("subject") and anchor.get("keep", True) and (
        anchor.get("role") in ("全身", "人物全身", "人物尺度标尺", "全身人物", "完整人物", "全身人像")
        or anchor.get("label") in ("前部完整单人", "梯面上完整的单人轮廓", "完整单人", "人物全身", "偏侧完整单人轮廓", "近处较大完整人物")
    ))


def _scale(height):
    percent = f"{height * 100:.4g}%"
    if 0 < height <= .2:
        return f"人物仅占画高{percent}，画高约为身高的{1/height:.2g}倍。保持远景，勿拉近人物"
    return f"人物占画高{percent}，不放大裁切"


def figure_placement(box):
    x, y, width, height = box
    return (f"{_scale(height)}；身体中线距左边{(x+width/2)*100:.4g}%，"
            f"头顶和脚底分别距上边{y*100:.4g}%、{(y+height)*100:.4g}%，不计随身道具")


# Bare 或 is common in unrelated visual descriptions. Only a finite
# alternative to this explicit body-height statement is undecided geometry.
_NUMERIC_ALTERNATIVE = re.compile(
    r"人物(?:从头到脚|全身)?(?:只|仅|约)?占画高\s*"
    r"\d+(?:\.\d+)?\s*[%％]\s*(?:[，,、]\s*)?或(?:是)?\s*"
    r"(?:人物(?:从头到脚|全身)?(?:只|仅|约)?占画高\s*)?\d+(?:\.\d+)?\s*[%％]"
)


def _affirmative_view(text):
    """Mask quotes, parenthetical text and unmistakable questions/alternatives."""
    chars = ["\uffff"] * len(text)
    for index, char in _unquoted_characters(text):
        chars[index] = char
    view = "".join(chars)
    for sentence in re.finditer(r"([^。；;！？!?\n]+)([。；;！？!?\n]?)", view):
        body, terminal = sentence.groups()
        if (terminal in ("？", "?") or any(word in body for word in ("还是", "或者", "是否", "要不要"))
                or _NUMERIC_ALTERNATIVE.search(body)):
            chars[sentence.start():sentence.end()] = ["\uffff"] * (sentence.end()-sentence.start())
    return "".join(chars)


# Only affirmative, exact shot phrases at an independent clause boundary.
# A garment's 半身裙, a quoted inscription and a question are not shot intent.
_PARTIAL_SHOT = re.compile(
    r"(?:^|[，,。；;！？!?])\s*(?:景别[：:]\s*)?"
    r"(?:只拍|只取|仅拍|仅取)?(?:横幅|竖幅)?"
    r"(?:(?:一位|一个|一名)(?:\d{1,2}岁)?(?:女生|男生|女性|男性|女子|男子|人物)(?:的|拍摄)?"
    r"|单人|双人|人物|拍摄)?"
    r"(?:七分身|上半身|半身|面部特写|脸部特写|手部特写|双手特写|大特写|头肩特写|头肩近景|"
    r"中近景|近景|膝盖以上|膝上景)(?:人像|肖像)?(?=\s*[，,。；;！!]|\s*$)"
)


def _partial_alias(value):
    if not isinstance(value, str):
        return False
    from .shot_semantics import TYPED_SHOTS, exact_frame_axes
    from .wardrobe_facts import _SHOTS
    from .scene_templates import _FULL_FIGURE_INCOMPATIBLE

    text = value.strip().casefold()
    axis = exact_frame_axes(text)
    shot = axis.body if axis else TYPED_SHOTS.get(text)
    if shot is not None:
        return shot in ("head", "half", "three_quarter", "head_shoulders")
    return (text in _SHOTS or
            re.sub(r"[-_\s]+", " ", text) in _FULL_FIGURE_INCOMPATIBLE)


def explicit_partial_shot(value):
    return isinstance(value, str) and (
        _partial_alias(value) or bool(_PARTIAL_SHOT.search(_affirmative_view(value))))


def typed_partial_shot(value):
    if not isinstance(value, dict):
        return False
    controls = value.get("controls")
    return any(_partial_alias(container.get(key))
               for container in (value, controls if isinstance(controls, dict) else {})
               for key in ("shot", "shot_size", "shot_scale", "scale", "distance_class", "size", "景别", "kind", "setting"))


# Literal crop endpoints need no layout anchor. Only exact author shot terms,
# not a general camera distance or a substring in a clothing/scene phrase.
_CROP_ENDPOINTS = {
    "full": {"head", "torso", "feet", "left_foot", "right_foot", "left_knee", "right_knee"},
    "head": {"head"},
    "head_shoulders": {"head","shoulders"},
    "face": {"head", "face"},
    "half": {"head", "torso"},
    "three_quarter": {"head", "torso"},
}
_EXACT_CROP = re.compile(
    r"(?:(?:景别|裁切)[:：]\s*)?(?:只拍|只取|仅拍|仅取)?(?:横幅|竖幅)?"
    r"(?:单人|人物|拍摄)?(?P<crop>从头到脚(?:完整)?(?:入画|可见|出现)|"
    r"全身(?:人像|肖像)?|面部特写|脸部特写|头肩特写|头肩近景|"
    r"半身(?:人像|肖像)?|上半身|七分身|膝上景|膝盖以上)"
)


def _framing_crop(value):
    """A single established endpoint crop class, separate from shot distance."""
    from .shot_semantics import TYPED_SHOTS, exact_frame_axes
    found = set()
    def check(text):
        if not isinstance(text, str):
            return
        for clause in re.split(r"[，,。；;！!]", _affirmative_view(text)):
            clause = clause.strip()
            if (shot := TYPED_SHOTS.get(clause.casefold())) is not None and shot in _CROP_ENDPOINTS:
                found.add("face" if clause in ("面部特写","脸部特写","face_close_up") else shot)
                continue
            # Compound/prefixed body declarations share the endpoint axis.
            if (axis := exact_frame_axes(clause)) and axis.body in _CROP_ENDPOINTS:
                found.add("face" if re.fullmatch(r"(?:单人|双人|人物|拍摄)?(?:面部特写|脸部特写)", clause) else axis.body)
                continue
            match = _EXACT_CROP.fullmatch(clause)
            if match:
                token = match["crop"]
                found.add("full" if token.startswith(("全身","从头到脚")) else
                          "face" if token in ("面部特写","脸部特写") else
                          "head_shoulders" if token in ("头肩特写","头肩近景") else
                          "three_quarter" if token in ("七分身","膝上景","膝盖以上") else "half")
    if isinstance(value, dict):
        controls = value.get("controls")
        for container in (value, controls if isinstance(controls, dict) else {}):
            for key in ("shot", "shot_size", "shot_scale", "scale", "size", "景别", "kind", "setting"):
                check(container.get(key))
        check(value.get("description"))
    else:
        check(value)
    return next(iter(found)) if len(found) == 1 else None


def _scope_supports_crop(scope, crop):
    """Exclusive visible parts must support the named crop, not invent it."""
    from .frame_visibility import _covers
    if scope.get("mode") != "partial":
        return True
    parts = scope.get("parts", [])
    if crop == "face":
        return _covers(parts, "face")
    head = _covers(parts, "face") or _covers(parts, "hair")
    if crop == "head":
        return head
    if crop == "head_shoulders":
        return head and _covers(parts, "shoulders")
    if crop in ("half", "three_quarter"):
        return head and _covers(parts, "torso")
    return crop != "full"



# Closed vocabulary for author-named face/eye regions, not a classifier
# of arbitrary scene text. A stable ID alone is not anatomical evidence.
_EYE_ANCHOR_ROLES = {"面部", "脸部", "脸", "眼位", "眼部", "双眼", "眼睛", "眉眼", "虹膜", "头部", "左眼", "右眼", "眼部特写", "双眼特写", "左眼特写", "右眼特写"}
_EYE_ENGLISH_ALIASES = {"eye", "eyes", "eye region", "eye close-up", "eye closeup", "left eye", "right eye", "face", "face region", "face close-up", "iris"}
_NON_EYE_REGIONS = {"手", "双手", "手部", "左手", "右手", "手与书", "左鞋", "右鞋", "鞋子", "脚", "足部", "脚部", "左脚", "右脚", "衣服", "躯干"}
_FACE_LABEL = re.compile(r"(?:[^，,。；;！？?]{1,30}的|人物|访客|主体)?(?:脸|面部|脸部|脸与眼|眼部|眼位|双眼|眼睛|眉眼|虹膜|头部|左眼|右眼|眼部特写|双眼特写|左眼特写|右眼特写)")


def is_eye_region_anchor(anchor):
    """Require an actual face/eye-role witness instead of mere actor binding."""
    if not isinstance(anchor, dict) or full_figure(anchor):
        return False
    role, label = anchor.get("role"), anchor.get("label")
    if role in _NON_EYE_REGIONS or label in _NON_EYE_REGIONS:
        return False
    return (role in _EYE_ANCHOR_ROLES
            or any(isinstance(text, str) and text.strip().casefold() in _EYE_ENGLISH_ALIASES
                   for text in (role, label))
            or isinstance(label, str) and bool(_FACE_LABEL.fullmatch(label)))


def eye_region_visible(scene, actor, anchor):
    from .frame_visibility import motion_part_visible
    labels = (anchor.get("role", ""), anchor.get("label", ""))
    sides = set()
    for text in labels:
        if not isinstance(text, str):
            continue
        token = text.strip().casefold()
        for word, english, part in (("左眼", "left eye", "left_eye"), ("右眼", "right eye", "right_eye")):
            if token == english or (_FACE_LABEL.fullmatch(token)
                                    and token.endswith((word, word + "特写"))):
                sides.add(part)
    if sides:
        return len(sides) == 1 and all(motion_part_visible(scene, actor, part) for part in sides)
    return any(motion_part_visible(scene, actor, part) for part in ("left_eye", "right_eye"))


def _face_crop_anchor(anchor):
    """Named face silhouettes include exact legacy face labels."""
    return (anchor.get("role") in {"面部", "脸部", "脸"}
            or isinstance(label := anchor.get("label"), str)
            and bool(re.fullmatch(r"(?:[^，,。；;！？?]{1,30}的)?(?:脸|面部|脸部|脸与眼)", label)))


def _figure_containment_issues(layout, scopes, owners):
    from .global_layout_controls import _bindings
    anchors = {a["id"]: a for a in layout.get("anchors", [])}
    bindings = _bindings(anchors, layout.get("controls", {}))
    figures = {}
    for a in anchors.values():
        entity = bindings.get(a["id"])
        if entity and entity.removeprefix("reflection:").startswith("subject:"):
            actor = entity.removeprefix("reflection:").removeprefix("subject:")
            if full_figure({**a, "subject": actor}):
                figures[entity] = a
    issues = []
    for index, a in enumerate(anchors.values()):
        entity = bindings.get(a["id"])
        if not entity or entity not in figures or not _face_crop_anchor(a) or not a.get("keep", True):
            continue
        actor = entity.removeprefix("reflection:").removeprefix("subject:")
        if actor not in owners or scopes.get(actor, {}).get("mode") == "offscreen":
            continue
        parent = figures[entity]["box"]
        child = a["box"]
        if any(child[axis] < parent[axis]-1e-9 or child[axis]+child[axis+2] > parent[axis]+parent[axis+2]+1e-9
               for axis in (0, 1)):
            issues.append({"severity":"error","code":"FIGURE_ANCHOR_CONTAINMENT",
                           "path":f"fields.layout.value.anchors.{index}.box",
                           "message":"同一可见实体的面部框必须位于其完整人物框内；请重新取景或明确独立倒影绑定。"})
    return issues

def figure_scope_conflicts(scene):
    """Whole-figure targets cannot coexist with an affirmative partial crop."""
    from .frame_visibility import _scopes, explicit_body_part_exclusions

    fields = scene["fields"]
    layout = fields.get("layout", {})
    framing = fields.get("framing", {})
    if framing.get("status") not in ("specified", "inherited", "variable"):
        return []
    layout_value = layout.get("value") if layout.get("status") in ("specified", "inherited", "variable") else None
    layout_value = layout_value if isinstance(layout_value, dict) else {}
    value = framing.get("value")
    scopes = _scopes(scene)
    # A whole-body height target needs the body's lower endpoint. A back
    # view, covered hands, or hidden facial features are not body crops.
    essential = _CROP_ENDPOINTS["full"]
    owners = {path.split(".")[1] if path.startswith("subjects.") else "main"
              for path in fields if path.startswith(("subjects.", "character."))}
    hidden_parts = {actor: explicit_body_part_exclusions(scene, actor) for actor in owners}
    excluded = {actor for actor, parts in hidden_parts.items() if parts & essential}
    prose = value.get("description") if isinstance(value, dict) else value
    # An unowned global shot label may describe the near subject while a
    # separate distant actor remains a complete figure. Only attribute the
    # crop when its owner is unambiguous in this frame.
    visible_owners = {actor for actor in owners if scopes.get(actor, {}).get("mode") != "offscreen"}
    partial_owner = (next(iter(visible_owners)) if len(visible_owners) == 1
                     and (typed_partial_shot(value) or explicit_partial_shot(prose)) else None)
    issues = _figure_containment_issues(layout_value, scopes, owners)
    full_actors = set()
    controls = layout_value.get("controls", {})
    bindings = controls.get("bindings", {}) if isinstance(controls, dict) else {}
    for index, anchor in enumerate(layout_value.get("anchors", [])):
        binding = bindings.get(anchor["id"], "") if isinstance(bindings, dict) else ""
        entity = binding.removeprefix("reflection:") if isinstance(binding, str) else ""
        actor = entity.removeprefix("subject:") if entity.startswith("subject:") else anchor.get("subject")
        mode = scopes.get(actor, {}).get("mode")
        if not full_figure({**anchor, "subject": actor}):
            # A named close crop protects its actual silhouette, not all
            # anatomy: eyes, an unrelated hand or legs may still be hidden.
            crop = ("face" if _face_crop_anchor(anchor) else
                    {"人物上半身": "half", "人物大腿以上": "three_quarter", "人物头肩":"head_shoulders"}.get(anchor.get("role")))
            if (actor in owners and mode != "offscreen" and anchor.get("keep", True)
                    and crop is not None and (_CROP_ENDPOINTS[crop] & hidden_parts[actor] or
                        not _scope_supports_crop(scopes.get(actor, {}), crop))):
                issues.append({"code": "FIGURE_SCOPE_CONFLICT", "severity": "error",
                               "path": f"fields.layout.value.anchors.{index}",
                               "message": "人物裁切锚点与其必保的面部或躯干出画要求冲突，请调整出画要求或重新选择取景锚点。"})
            continue
        # Whole-subject offscreen is a projection. Canonical visibility
        # checks explicit contradictions; historical anchors are omitted
        # without deleting author layout, references or locks.
        if mode == "offscreen":
            continue
        binding = bindings.get(anchor["id"], "") if isinstance(bindings, dict) else ""
        if not isinstance(binding, str) or not binding.startswith("reflection:"):
            if actor in full_actors:
                issues.append({"code":"FIGURE_DUPLICATE_ANCHOR", "severity":"error",
                               "path":f"fields.layout.value.anchors.{index}",
                               "message":"同一实体只能有一个完整人物框；独立倒影必须明确绑定。"})
            full_actors.add(actor)
        if mode == "partial" or actor in excluded or actor == partial_owner:
            issues.append({"code": "FIGURE_SCOPE_CONFLICT", "severity": "error",
                           "path": f"fields.layout.value.anchors.{index}",
                           "message": "全身必保锚点与同一主体的局部取景或出画要求冲突，请调整出画要求，或改为允许相应裁切的景别并重新选择锚点。"})
    # A current explicit crop remains authoritative when there is no
    # layout, or its layout does not contain a matching body anchor.
    # Unowned crops and raw exclusions must not be guessed for another
    # actor. Preserve the anchor-origin diagnostic when already present.
    if len(visible_owners) == 1 and (crop := _framing_crop(value)) is not None:
        actor = next(iter(visible_owners))
        if (not any(i["code"] == "FIGURE_SCOPE_CONFLICT" for i in issues)
                and (_CROP_ENDPOINTS[crop] & hidden_parts[actor] or
                     not _scope_supports_crop(scopes.get(actor, {}), crop))):
            issues.append({"code": "FIGURE_SCOPE_CONFLICT", "severity": "error",
                           "path": "fields.framing",
                           "message": "明确景别需保护的身体端点与出画要求冲突，请调整出画要求或改为相容的景别。"})
    # A new crop diagnostic must not erase the existing precise contact
    # diagnostic when strict validation stops before the goal guard. Reuse
    # the same checker, not a second chin-rest interpretation.
    if any(row["code"] == "FIGURE_SCOPE_CONFLICT" for row in issues):
        from .portrait_motion import check_chin_rest_contact
        def contact_issue(code, path, text, start, end, message):
            issues.append({"code": code, "severity": "error", "path": "goal",
                           "related_path": path, "source_span": [start, end],
                           "source_text": text, "message": message})
        if isinstance(scene.get("goal"), str):
            check_chin_rest_contact(scene, contact_issue)
    return issues


# A narrow literal fallback for existing single-person briefs without boxes.
_HEIGHT = re.compile(r"(?:^|[，。；])人物(?:从头到脚|全身)(?:只|仅|约)?占画高\s*(\d{1,2}(?:\.\d+)?)\s*%(?=\s*[，。；]|\s*$)")


def literal_scale(framing):
    if isinstance(framing, str) and len(matches := _HEIGHT.findall(_affirmative_view(framing))) == 1:
        height = float(matches[0]) / 100
        if .01 <= height <= .2:
            return _scale(height)
    return None
