"""Shared, editable presets for declared people. Never create a cast here."""
import re
from collections.abc import Sequence, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .author_facts import AuthorSpan
from .core.scene_types import SceneFields, FieldRecord

AGE = 20
GENDER = "女性"
HAIR = "披肩散发"
SOURCE = "default:person"
_HAIR = re.compile(r"披肩散发|披肩长发|短发|寸头|光头|秃头|高马尾|低马尾|马尾|发髻|丸子头|盘发|辫子|卷发|长发")
_AGE = re.compile(r"(?:[0-9]{1,3}|[一二三四五六七八九十百零两]+)岁|老年|中年|老人|少年|儿童|幼儿|婴儿|小孩")
# A gender-marked occupational/social role is an explicit identity noun,
# not a gender inference from a profession alone.
ROLE_NOUN = r"(?:游客|摄影师|设计师|画家|舞者|学生|模特|医生|厨师)"
GENDERED_ROLE = r"(?:女|男)" + ROLE_NOUN
_GENDER = re.compile(GENDERED_ROLE + r"|男性|男生|男子|男孩|男人|男士|男青年|男孩儿|女性|女生|女子|女孩|女人|女士|女青年|非二元")


# A named past age followed directly by a temporal noun is an event-time
# reference, not evidence of the current actor's age or roster.
_TEMPORAL_AGE = re.compile(
    r"(?:" + _AGE.pattern + r"|青年|童年|幼年|年轻)(?=时(?:期|代|候|光)?|之时|年代|阶段)"
)


def current_identity_view(text: str) -> str:
    """Mask temporal age references at their original offsets for identity only."""
    masked = list(text)
    for match in _TEMPORAL_AGE.finditer(text):
        masked[match.start():match.end()] = "\uffff" * len(match.group())
    return "".join(masked)


# One continuous identity phrase shares a local polarity. In “不是35岁男性”
# neither component is an independently affirmed age/sex. Separate clauses
# and unrelated actions retain their own scope.
_IDENTITY_PHRASE = re.compile(
    r"(?:" + _AGE.pattern + r")(?:(?:的)?(?:留着)?(?:" + _HAIR.pattern + r"))?(?:的)?(?:" + _GENDER.pattern + r")?"
    r"|(?:" + _HAIR.pattern + r")(?:的)?(?:" + _GENDER.pattern + r")?"
    r"|(?:" + _GENDER.pattern + r")")


def _identity_evidence(text: str, *, physical_owner: bool = True) -> list[tuple[str, "AuthorSpan"]]:
    from .author_facts import AuthorSpan, scoped_matches
    result: list[tuple[str, AuthorSpan]] = []
    for span in scoped_matches(current_identity_view(text),_IDENTITY_PHRASE,physical_owner=physical_owner):
        for axis, pattern in (("age",_AGE),("gender",_GENDER),("hair",_HAIR)):
            result.extend((axis,AuthorSpan(m.group(),span.start+m.start(),
                                           span.start+m.end(),span.state))
                          for m in pattern.finditer(span.text))
    return result


def identity_conflicts(goal: str, appearance: str) -> list[tuple[str, "AuthorSpan"]]:
    """Compare definite, unique physical identity facts of a known single actor.

    Only exact ages and explicit gender classes can prove incompatibility.
    A complex, quoted, represented, negated or ambiguous phrase does not
    authorize creating or relabelling an actor.
    """
    from .intent_planner import _number_value

    def canonical(axis: str, value: str) -> str | int | None:
        if axis == "gender":
            return "male" if value.startswith("男") else "female" if value.startswith("女") else value
        if axis == "age" and value.endswith("岁"):
            return _number_value(value[:-1])
        return None

    expected = _identity_evidence(goal)
    actual = _identity_evidence(appearance)
    conflicts = []
    for axis in ("age", "gender"):
        # Multiple alternatives, coarse age bands or negated identities are
        # not a reliable single-value contradiction.
        wanted = [(canonical(axis, span.text),span) for key,span in expected
                  if key==axis and span.state=="affirmed"]
        found = [(canonical(axis, span.text),span) for key,span in actual
                 if key==axis and span.state=="affirmed"]
        wanted_values = {value for value,_ in wanted}
        found_values = {value for value,_ in found}
        if (len(wanted_values)==1 and len(found_values)==1
                and None not in wanted_values and None not in found_values
                and wanted_values != found_values):
            conflicts.append((axis,wanted[0][1]))
    return conflicts


def _axis_fallback(axis: str, goal: str, fallback: str) -> str:
    rows = [span for key,span in _identity_evidence(goal) if key==axis]
    affirmative = {span.text for span in rows if span.state=="affirmed"}
    if len(affirmative)==1 and all(span.state=="affirmed" or span.text not in affirmative for span in rows):
        return next(iter(affirmative))
    # A known contradiction or uncertain/negative axis is not missing.
    return "" if rows else fallback


def complete_identity(text: str, *, goal: str = "") -> str:
    """Augment recognized identity only where the full author goal permits."""
    age = "" if _AGE.search(text) else _axis_fallback("age",goal,f"{AGE}岁")
    gender = "" if _GENDER.search(text) else _axis_fallback("gender",goal,GENDER)
    return "，".join(filter(None, (text, age + gender)))


def identity(text: str) -> str:
    """Keep explicit age/sex cues in a single-person brief."""
    age = _AGE.search(text)
    gender = _GENDER.search(text)
    return (age[0] if age else f"{AGE}岁") + (gender[0] if gender else GENDER)


def _positive_cues(text: str) -> str:
    """Mask unproven identity components while retaining group/owner wording."""
    from .author_facts import visible_text
    masked = list(current_identity_view(visible_text(text)))
    allowed = {(span.start,span.end) for _,span in _identity_evidence(text)
               if span.state=="affirmed"}
    for _,span in _identity_evidence(text,physical_owner=False):
        if (span.start,span.end) not in allowed:
            masked[span.start:span.end] = " " * (span.end-span.start)
    return "".join(masked)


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
        if (scene.get("detail_level") == "unified" and axis in reference_identity_axes(scene).get(owner, set())
                and record.get("source") == SOURCE):
            fields.pop(path)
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


def reference_identity_axes(scene: Mapping[str, object]) -> dict[str, set[str]]:
    """Resolve only declared per-actor identity/body/hair reference ownership.

    An unscoped identity reference defers both baseline axes. A binding with
    declared parts only owns the specified identity features; a hair-only
    binding never freezes another actor or the rest of the face.
    """
    from .production import references_for_delivery
    from .identity_contract import _SCOPES
    production = scene.get("production")
    bindings = production.get("reference_bindings", []) if isinstance(production, dict) else []
    result: dict[str, set[str]] = {}
    if not isinstance(bindings, list):
        bindings = []
    for ref in references_for_delivery(dict(scene)):
        if not isinstance(ref, dict) or not isinstance(ref.get("subject"), str):
            continue
        role = ref.get("role")
        if role not in ("identity", "body", "hair"):
            continue
        owner = ref["subject"]
        matched = [b for b in bindings if isinstance(b, dict) and b.get("ref_id") == ref.get("id")
                   and b.get("subject", owner) == owner and isinstance(b.get("parts"), list)]
        scope = set(_SCOPES[role])
        if matched:
            scope = {part for b in matched for part in b["parts"] if isinstance(part, str)} & scope
        axes = result.setdefault(owner, set())
        if scope.intersection({"face", "eyes", "nose", "mouth", "skin", "body", "marks", "hands"}):
            axes.add("appearance")
        if "hair" in scope:
            axes.add("hair")
    return result


def preset_fields(fields: Mapping[str, object], prefixes: Sequence[str], scene: dict[str, object]) -> SceneFields:
    """Only supply omitted fields. Unknown and N/A are deliberate author choices."""
    result: dict[str, FieldRecord] = {}
    provenance=scene.get("provenance")
    if isinstance(provenance,dict) and provenance.get("content_authority")=="author":
        return result
    goal = scene.get("goal")
    production = scene.get("production")
    cast = production.get("cast") if isinstance(production, dict) else None
    cues = _positive_cues(goal) if isinstance(goal, str) else ""
    single = cues if len(prefixes) == 1 else ""
    # A shared age or gender requires an explicit group phrase. Do not assign
    # an individual cue to every member of a mixed cast.
    group = re.search(r"(?:两|三|2|3)(?:位|个)(?:[0-9]{1,3}岁的?)?(?:成年)?(?:男性|女性|男子|女子|男生|女生)", cues)
    identity_cue = single or (group[0] if group and len(prefixes) > 1 else "")
    single_goal = goal if isinstance(goal, str) and len(prefixes) == 1 else ""
    identity_evidence = _identity_evidence(single_goal)
    from .default_visual_vetoes import exact_default_vetoes
    tied_hair_veto = exact_default_vetoes(scene, declared_prefixes=prefixes).get("hair")
    tied_hair = tied_hair_veto.literal if tied_hair_veto else None
    age_unclear = any(axis=="age" and span.state != "affirmed" for axis,span in identity_evidence)
    gender_unclear = any(axis=="gender" and span.state != "affirmed" for axis,span in identity_evidence)
    hair_excludes_default = any(axis=="hair" and span.state != "affirmed" and span.text in ("披肩散发","披肩长发")
                                for axis,span in identity_evidence)
    # Resolve the same explicitly authored owner used at delivery. The
    # binding validator still rejects incompatible roles or owners later.
    from .production import references_for_delivery
    refs = references_for_delivery(scene)
    identities = [ref.get("subject") for ref in refs if isinstance(ref, dict)
                  and ref.get("role") == "identity"] if isinstance(refs, list) else []
    scoped = reference_identity_axes(scene) if scene.get("detail_level") == "unified" else {}
    for prefix in sorted(prefixes):
        appearance, hair = prefix + "appearance", prefix + "hair"
        owner = prefix.split(".")[1] if prefix.startswith("subjects.") else "main"
        actor = cast.get(owner) if isinstance(cast, dict) else None
        actor = actor if isinstance(actor, dict) else {}
        if scene.get("detail_level") != "unified" and owner in identities:
            continue
        bound = scoped.get(owner, set())
        if appearance not in fields and "appearance" not in bound and not ("face" in actor or "body" in actor):
            age = _AGE.search(identity_cue)
            gender = _GENDER.search(identity_cue)
            age_value = age[0] if age else "" if age_unclear else f"{AGE}岁"
            gender_value = gender[0] if gender else "" if gender_unclear else GENDER
            result[appearance] = {"status": "specified", "value": (age_value + gender_value) or "人物",
                                  "source": "brief:identity" if age or gender or age_unclear or gender_unclear else SOURCE}
        item = fields.get(appearance)
        description = item.get("value") if isinstance(item, dict) else None
        style = _HAIR.search(_positive_cues(description)) if isinstance(description, str) else None
        style = style or _HAIR.search(single)
        if (hair not in fields and "hair" not in bound and "hair" not in actor
                and not any(prefix + key in fields for key in ("hair_style", "hair_topology"))
                and (style is not None or tied_hair is not None or not hair_excludes_default)):
            result[hair] = {"status": "specified", "value": style[0] if style else tied_hair or HAIR,
                            "source": "brief:hair" if style or tied_hair else SOURCE}
    return result
