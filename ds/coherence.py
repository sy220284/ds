"""Deterministic checks for explicit cross-field art direction.

This is not a prose interpreter. It checks an optional exact-value style policy,
a small vocabulary of unequivocal whole-image declarations, and literal
must/forbidden placement pairs. It never rewrites or scores a SceneSpec.
"""

from __future__ import annotations

from collections.abc import Iterator
from math import isfinite
import re
from typing import Any

from .explicit_visibility import validate_explicit_visibility
from .eastern_composition import validate_eastern_composition
from .composition_guards import composition_guard_schema, validate_composition_guards

__all__ = ["coherence_schema", "validate_coherence"]

_ACTIVE = ("specified", "inherited", "variable")
_PATH = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9][a-z0-9_-]*)*")
_COLOR_FIELDS = ("style", "palette", "aesthetics", "light", "post", "negative", "grading")
_PLACEMENT_FIELDS = ("composition", "framing", "occlusion", "negative")
_WHOLE_FRAME = r"(?:全画面|全图|整幅画面|整幅图|整张照片|最终成片|成片)"
_CHOICE = r"(?:必须)?(?:只用|仅用|采用|使用|保持|呈现|为)?"
_MONO = (
    re.compile(r"(?:纯黑白|纯灰阶|无彩色灰阶)(?:摄影|影像|画面|照片|成片)?"),
    re.compile(r"(?:黑白|灰阶)摄影"),
    re.compile(_WHOLE_FRAME + _CHOICE + r"(?:纯?黑白(?:灰阶|影像|画面|摄影)?|纯?灰阶|黑白灰|无彩色(?:灰阶)?)"),
    re.compile(_WHOLE_FRAME + r"(?:不得|禁止|不允许|不)(?:出现|加入|使用)(?:任何)?彩色"),
)
# Distinct chromatic declarations imply visible hue, but not necessarily
# one another. E.g. a full-color photo need not be highly saturated.
_CHROMA = {
    "full_color": (
        re.compile(r"全彩(?:照片|摄影|画面|影像|成片)?"),
        re.compile(_WHOLE_FRAME + _CHOICE + r"全彩(?:画面|影像|配色|照片)?"),
    ),
    "multicolor": (re.compile(_WHOLE_FRAME + _CHOICE + r"明确多彩(?:配色|画面)?"),),
    "high_saturation_multicolor": (re.compile(
        _WHOLE_FRAME + _CHOICE + r"高饱和(?:度)?(?:的)?多彩(?:配色|颜色|色彩|画面)?"),),
    "high_saturation": (re.compile(
        _WHOLE_FRAME + _CHOICE + r"高饱和(?:度)?(?:的)?(?:鲜艳|彩色)?(?:配色|颜色|色彩|画面)?"),),
}
_STRUCTURED_COLOR = {
    "black_and_white": "mono",
    "grayscale": "mono",
    "full_color": "full_color",
}
_MEDIUM_FIELDS = ("style", "aesthetics", "post")
_MEDIUM_NAMES = {"photography": "实拍摄影", "illustration": "手绘插画", "3d": "三维渲染"}
_MEDIUM_WORDS = {
    "photography": r"(?:实拍摄影|真实摄影|实拍照片)",
    "illustration": r"(?:手绘插画|手绘绘画|平面插画)",
    "3d": r"(?:三维渲染|3D渲染|(?i:CG)(?:渲染|图像)?)",
}
_EXCLUSIVE = r"(?:仅(?:采用|使用|保留)?|只(?:用|采用|允许|保留)|只能(?:采用|使用))"
_MEDIUM_RULES = {
    mode: re.compile(r"(?:纯|" + _WHOLE_FRAME + _EXCLUSIVE + r")" + word + r"(?:画面|成片)?")
    for mode, word in _MEDIUM_WORDS.items()
}
_GRAY_RULE = "atl-06-b5a77a947e00"
_SPLIT_RULE = "atl-06-c3ca280ef77e"
_GRADING_RULE = "ds-aesthetic-colour-treatment"
# The following entries explicitly introduce hues, not just tonal contrast.
_COLORED_GRADING = re.compile(
    r"采用(?:阴影偏青、受光暖橙|浓郁绿红与深阴影|冷蓝紫与少量霓虹点色)"
    r"，整体影响约(?P<strength>[0-9]{1,3})%"
)
# This narrow, affirmative whole-frame statement from the author is distinct
# from a grayscale foundation with a local color highlight.
_NO_LOCAL_MONO = re.compile(
    _WHOLE_FRAME + _CHOICE + r"(?:中性)?(?:黑白灰阶|黑白|灰阶)，"
    r"(?:没有|不保留|不允许)局部彩色(?:，.*)?"
)

_QUOTES = {"“": "”", "‘": "’", "「": "」", "『": "』", "《": "》", '"': '"', "'": "'", "`": "`"}
_BRACKETS = {"（": "）", "【": "】", "(": ")", "[": "]", "{": "}"}
_ZONE_ALIASES = {"中心": "中央", "左边": "左侧", "右边": "右侧"}
_ZONE = r"(?P<zone>左上角|右上角|左下角|右下角|左侧|右侧|左边|右边|中央|中心|上方|下方|中)"
_ENTITY = r'(?P<entity>[\w-]{1,18}|「[^「」。！？；]{1,28}」|“[^“”。！？；]{1,28}”|"[^"。！？；]{1,28}")'
_ZONE_PAIR = re.compile(
    _ENTITY + r"\s*(?P<modality>必须|务必|不得|禁止|不允许)\s*(?:出现在|位于|处于|在)\s*画面" + _ZONE
)
_FRAME_PAIR = re.compile(
    _ENTITY + r"\s*(?P<modality>必须|务必|不得|禁止|不允许)\s*(?:完整)?(?:入画|进入画面|出现在画面)"
)
_FORBID_FIRST_ZONE = re.compile(
    r"(?P<modality>禁止|不允许)\s*" + _ENTITY + r"\s*(?:出现在|位于|处于|在)\s*画面" + _ZONE
)
_NEGATED = ("不", "无", "非", "莫", "另", "除", "仅", "尽量", "可以", "建议", "如果")


def coherence_schema() -> dict[str, Any]:
    """Describe v1 optional policy and conservative automatic checks."""
    return {
        "policy_keys": ["fixed"],
        "fixed": {
            "meaning": "声明本场景必须保留的已有字段值，如 style、palette、light；只比对不覆盖。",
            "shape": {"fixed": {"style": "自然纪实摄影"}},
            "comparison": "对象键序无关、数组次序有关、布尔值不同于数字；字段必须存在且有实际值。",
        },
        "automatic": [
            "明确整幅无彩与明确整幅彩色冲突；纯黑白不等于黑白基底配局部点色。",
            "带对应来源且指令仍存在的黑白明度、分裂互补及非零明确色偏调色方法可作为色彩证据。",
            "整幅成片被指定为两种不同的唯一制作媒介时冲突；有范围的混合媒介并不冲突。",
            "negative 中独立的整幅色彩模式是排除项，而非正向色彩声明；全彩、高饱和、多彩分别检查。禁止任何彩色时也与明确引入色相的已应用手法冲突。",
            "同一名称的物件在同一区域被明确要求出现、又明确禁止时冲突。",
            "明确禁止手机或倒影时，与已知手机标识或无歧义的入画句冲突；仅禁止实体不等同于禁止倒影。",
            "同一主体同时明确闭唇和露齿时冲突，仅校验结构化事实、少量无歧义短句和仍有效的注册露齿笑容。",
            "同一在画主体明确全散未扎与高束马尾、明确单人景别与注册全身／头肩景别互斥时冲突。",
            "单主体人像明确入画与仍有效的空镜注册手法冲突；仅保留角色记录不是人物入画证据。",
        ],
        "composition_readability": composition_guard_schema(),
        "structured_color_hint": {
            "scope": "whole_frame",
            "color_modes": sorted(_STRUCTURED_COLOR),
            "fields": list(_COLOR_FIELDS),
        },
        "structured_medium_hint": {
            "scope": "whole_frame",
            "render_medium": list(_MEDIUM_NAMES),
            "fields": list(_MEDIUM_FIELDS),
        },
        "boundary": "不推断自然语言同义关系，不把自然与人工混光、局部接色或冷暖搭配判成冲突。",
    }


def _issue(code: str, path: str, message: str, related_paths: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "severity": "error", "code": code, "path": path, "message": message,
        "related_paths": sorted(set(related_paths) - {path}),
    }


def _text(value: Any) -> bool:
    if type(value) is not str:
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _active(entry: Any) -> bool:
    return type(entry) is dict and entry.get("status") in _ACTIVE and "value" in entry


def _canonical_json(value: Any, depth: int = 0) -> Any:
    """Type-tag equality to avoid True == 1 and ignore JSON object key order."""
    if depth > 32:
        raise ValueError("JSON 嵌套超过 32 层。")
    kind = type(value)
    if value is None:
        return ("null",)
    if kind is bool:
        return "bool", value
    if kind is int or (kind is float and isfinite(value)):
        return "number", value
    if _text(value):
        return "string", value
    if kind is list:
        return "list", tuple(_canonical_json(item, depth + 1) for item in value)
    if kind is dict and all(_text(key) for key in value):
        return "object", tuple((key, _canonical_json(value[key], depth + 1)) for key in sorted(value))
    raise ValueError("须为有限数值或其他有效 UTF-8 JSON 数据。")


def _check_fixed(fields: dict, policy: Any) -> list[dict[str, Any]]:
    if policy is None:
        return []
    if type(policy) is not dict:
        return [_issue("COHERENCE_INVALID_POLICY", "coherence", "风格一致性须以对象声明。")]
    issues = []
    for key in policy.keys() - {"fixed"}:
        suffix = key if _text(key) and key else "<无效键>"
        issues.append(_issue("COHERENCE_UNKNOWN_POLICY_KEY", f"coherence.{suffix}", "只支持 fixed。"))
    fixed = policy.get("fixed", {})
    if type(fixed) is not dict:
        issues.append(_issue("COHERENCE_INVALID_FIXED", "coherence.fixed", "固定项须为字段路径到预期值的对象。"))
        return issues
    for key, expected in fixed.items():
        if not _text(key) or not _PATH.fullmatch(key):
            issues.append(_issue("COHERENCE_INVALID_FIXED_PATH", "coherence.fixed", "固定项须使用实际字段路径。"))
            continue
        policy_path = f"coherence.fixed.{key}"
        try:
            if expected is None:
                raise ValueError("固定项须填写明确的非空值。")
            expected_key = _canonical_json(expected)
        except ValueError as exc:
            issues.append(_issue("COHERENCE_INVALID_FIXED_VALUE", policy_path, str(exc), (key,)))
            continue
        entry = fields.get(key)
        if not _active(entry) or entry["value"] is None:
            issues.append(_issue(
                "COHERENCE_FIXED_UNRESOLVED", policy_path,
                f"固定项 {key} 尚无有效值；请补齐，而不是让编译器猜测。", (key,),
            ))
            continue
        try:
            agrees = _canonical_json(entry["value"]) == expected_key
        except ValueError:
            agrees = False
        if not agrees:
            issues.append(_issue(
                "COHERENCE_FIXED_MISMATCH", policy_path,
                f"字段 {key} 与声明的固定值不一致；请改正字段，或明确更新风格基准。", (key,),
            ))
    return issues


def _descriptions(value: Any) -> Iterator[str]:
    """Only inspect direct descriptive text, not arbitrary nested keys or labels."""
    if _text(value):
        yield value
    elif type(value) is list:
        yield from (item for item in value if _text(item))
    elif type(value) is dict and _text(value.get("description")):
        yield value["description"]


def _clauses(text: str) -> Iterator[str]:
    """Split only definite top-level prose boundaries, not quoted signs or titles."""
    start = 0
    quote = ""
    escaped = False
    brackets: list[str] = []
    for index, char in enumerate(text):
        if quote:
            if char == quote and not escaped:
                quote = ""
            escaped = char == "\\" and not escaped
            continue
        if char == "'" and 0 < index < len(text) - 1 and (
            text[index - 1].isascii() and text[index - 1].isalnum()
            and text[index + 1].isascii() and text[index + 1].isalnum()
        ):
            continue
        if char in _QUOTES:
            quote = _QUOTES[char]
        elif brackets and char == brackets[-1]:
            brackets.pop()
        elif char in _BRACKETS:
            brackets.append(_BRACKETS[char])
        elif not brackets and char in "。；！？!?;\n":
            if char not in "？?" and (clause := text[start:index].strip()):
                yield clause  # Questions are not affirmative declarations.
            start = index + 1
    if (clause := text[start:].strip()):
        yield clause


# Local color/exclusion semantics use the same complete, source-qualified
# recipe evidence as append/region validation. Raw prose is not a witness.
_NEUTRAL_POST = {"中性白", "中性灰", "不引入色偏"}
_POST_EXCLUSION_PREFIX = (r"(?:不要|禁止|避免|排除|不得|不许|无|不添加|不使用|不做|不加)?"
                          r"(?:再)?(?:出现|加入|添加|使用|保留|呈现|生成)?(?:任何|局部)?")
_POST_EXCLUSIONS = {
    "ds-post-film-edge-leak": r"(?:漏光|成像漏光)",
    "ds-post-local-colour-mist": r"(?:彩雾|雾感|雾色|成像雾感|彩色雾感)",
    "ds-post-retro-edge-falloff": r"(?:暗角|边缘衰减|复古成像边缘衰减)",
}


def _registered_post_effects(entry: Any) -> set[tuple[str, str]]:
    from .post_method_contract import POST_RECIPES, RETRO, post_recipe_parameters
    found = set()
    for identity in POST_RECIPES:
        params, complete = post_recipe_parameters(entry, identity)
        if complete:
            key = "color_shift" if identity == RETRO else "tint"
            found.update((identity, row[key]) for row in params)
    return found


def _excluded_atoms(fields: dict) -> list[str]:
    negative = fields.get("negative")
    if not _active(negative):
        return []
    # A negative-field atom is an exclusion; do not confuse a question,
    # quoted title, or a longer request limiting just a local consequence
    # (e.g. "不要漏光遮住眼睛") with a ban on the effect itself.
    from .author_facts import scoped_clauses
    return [clause.strip() for text in _descriptions(negative["value"])
            for _, clause, uncertain in scoped_clauses(text) if not uncertain]


def _check_post_exclusions(fields: dict) -> list[dict[str, Any]]:
    effects = _registered_post_effects(fields.get("post"))
    if not effects:
        return []
    forbidden = _excluded_atoms(fields)
    issues = []
    for method, tint in sorted(effects):
        pattern = _POST_EXCLUSIONS[method]
        if method == "ds-post-local-colour-mist" and tint == "低饱和暗红":
            pattern = r"(?:" + pattern + r"|红雾|暗红雾感|红朦雾感)"
        if any(re.fullmatch(_POST_EXCLUSION_PREFIX + pattern, clause) for clause in forbidden):
            issues.append(_issue("COHERENCE_POST_EXCLUSION_CONFLICT", "post",
                                 "已应用成像效果与作者明确排除项冲突；请保留排除项并移除该手法：" + method,
                                 ("post", "negative")))
    return issues


# Exact whole-frame terms, not quoted mentions or scoped object colors.
_ENGLISH_COLOR = {
    "mono": re.compile(r"(?:pure\s+)?(?:monochrome|gr[ae]yscale|black[- ]and[- ]white)(?:\s+(?:photography|photo|image|frame))?", re.I),
    "full_color": re.compile(r"full[- ]colou?r(?:\s+(?:photography|photo|image|frame))?", re.I),
}
_COLOR_EXCLUSION_PREFIX = re.compile(
    r"^(?:不要|禁止|避免|排除|不得|不许|勿|不使用|不采用|不保留|no\s+|avoid\s+|exclude\s+|not\s+)", re.I
)


def _literal_color(clause: str, *, exclusion: bool = False) -> set[str]:
    clause = clause.strip().removesuffix(".").rstrip()
    if exclusion:
        clause = _COLOR_EXCLUSION_PREFIX.sub("", clause.strip(), count=1).strip()
    compact = "".join(clause.split())
    found = set()
    # A complete explicit ban on color names the excluded chroma mode
    # even inside negative (as opposed to the banned look "monochrome").
    if exclusion and _MONO[-1].fullmatch(compact):
        return {"no_color"}
    # The final mono pattern describes absence of color as an affirmative
    # whole-frame instruction, not a look named in the negative field.
    if any(rule.fullmatch(compact) for rule in (_MONO[:-1] if exclusion else _MONO)) or (
            not exclusion and _NO_LOCAL_MONO.fullmatch(compact)):
        found.add("mono")
    found.update(mode for mode, rules in _CHROMA.items()
                 if any(rule.fullmatch(compact) for rule in rules))
    # Conjunctive affirmative facts imply each component. A conjunctive
    # exclusion doesn't ban either component independently.
    if not exclusion and "high_saturation_multicolor" in found:
        found.update(("high_saturation", "multicolor"))
    found.update(mode for mode, rule in _ENGLISH_COLOR.items() if rule.fullmatch(clause.strip()))
    return found


def _color_declarations(entry: dict, *, exclusion: bool = False) -> set[str]:
    value = entry["value"]
    found = set()
    if type(value) is dict and "scope" in value:
        if value["scope"] != "whole_frame":
            return found
        mode = value.get("color_mode")
        if type(mode) is str and mode in _STRUCTURED_COLOR:
            found.add(_STRUCTURED_COLOR[mode])
    for text in _descriptions(value):
        for clause in _clauses(text):
            found.update(_literal_color(clause, exclusion=exclusion))
    return found


def _color_modes(entry: dict, path: str) -> set[tuple[str, str]]:
    if path == "negative":
        return set()  # Exclusions are not affirmative color witnesses.
    value = entry["value"]
    # Existing affirmative checks intentionally operate on the broader hue
    # evidence class. Exclusions use precise declarations separately.
    found = {("mono" if mode == "mono" else "chroma", "")
             for mode in _color_declarations(entry)}
    descriptions = [clause for text in _descriptions(value) for clause in _clauses(text)]

    # A bare label or stale method ID is not evidence: require the recognizable
    # active instruction generated by that known rule as well as its provenance.
    source = entry.get("source")
    if _text(source):
        parts = {item.strip() for item in source.split(" + ")}
        if path == "grading" and f"method:{_GRADING_RULE}" in parts and any(
            (match := _COLORED_GRADING.fullmatch(begin)) and 0 < int(match["strength"]) <= 100
            and follow.startswith("优先保护") and "不同材质的反光和透光差异" in follow
            for begin, follow in zip(descriptions, descriptions[1:])
        ):
            found.add(("chroma", _GRADING_RULE))
        # Explicit non-neutral regional effects conflict with whole-frame
        # no-colour declarations; neutral alternatives remain independent.
        if path == "post":
            found.update(("chroma", method) for method, tint in _registered_post_effects(entry)
                         if tint not in _NEUTRAL_POST)
        if path == "palette" and f"method:{_GRAY_RULE}" in parts and any(
            part.startswith("去掉可见色相，让暗区落在约") and "灰度" in part for part in descriptions
        ):
            found.add(("mono", _GRAY_RULE))
        if path == "palette" and f"method:{_SPLIT_RULE}" in parts and any(
            begin.startswith("选色轮") and "为主色" in begin and "有效有色面积" in begin
            and follow.startswith("以主色的对宫为中心") and "落两支辅色" in follow
            for begin, follow in zip(descriptions, descriptions[1:])
        ):
            found.add(("chroma", _SPLIT_RULE))
    return found


def _check_color(fields: dict) -> list[dict[str, Any]]:
    found: dict[str, set[tuple[str, str]]] = {"mono": set(), "chroma": set()}
    for path in _COLOR_FIELDS:
        entry = fields.get(path)
        if not _active(entry):
            continue
        for mode, method in _color_modes(entry, path):
            found[mode].add((path, method))
    negative = fields.get("negative")
    excluded = _color_declarations(negative, exclusion=True) if _active(negative) else set()
    exclusions = []
    for mode in sorted(excluded):
        # Absolute absence of hue conflicts with every proven chromatic
        # witness, including complete non-neutral source-qualified recipes.
        # A narrower excluded look only conflicts with matching declarations.
        if mode == "no_color":
            witnesses = found["chroma"]
        elif mode == "mono":
            witnesses = found["mono"]
        else:
            witnesses = {(path, "") for path, method in found["chroma"] if not method
                         and mode in _color_declarations(fields[path])}
        paths = sorted({path for path, _ in witnesses})
        if paths:
            methods = sorted({method for _, method in witnesses if method})
            hint = f"涉及已应用手法：{'、'.join(methods)}。" if methods else ""
            message = ("已明确禁止整幅任何彩色，又指定可见色相；请统一成片色彩要求。"
                       if mode == "no_color" else
                       "已明确指定整幅色彩模式，又将同一模式列为排除项；请统一成片色彩要求。")
            exclusions.append(_issue(
                "COHERENCE_COLOR_CONFLICT", "palette" if "palette" in paths else paths[0],
                message + hint,
                (*paths, "negative"),
            ))
    if not found["mono"] or not found["chroma"]:
        return exclusions
    paths = sorted({path for groups in found.values() for path, _ in groups})
    origin = "palette" if "palette" in paths else paths[0]
    methods = sorted({method for groups in found.values() for _, method in groups if method})
    hint = f"涉及已应用手法：{'、'.join(methods)}。" if methods else ""
    return exclusions + [_issue(
        "COHERENCE_COLOR_CONFLICT", origin,
        "同一成片同时要求整幅黑白／灰阶和明确的彩色配色或调色；请统一色彩方向，或改用不引入色相的影调处理。"
        + hint,
        tuple(paths),
    )]


def _check_medium(fields: dict) -> list[dict[str, Any]]:
    matches: dict[str, set[str]] = {}
    for path in _MEDIUM_FIELDS:
        entry = fields.get(path)
        if not _active(entry):
            continue
        value = entry["value"]
        if type(value) is dict and value.get("scope") == "whole_frame":
            mode = value.get("render_medium")
            if type(mode) is str and mode in _MEDIUM_NAMES:
                matches.setdefault(mode, set()).add(path)
        for text in _descriptions(value):
            for clause in _clauses(text):
                compact = "".join(clause.split())
                for mode, rule in _MEDIUM_RULES.items():
                    if rule.fullmatch(compact):
                        matches.setdefault(mode, set()).add(path)
    forbidden = _excluded_atoms(fields)
    excluded = [_issue("COHERENCE_MEDIUM_EXCLUSION_CONFLICT", "style" if "style" in paths else sorted(paths)[0],
                       f"已声明整幅{_MEDIUM_NAMES[mode]}与作者明确排除的同一媒介冲突；请保留排除项并改选媒介。",
                       tuple(sorted(paths | {"negative"})))
                for mode, paths in matches.items()
                if any(re.fullmatch(_POST_EXCLUSION_PREFIX + _MEDIUM_WORDS[mode], clause, re.IGNORECASE)
                       for clause in forbidden)]
    if len(matches) < 2:
        return excluded
    paths = sorted(set().union(*matches.values()))
    origin = "style" if "style" in paths else paths[0]
    values = "、".join(label for mode, label in _MEDIUM_NAMES.items() if mode in matches)
    return excluded + [_issue(
        "COHERENCE_MEDIUM_CONFLICT", origin,
        f"同一幅成片同时把{values}指定为唯一的整幅制作媒介；请统一媒介，或明确各媒介的局部范围。",
        tuple(paths),
    )]


def _placement(clause: str) -> tuple[str, str, bool] | None:
    found = _ZONE_PAIR.fullmatch(clause) or _FORBID_FIRST_ZONE.fullmatch(clause) or _FRAME_PAIR.fullmatch(clause)
    if found is None:
        return None
    entity = found["entity"]
    if entity.startswith(("「", "“", '"')):
        entity = entity[1:-1].strip()
    elif entity.startswith(_NEGATED):
        return None  # Don't turn a compound qualifier or counterinstruction into a name.
    if not entity:
        return None
    zone = found.groupdict().get("zone") or "画面中"
    zone = _ZONE_ALIASES.get(zone, zone)
    if zone != "画面中":
        zone = f"画面{zone}"
    required = found["modality"] in ("必须", "务必")
    return entity, zone, required


def _check_placement(fields: dict) -> list[dict[str, Any]]:
    need: dict[tuple[str, str], set[str]] = {}
    forbid: dict[tuple[str, str], set[str]] = {}
    for path in _PLACEMENT_FIELDS:
        entry = fields.get(path)
        if not _active(entry):
            continue
        for text in _descriptions(entry["value"]):
            for clause in _clauses(text):
                fact = _placement(clause)
                if fact is not None:
                    name, zone, required = fact
                    (need if required else forbid).setdefault((name, zone), set()).add(path)
    issues = []
    for name, zone in sorted(need.keys() & forbid.keys()):
        banned_at = forbid[name, zone]
        required_at = need[name, zone]
        origin = "negative" if "negative" in banned_at else min(banned_at)
        issues.append(_issue(
            "COHERENCE_ZONE_CONFLICT", origin,
            f"同一物件「{name}」在{zone}被同时要求出现与禁止出现；请统一构图与限制。",
            tuple(banned_at | required_at),
        ))
    return issues


def validate_coherence(fields: Any, policy: Any = None) -> list[dict[str, Any]]:
    """Check declared invariants and narrow mechanical cross-field contradictions."""
    if type(fields) is not dict:
        return [_issue("COHERENCE_INVALID_FIELDS", "fields", "一致性检查需要 SceneSpec 的字段对象。")]
    issues = _check_fixed(fields, policy)
    issues.extend(_check_color(fields))
    issues.extend(_check_post_exclusions(fields))
    from .post_method_contract import post_recipe_conflicts, unbound_post_regions
    issues.extend(_issue("COHERENCE_POST_REGION_REQUIRED", "post",
                         "已有成像配方仅写默认边缘空隙，尚未明确区域；请重新选择实际区域：" + method,
                         ("post",))
                  for method in unbound_post_regions(fields.get("post")))
    issues.extend(_issue("COHERENCE_POST_REGION_CONFLICT", "post",
                         "同一成像手法在同一区域存在不同参数；请明确替换：" + method + " / " + region,
                         ("post",))
                  for method, region in post_recipe_conflicts(fields.get("post")))
    issues.extend(_check_medium(fields))
    issues.extend(_check_placement(fields))

    def authored_clauses(path: str) -> Iterator[str]:
        entry = fields.get(path)
        if _active(entry):
            for text in _descriptions(entry["value"]):
                yield from _clauses(text)

    issues.extend(validate_eastern_composition(fields, authored_clauses))
    issues.extend(validate_explicit_visibility(fields, authored_clauses))
    issues.extend(validate_composition_guards(fields, authored_clauses))
    return sorted(issues, key=lambda item: (item["path"], item["code"], item["message"]))
