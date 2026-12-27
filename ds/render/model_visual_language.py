"""Conservative model-only language projection; never changes SceneSpec."""
from __future__ import annotations

import re
from collections import Counter
from ..core.literal_text import _unquoted_characters
from ..person_labels import actor_display_names, cast_label


def model_actor_names(scene):
    """Use a unique authored visible person noun or cast name, not guessed identity."""
    names = actor_display_names(scene)
    fields = scene.get("fields", {})
    candidates = {}
    for identity, label in names.items():
        if cast_label(scene, identity):
            # Existing collision-safe label remains the exact authored alias.
            candidates[identity] = label
            continue
        path = f"subjects.{identity}.appearance"
        row = fields.get(path, fields.get("character.appearance", {}) if identity == "main" else {})
        value = row.get("value")
        if not isinstance(value, str):
            continue
        words = {("女性" if match in ("女性","女生","女子","女人","女士","女孩") else "男性")
                 for match in re.findall(r"女性|女生|女子|女人|女士|女孩|男性|男生|男子|男人|男士|男孩", value[:26])}
        if len(words) == 1:
            candidates[identity] = next(iter(words))
    counts = Counter(candidates.values())
    garments = {}
    for identity in names:
        row = fields.get(f"subjects.{identity}.clothing", {})
        value = row.get("value")
        if not isinstance(value, str):
            continue
        first = re.split(r"[，,；;、。]", value, maxsplit=1)[0].strip()
        if (len(first) <= 16 and re.fullmatch(r"[一-龥A-Za-z0-9]+(?:雨衣|风衣|外衣|外套|衬衫|衬衣|T恤|连衣裙|裙|裤|卫衣|夹克|西装|上衣)", first)
                and not _COMPLEX.search(first)):
            garments[identity] = first + "的人"
    garment_counts = Counter(garments.values())
    for identity, label in garments.items():
        if (not cast_label(scene, identity) and counts.get(candidates.get(identity), 0) != 1
                and garment_counts[label] == 1 and label not in candidates.values()):
            candidates[identity] = label
    counts = Counter(candidates.values())
    for identity, label in candidates.items():
        if counts[label] == 1 and not explicit_actor_id(scene, identity):
            names[identity] = label
    return names


def explicit_actor_id(scene, identity):
    """Preserve a literal stable-owner bridge in authored visible prose."""
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)
    # If the author's literal prose actually refers to a stable machine token,
    # preserve the bridge. Never rewrite quoted labels, appearance or prose.
    fields = scene.get("fields", {})
    texts = [scene.get("goal", ""), *[s for row in fields.values()
             for s in strings(row.get("value")) if isinstance(row, dict)]]
    phrase = re.compile(r"(?:主体|人物)\s*" + re.escape(identity) + r"(?![a-zA-Z0-9_-])")
    for t in texts:
        if not isinstance(t, str):
            continue
        visible = dict(_unquoted_characters(t))
        if phrase.search("".join(visible.get(i, " ") for i in range(len(t)))):
            return True
    return False

_SAFE_STYLE = ("真实生活抓拍", "真实生活摄影", "自然纪实摄影", "自然写实摄影", "轻后期")
_PUNCT = "，,；;。"
_COMPLEX = re.compile(r"不|未|无|勿|别|禁止|没有|先|再|随后|然后|之后|依次|分别|仅|只|但|然而|却|而非|否则|是否|或者|还是|[?？!！]")
_QUOTES = "“”‘’「」『』《》`\"'（）()【】〔〕[]{}"
# A comma-separated phrase is not proof of a positive assertion if the
# surrounding text introduces an excluded/conditional list or a dependent
# clause. Keep this conservative rule confined to current projection so old
# compact handoffs retain their exact saved rendering.
_STYLE_SCOPE = re.compile(
    r"[:：]|避免|排除|拒绝|杜绝|禁用|忌|剔除|去掉|去除|舍弃|排斥|省略|取消|反对|"
    r"参照|对照|假设|如果|若|倘|除非|否则|因为|因此|所以|因而|由此|从而|以便|"
    r"进而|故而|故此|致使|导致|为此|以此|继而|同时|反之|相反|反而"
)


def _simple(text):
    return isinstance(text, str) and bool(text) and not _COMPLEX.search(text) and not any(ch in text for ch in _QUOTES)


def _simple_style(text):
    return _simple(text) and not _STYLE_SCOPE.search(text)


def _remove_exact_clause(text, phrase):
    """Remove a complete exact, non-scoped clause, never a substring of another."""
    if not _simple(phrase) or any(ch in text for ch in _QUOTES) or _COMPLEX.search(text):
        return text, None
    m = re.search(r"(^|[，,；;。])\s*(" + re.escape(phrase) + r")(?=$|[，,；;。])", text)
    if not m:
        return text, None
    start, end = m.span()
    if start == 0 and end < len(text) and text[end] in _PUNCT:
        end += 1
    result = (text[:start] + text[end:]).strip().lstrip(_PUNCT).strip()
    return result, m[2]


def dedup_style(display, second, *, professional=False):
    """Only exact, unqualified shared style phrases; preserve other clauses."""
    if not isinstance(display, str) or not isinstance(second, str) or any(ch in display+second for ch in _QUOTES):
        return second, []
    if professional and not _simple_style(display):
        # Negation, sequencing or qualification may govern a comma list.
        # No positive shared premise is established by this display alone.
        return second, []
    removed = []
    for phrase in _SAFE_STYLE:
        if re.search(r"(^|[，,；;。])" + re.escape(phrase) + r"(?=$|[，,；;。])", display):
            # Only a shared leading phrase. Later authored constraints stay
            # intact; a contrast/sequence connector must retain its premise.
            match = re.match(re.escape(phrase) + r"(?=$|[，,；;。])", second)
            if match:
                tail = second[match.end():].lstrip(_PUNCT).lstrip()
                if (not tail.startswith(("但","然而","却","而非","随后","然后","因此","所以","否则"))
                        and not (professional and (_STYLE_SCOPE.match(tail) or _COMPLEX.match(tail)))):
                    removed.append(phrase)
                    second = tail
    return second, removed


def compact_goal(goal, fields, model, rendered, names, *, professional=False):
    """Exact same-actor expressions and duplicate style, with an omission receipt."""
    omissions = []
    if len(names) == 1 and str(fields.get("layout", {}).get("source","")).startswith("shot:"):
        for path, entry in fields.items():
            tag = {"pose":"姿势", "action":"动作", "expression":"神情"}.get(path.rsplit(".", 1)[-1])
            value = entry.get("value")
            if tag and isinstance(value, str) and value in rendered and value in (model.get(path) or ""):
                first = re.split("[，,；;。]",value)[0]
                goal, removed = _remove_exact_clause(goal, tag+"："+first)
                if removed:
                    omissions.append({"path":"goal","reason":"exact_literal_already_rendered","value":removed,"represented_by":[path]})
    for identity, name in names.items():
        # A human noun uniquely resolved to this owner can prove the scope of
        # the entire exact expression. Do not guess from an arbitrary broad cue.
        if name not in ("女性", "男性"):
            continue
        for axis in ("expression", "gaze"):
            path = f"subjects.{identity}.{axis}"
            value = fields.get(path, {}).get("value")
            if not _simple(value) or not model.get(path) or value not in model[path] or value not in rendered:
                continue
            goal, removed = _remove_exact_clause(goal, name + value)
            if removed:
                omissions.append({"path":"goal","reason":"exact_literal_already_rendered","value":removed,"represented_by":[path]})
    for phrase in _SAFE_STYLE:
        hosts = [path for path in ("style","aesthetics") if isinstance(fields.get(path, {}).get("value"), str)
                 and (not professional or (_simple_style(fields[path]["value"]) and _simple_style(goal)))
                 and re.search(r"(^|[，,；;。])" + re.escape(phrase) + r"(?=$|[，,；;。])", fields[path]["value"]) and phrase in rendered]
        if hosts and re.search(r"(?:^|[\n；，。])(?:保持)?(?:风格与审美|风格与媒介|审美目标)：[^\n]*" + re.escape(phrase), rendered):
            goal, removed = _remove_exact_clause(goal, phrase)
            if removed:
                omissions.append({"path":"goal","reason":"exact_literal_already_rendered","value":removed,"represented_by":hosts})
    return goal, omissions


def concrete_visual_text(path, value):
    """Finite, whole-clause aliases for two verified non-visual abstractions."""
    if not isinstance(value, str) or any(ch in value for ch in _QUOTES):
        return value, []
    pairs = {
        "light": (("脸最亮，背景低两档", "受光面颊清楚，背景暗部整体更深但保留轮廓"),),
        "aesthetics": (("人物关系优先于背景装饰", "人物与其交互物件清晰可辨，背景装饰避开主要互动，不形成抢眼的高反差细节"),),
    }.get(path, ())
    replaced = []
    for old, new in pairs:
        pattern = r"(^|[，,；;。])\s*(" + re.escape(old) + r")(?=$|[，,；;。])"
        found = re.search(pattern, value)
        if found and not _COMPLEX.search(value[:found.start()] + value[found.end():]):
            # The mapped wording is a visible approximation, not a measured EV.
            value = value[:found.start(2)] + new + value[found.end(2):]
            replaced.append(old)
    return value, replaced
