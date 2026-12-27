"""Deterministic, offline discovery of authored choices, never scene inference.

Alias families are editorial retrieval hints, not equivalent field values.  Each
hit names its actual target and why it is only a candidate.  No scene is written.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import json
import re
import unicodedata

# (phrases, kind -> [(id, explanation)]). Head pose, gaze and facial emotion
# stay separate even when an everyday phrase may involve all three.
_FAMILIES = (
    (("回头", "回眸", "回望", "转头"), {
        "asset": (
            ("natural-head-turn", "侧向转头候选：须明确人物自身左右侧及小幅转动或后向转动；不推断视线或情绪。"),
        ),
        "method": (("atl-17-593af56a534d", "回眸的眼先头后瞬间候选：可调头部与视轴角度，还须明确视线落点。"),),
    }),
    (("睁", "睁眼", "睁开眼睛", "眼睛睁开"), {
        "asset": (
            ("eyelid-motion-natural-open", "中性睁眼的动态眼睑候选，只控制开合，不改眼型、视线或情绪。"),
            ("eyelid-motion-uneven-open", "独立眼睑开合候选：一侧上睑略高，不猜左右；可明确人物自身左侧或右侧较高，不设置视线或情绪。"),
            ("emotion-pleasant-surprise", "双眼睁开的惊喜候选；含惊喜与微张嘴，不是中性睁眼的等价替代。"),
            ("emotion-shy-caught-off-guard", "短暂睁眼的害羞候选；只在需要被注意到的反应时选择。"),
        ),
    }),
    (("刚看见", "刚看到", "刚发现", "看到熟人"), {
        "asset": (
            ("emotion-beat-anticipation-first", "看见期待对象时的欣喜候选；仅改变面部反应，不替你选注视对象。"),
            ("emotion-pleasant-surprise", "刚看见意外对象时的惊喜候选；是否惊喜由你决定。"),
            ("emotion-curious", "刚发现新事物时的好奇候选；并非所有看见都意味着好奇。"),
        ),
        "method": (("atl-17-593af56a534d", "刚看见时可选目光先于头部转向；仍需明确目标与方向。"),),
    }),
    (("期待", "盼望", "等回应"), {
        "asset": (
            ("emotion-beat-anticipation-first", "期待得到回应前的细小笑意，只控制表情。"),
            ("emotion-beat-anticipation-answer", "已经得到回应的欣喜，只控制表情。"),
        ),
    }),
    (("屏息", "憋气", "屏住呼吸"), {
        "asset": (("phys-breath-held-throat", "呼吸静帧的生理线索候选；不等同紧张、期待或其他情绪。"),),
    }),
    (("螺旋楼梯", "螺旋阶梯", "旋转楼梯", "环形楼梯", "旋梯"), {
        "template": (("open-curve-stair-close", "环境人像候选：仅当取景能保留一段开放曲梯与近处完整人物时选择；须绑定真实承重梯段。"),
                     ("spiral-stair-scale", "仅在明确以建筑尺度为主、人物为小点景时选择；须绑定真实承重旋梯。")),
    }),
    (("看镜头", "看相机", "看向镜头", "对视镜头"), {
        "asset": (("gaze-camera", "视线落在成像镜头；不改变头部姿势，不是看屏幕预览。"),),
        "method": (("atl-22-0f5621eff52b", "镜头对视候选；眼睑和停顿可调，保留原头部与身体朝向。"),),
    }),
)
# Curated positive state phrases. Keep these separate from category words: a
# breathing category does not license choosing a phase, speed or emotion.
_FAMILIES += (
    (("背光","逆光","侧逆光","逆光轮廓"), {
        "asset": (
            ("light-side-back-strand","侧后方的窄轮廓光候选，突出发丝与远肩；不默认添加瞳孔或生理表现。"),
            ("precision-light-rear-split","后侧轮廓光与正面弱反射的联合候选，须与既有光源和人物方向相容。"),
        ),
        "method": (("atl-05-8da5252e6c84","后侧轮廓光候选；具体光向和强度按现有场景选择。"),),
    }),
    (("捧", "捧杯", "捧住杯子", "双手持物", "双手捧着杯子", "双手捧杯", "双手托物"), {
        "template": (("two-hand-prop-support", "双手分工持物模板候选：需明确两手、持物与躯干支撑；不自动指定杯子、握法、视线或情绪。单手捧物不要选此模板。"),),
    }),
    (("停步", "停下脚步", "停住脚步", "脚步停下", "驻足"), {
        "asset": (("bms-action-brake-forward", "停步动作候选：沿原方向减速、前脚承重；属于将停的阶段，不等同已经站稳，也不自动添加回头。"),),
    }),
    (("已经停步", "已经停下脚步", "台阶上停下", "停步后站定"), {
        "asset": (("natural-action-stop-on-support", "已结束步伐的停步候选；须绑定实际支撑面且双方脚已稳定入画，不是刚减速或下一步。"),),
    }),
    (("停步回身", "停步回头", "停步回眸"), {
        "asset": (("action-step-stop-turn", "停步与转身组合候选：脚步将停、肩先回转；不是静止站立。"),),
        "method": (("atl-21-d529dbcd2202", "停步回身候选；支撑和动作阶段仍需按实际场景选择。"),),
    }),
    (("看向远山", "望向远山", "凝望远山", "看向远处", "眺望远处", "望向远方", "远眺"), {
        "asset": (("natural-gaze-distant-scene", "远眺视线候选；须绑定已声明远处目标，不指定头部或情绪。"),),
        "method": (("atl-22-2a98fc6a4c07", "远眺候选：越过近物看向远点；仍需声明近物与远点，不能把这个有前景条件的手法当成所有远眺的等价选项。"),),
    }),
    (("呼吸平缓", "平缓呼吸", "呼吸平稳", "呼吸均匀", "均匀呼吸", "呼吸舒缓"), {
        "asset": (("phys-breath-even-rest", "平缓呼吸的静帧候选：低幅胸肩与鼻翼线索；单张画面不证明呼吸频率，不添加情绪或特定换气阶段。"),),
    }),
    (("笑容渐渐展开", "笑意渐渐展开", "笑容慢慢展开", "笑意慢慢展开", "笑容展开", "笑意展开"), {
        "asset": (("mouth-motion-smile-emerging", "笑容由静息向外展开的阶段候选；只控制笑弧，不代选情绪、视线或露齿。"),),
    }),
    (("笑容消退", "笑意消退", "笑容渐渐收回", "笑意渐渐收回"), {
        "asset": (("mouth-motion-smile-fading", "笑容由展开回落的阶段候选；不用于笑容正在展开。"),),
    }),
    (("下眼睑微微抬起", "下眼睑轻轻抬起", "下睑轻轻抬起", "下睑微微抬起", "下眼睑抬起", "下睑抬起"), {
        "asset": (("eyelid-motion-lower-subtle-lift", "下睑轻托的局部候选：上睑维持原位、眼睛仍张开；不是眨眼、闭眼或强烈微眯。"),),
    }),
)

# Authored state aliases: describe only the requested body channel and keep
# multi-stage, direction-specific and emotional alternatives separate.
_FAMILIES += (
    (("眯眼微笑", "微眯眼睛笑"), {
        "asset": (("eyelid-motion-light-squint", "微眯动态只控制眼睑，不推断情绪。"),
                  ("mouth-motion-subtle-closed-smile", "独立的小弧度笑容候选；与眼睑选项需一起复核，未形成组合见证。")),
    }),
    (("眼睛微眯", "微微眯眼", "略微眯眼"), {
        "asset": (("eyelid-motion-light-squint", "眼睑局部微眯候选；不设置笑容、光线或感情。"),),
    }),
    (("抿嘴", "微抿嘴", "微微抿嘴", "抿住嘴唇"), {
        "asset": (("mouth-motion-press-light", "微抿双唇候选，只调整唇部开合及压力，不自动赋予害羞、紧张或笑意。"),),
    }),
    (("嘴角微扬", "嘴角轻扬", "嘴角略微上扬"), {
        "asset": (("mouth-motion-subtle-closed-smile", "轻合双唇的小弧度笑容候选；不自动规定眼神或情绪，也不是单侧嘴角。"),),
    }),
    (("眼睛看向远方", "目光望向远方", "视线望向远处"), {
        "asset": (("natural-gaze-distant-scene", "远眺候选：绑定已声明远点，保持头部和情绪独立。"),),
        "method": (("atl-22-2a98fc6a4c07", "越过近物远眺的手法候选；仍需已有近、远参照。"),),
    }),
    (("视线落在手中物件", "看向手中物件", "目光落在手里的物品", "注视手中道具"), {
        "asset": (("gaze-track-named-prop", "注视已登记道具候选，须绑定实际道具；不指定左手或右手。"),),
        "method": (("atl-22-d6089c1c02fe", "近处物件视线候选；需声明物件和具体接触细节。"),),
    }),
    (("双手托住物件", "双手托着物件", "双手托住道具"), {
        "template": (("two-hand-prop-support", "双手持物结构候选，须明确两手分工和道具；不适用于单手要求。"),),
    }),
)

_CATEGORY_HINTS = {
    "呼吸": ("physiology", "生理状态"), "换气": ("physiology", "生理状态"),
    "生理状态": ("physiology", "生理状态"),
    "笑容": ("mouth_expression", "嘴部状态"), "笑意": ("mouth_expression", "嘴部状态"),
    "眼睑": ("eyelids", "眼睑动态"), "下眼睑": ("eyelids", "眼睑动态"),
    "上眼睑": ("eyelids", "眼睑动态"), "下睑": ("eyelids", "眼睑动态"), "上睑": ("eyelids", "眼睑动态"),
    "眼神": ("gaze_expression", "眼神表现"), "视线": ("gaze", "视线"),
    "表情": ("expression", "表情"), "神情": ("expression", "表情"),
    "动作": ("action", "动作"), "肢体动作": ("action", "动作"),
}

_ASSET_TARGETS = {
    "light-side-back-strand":"light", "precision-light-rear-split":"light",
    "mouth-motion-press-light": "mouth_expression", "mouth-motion-subtle-closed-smile": "mouth_expression",
    "eyelid-motion-light-squint": "eyelids",
    "gaze-track-named-prop": "gaze",
    "action-step-stop-turn": "action",
    "natural-head-turn": "head_pose",
    "eyelid-motion-natural-open": "eyelids", "eyelid-motion-uneven-open": "eyelids",
    "emotion-pleasant-surprise": "expression",
    "emotion-shy-caught-off-guard": "expression", "emotion-beat-anticipation-first": "expression",
    "emotion-beat-anticipation-answer": "expression", "emotion-curious": "expression",
    "phys-breath-held-throat": "physiology", "gaze-camera": "gaze",
    "bms-action-brake-forward": "action", "natural-action-stop-on-support": "action", "phys-breath-even-rest": "physiology",
    "mouth-motion-smile-emerging": "mouth_expression", "mouth-motion-smile-fading": "mouth_expression",
    "eyelid-motion-lower-subtle-lift": "eyelids", "natural-gaze-distant-scene": "gaze",
}

from .physiology_families import PHYSIOLOGY_DISPOSITIONS, physiology_requested_ids
_ASSET_TARGETS.update({identity:"physiology" for identity in PHYSIOLOGY_DISPOSITIONS})

_NEGATION = ("不要", "别", "不想", "不是", "并非", "不", "无", "避免", "排除", "禁止", "不能", "勿", "没有", "没", "未", "尚未")
_RANK = {"id": 0, "exact_name": 1, "alias": 2, "intent": 3, "aesthetic": 3, "title": 4, "text": 5, "value": 6}

_WARDROBE_ALIASES = {
    "耳环": ("ornament-ear-clip", "ornament-ear-drop"),
    "耳饰": ("ornament-ear-clip", "ornament-ear-drop"),
    "耳坠": ("ornament-ear-drop",),
}
_OBJECT_HINTS = {
    "杯子": "只给出了物件，未确定动作。可搜索 捧杯、双手持物，或直接在简报中描述杯子的外观；不会据此推定饮水或吞咽。",
    "杯": "只给出了物件，未确定动作。可搜索 捧杯、双手持物；不会自动加入饮水、吞咽或视线。",
}
_GENERIC_TEMPLATE_WORDS = frozenset(('全身', '半身', '单人', '人物', '近景', '远景', '前景', '构图'))

# Only directions adjacent to a head-turn verb qualify a head-pose candidate.
# Scene placement and gaze targets are deliberately not head orientation.
_HEAD_TURN_ID = "natural-head-turn"
_TURN_VERB = r"(?:回头(?!客|率)|回眸|回望|转头)"
# Detect the qualifier first, then validate its grammar. An unknown modifier
# must not make an explicit direction disappear and re-enable its opposite.
_TURN_QUALIFIER = re.compile(
    r"(?:向|往|朝)(?P<frame>(?:人物|她|他)?自身|人物|她|他|画面|屏幕|镜头|相机|观众)?"
    r"(?:的)?(?P<side>[左右])(?P<tail>[^，,；;。.!！？?\n向往朝]*?)" + _TURN_VERB)
_KNOWN_TURN_TAIL = re.compile(
    r"(?:后方|后侧|侧|边|方|后)?(?:轻轻地?|微微地?|稍微|慢慢地?|缓缓地?|迅速地?|快速地?)?")
_OTHER_DIRECTION_OWNER = re.compile(r"(?:看|望|注视|面|身体|躯干)$")
_SCREEN_FRAMES = frozenset(('画面', '屏幕', '镜头', '相机', '观众'))
_NON_ACTION_COMPOUND = re.compile(r"回头(?:客|率)")



def _head_turn_direction(query: str) -> str | None:
    """Bounded lexical qualifiers, not general subject/coordinate inference."""
    q = normalize(query)
    if _negative(q):
        return None
    sides = set()
    for match in _TURN_QUALIFIER.finditer(q):
        if _OTHER_DIRECTION_OWNER.search(q[:match.start()]):
            continue  # Looking/facing a direction does not specify a head turn.
        if (match['frame'] in _SCREEN_FRAMES
                or _KNOWN_TURN_TAIL.fullmatch(match['tail']) is None):
            return "unresolved"
        sides.add(match['side'])
    if len(sides) > 1:
        return "unresolved"
    return {"左": "left", "右": "right"}.get(next(iter(sides), ""))


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().casefold()


def _negative(query: str) -> bool:
    # Explicit contrast wins even when its next word is a lexical concept
    # (e.g. "而非对称构图" must not recall the excluded symmetry).
    query = query.replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    # 非常 is an affirmative intensifier, including after 而. Keep any
    # separate negation (非常不想 -> 不想) and explicit 而非非常 -> 而非.
    query = query.replace("非常", "")
    if any(t in query for t in ("而非", "并非", "绝非")):
        return True
    # Complete editorial concepts can contain a negating character without
    # being a negation instruction. Mask the whole unit, not its prefix.
    query = re.sub(r"不安|不对称|不规则|不透明|不锈钢|未来|非对称|非线性|非均匀|非关键|非叙事|非写实|非摄影|非直线|非正交", "", query)
    return ("非" in query or any(t in query for t in _NEGATION)
            or bool(re.search(r"\b(?:not|no|without|avoid|never|don't|can't|cannot|exclude|excluding|forbid|forbidden|omit|rather than|instead of)\b", query)))


def registered_phrases(query: str, phrases) -> list[str]:
    """Longest non-overlapping registered phrases, never generated n-grams.

    This is lexical retrieval, not general language understanding. Negated
    sentences are conservatively left for callers to split into positive clauses.
    A one-character alias is useful only when it is the whole query.
    """
    q = normalize(query)
    if not q or _negative(q):
        return []
    spans = []
    protected = [match.span() for match in _NON_ACTION_COMPOUND.finditer(q)]
    opposite_symmetry = [match.span() for match in re.finditer(r"(?:不|非)对称", q)]
    for phrase in set(phrases):
        term = normalize(phrase)
        if not term or (len(term) < 2 and q != term):
            continue
        start = 0
        while (index := q.find(term, start)) >= 0:
            end = index + len(term)
            def ascii_word(c):
                return c.isascii() and (c.isalnum() or c == "_")
            word_boundary = ((index == 0 or not ascii_word(term[0]) or not ascii_word(q[index-1]))
                             and (end == len(q) or not ascii_word(term[-1]) or not ascii_word(q[end])))
            # The interior symmetric word is not a positive occurrence in
            # an asymmetric concept. Complete registered asymmetric phrases
            # still match from the outer span start.
            inner_opposite = term.startswith("对称") and any(left < index < right for left,right in opposite_symmetry)
            if word_boundary and not inner_opposite and not any(index < right and end > left for left, right in protected):
                spans.append((index, end, term))
            start = end
    selected = []
    for start, end, term in sorted(spans, key=lambda x: (-(x[1] - x[0]), x[0], x[2])):
        if not any(start < right and end > left for left, right, _ in selected):
            selected.append((start, end, term))
    return list(dict.fromkeys(term for _, _, term in sorted(selected)))


def category_only(query: str) -> bool:
    return normalize(query) in _CATEGORY_HINTS


def dimension_hints(query: str, dimension: str | None = None) -> list[dict]:
    """Suggest fields, never asset values, for recognized category words."""
    hints = {}
    for term in registered_phrases(query, _CATEGORY_HINTS):
        axis, label = _CATEGORY_HINTS[term]
        if dimension is not None and dimension != axis:
            continue
        hints.setdefault(axis, dict(dimension=axis, label=label, term=term,
            reason="识别到维度词，不代表已确定具体状态；请补充状态或按维度查看选项。",
            next_command=["ds", "assets", "list", "--dimension", axis, "--json"]))
    if dimension in (None,'physiology'):
        from .physiology_families import physiology_requested_channels
        from .physiology import _CHANNELS
        channels=physiology_requested_channels(query)
        if channels:
            hints.setdefault('physiology',dict(dimension='physiology',label='生理状态',term=query,
                reason='识别到明确生理通道；先选择实际入画区域和静帧可见幅度，不由语境推断症状。',
                next_command=['ds','assets','list','--dimension','physiology','--summary','--json']))
            hints['physiology']['channels']=[{'id':key,'label':_CHANNELS[key]} for key in _CHANNELS if key in channels]
    return list(hints.values())


def intent_hits(query: str, kind: str) -> dict:
    """Match registered positive phrase components without inferring values."""
    q = normalize(query)
    terms = set(registered_phrases(q, (p for phrases, _ in _FAMILIES for p in phrases)))
    result = {}
    direction = _head_turn_direction(q) if kind == "asset" else None
    for phrases, catalogs in _FAMILIES:
        term = next((p for p in sorted(phrases, key=len, reverse=True) if p in terms), None)
        if term is None:
            continue
        for order, (identity, reason) in enumerate(catalogs.get(kind, ())):
            if identity == _HEAD_TURN_ID and direction == "unresolved":
                continue
            if identity == 'two-hand-prop-support' and re.search(r'单手|一只手|一手', q):
                continue
            result.setdefault(identity, {"kind": "alias" if q == term else "intent",
                                         "term": term, "reason": reason,
                                         "candidate_only": True, "order": order})
            if identity == _HEAD_TURN_ID and direction in ("left", "right"):
                result[identity]["binding_hints"] = {"side": direction}
    if kind=="asset" and not _negative(q):
        for order,identity in enumerate(physiology_requested_ids(query)):
            result.setdefault(identity,{"kind":"intent","term":query,
                "reason":"明确点名的单帧生理形态候选；仅当所需实际部位可见才推荐，不推断情绪、病理、动作速度或照明。",
                "candidate_only":True,"order":order})
    return result


def _value_contains(value, query: str) -> bool:
    """Search authored value leaves, omitting explicitly negated cue clauses.

    This is conservative lexical exclusion, not natural-language entailment.
    Explicitly negated query text may still be located literally.
    """
    if isinstance(value, dict):
        return any(_value_contains(item, query) for item in value.values())
    if isinstance(value, list):
        return any(_value_contains(item, query) for item in value)
    if not isinstance(value, str):
        return False
    for clause in re.split(r"[，,；;。.!！？?\n]", normalize(value)):
        index = clause.find(query)
        if index >= 0 and (_negative(query) or not _negative(clause[:index])):
            return True
    return False


def search_rows(rows: list[dict], query: str, kind: str) -> list[dict]:
    """Keep original rows for empty searches; annotate only explicit searches."""
    q = normalize(query)
    if not q:
        return deepcopy(rows)
    exact=[row for row in rows if q==normalize(row['id'])]
    if exact:
        rows=exact
    intents = {} if exact else intent_hits(q, kind)
    matches = []
    for row in rows:
        identity, name = row['id'], row.get('name', row.get('title', ''))
        if q == normalize(identity):
            match = dict(kind='id', term=identity, reason='编号完全命中。', candidate_only=False)
        elif q == normalize(name):
            match = dict(kind='exact_name', term=name, reason='完整名称命中。', candidate_only=False)
        elif category_only(q):
            continue
        elif identity in intents and (kind != "asset" or (
                row.get("dimension") == _ASSET_TARGETS.get(identity)
                and row.get("provenance", {}).get("kind") == "synthetic")):
            match = dict(intents[identity])
        elif q in normalize(identity + ' ' + name):
            match = dict(kind='title', term=query.strip(), reason='命中名称或编号片段。', candidate_only=False)
        elif any(_value_contains(s, q) for s in (row.get('description', ''), *row.get('tags', []))):
            match = dict(kind='text', term=query.strip(), reason='命中说明或标签原文；请核对实际写入维度。', candidate_only=True)
        elif _value_contains(row.get('value', ''), q):
            match = dict(kind='value', term=query.strip(), reason='命中素材值原文；实际写入字段见 target。', candidate_only=True)
        else:
            continue
        rank = (_RANK[match['kind']], match.pop('order', 0), row.get('dimension', ''), identity)
        hit = {**deepcopy(row), 'match': match}
        matches.append((rank, hit))
    return [row for _, row in sorted(matches, key=lambda pair: pair[0])]


def search_templates(query: str = '') -> list[dict]:
    from .scene_templates import list_scene_templates
    return search_rows(list_scene_templates(), query, 'template')


@lru_cache(maxsize=1)
def _wardrobe_rows() -> tuple:
    """Process-local built-in index; callers never receive these mutable rows."""
    from .wardrobe_items import wardrobe_options
    return tuple(wardrobe_options())


def search_wardrobe(query: str = '') -> list[dict]:
    """Search existing item options; aliases are alternatives, not synonyms."""
    from .wardrobe_items import CONSTRUCTION
    q = normalize(query)
    rows = _wardrobe_rows()
    if not q:
        return [deepcopy(r) for r in rows]
    if any(q==normalize(row['id']) for row in rows):
        return search_rows(rows, query, 'wardrobe')
    candidates = {}
    if not _negative(q):
        for term in registered_phrases(q, _WARDROBE_ALIASES):
            for identity in _WARDROBE_ALIASES[term]:
                candidates[identity] = term
    hits = {r['id']: r for r in search_rows(rows, query, 'wardrobe')}
    # Reuse the public category definitions without reloading the asset package
    # for every clause of a brief. User-supplied asset catalogs are not cached.
    axis = next((key for key, label in CONSTRUCTION.items() if q in (key, label)), None)
    value_axis = {'面料': 'material', '材质': 'material', '工艺': 'finish'}.get(q)
    category_rows = [r for r in rows if
                     (axis and axis in r['values'].get('construction', {}))
                     or (value_axis and value_axis in r['values'])
                     or q in normalize(str(r))]
    for row in category_rows:
        hits.setdefault(row['id'], {**deepcopy(row), 'match': {
            'kind': 'text', 'term': query.strip(), 'reason': '命中现有服装选值分类或原文。',
            'candidate_only': True}})
    for row in rows:
        if row['id'] in candidates and row['id'] not in hits:
            term = candidates[row['id']]
            hits[row['id']] = {**deepcopy(row), 'match': {
                'kind': 'alias' if q == term else 'intent', 'term': term,
                'reason': '耳部配饰候选；耳夹与耳针垂饰的固定方式不同，须自行选择并指定佩戴位置。',
                'candidate_only': True}}
    return sorted(hits.values(), key=lambda row: (_RANK.get(row['match']['kind'], 9), row['id']))


def collapse_equivalent_choices(rows: list[dict]) -> list[dict]:
    """Group only identical built-in application payloads, never similar prose.

    Full catalogs and exact-ID lookups are unchanged. Preconditions, bindings,
    target and values participate in equality; a shared name is not sufficient.
    """
    result, seen = [], {}
    descriptive = {'id', 'name', 'tags', 'description', 'match', 'next_command',
                   'usage', 'context_note', 'provenance', 'equivalent_ids', 'expression_family', 'parameter_choices', 'default_value'}
    for original in rows:
        row = deepcopy(original)
        signature = None
        if (row.get('catalog_kind') == 'asset' and row.get('provenance', {}).get('kind') == 'synthetic'
                and row.get('match', {}).get('kind') != 'id'):
            payload = {k: v for k, v in row.items() if k not in descriptive}
            signature = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        if signature is not None and signature in seen:
            seen[signature].setdefault('equivalent_ids', []).append(row['id'])
        else:
            result.append(row)
            if signature is not None:
                seen[signature] = row
    return result


def _usage(row: dict) -> dict:
    axis, identity = row.get('dimension'), row['id']
    core = {'scene', 'composition', 'framing', 'action', 'pose', 'head_pose', 'expression',
            'gaze', 'light', 'palette', 'style', 'aesthetics'}
    special = (axis in {'physiology', 'camera.sensor', 'camera.orientation',
                        'camera.circle_of_confusion_mm', 'camera.focus_distance_m'}
               or identity.startswith('ds-optics-')
               or (identity.startswith('ds-spatial-') and identity.endswith('-projection')))
    tier = 'special' if special else 'core' if axis in core else 'professional'
    return {'tier': tier, 'label': {'core': '常用', 'professional': '精调', 'special': '特定需求'}[tier],
            'required': False}


def _asset_minimum_actors(row: dict) -> int:
    targets = [row.get('target', ''), *row.get('patches', {})]
    return max(row.get('requirements', {}).get('min_actors', 0),
               int(any(target.startswith(('subjects.', 'character.')) for target in targets)
                   or any(kind == 'subject' for kind in row.get('bindings', {}).values())))


def _person_specific(row: dict) -> bool:
    if row['catalog_kind'] == 'wardrobe' or row.get('target', '').startswith(('subjects.', 'character.')):
        return True
    # A method with a human-only default can still have a valid actor-free
    # parameter choice; discovery filters unconditional need, not defaults.
    requirements=row.get('requirements', {})
    if requirements.get('base_min_actors', requirements.get('min_actors', 0)) > 0:
        return True
    if row['catalog_kind'] == 'asset' and _asset_minimum_actors(row) > 0:
        return True
    if row['catalog_kind'] == 'template':
        from .scene_templates import get_scene_template
        return get_scene_template(row['id']).get('actor_count', 0) > 0
    return False


def _brief_result(row: dict) -> dict:
    keep = {'id', 'name', 'title', 'target', 'dimension', 'catalog_kind', 'match',
            'next_command', 'usage', 'context_note', 'equivalent_ids', 'effect_family', 'expression_family', 'requirements', 'bindings', 'binding_defaults', 'parameter_choices', 'matched_by', 'matched_write_paths', 'write_fields', 'actorless_parameter_status','look_review','physiology_review','wardrobe_review'}
    return {k: deepcopy(v) for k, v in row.items() if k in keep}


@lru_cache(maxsize=1)
def _registered_id_kinds():
    """Bundled IDs only. Explicit local asset catalogs are handled by list_assets."""
    from .methods import load_methods
    from .assets import load_asset_catalog
    from .scene_templates import list_scene_templates
    catalog=load_asset_catalog()
    groups={
        'method':load_methods().keys(),
        'asset':(r['id'] for section in ('assets','presets') for r in catalog[section]),
        'template':(r['id'] for r in list_scene_templates()),
        'wardrobe':(r['id'] for r in _wardrobe_rows()),
    }
    index={}
    for kind, ids in groups.items():
        for identity in ids:
            index.setdefault(normalize(identity),set()).add(kind)
    return {k:frozenset(v) for k,v in index.items()}


def discover_choices(query: str, *, kind: str | None = None,
                     dimension: str | None = None, limit: int = 12,
                     details: bool = True, profile: str | None = None,
                     _group_assembly: bool = True) -> dict:
    """Cross-catalog read-only entry point with actionable no-match responses."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query 须为非空查询词。")
    if kind is not None and kind not in ("asset", "method", "template", "wardrobe"):
        raise ValueError("kind 须为 asset、method、template 或 wardrobe。")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 须为正整数。")
    if type(details) is not bool or profile not in (None, 'portrait', 'product', 'scene'):
        raise ValueError("details 须为布尔值；profile 须为 portrait、product 或 scene。")
    from .assets import _dimension, _asset_write_paths, list_assets, load_asset_catalog
    from .discovery import discover_methods
    from .methods import load_methods
    from .actor_applicability import method_requirements
    from .dimensions import axis_for_path, matching_write_paths, method_dimension_match

    axis = _dimension(dimension) if dimension is not None else None
    q=normalize(query)
    # Do not tokenize a known ID across catalogs. Ordinary Chinese queries
    # need not load a separate index; direct aliases remain searchable.
    exact_kinds=_registered_id_kinds().get(q) if re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,127}",q) else None
    def selected_catalog(name):
        return kind in (None,name) and (exact_kinds is None or name in exact_kinds)
    results = []
    atom_by_id = {}
    method_records = {}
    if selected_catalog('asset'):
        catalog = load_asset_catalog()
        atom_by_id = {row['id']: row for row in catalog['assets']}
        # Legacy assets list remains a primary-target browse. Discovery, like
        # method discovery, also exposes genuine secondary/preset writes.
        # Preserve the existing hair/hair_style browse alias and the preset
        # management category without describing either as a new write path.
        asset_axes = {"hair", "hair_style"} if axis == "hair" else {axis}
        asset_rows = list_assets(catalog, query=query)
        if axis == "physiology":
            # Explicit manual browsing of this axis is different from an
            # unscoped mood/weather search or automatic scene completion.
            seen_ids={row["id"] for row in asset_rows}
            asset_rows.extend(row for row in list_assets(catalog,query=query,dimension="physiology")
                              if row["id"] not in seen_ids)
        for row in asset_rows:
            if axis is not None and row['dimension'] not in asset_axes:
                actual_paths = _asset_write_paths(row, atom_by_id)
                writes = matching_write_paths(actual_paths, axis)
                if axis == 'hair':
                    writes = list(dict.fromkeys([*writes, *matching_write_paths(actual_paths, 'hair_style')]))
                if not writes:
                    continue
                row.update(matched_by='write' if row['kind']=='preset' else 'linked',
                           matched_write_paths=writes)
            if row['kind'] == 'preset':
                # Presets inherit the actor requirements of their actual atoms;
                # keep the original record and expose the minimum for discovery.
                minima = [_asset_minimum_actors(row)]
                for selection in row['selections']:
                    minima.append(max(_asset_minimum_actors(atom_by_id[selection['id']]),
                                      int(bool(selection.get('subject')))))
                row['requirements'] = {**row.get('requirements', {}), 'min_actors': max(minima)}
            results.append({**row, 'catalog_kind': 'asset',
                            'next_command': ['ds', 'assets', 'show', row['id'], '--json']})
    if selected_catalog('method'):
        rows = []
        method_records = load_methods()
        for item in method_records.values():
            primary = axis_for_path(item['target'])
            primary_match, linked = method_dimension_match(item, axis) if axis is not None else (True, [])
            if primary_match or linked:
                rows.append(dict(id=item['id'], name=item['name'], target=item['target'],
                                 dimension=primary, category=item['category'], requirements=method_requirements(item),
                                 **({'matched_by': 'primary' if primary_match else 'linked', 'matched_write_paths': linked}
                                    if axis is not None else {}),
                                 **{key: deepcopy(item[key]) for key in ('aesthetic_effect', 'moods', 'impact') if key in item}))
        for row in discover_methods(rows, query):
            results.append({**row, 'catalog_kind': 'method',
                            'next_command': ['ds', 'method', 'schema', row['id'], '--json']})
    if selected_catalog('template'):
        from .scene_templates import get_scene_template
        for row in search_templates(query):
            if (normalize(query) in _GENERIC_TEMPLATE_WORDS
                    and row['match']['kind'] not in ('id', 'exact_name', 'alias', 'intent')):
                continue  # A framing word does not imply a corridor or other new scene.
            write_fields = get_scene_template(row['id'])['write_fields']
            matched = matching_write_paths(write_fields, axis) if axis is not None else []
            if axis is not None and not matched:
                continue
            results.append({**row, 'catalog_kind': 'template',
                            'write_fields': write_fields,
                            **({'matched_by':'write','matched_write_paths':matched} if axis is not None else {}),
                            'next_command': ['ds', 'template', 'show', row['id'], '--json']})
    if selected_catalog('wardrobe'):
        for row in search_wardrobe(query):
            item_axis = 'ornament' if row['kinds'] == ['accessory'] else 'clothing'
            if axis is not None and axis != item_axis:
                continue
            results.append({**row, 'catalog_kind': 'wardrobe', 'dimension': item_axis,
                            'target': 'production.look.subjects.{subject}.' + (
                                'accessories' if item_axis == 'ornament' else 'garments'),
                            'next_command': ['ds', 'wardrobe', 'list', '--query', row['id'], '--json']})
    if exact_kinds is not None:
        results=[row for row in results if normalize(row['id'])==q and row['match']['kind']=='id']
    if normalize(query) in ('全身', '半身', '近景', '远景'):
        # A generic shot query should not infer specialty objects from prose
        # (e.g. a collar recipe which happens to mention a close shot).
        results = [r for r in results if r['match']['kind'] not in ('text', 'value')]
    if profile in ('product', 'scene'):
        from .actor_applicability import method_actorless_parameter_status
        filtered = []
        for row in results:
            person_specific = _person_specific(row)
            if (not person_specific and row['catalog_kind']=='method'
                    and row.get('requirements',{}).get('min_actors_by_choice')):
                evidence = method_actorless_parameter_status(method_records[row['id']])
                row['actorless_parameter_status'] = evidence
                if evidence == 'impossible':
                    person_specific = True
                elif evidence == 'conditional':
                    row['context_note'] = '有限参数检索尚未证实无人物组合；请确认实际登记参数与场景条件，不代表直接可用。'
            if not person_specific:
                filtered.append(row)
            elif row['match']['kind'] == 'id':
                row['context_note'] = '这是需要人物的明确编号；无人检索范围不代表可直接用于当前画面。'
                filtered.append(row)
        results = filtered
    # Stable sort preserves authored relevance order within each catalog.
    results.sort(key=lambda r: (_RANK.get(r['match']['kind'], 9), r['catalog_kind']))
    results = collapse_equivalent_choices(results)
    if exact_kinds is None:
        from .expression_families import group_expression_choices
        results = group_expression_choices(results)
    if axis is None and exact_kinds is None and _group_assembly:
        from .assembly_vocabulary import group_effect_choices
        results = group_effect_choices(results, q, atom_records=atom_by_id, explicit_kind=kind)
    for row in results:
        row['usage'] = _usage(row)
    suggestions = []
    if _head_turn_direction(query) == "unresolved":
        suggestions.append('转头方向未解析：画面/镜头坐标不能直接换算人物自身左右，陌生修饰请改为简单方向，多人左右要求请拆开检索。未推荐固定方向的头部素材。')
    if not results:
        if normalize(query) in _OBJECT_HINTS:
            suggestions.append(_OBJECT_HINTS[normalize(query)])
        if re.search(r'单手|一只手|一手', normalize(query)) and '捧' in query:
            suggestions.append('当前是单手持物要求，不推荐双手模板；可在 blocking.contacts 中指定一只手、物件与握法。')
        suggestions.append('换成单个动作或状态词，例如 回头、睁眼、期待、屏息；或输入完整素材/手法 ID。')
        if _negative(normalize(query)):
            suggestions.append('检测到否定词：未把否定要求映射成正向意图；请单独搜索要保留的正向选项。')
        if dimension:
            suggestions.append('维度筛选没有自动放宽；可去掉 --dimension 查看其它维度的候选。')
        suggestions.append('查看可选维度：ds assets coverage --summary --json；查看模板：ds template list --json。')
    hints = dimension_hints(query, axis) if not results else []
    if hints:
        suggestions.append('只识别到维度，未替你选择状态；请按 dimension_suggestions 查看或补充具体状态。')
    related = []
    if not results and axis is not None and not _negative(normalize(query)):
        # Recover only real output axes from a bounded sample of wider
        # lexical matches. Template inputs and preset management are not
        # visual writes; preserve all original replay filters.
        wider = discover_choices(query, kind=kind, limit=6, details=True, profile=profile, _group_assembly=False)
        seen_axes = set()
        for row in wider['results']:
            catalog_kind = row['catalog_kind']
            if catalog_kind == 'template':
                paths = row['write_fields']
            elif catalog_kind == 'method':
                method = method_records[row['id']]
                paths = [method['target'], *method.get('writes', {})]
            elif catalog_kind == 'asset':
                paths = _asset_write_paths(row, atom_by_id)
            else:  # existing wardrobe item axis + typed production target
                paths = [row['target']]
            by_axis = {}
            for path in dict.fromkeys(paths):
                other_axis = row['dimension'] if catalog_kind == 'wardrobe' else axis_for_path(path)
                by_axis.setdefault(other_axis, []).append(path)
            for other_axis, write_paths in by_axis.items():
                if other_axis == axis or other_axis in seen_axes:
                    continue
                seen_axes.add(other_axis)
                related.append({'dimension': other_axis, 'example_id': row['id'],
                    'catalog_kind': catalog_kind, 'write_paths': write_paths,
                    'reason': '相关选项实际写入此维度；当前筛选保持不变。',
                    'next_command': ['ds', 'discover', *(["--query="+query] if query.startswith("-") else [query]), '--dimension', other_axis,
                                     *(['--kind', kind] if kind else []),
                                     *(['--profile', profile] if profile else []),
                                     '--limit', str(limit), *(['--details'] if details else []), '--json']})
    notes = ['候选仅供选择，未修改场景；只匹配登记的关键词，不保证整句语义覆盖。',
             '常用／精调／特定需求仅为阅读层级，不是必填清单；完整选值由 next_command 查看。']
    if profile in ('product', 'scene'):
        notes.append('本次按无人物检索范围筛选；有人物的混合场景请去掉 --profile。')
    return dict(query=query, status='matches' if results else 'no_match',
                candidate_only=True, applied=False, total=len(results),
                results=results[:limit] if details else [_brief_result(r) for r in results[:limit]],
                notes=notes, suggestions=suggestions, dimension_suggestions=hints,
                related_searches=related)
