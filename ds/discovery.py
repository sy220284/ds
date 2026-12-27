"""Offline, curated discovery for the bundled method registry."""
from __future__ import annotations

from functools import lru_cache
import unicodedata

from ._discovery_data import ALIASES, ATLAS_IDS, INTENTS, RETRIEVAL_ALIASES

_LEAD = ("这组照片里", "这张照片里", "这张图里", "这张图", "这张", "这幅图里",
         "这幅图", "人物的", "人物", "请问", "怎么处理", "如何处理")
_TAIL = ("怎么优化", "怎么处理", "怎么解决", "怎么改", "怎么办", "如何处理",
         "怎么修", "怎么拍", "了吗", "了", "吗", "呢", "呀")


def _text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _phrase(value: str) -> str:
    return "".join(c for c in _text(value) if c.isalnum())


def _intent_keys(key: str):
    """Only peel small conversational wrappers; never infer negation or concepts."""
    yield key
    for _ in range(4):
        old = key
        lead = next((p for p in _LEAD if key.startswith(p) and len(key) > len(p)), "")
        if lead:
            key = key[len(lead):]
        tail = next((s for s in _TAIL if key.endswith(s) and len(key) > len(s)), "")
        if tail:
            key = key[:-len(tail)]
        if key == old:
            break
        yield key


@lru_cache(maxsize=1)
def _index():
    aliases = {_phrase(term): (identity, term) for identity, terms in ALIASES for term in terms}
    intents = {_phrase(term): (term, candidates) for terms, candidates in INTENTS for term in terms}
    return aliases, intents


@lru_cache(maxsize=1)
def _title_index():
    from .methods import load_methods
    result={}
    for item in load_methods().values():
        result.setdefault(_text(item["name"]), []).append(item["id"])
    return {k:tuple(v) for k,v in result.items()}


@lru_cache(maxsize=1)
def _method_ids():
    return frozenset(_text(identity) for identities in _title_index().values() for identity in identities)


_NEW_ALIASES = frozenset(_phrase(term) for _, terms in RETRIEVAL_ALIASES for term in terms)


class DiscoveryIndexError(ValueError):
    """Frozen index data failed its integrity check."""


def _index_check(condition: bool, message: str) -> None:
    """数据表自检用显式异常，不随 python -O 失效。"""
    if not condition:
        raise DiscoveryIndexError(message)


def validate_index(registry: dict) -> None:
    """Check frozen crosswalk and curated metadata against the actual registry."""
    aliases, intents = _index()
    _index_check(len(ATLAS_IDS) == 148, "图谱 ID 数量与冻结值不符。")
    _index_check(ATLAS_IDS <= set(registry), "图谱 ID 超出手法注册表。")
    _index_check(ATLAS_IDS == {i for i, m in registry.items() if m["category"] in {
        f"{n:02}" for n in range(1, 21)
    }}, "图谱 ID 与注册表分类不一致。")
    _index_check(len(aliases) == sum(len(terms) for _, terms in ALIASES) and "" not in aliases, "别名表数量或空项不一致。")
    _index_check(len(intents) == sum(len(terms) for terms, _ in INTENTS) and "" not in intents, "意图表数量或空项不一致。")
    _index_check(all(identity in registry for identity, _ in aliases.values()), "别名指向未注册的手法。")
    for _, candidates in intents.values():
        ids = [identity for identity, _ in candidates]
        _index_check(1 <= len(ids) <= 3 and len(set(ids)) == len(ids), "意图候选数须为 1–3 且不重复。")
        _index_check(all(identity in registry and why.strip() for identity, why in candidates), "意图候选须指向已注册手法且带说明。")


def origin_for(identifier: str) -> dict[str, str | None]:
    """Report the frozen original-atlas crosswalk without accessing private files."""
    if identifier in ATLAS_IDS:
        return {"origin": "atlas", "source_method_id": identifier}
    return {"origin": "builtin", "source_method_id": None}


def method_discovery_row(record: dict, axis: str | None = None) -> dict | None:
    """Project one executable catalog record for list, discover and recommend.

    Scope and shared-control families come from the same reviewed contracts as
    method schema. Linked writes remain distinct from the primary target.
    """
    from copy import deepcopy
    from .actor_applicability import method_requirements
    from .coverage_inventory import method_applicability
    from .dimensions import axis_for_path, method_dimension_match
    from .method_family_view import family_details
    primary,linked=method_dimension_match(record,axis) if axis is not None else (True,[])
    if not (primary or linked):
        return None
    return {'id':record['id'],'name':record['name'],'category':record['category'],
            'target':record['target'],'dimension':axis_for_path(record['target']),
            'requirements':method_requirements(record),'applicability':method_applicability(record),
            **family_details(record),
            **({'matched_by':'primary' if primary else 'linked','matched_write_paths':linked} if axis is not None else {}),
            **{key:deepcopy(record[key]) for key in ('aesthetic_effect','moods','impact') if key in record}}


def discover_methods(rows: list[dict], query: str) -> list[dict]:
    """Rank runnable rows already filtered by the requested category/axis."""
    raw, key = _text(query), _phrase(query)
    if not raw:
        return [{**row, **origin_for(row["id"])}
                for row in sorted(rows, key=lambda row: (row["category"], row["id"]))]
    if not key:
        return []
    # A complete registered ID is an identity lookup, not a phrase such as
    # "bokeh" embedded in another method's hyphenated ID. Do not widen a
    # filter when the requested exact ID exists outside the filtered rows.
    if raw in _method_ids():
        return [{**row, **origin_for(row["id"]), "match":{
            "kind":"id", "term":row["id"], "reason":"编号完全命中。", "candidate_only":False}}
                for row in rows if raw == _text(row["id"])]
    from .intent_search import intent_hits, registered_phrases, category_only, _negative
    choice_intents = intent_hits(query, "method")
    aliases, intents = _index()
    alias = aliases.get(key)
    # Positive complete registered names, aliases and curated intent phrases,
    # with longest overlap protection. No generated ngrams or value prose.
    # Filtered rows remain hard filters but the global alias/intent vocabulary
    # still protects a longer phrase from an unrelated short alias.
    titles = _title_index()
    vocabulary = {*titles, *(term for _, term in aliases.values()),
                  *(term for term, _ in intents.values())}
    matched_phrases = registered_phrases(query, vocabulary)
    phrase_aliases = {}; phrase_intents = {}
    for phrase in matched_phrases:
        for identity in titles.get(_text(phrase), []):
            phrase_aliases.setdefault(identity, phrase)
        if entry := aliases.get(_phrase(phrase)):
            identity, term = entry
            phrase_aliases.setdefault(identity, term)
        if entry := intents.get(_phrase(phrase)):
            term, choices = entry
            for index, (identity, reason) in enumerate(choices):
                phrase_intents.setdefault(identity, (index, term, reason))
    intent = next((intents[k] for k in _intent_keys(key) if k in intents), None)
    candidates = ({identity: (index, reason) for index, (identity, reason) in enumerate(intent[1])}
                  if intent else {})
    matches = []
    for row in rows:
        identity, title = row["id"], row["name"]
        if raw == _text(identity):
            rank, kind, term, reason = (0, 0), "id", identity, "编号完全命中。"
        elif key == _phrase(title):
            rank, kind, term, reason = (1, 0), "exact_name", title, "完整名称命中。"
        elif intent and key in intents:
            if identity not in candidates:
                continue
            index, reason = candidates[identity]
            rank, kind, term = (2, index), "intent", intent[0]
        elif _negative(raw) or category_only(raw):
            continue
        elif alias and alias[0] == identity:
            rank, kind, term, reason = (2, 0), "alias", alias[1], "命中此手法的常用别名。"
            if key in _NEW_ALIASES:
                reason = "命中摄影/构图词汇的既有手法候选；须核对参数、实际场景与输出维度。"
        elif identity in candidates:
            index, reason = candidates[identity]
            rank, kind, term = (3, index), "intent", intent[0]
        elif any(key == _phrase(mood) or (len(key) >= 2 and key in _phrase(mood)) for mood in row.get("moods", [])) or key in _phrase(row.get("aesthetic_effect", "")):
            rank, kind, term, reason = (3, 0), "aesthetic", query.strip(), "命中该手法登记的读感或情绪候选；仍须核对实际写入维度。"
        elif identity in choice_intents:
            entry = choice_intents[identity]
            rank, kind, term, reason = (3, entry["order"]), "intent", entry["term"], entry["reason"]
        elif identity in phrase_intents:
            index, term, reason = phrase_intents[identity]
            rank, kind = (3, index), "intent"
        elif identity in phrase_aliases:
            term = phrase_aliases[identity]
            rank, kind, reason = (3, 0), "intent", "整句中命中已登记的手法名称或别名；仅提供候选，不代表整句需求已满足。"
        elif raw in _text(f"{identity} {title}"):
            rank, kind, term, reason = (4, 0), "title", query.strip(), "命中名称或编号片段。"
        else:
            continue
        hit = {"kind": kind, "term": term, "reason": reason, "candidate_only": kind in {"intent", "aesthetic"} or (kind == "alias" and key in _NEW_ALIASES)}
        matches.append((rank, row["category"], identity, {**row, **origin_for(identity), "match": hit}))
    return [row for _, _, _, row in sorted(matches, key=lambda match: match[:3])]
