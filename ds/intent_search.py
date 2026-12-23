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
_ASSET_TARGETS = {
    "bms-head-left-part-turn": "head_pose", "action-step-stop-turn": "action",
    "eyelid-motion-natural-open": "eyelids",
    "lids-one-side-more-open": "expression", "emotion-pleasant-surprise": "expression",
    "emotion-shy-caught-off-guard": "expression", "emotion-beat-anticipation-first": "expression",
    "emotion-beat-anticipation-answer": "expression", "emotion-curious": "expression",
    "phys-breath-held-throat": "physiology", "gaze-camera": "gaze",
}

_NEGATION = ("不要", "别", "不想", "不是", "并非", "不", "无", "避免", "排除", "禁止", "不能", "勿")
_RANK = {"id": 0, "exact_name": 1, "alias": 2, "intent": 3, "title": 4, "text": 5, "value": 6}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().casefold()


def _negative(query: str) -> bool:
    return any(t in query for t in _NEGATION) or bool(re.search(r"\b(?:not|no|without|avoid|don't)\b", query))


def intent_hits(query: str, kind: str) -> dict:
    """Exact aliases or explicit positive phrase components, never negated text."""
    q = normalize(query)
    if not q or _negative(q):
        return {}
    result = {}
    for phrases, catalogs in _FAMILIES:
        term = next((p for p in sorted(phrases, key=len, reverse=True)
                     if q == p or (len(p) >= 2 and p in q)), None)
        if not term:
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
                                 dimension=primary, category=item['category'],
                                 **{key: deepcopy(item[key]) for key in ('aesthetic_effect', 'moods', 'impact') if key in item}))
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
    notes = ['候选仅供选择，未修改场景；整句搜索只匹配登记的关键词，不保证覆盖全部需求。',
             '回头属于头部姿态，视线属于 gaze，情绪属于 expression，屏息属于 physiology；按需分别选择。']
    return dict(query=query, status='matches' if results else 'no_match',
                candidate_only=True, applied=False, total=len(results), results=results[:limit],
                notes=notes, suggestions=suggestions)
