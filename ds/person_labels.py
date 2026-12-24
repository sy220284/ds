"""Stable human display names for authored actor IDs, never free-text rewriting."""

from collections import Counter

from .scene_contract import _ALIAS_RE, _SUBJECT_RE


def cast_label(scene: dict, identity: str) -> str | None:
    production = scene.get("production")
    cast = production.get("cast", {}) if isinstance(production, dict) else {}
    record = cast.get(identity, {}) if isinstance(cast, dict) else {}
    label = record.get("label") if isinstance(record, dict) else None
    return " ".join(label.split()) if isinstance(label, str) and label.strip() else None


def actor_display_names(scene: dict, *, fallback: str = "主体") -> dict[str, str]:
    """Map declared actors to unique labels even when cast names are identical.

    Stable subject tokens are reserved for their owner; aliases never acquire
    another actor's stable token. Suffixes resolve collisions without changing
    authored cast records. If a constructed alias collides, use the stable
    token, whose exact association is already stated by the subject row.
    """
    fields = scene.get("fields")
    paths = [path for path in fields if isinstance(path, str)] if isinstance(fields, dict) else []
    identities = {match[1] for path in paths if (match := _SUBJECT_RE.fullmatch(path))}
    if any(_ALIAS_RE.fullmatch(path) for path in paths):
        identities.add("main")
    labels = {identity: cast_label(scene, identity) for identity in identities}
    counts = Counter(labels.values())
    reserved = {prefix + " " + identity: identity for identity in identities
                for prefix in ("主体", "人物")}
    names = {}
    for identity in sorted(identities):
        label = labels[identity]
        if label and counts[label] == 1 and reserved.get(label, identity) == identity:
            names[identity] = label
    used = set(names.values()) | reserved.keys()
    for identity in sorted(identities - names.keys()):
        label = labels[identity]
        candidate = f"{label}（主体 {identity}）" if label else None
        if candidate and candidate not in used:
            names[identity] = candidate
            used.add(candidate)
        else:
            names[identity] = f"{fallback} {identity}"
    return names
