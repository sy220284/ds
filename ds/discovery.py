"""Offline, curated discovery for the bundled method registry."""
from __future__ import annotations

from functools import lru_cache
import unicodedata

from ._discovery_data import ALIASES, ATLAS_IDS, INTENTS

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


def discover_methods(rows: list[dict], query: str) -> list[dict]:
    """Rank runnable rows already filtered by the requested category/axis."""
    raw, key = _text(query), _phrase(query)
    if not raw:
        return [{**row, **origin_for(row["id"])}
                for row in sorted(rows, key=lambda row: (row["category"], row["id"]))]
    if not key:
        return []
    from .intent_search import intent_hits, registered_phrases, category_only, _negative
    choice_intents = intent_hits(query, "method")
    aliases, intents = _index()
    alias = aliases.get(key)
    phrase_aliases = {}
    for phrase in registered_phrases(query, (term for _, term in aliases.values())):
        identity, term = aliases[_phrase(phrase)]
        phrase_aliases.setdefault(identity, term)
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
        elif _negative(raw) or category_only(raw):
            continue
        elif alias and alias[0] == identity:
            rank, kind, term, reason = (2, 0), "alias", alias[1], "命中此手法的常用别名。"
        elif identity in candidates:
            index, reason = candidates[identity]
            rank, kind, term = (3, index), "intent", intent[0]
        elif any(key == _phrase(mood) or (len(key) >= 2 and key in _phrase(mood)) for mood in row.get("moods", [])) or key in _phrase(row.get("aesthetic_effect", "")):
            rank, kind, term, reason = (3, 0), "aesthetic", query.strip(), "命中该手法登记的读感或情绪候选；仍须核对实际写入维度。"
        elif identity in choice_intents:
            entry = choice_intents[identity]
            rank, kind, term, reason = (3, entry["order"]), "intent", entry["term"], entry["reason"]
        elif identity in phrase_aliases:
            term = phrase_aliases[identity]
            rank, kind, reason = (3, 0), "intent", "整句中命中已登记的手法别名；仅提供候选，不代表整句需求已满足。"
        elif raw in _text(f"{identity} {title}"):
            rank, kind, term, reason = (4, 0), "title", query.strip(), "命中名称或编号片段。"
        else:
            continue
        hit = {"kind": kind, "term": term, "reason": reason, "candidate_only": kind in {"intent", "aesthetic"}}
        matches.append((rank, row["category"], identity, {**row, **origin_for(identity), "match": hit}))
    return [row for _, _, _, row in sorted(matches, key=lambda match: match[:3])]
