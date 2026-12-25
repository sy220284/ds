"""Shared, editable presets for declared people. Never create a cast here."""
import re
from collections.abc import Sequence, Mapping
from .core.scene_types import SceneFields, FieldRecord

AGE = 20
GENDER = "女性"
HAIR = "披肩散发"
SOURCE = "default:person"
_HAIR = re.compile(r"披肩散发|披肩长发|短发|寸头|光头|秃头|高马尾|低马尾|马尾|发髻|盘发|辫子|卷发|长发")
_AGE = re.compile(r"(?:[0-9]{1,3}|[一二三四五六七八九十百零两]+)岁|老年|中年|老人|少年|儿童|幼儿|婴儿|小孩")
_GENDER = re.compile(r"男性|男生|男子|男孩|男人|男士|男青年|男孩儿|女性|女生|女子|女孩|女人|女士|女青年|非二元")


def complete_identity(text: str) -> str:
    """Only augment the planner's recognized identity, never rewrite authored fields."""
    age = "" if _AGE.search(text) else f"{AGE}岁"
    gender = "" if _GENDER.search(text) else GENDER
    return "，".join(filter(None, (text, age + gender)))


def identity(text: str) -> str:
    """Keep explicit age/sex cues in a single-person brief, supplying missing axes."""
    age = _AGE.search(text)
    gender = _GENDER.search(text)
    return (age[0] if age else f"{AGE}岁") + (gender[0] if gender else GENDER)


def _positive_cues(text: str) -> str:
    """Do not project exclusions or embedded imagery onto the portrait."""
    from .goal_claims import local_question
    return "，".join(match.group() for match in re.finditer(r"[^，,。；;\n！？!?]+", text)
                    if not local_question(text, match.start(), match.group())
                    and not re.search(r"不|没有|禁止|避免|排除|屏幕|海报|画像|照片|倒影|文字|[“「]", match.group()))


def discard_default_hair[T](fields: dict[str, T], scene: Mapping[str, object]) -> None:
    """A specific hairstyle supersedes only our own, editable fallback."""
    coherence = scene.get("coherence")
    fixed = coherence.get("fixed") if isinstance(coherence, dict) else None
    production = scene.get("production")
    cast = production.get("cast", {}) if isinstance(production, dict) else {}
    for path in list(fields):
        if not isinstance(path, str) or not path.endswith((".appearance", ".hair")):
            continue
        prefix, axis = path.rsplit(".", 1)
        owner = prefix.split(".")[1] if prefix.startswith("subjects.") else "main"
        actor = cast.get(owner, {}) if isinstance(cast, dict) else {}
        record = fields[path]
        if not isinstance(actor, dict) or not isinstance(record, dict) or record.get("locked") or (isinstance(fixed, dict) and path in fixed):
            continue
        if axis == "hair" and "hair" in actor and record.get("source") == SOURCE:
            fields.pop(path)
        if axis == "appearance" and ("face" in actor or "body" in actor):
            if record.get("source") == SOURCE:
                fields.pop(path)
            elif record.get("source") == "intent:literal + default:person" and isinstance(record.get("value"), str):
                goal = scene.get("goal")
                if isinstance(goal, str) and not _AGE.search(_positive_cues(goal)):
                    # Only remove the known appended default age, retaining explicit gender/description.
                    record["value"] = re.sub(r"，20岁$", "", record["value"])
    for path in list(fields):
        if not isinstance(path, str) or not path.endswith((".hair_style", ".hair_topology")):
            continue
        detail = fields[path]
        if not isinstance(detail, dict) or detail.get("status") not in ("specified", "variable", "inherited"):
            continue
        # Atlas quality may add natural movement to its existing loose-hair
        # fallback; this is not an authored alternative hairstyle.
        if detail.get("source") == "default:atlas-quality-v1":
            from .composition_policy import owned_default_value
            if owned_default_value(path, detail.get("value")):
                continue
        key = path.rsplit(".", 1)[0] + ".hair"
        old = fields.get(key)
        if (isinstance(old, dict) and old.get("source") == SOURCE and old.get("value") == HAIR
                and not old.get("locked") and not (isinstance(fixed, dict) and key in fixed)):
            del fields[key]


def preset_fields(fields: Mapping[str, object], prefixes: Sequence[str], scene: dict[str, object]) -> SceneFields:
    """Only supply omitted fields. Unknown and N/A are deliberate author choices."""
    result: dict[str, FieldRecord] = {}
    goal = scene.get("goal")
    production = scene.get("production")
    cast = production.get("cast") if isinstance(production, dict) else None
    cues = _positive_cues(goal) if isinstance(goal, str) else ""
    single = cues if len(prefixes) == 1 else ""
    # A shared age or gender requires an explicit group phrase. Do not assign
    # an individual cue to every member of a mixed cast.
    group = re.search(r"(?:两|三|2|3)(?:位|个)(?:[0-9]{1,3}岁的?)?(?:成年)?(?:男性|女性|男子|女子|男生|女生)", cues)
    identity_cue = single or (group[0] if group and len(prefixes) > 1 else "")
    # Resolve the same explicitly authored owner used at delivery. The
    # binding validator still rejects incompatible roles or owners later.
    from .production import references_for_delivery
    refs = references_for_delivery(scene)
    identities = [ref.get("subject") for ref in refs if isinstance(ref, dict)
                  and ref.get("role") == "identity"] if isinstance(refs, list) else []
    for prefix in sorted(prefixes):
        appearance, hair = prefix + "appearance", prefix + "hair"
        owner = prefix.split(".")[1] if prefix.startswith("subjects.") else "main"
        actor = cast.get(owner) if isinstance(cast, dict) else None
        actor = actor if isinstance(actor, dict) else {}
        if owner in identities:
            continue
        if appearance not in fields and not ("face" in actor or "body" in actor):
            result[appearance] = {"status": "specified", "value": identity(identity_cue),
                                  "source": "brief:identity" if _GENDER.search(identity_cue) or _AGE.search(identity_cue) else SOURCE}
        item = fields.get(appearance)
        description = item.get("value") if isinstance(item, dict) else None
        style = _HAIR.search(_positive_cues(description)) if isinstance(description, str) else None
        style = style or _HAIR.search(single)
        if hair not in fields and "hair" not in actor and not any(prefix + key in fields for key in ("hair_style", "hair_topology")):
            result[hair] = {"status": "specified", "value": style[0] if style else HAIR,
                            "source": "brief:hair" if style else SOURCE}
    return result
