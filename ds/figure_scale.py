"""Shared full-figure targets for visible layout prose and manual review."""
import re

from .core.literal_text import _unquoted_characters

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
    from .shot_semantics import TYPED_SHOTS
    from .wardrobe_facts import _SHOTS
    from .scene_templates import _FULL_FIGURE_INCOMPATIBLE

    text = value.strip().casefold()
    shot = TYPED_SHOTS.get(text)
    if shot is not None:
        return shot in ("head", "half", "three_quarter")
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


def figure_scope_conflicts(scene):
    """Whole-figure targets cannot coexist with an affirmative partial crop."""
    from .frame_visibility import _scopes, explicit_body_part_exclusions

    fields = scene["fields"]
    layout = fields.get("layout", {})
    framing = fields.get("framing", {})
    if layout.get("status") not in ("specified", "inherited", "variable"):
        return []
    if framing.get("status") not in ("specified", "inherited", "variable"):
        return []
    if not isinstance(layout.get("value"), dict):
        return []
    value = framing.get("value")
    scopes = _scopes(scene)
    # A whole-body height target needs the body's lower endpoint. A back
    # view, covered hands, or hidden facial features are not body crops.
    essential = {"head", "feet", "left_foot", "right_foot", "left_knee", "right_knee", "torso"}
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
    issues = []
    full_actors = set()
    controls = layout["value"].get("controls", {})
    bindings = controls.get("bindings", {}) if isinstance(controls, dict) else {}
    for index, anchor in enumerate(layout["value"].get("anchors", [])):
        actor = anchor.get("subject")
        mode = scopes.get(actor, {}).get("mode")
        if not full_figure(anchor):
            # A named close crop protects its actual silhouette, not all
            # anatomy: eyes, an unrelated hand or legs may still be hidden.
            required = ({"head", "face"} if anchor.get("role") == "面部" else
                        {"head", "torso"} if anchor.get("role") in ("人物上半身", "人物大腿以上") else set())
            if (actor in owners and mode != "offscreen" and anchor.get("keep", True)
                    and required & hidden_parts[actor]):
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
    return issues


# A narrow literal fallback for existing single-person briefs without boxes.
_HEIGHT = re.compile(r"(?:^|[，。；])人物(?:从头到脚|全身)(?:只|仅|约)?占画高\s*(\d{1,2}(?:\.\d+)?)\s*%(?=\s*[，。；]|\s*$)")


def literal_scale(framing):
    if isinstance(framing, str) and len(matches := _HEIGHT.findall(_affirmative_view(framing))) == 1:
        height = float(matches[0]) / 100
        if .01 <= height <= .2:
            return _scale(height)
    return None
