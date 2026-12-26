"""Small, authored readability contracts. No pixels or free-text intent inference."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from .actor_applicability import canonical_actor_prefix, stored_actor_path

_ACTIVE = ("specified", "inherited", "variable")
_WIDE = {"全景", "远景", "大远景", "极远景", "环境远景", "wide", "long", "wide_shot", "long_shot", "full_shot", "extreme_long_shot"}
_IRIS = re.compile(r"(?:subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.iris_color")
_LOCAL_ACTION = re.compile(r"(?P<owner>subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?:action|interaction)")
_HAND = re.compile(r"(?P<owner>subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?P<part>hands|left_hand|right_hand)")
_HANDS = {"hands": {"left", "right"}, "双手": {"left", "right"}, "手部": {"left", "right"},
          "left-hand": {"left"}, "left_hand": {"left"}, "左手": {"left"},
          "right-hand": {"right"}, "right_hand": {"right"}, "右手": {"right"}}
_CROPPED = {f"{noun}{tail}": sides for noun, sides in (("双手", {"left", "right"}), ("左手", {"left"}), ("右手", {"right"}))
            for tail in ("不入画", "不得入画", "被裁掉")}
_CROPPED.update({f"裁掉{noun}": sides for noun, sides in (("双手", {"left", "right"}), ("左手", {"left"}), ("右手", {"right"}))})

# Only named anatomical crops imply a bound. Plain close-up and medium close-up
# can be aimed at a hand or garment, so neither carries an implicit crop.
_TIGHT = {"胸上中近景", "胸部以上", "胸部以上裁切", "胸像", "上半身", "上半身裁切", "上半身中近景", "只取上半身",
          "chest_up", "chest-up", "bust_only", "upper_body", "upper-body", "upper_body_crop", "upper-body-crop"}
_TIGHT_QUALIFIERS = {"关键动作和手保留", "保留关键动作和手", "保留双手", "保留面部"}
_OWNER = r"subjects\.[a-z0-9][a-z0-9_-]{0,47}|character"
_LOCAL_VISIBILITY = re.compile(rf"(?P<owner>{_OWNER})\.(?:clothing|pose|action|interaction)")
_SCOPED_DETAIL = re.compile(rf"(?P<owner>{_OWNER})\.(?P<detail>[a-z_]+)")
_ELEMENT_ID = re.compile(r"(?:(?:object|anchor):)?(?:[a-z0-9][a-z0-9_-]{0,47}|[\u4e00-\u9fff]{1,24})")
_GLOBAL_VISIBILITY = {"framing", "composition", "interaction", "scene", "product"}
_DETAIL_LABELS = {
    "long_coat_hem": "长衣下摆", "full_long_garment_length": "完整长衣长度",
    "garment_hem": "衣摆", "full_garment_length": "完整衣长",
    "left_foot": "左脚", "right_foot": "右脚", "shoes": "鞋子",
    "foot_ground_contact": "脚与地面的接触点", "curb_contact": "脚与路缘的位置关系", "road_curb": "路缘",
}
_UNQUALIFIED_GARMENT = {"garment_hem", "full_garment_length"}
_BELOW_UPPER_BODY = _DETAIL_LABELS.keys() - _UNQUALIFIED_GARMENT - {"road_curb"}
_DETAIL_ALIASES = {
    **{key: frozenset({key}) for key in _DETAIL_LABELS},
    **{key.replace("_", "-"): frozenset({key}) for key in _DETAIL_LABELS},
    "coat_hem": frozenset({"garment_hem"}), "coat-hem": frozenset({"garment_hem"}),
    "feet": frozenset({"left_foot", "right_foot"}),
    "双脚": frozenset({"left_foot", "right_foot"}), "脚部": frozenset({"left_foot", "right_foot"}),
    "衣摆": frozenset({"garment_hem"}), "下摆": frozenset({"garment_hem"}),
    "落地衣摆": frozenset({"long_coat_hem"}), "长外套下摆": frozenset({"long_coat_hem"}),
    "长风衣下摆": frozenset({"long_coat_hem"}), "完整长衣长度": frozenset({"full_long_garment_length"}),
    "完整衣长": frozenset({"full_garment_length"}), "全衣长": frozenset({"full_garment_length"}),
    "左脚": frozenset({"left_foot"}), "右脚": frozenset({"right_foot"}), "鞋子": frozenset({"shoes"}),
    "脚与地面的接触点": frozenset({"foot_ground_contact"}),
    "脚与路缘的位置关系": frozenset({"curb_contact"}), "路缘": frozenset({"road_curb"}), "路沿": frozenset({"road_curb"}),
}
_DETAIL_NOUNS = "|".join(sorted((key for key in _DETAIL_ALIASES if not key.isascii()), key=lambda key: (-len(key), key)))
_NEED_DETAIL = re.compile(rf"(?:(?:必须展示|务必展示|必须保留)(?P<target1>{_DETAIL_NOUNS})|(?P<target2>{_DETAIL_NOUNS})(?:必须|务必)(?:完整)?(?:入画|可见))")
_DROP_DETAIL = re.compile(rf"(?:裁掉(?P<target1>{_DETAIL_NOUNS})|(?P<target2>{_DETAIL_NOUNS})(?:不入画|不得入画|被裁掉))")
_SOFT_LAYOUT = (
    (re.compile(r"(?:画面)?(?:左侧|右侧|两侧)留出(?:落地衣摆|及踝衣摆|长风衣下摆|长外套下摆)的展开空间"), "long_coat_hem"),
    (re.compile(r"(?:路面|人行道)(?:斜线|引导线)从(?:画边|画面边缘)指向(?:人物|主体)脚下"), "foot_ground_contact"),
)
_SOFT_POSE = re.compile(r"(?:单脚|一只脚)(?:停在|踩在|落在)(?:路沿|路缘)(?:内侧|边缘)")
_PROSE_AMBIGUITY = re.compile(r"[“”‘’「」『』《》\"'`（）()【】\[\]{}]|如果|假如|若|可选|设想|不要|无需|不用|先拍|再拍|再切|下一镜|前一镜|不必")

def composition_guard_schema() -> dict:
    return {
        "wide_shots": sorted(_WIDE),
        "primary_iris": "focus.value.primary 精确指向有值的 subjects.<id>.iris_color 或 character.iris_color；也支持 layout.attention 首项为绑定主体的 iris/<id>-iris 锚点。",
        "hands": "framing.visible，或 action/interaction.value.must_show 中的 hands/left-hand/right-hand、subjects.<id>.hands/left_hand/right_hand；本地主体动作中的未限定 hands 只指该主体。",
        "excluded": "framing.excluded 同类标识，或 framing/negative 中完整的裁掉双手/左手/右手、双手/左手/右手不入画等短句。",
        "lower_frame": {
            "tight_shots": sorted(_TIGHT),
            "known_details": {key: sorted(identities) for key, identities in sorted(_DETAIL_ALIASES.items())},
            "must_show": "framing.visible、构图/场景/商品/交互和主体服装/姿态/动作/交互的 must_show；关键布局锚点沿用 keep 与 attention。",
            "certainty": "明确要求且确知出画时报错；未明确的构图线索或未声明衣长的全衣长/衣摆仅提醒。通用道具只有明确同 ID 排除时才冲突。",
        },
        "boundary": "远景虹膜仅提醒，不判成图失败；动作未声明 must_show 时不推断必须露手。自由叙述、标签、引文和不认识的 ID 不作视觉事实。",
    }


def _value(fields: dict, path: str) -> Any:
    entry = fields.get(path)
    return entry.get("value") if type(entry) is dict and entry.get("status") in _ACTIVE else None


def _token(value: Any) -> str:
    return value.strip() if type(value) is str else ""


def _list(value: Any) -> list:
    return value if type(value) is list else []


def _primary_iris(fields: dict) -> list[tuple[str, str]]:
    matches = []
    focus = _value(fields, "focus")
    if type(focus) is dict:
        primary = stored_actor_path(fields, _token(focus.get("primary")))
        if _IRIS.fullmatch(primary) and _value(fields, primary) is not None:
            matches.append((primary, "focus.primary"))
    layout = _value(fields, "layout")
    if type(layout) is dict:
        attention = _list(layout.get("attention"))
        if attention:
            for anchor in _list(layout.get("anchors")):
                if type(anchor) is not dict:
                    continue
                owner = _token(anchor.get("subject"))
                identity = anchor.get("id")
                path = stored_actor_path(fields, f"subjects.{owner}.iris_color")
                if (owner and identity == attention[0] and identity in ("iris", f"{owner}-iris")
                        and _IRIS.fullmatch(path) and _value(fields, path) is not None):
                    matches.append((path, "layout.attention[0]"))
    return matches


def _hands(value: Any, owner: str = "*") -> set[tuple[str, str]]:
    token = _token(value)
    match = _HAND.fullmatch(token)
    if match:
        owner = match["owner"]
        token = match["part"]
    return {(canonical_actor_prefix(owner), side) for side in _HANDS.get(token, set())}



def _tight_crop(framing: Any) -> bool:
    if type(framing) is dict:
        if _token(framing.get("shot")) in _TIGHT:
            return True
        if _token(framing.get("shot")):
            return False  # The separately authored shot takes precedence over descriptive prose.
        framing = framing.get("description")
    parts = [part.strip() for part in re.split(r"[，,]", _token(framing).rstrip("。.!！"))]
    return parts[0] in _TIGHT and all(part in _TIGHT_QUALIFIERS for part in parts[1:])


def _details(raw: Any, owner: str = "*", *, known_only: bool = False) -> set[tuple[str, str]]:
    token = _token(raw)
    if match := _SCOPED_DETAIL.fullmatch(token):
        owner, token = match["owner"], match["detail"]
        known_only = True
    if parts := _DETAIL_ALIASES.get(token):
        return {(canonical_actor_prefix(owner), part) for part in parts}
    # Generic object/anchor IDs use exact names and are never tied to crop geometry.
    return {("*", token)} if not known_only and token not in _HANDS and _ELEMENT_ID.fullmatch(token) else set()


def _soft_crop_details(path: str, clauses: Iterable[str]) -> set[str]:
    if path != "composition" and not path.endswith(".pose"):
        return set()
    hinted = set()
    for clause in clauses:
        # A comma is useful for matching a bounded composition instruction, but
        # never split a quote, parenthetical, conditional or multi-shot note.
        if _PROSE_AMBIGUITY.search(clause):
            continue
        for part in re.split(r"[,，]", clause):
            part = part.strip()
            if path == "composition":
                hinted.update(detail for rule, detail in _SOFT_LAYOUT if rule.fullmatch(part))
            elif _SOFT_POSE.fullmatch(part):
                hinted.add("curb_contact")
    return hinted


def _validate_crop_requirements(
    fields: dict, framing: Any, clauses: Callable[[str], Iterable[str]],
) -> list[dict]:
    # Each record includes the authored path plus the raw identifier for
    # deferring exact framing/layout overlap to the established validators.
    required: list[tuple[str, str, str, str]] = []
    excluded: list[tuple[str, str, str, str]] = []
    soft: set[tuple[str, str]] = set()
    tight = _tight_crop(framing)

    def collect(records, value, path, owner="*", *, known_only=False):
        records.extend((subject, entity, path, _token(value)) for subject, entity in
                       sorted(_details(value, owner, known_only=known_only)))

    if type(framing) is dict:
        for key, records in (("visible", required), ("excluded", excluded)):
            for token in _list(framing.get(key)):
                collect(records, token, f"framing.{key}")
    layout = _value(fields, "layout")
    if type(layout) is dict:
        attention = {name for name in _list(layout.get("attention")) if type(name) is str}
        for index, anchor in enumerate(_list(layout.get("anchors"))):
            if type(anchor) is not dict or type(anchor.get("id")) is not str:
                continue
            identity = anchor["id"]
            subject = _token(anchor.get("subject"))
            source = f"layout.anchors[{index}]"
            if anchor.get("keep", True) is not True and identity not in attention:
                continue
            token = identity.removeprefix(subject + "-") if subject else identity
            # Existing FRAMING_LAYOUT_CONFLICT already covers same raw ID, but
            # a known detail also carries a bounded, subject-scoped meaning.
            for owner, entity in sorted(_details(token, f"subjects.{subject}" if subject else "*", known_only=True)):
                required.append((owner, entity, source, identity))

    for path in sorted(key for key in fields if type(key) is str):
        local = _LOCAL_VISIBILITY.fullmatch(path)
        if local is None and path not in _GLOBAL_VISIBILITY and path != "negative":
            continue
        owner = local["owner"] if local else "*"
        value = _value(fields, path)
        if path != "negative" and type(value) is dict:
            for token in _list(value.get("must_show")):
                collect(required, token, f"{path}.must_show", owner)
        authored = list(clauses(path))
        for clause in authored:
            if path != "negative" and (match := _NEED_DETAIL.fullmatch(clause)):
                collect(required, match["target1"] or match["target2"], path, owner, known_only=True)
            if path in ("negative", "framing") and (match := _DROP_DETAIL.fullmatch(clause)):
                collect(excluded, match["target1"] or match["target2"], path, known_only=True)
        if tight:
            soft.update((detail, path) for detail in _soft_crop_details(path, authored))

    hard: dict[str, set[tuple[str, str]]] = {}
    for owner, entity, source, raw in required:
        if tight and entity in _BELOW_UPPER_BODY:
            hard.setdefault("framing", set()).add((entity, source))
        elif tight and entity in _UNQUALIFIED_GARMENT:
            soft.add((entity, source))
        for other, banned, location, ban_raw in excluded:
            if entity != banned or (owner != other and "*" not in (owner, other)):
                continue
            if location == "framing.excluded" and raw == ban_raw and (
                source == "framing.visible" or source.startswith("layout.anchors[")
            ):
                continue  # FRAMING_CONFLICT or FRAMING_LAYOUT_CONFLICT.
            hard.setdefault(location, set()).add((entity, source))

    def labels(rows):
        return "、".join(sorted({_DETAIL_LABELS.get(entity, entity) for entity, _ in rows}))

    issues = [{
        "severity": "error", "code": "COHERENCE_CROP_VISIBILITY_CONFLICT", "path": location,
        "message": f"明确要求展示「{labels(rows)}」，但裁切或排除要求与之矛盾；请统一入画范围。",
        "related_paths": sorted({source for _, source in rows} - {location}),
    } for location, rows in sorted(hard.items())]
    blocked = {entity for rows in hard.values() for entity, _ in rows}
    soft = {(entity, source) for entity, source in soft if entity not in blocked}
    if soft:
        issues.append({
            "severity": "warning", "code": "COHERENCE_CROP_READABILITY_WARNING", "path": "framing",
            "message": f"当前明确取上半身，但「{labels(soft)}」可能承担画面信息；请确认是否要扩大景别或改写动作与构图。未检查成图。",
            "related_paths": sorted({source for _, source in soft} - {"framing"}),
        })
    return issues


def validate_composition_guards(fields: dict, clauses: Callable[[str], Iterable[str]]) -> list[dict]:
    issues = []
    framing = _value(fields, "framing")
    shot = _token(framing.get("shot") if type(framing) is dict else framing)
    primary = _primary_iris(fields)
    if shot in _WIDE and primary:
        issues.append({
            "severity": "warning", "code": "COHERENCE_IRIS_SCALE_WARNING", "path": "framing",
            "message": "已声明长景别且虹膜为首要视觉目标；请核对主体占比或改用近景。这里只提示规格间的可读性风险，未检查成图。",
            "related_paths": sorted({path for pair in primary for path in pair}),
        })

    required: list[tuple[set, str]] = []
    excluded: list[tuple[set, str]] = []
    if type(framing) is dict:
        for key, collection in (("visible", required), ("excluded", excluded)):
            for token in _list(framing.get(key)):
                if hands := _hands(token):
                    collection.append((hands, f"framing.{key}"))
    for path in sorted(key for key in fields if type(key) is str):
        local = _LOCAL_ACTION.fullmatch(path)
        if path != "interaction" and local is None:
            continue
        value = _value(fields, path)
        if type(value) is dict:
            owner = local["owner"] if local else "*"
            for token in _list(value.get("must_show")):
                if hands := _hands(token, owner):
                    required.append((hands, f"{path}.must_show"))
    for path in ("framing", "negative"):
        for clause in clauses(path):
            clean = clause.strip().rstrip("。.!！").strip()
            if sides := _CROPPED.get(clean):
                excluded.append(({("*", side) for side in sides}, path))
    conflicts = set()
    for needed, source in required:
        for banned, location in excluded:
            if any(s1 == s2 and (o1 == o2 or "*" in (o1, o2)) for o1, s1 in needed for o2, s2 in banned):
                conflicts.add((location, source))
    for location in sorted({p[0] for p in conflicts}):
        issues.append({
            "severity": "error", "code": "COHERENCE_HAND_VISIBILITY_CONFLICT", "path": location,
            "message": "同一只手被明确要求展示，却又被指定出画或裁掉；请统一动作展示与裁切要求。",
            "related_paths": sorted({source for loc, source in conflicts if loc == location}),
        })
    issues.extend(_validate_crop_requirements(fields, framing, clauses))
    return issues
