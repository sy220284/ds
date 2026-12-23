"""Deterministic, offline discovery of authored choices, never scene inference.

Alias families are editorial retrieval hints, not equivalent field values.  Each
hit names its actual target and why it is only a candidate.  No scene is written.
"""
from __future__ import annotations

from copy import deepcopy
import re
import unicodedata

# (phrases, kind -> [(id, explanation)]). Head pose, gaze and facial emotion
# stay separate even when an everyday phrase may involve all three.
_FAMILIES = (
    (("回头", "回眸", "回望", "转头"), {
        "asset": (
            ("bms-head-left-part-turn", "回头的头颈姿态候选：此项只向人物自身左侧转头；视线目标与情绪须另选。"),
            ("action-step-stop-turn", "回望时的身体动作候选：步幅将停、肩线回转；不指定头朝向或视线。"),
        ),
        "method": (("atl-17-593af56a534d", "回眸的眼先头后瞬间候选：可调头部与视轴角度，还须明确视线落点。"),),
    }),
    (("睁", "睁眼", "睁开眼睛", "眼睛睁开"), {
        "asset": (
            ("eyelid-motion-natural-open", "中性睁眼的动态眼睑候选，只控制开合，不改眼型、视线或情绪。"),
            ("lids-one-side-more-open", "眼睑开合候选：仅一侧上睑稍高，不替你设置视线或情绪。"),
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
        "template": (("spiral-stair-scale", "旋梯与单人尺度模板；须另声明旋梯、人物与真实支撑关系。"),),
    }),
    (("看镜头", "看相机", "看向镜头", "对视镜头"), {
        "asset": (("gaze-camera", "视线落在成像镜头；不改变头部姿势，不是看屏幕预览。"),),
        "method": (("atl-22-0f5621eff52b", "镜头对视候选；眼睑和停顿可调，保留原头部与身体朝向。"),),
    }),
)
# Curated positive state phrases. Keep these separate from category words: a
# breathing category does not license choosing a phase, speed or emotion.
_FAMILIES += (
    (("停步", "停下脚步", "停住脚步", "脚步停下", "驻足"), {
        "asset": (("bms-action-brake-forward", "停步动作候选：沿原方向减速、前脚承重；属于将停的阶段，不等同已经站稳，也不自动添加回头。"),),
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
        "asset": (("smile-gently-unfolding", "笑容由静息向外展开的阶段候选；只控制笑弧，不代选情绪、视线或露齿。"),),
    }),
    (("笑容消退", "笑意消退", "笑容渐渐收回", "笑意渐渐收回"), {
        "asset": (("smile-fade", "笑容由展开回落的阶段候选；不用于笑容正在展开。"),),
    }),
    (("下眼睑微微抬起", "下眼睑轻轻抬起", "下睑轻轻抬起", "下睑微微抬起", "下眼睑抬起", "下睑抬起"), {
        "asset": (("eyelid-motion-lower-subtle-lift", "下睑轻托的局部候选：上睑维持原位、眼睛仍张开；不是眨眼、闭眼或强烈微眯。"),),
    }),
)

_CATEGORY_HINTS = {
    "呼吸": ("physiology", "生理状态"), "换气": ("physiology", "生理状态"),
    "生理状态": ("physiology", "生理状态"),
    "笑容": ("smile", "笑容"), "笑意": ("smile", "笑容"),
    "眼睑": ("eyelids", "眼睑动态"), "下眼睑": ("eyelids", "眼睑动态"),
    "上眼睑": ("eyelids", "眼睑动态"), "下睑": ("eyelids", "眼睑动态"), "上睑": ("eyelids", "眼睑动态"),
    "眼神": ("gaze", "视线"), "视线": ("gaze", "视线"),
    "表情": ("expression", "表情"), "神情": ("expression", "表情"),
    "动作": ("action", "动作"), "肢体动作": ("action", "动作"),
}

_ASSET_TARGETS = {
    "bms-head-left-part-turn": "head_pose", "action-step-stop-turn": "action",
    "eyelid-motion-natural-open": "eyelids",
    "lids-one-side-more-open": "expression", "emotion-pleasant-surprise": "expression",
    "emotion-shy-caught-off-guard": "expression", "emotion-beat-anticipation-first": "expression",
    "emotion-beat-anticipation-answer": "expression", "emotion-curious": "expression",
    "phys-breath-held-throat": "physiology", "gaze-camera": "gaze",
    "bms-action-brake-forward": "action", "phys-breath-even-rest": "physiology",
    "smile-gently-unfolding": "smile", "smile-fade": "smile",
    "eyelid-motion-lower-subtle-lift": "eyelids", "natural-gaze-distant-scene": "gaze",
}

_NEGATION = ("不要", "别", "不想", "不是", "并非", "不", "无", "避免", "排除", "禁止", "不能", "勿", "没有", "没", "未", "尚未")
_RANK = {"id": 0, "exact_name": 1, "alias": 2, "intent": 3, "title": 4, "text": 5, "value": 6}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().casefold()


def _negative(query: str) -> bool:
    return any(t in query for t in _NEGATION) or bool(re.search(r"\b(?:not|no|without|avoid|don't)\b", query))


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
    for phrase in set(phrases):
        term = normalize(phrase)
        if not term or (len(term) < 2 and q != term):
            continue
        start = 0
        while (index := q.find(term, start)) >= 0:
            spans.append((index, index + len(term), term))
            start = index + len(term)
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
    return list(hints.values())


def intent_hits(query: str, kind: str) -> dict:
    """Match registered positive phrase components without inferring values."""
    q = normalize(query)
    terms = set(registered_phrases(q, (p for phrases, _ in _FAMILIES for p in phrases)))
    result = {}
    for phrases, catalogs in _FAMILIES:
        term = next((p for p in sorted(phrases, key=len, reverse=True) if p in terms), None)
        if term is None:
            continue
        for order, (identity, reason) in enumerate(catalogs.get(kind, ())):
            result.setdefault(identity, {"kind": "alias" if q == term else "intent",
                                         "term": term, "reason": reason,
                                         "candidate_only": True, "order": order})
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
    intents = intent_hits(q, kind)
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
        elif any(q in normalize(s) for s in (row.get('description', ''), *row.get('tags', []))):
            match = dict(kind='text', term=query.strip(), reason='命中说明或标签原文；请核对实际写入维度。', candidate_only=True)
        elif _value_contains(row.get('value', ''), q):
            match = dict(kind='value', term=query.strip(), reason='命中素材值原文；实际写入字段见 target。', candidate_only=True)
        else:
            continue
        rank = (_RANK[match['kind']], match.pop('order', 0), row.get('dimension', ''), identity)
        matches.append((rank, {**deepcopy(row), 'match': match}))
    return [row for _, row in sorted(matches, key=lambda pair: pair[0])]


def search_templates(query: str = '') -> list[dict]:
    from .scene_templates import list_scene_templates
    return search_rows(list_scene_templates(), query, 'template')


def discover_choices(query: str, *, kind: str | None = None,
                     dimension: str | None = None, limit: int = 12) -> dict:
    """Cross-catalog read-only entry point with actionable no-match responses."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query 须为非空查询词。")
    if kind is not None and kind not in ("asset", "method", "template"):
        raise ValueError("kind 须为 asset、method 或 template。")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 须为正整数。")
    from .assets import _dimension, list_assets, load_asset_catalog
    from .discovery import discover_methods
    from .methods import load_methods

    axis = _dimension(dimension) if dimension is not None else None
    results = []
    if kind in (None, 'asset'):
        for row in list_assets(load_asset_catalog(), dimension=dimension, query=query):
            results.append({**row, 'catalog_kind': 'asset',
                            'next_command': ['ds', 'assets', 'show', row['id'], '--json']})
    if kind in (None, 'method'):
        rows = []
        for item in load_methods().values():
            primary = item['target'].rsplit('.', 1)[-1] if item['target'].startswith('subjects.') else item['target']
            if axis is None or axis == primary:
                rows.append(dict(id=item['id'], name=item['name'], target=item['target'],
                                 dimension=primary, category=item['category']))
        for row in discover_methods(rows, query):
            results.append({**row, 'catalog_kind': 'method',
                            'next_command': ['ds', 'method', 'schema', row['id'], '--json']})
    if kind in (None, 'template') and axis is None:
        for row in search_templates(query):
            results.append({**row, 'catalog_kind': 'template',
                            'write_fields': ['composition', 'framing', 'layout'],
                            'next_command': ['ds', 'template', 'show', row['id'], '--json']})
    # Stable sort preserves authored relevance order within each catalog.
    results.sort(key=lambda r: (_RANK.get(r['match']['kind'], 9), r['catalog_kind']))
    suggestions = []
    if not results:
        suggestions.append('换成单个动作或状态词，例如 回头、睁眼、期待、屏息；或输入完整素材/手法 ID。')
        if _negative(normalize(query)):
            suggestions.append('检测到否定词：未把否定要求映射成正向意图；请单独搜索要保留的正向选项。')
        if dimension:
            suggestions.append('维度筛选没有自动放宽；可去掉 --dimension 查看其它维度的候选。')
        suggestions.append('查看可选维度：ds assets coverage --json；查看模板：ds template list --json。')
    hints = dimension_hints(query, axis) if not results else []
    if hints:
        suggestions.append('只识别到维度，未替你选择状态；请按 dimension_suggestions 查看或补充具体状态。')
    notes = ['候选仅供选择，未修改场景；整句搜索只匹配登记的关键词，不保证覆盖全部需求。',
             '回头属于头部姿态，视线属于 gaze，情绪属于 expression，屏息属于 physiology；按需分别选择。']
    return dict(query=query, status='matches' if results else 'no_match',
                candidate_only=True, applied=False, total=len(results), results=results[:limit],
                notes=notes, suggestions=suggestions, dimension_suggestions=hints)
