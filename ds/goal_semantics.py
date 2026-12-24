"""Final-frame guard for provable goal claims, not unrestricted prose semantics."""
from __future__ import annotations

import re
from typing import Any

from .goal_claims import control_value, equivalent, goal_claims, goal_pieces
from .shot_semantics import TYPED_SHOTS

# Contradict only unambiguously exclusive known shot scopes. A wide or medium
# view may contain a whole subject; their wording alone cannot prove otherwise.
_SHOT_CONFLICTS = {frozenset(pair) for pair in (
    ("全身", "半身"), ("全身", "面部特写"), ("全身", "大特写"),
    ("半身", "面部特写"), ("半身", "大特写"),
    ("全景", "面部特写"), ("全景", "大特写"),
    ("远景", "面部特写"), ("远景", "大特写"),
)}
_ANGLE_GROUPS = {"平视": "level", "仰拍": "up", "轻微仰拍": "up",
                 "俯拍": "down", "轻微俯拍": "down", "顶视": "down"}
_DIRECTIONS = {
    "左侧": (-1, 0), "左方": (-1, 0), "左边": (-1, 0),
    "右侧": (1, 0), "右方": (1, 0), "右边": (1, 0),
    "上方": (0, 1), "下方": (0, -1),
    "左上方": (-1, 1), "左下方": (-1, -1),
    "右上方": (1, 1), "右下方": (1, -1),
    # Exact registered offscreen target IDs, not arbitrary literal names.
    "offscreen:left": (-1, 0), "offscreen:right": (1, 0),
    "offscreen:up": (0, 1), "offscreen:down": (0, -1),
}
_SHOT_CLASS_WORD = {"full": "全身", "half": "半身", "head": "面部特写"}
_FACE_PARTS = ("face", "eyes", "left_eye", "right_eye", "brows", "nose", "mouth")
_PARTS = {"正脸": "face", "面部": "face", "脸部": "face",
          "双眼": "eyes", "双目": "eyes", "双手": "hands", "双脚": "feet",
          "披肩散发": "hair", "头发": "hair", "发型": "hair",
          "服装": "clothing", "整件服装": "clothing", "全身": "all"}
_PART_TERM = r"(?:完整)?(?:" + "|".join(map(re.escape, _PARTS)) + r")"
_VISIBLE = re.compile(
    r"(?:(?:同一位|这位|一位)?(?:女性|女生|女子|男性|男生|男子|人物|主体)(?:的)?)?"
    r"(?P<parts>" + _PART_TERM + r"(?:(?:和|与|及|、)" + _PART_TERM + r")*)"
    r"(?:都|均)?(?:清楚可见|清晰可见|完整可见|完整出现|完整入画|可见|出现|入画|出镜)"
)
_TWO_VISIBLE = re.compile(r"(?:两个主体|两位人物|两名人物|两个人|双人)(?:同时|都|均)(?:出镜|入画|可见)")


def _shot(value: str) -> str:
    term = re.sub(r"^(?:单人|双人|人物|拍摄)", "", value)
    return _SHOT_CLASS_WORD.get(TYPED_SHOTS.get(term), term)


def _framing_value(entry: dict) -> str | None:
    value = control_value("framing", entry)
    if value is not None:
        return value
    raw = entry.get("value")
    if entry.get("status") not in ("specified", "inherited", "variable"):
        return None
    from .intent_planner import _SHOT_CLAUSE

    def declared_shot(text):
        if not isinstance(text, str):
            return None
        if text.strip() in TYPED_SHOTS:
            return _shot(text.strip())
        # An explicit opening shot label may be followed by descriptive
        # details, e.g. "竖幅单人半身，保留近侧眼". Do not scan later prose
        # for a shot term such as 半身裙 or text on a poster.
        match = re.match(r"(?:横幅|竖幅)?(?P<shot>" + _SHOT_CLAUSE + r")\s*(?=$|[，,；;。])", text.strip())
        return _shot(match["shot"]) if match else None

    if isinstance(raw, str):
        return declared_shot(raw)
    if not isinstance(raw, dict):
        return None
    exact = {shot for key in ("shot", "shot_size", "scale", "kind", "setting", "description")
             if (shot := declared_shot(raw.get(key))) is not None}
    controls = raw.get("controls")
    if isinstance(controls, dict):
        exact.update(shot for key in ("shot", "shot_size", "scale")
                     if isinstance(controls.get(key), str)
                     and controls[key] in TYPED_SHOTS
                     and (shot := declared_shot(controls[key])) is not None)
    return next(iter(exact)) if len(exact) == 1 else None


def _hair_conflict(a: str, b: str) -> bool:
    if (a == "光头") != (b == "光头"):
        return True
    short, long = {"寸头", "短发"}, {"长发", "披肩散发", "黑色长发", "金色长发"}
    arranged = {"高马尾", "低马尾", "马尾", "盘发", "发髻"}
    return ((a in short and b in long) or (b in short and a in long)
            or (a == "披肩散发" and b in arranged) or (b == "披肩散发" and a in arranged))


def _gaze_conflict(a: str, b: str) -> bool:
    if a == b:
        return False
    if a in _DIRECTIONS and b in _DIRECTIONS:
        return any(x * y < 0 for x, y in zip(_DIRECTIONS[a], _DIRECTIONS[b]))
    # Camera position relative to a left/right direction is not known.
    if a in _DIRECTIONS or b in _DIRECTIONS:
        return False
    # Explicit direct lens gaze vs another declared target are distinct.
    return a == "camera:lens" or b == "camera:lens"


def _conflicts(claim, entry: dict) -> bool:
    path, wanted = claim.path, claim.value
    actual = _framing_value(entry) if path == "framing" else control_value(path, entry)
    if path == "camera.angle" and actual is None and isinstance(entry.get("value"), str):
        actual = {"从远处略高的位置俯看": "俯拍", "低机位略向上仰拍": "仰拍",
                  "高机位斜俯视，展开地面层次": "俯拍", "低机位仰拍": "仰拍",
                  "高机位俯拍": "俯拍"}.get(entry["value"])
    if actual is None:
        return False
    if path == "aspect_ratio":
        if not equivalent(path, wanted, actual):
            return True
        if not re.fullmatch(r"[1-9]\d{0,5}:[1-9]\d{0,5}", wanted):
            return False
        w, h = map(int, wanted.split(":"))
        return ("横幅" in claim.token and w <= h) or ("竖幅" in claim.token and w >= h)
    if path == "camera.lens_mm":
        return wanted != actual
    if path == "framing":
        return frozenset((_shot(wanted), _shot(actual))) in _SHOT_CONFLICTS
    if path == "camera.angle":
        return (wanted in _ANGLE_GROUPS and actual in _ANGLE_GROUPS
                and _ANGLE_GROUPS[wanted] != _ANGLE_GROUPS[actual])
    if path.endswith(".hair"):
        return _hair_conflict(wanted, actual)
    if path.endswith(".gaze"):
        return _gaze_conflict(wanted, actual)
    return False


def goal_literal_issues(scene: dict) -> list[dict[str, Any]]:
    """Check only complete recognized goal controls against validated facts.

    Call after structure and visibility checks, for a final strict/delivery
    frame. An intermediate method selection may temporarily differ from an
    explicit new purpose before the rest of a composition is applied.
    """
    from .intent_planner import _owners
    from .frame_visibility import _scopes, subject_part_visible
    fields = scene["fields"]
    pieces = goal_pieces(scene)
    if not pieces:
        return []
    issues = []
    seen = set()
    claims = goal_claims(scene, pieces=pieces)

    def add(code, path, text, start, end, detail):
        key = (code, path, start, end)
        if key in seen:
            return
        seen.add(key)
        issues.append({"severity": "error", "code": code, "path": "goal", "related_path": path,
                       "source_span": [start, end], "source_text": text, "message": detail})

    # Compare standalone, unquoted instructions to the final geometry.
    # A multi-person frame does not establish which figure a bare claim names.
    from .figure_scale import full_figure
    from .global_layout_controls import layout_for_global_prompt

    if len(_owners(scene)) == 1 and "layout" in fields:
        framing = _framing_value(fields.get("framing", {}))
        if framing in ("半身", "面部特写"):
            for start, text in pieces:
                if (re.fullmatch(r"人物(?:全身|从头到脚)?(?:只|仅)?占画高[0-9]{1,3}(?:[.][0-9]+)?%", text)
                        or (framing == "半身" and re.fullmatch(r"(?:只拍|仅拍|只要)?(?:面部特写|脸部特写|大特写)", text))
                        or (framing == "面部特写" and re.fullmatch(r"(?:只拍|仅拍|只要)?半身(?:人像)?", text))
                        or re.fullmatch(r"(?:只拍|仅拍|只要)?全身(?:人像)?", text)):
                    add("GOAL_LITERAL_CONFLICT", "framing", text, start, start+len(text),
                        f"目标「{text}」与当前裁切「{framing}」冲突。")
        anchors = [a for a in layout_for_global_prompt(scene).get("anchors", []) if full_figure(a)]
        if len(anchors) == 1:
            x, _, width, height = anchors[0]["box"]
            center = x + width / 2
            for start, text in pieces:
                ratio = re.fullmatch(r"人物(?:全身|从头到脚)?(?:只|仅)?占画高([0-9]{1,3}(?:[.][0-9]+)?)%", text)
                if (re.fullmatch(r"(?:只拍|仅拍|只要)?(?:面部特写|脸部特写|大特写|半身|半身人像)|(?:不要|禁止|不拍)全身", text)
                        or (text in ("人物居中", "主体居中", "人物位于中轴") and abs(center-.5) > .03)
                        or (ratio and abs(float(ratio[1])/100-height) > .0050001)):
                    add("GOAL_LITERAL_CONFLICT", "layout", text, start, start+len(text),
                        f"目标「{text}」与全身框冲突，当前中心距左边{center:.1%}，人物占画高{height:.1%}。")

    for claim in claims:
        entry = fields.get(claim.path, {})
        if _conflicts(claim, entry):
            add("GOAL_LITERAL_CONFLICT", claim.path, claim.token, claim.start, claim.end,
                f"goal 中的明确控制「{claim.phrase}」与 {claim.path} 当前值冲突；请一次明确修订目标或字段，不会自动改锁。")

    scopes = _scopes(scene)
    owners = _owners(scene)
    actors = ["main" if owner == "character." else owner for owner in owners]

    def visible_parts(actor, parts):
        expanded = {item for part in parts for item in
                    (("face", "torso", "feet") if part == "all" else (part,))}
        return all(subject_part_visible(scene, actor, part) for part in expanded)

    def scope_issue(text, start, end):
        add("GOAL_LITERAL_SCOPE_CONFLICT", "framing", text, start, end,
            f"goal 明确要求「{text}」，但本镜主体或部位已声明在画外；请修订目标或可见范围。")

    if len(actors) == 1:
        actor = actors[0]
        for start, piece in pieces:
            if match := _VISIBLE.fullmatch(piece):
                part_words = re.split(r"和|与|及|、", match["parts"])
                parts = [_PARTS[word.removeprefix("完整")] for word in part_words]
                if not visible_parts(actor, parts):
                    scope_issue(piece, start, start + len(piece))
        for claim in claims:
            if claim.path != "framing":
                continue
            shot = _shot(claim.value)
            if shot == "全身" and not visible_parts(actor, ["all"]):
                scope_issue(claim.phrase, claim.start, claim.end)
            elif shot == "面部特写" and not any(subject_part_visible(scene, actor, part) for part in _FACE_PARTS):
                # A detail crop may include just eyes or one facial feature.
                # Only a completely absent face region proves a contradiction.
                scope_issue(claim.phrase, claim.start, claim.end)
    elif scene.get("profile") == "portrait" and len(actors) == 2:
        if any(scopes.get(actor, {}).get("mode") == "offscreen" for actor in actors):
            for start, piece in pieces:
                if _TWO_VISIBLE.fullmatch(piece):
                    scope_issue(piece, start, start + len(piece))
            for claim in claims:
                if claim.path == "framing" and claim.value.startswith("双人"):
                    scope_issue(claim.phrase, claim.start, claim.end)
    return issues
