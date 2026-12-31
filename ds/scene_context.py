"""Small explicit context policy; never infer a new scene or rewrite artistic intent."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

_ACTIVE = {'specified', 'inherited', 'variable'}
_NONPHOTO = re.compile(r'水彩(?:画|插画)?|水墨|国画|油画|版画|剪纸|纸雕|矢量插画|平面插画|像素画|像素艺术|watercolou?r|ink painting|oil painting|vector illustration', re.I)
_PHOTO = re.compile(r'摄影|照片|相机|photo|camera', re.I)


def nonphotographic_medium(fields: dict) -> bool:
    """Only explicit whole-frame medium or unambiguous authored style counts."""
    for path in ('style', 'aesthetics', 'post'):
        entry = fields.get(path, {})
        if entry.get('status') not in _ACTIVE:
            continue
        value = entry.get('value')
        if isinstance(value, dict) and value.get('scope') == 'whole_frame':
            medium = value.get('render_medium')
            if medium in ('photography', '3d'):
                return False
            if medium == 'illustration':
                return True
    entry = fields.get('style', {})
    value = entry.get('value') if entry.get('status') in _ACTIVE else None
    return isinstance(value, str) and bool(_NONPHOTO.search(value)) and not bool(_PHOTO.search(value))


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def _contains_unquoted(text, fragment):
    from .core.literal_text import _unquoted_characters
    if not isinstance(text,str):
        return False
    eligible = {index for index, _ in _unquoted_characters(text)}
    start = text.find(fragment)
    while start >= 0:
        if all(index in eligible for index in range(start,start+len(fragment))):
            return True
        start = text.find(fragment, start+len(fragment))
    return False


def provenance_issues(scene: dict) -> list[dict]:
    raw = scene.get('provenance')
    if raw is None and 'provenance' not in scene:
        return []
    invalid = not isinstance(raw, dict) or set(raw) - {'original_goal', 'goal_review', 'intent_review', 'method_parameter_receipts', 'author_subject_bindings', 'content_authority'}
    if not invalid:
        invalid = not _text(raw.get('original_goal'))
    if not invalid and 'goal_review' in raw:
        rows = raw['goal_review']
        invalid = not isinstance(rows, list) or any(
            not isinstance(row, dict) or set(row) != {'path', 'previous_fragments'}
            or not _text(row.get('path'))
            or not isinstance(row.get('previous_fragments'), list)
            or not all(_text(item) for item in row['previous_fragments'])
            for row in rows
        )
    if not invalid and 'content_authority' in raw:
        invalid = raw['content_authority'] != 'author'
    if not invalid and 'intent_review' in raw:
        from .flow_contract import valid_intent_review
        invalid = not valid_intent_review(raw['intent_review'])
    if not invalid and 'method_parameter_receipts' in raw:
        from .method_parameter_receipts import valid_method_parameter_receipts
        invalid = not valid_method_parameter_receipts(raw['method_parameter_receipts'])
    if not invalid and 'author_subject_bindings' in raw:
        from .actor_roster import valid_binding_receipt
        invalid = not valid_binding_receipt(raw['author_subject_bindings'])
    if invalid:
        return [{'severity':'error','code':'INVALID_PROVENANCE','path':'provenance',
                 'message':'provenance 仅保存 original_goal、goal_review、intent_review、method_parameter_receipts、author_subject_bindings 和 content_authority；来源记录不进入提示词。'}]
    issues = []
    goal = scene.get('goal', '')
    for row in raw.get('goal_review', []):
        fragments = [item for item in row['previous_fragments'] if _contains_unquoted(goal,item)]
        if fragments:
            issues.append({'severity':'error','code':'GOAL_STALE_VALUE','path':'goal',
                'related_path':row['path'],
                'message':f"{row['path']} 已修改，但 goal 仍包含旧描述「{'、'.join(fragments)}」。请用 revise 的 goal 与当前字段一起明确修订；不会猜测删除原意。"})
    return issues


def _fragments(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if len(value.strip()) >= 2 else []
    if isinstance(value, list):
        return [part for item in value for part in _fragments(item)]
    if isinstance(value, dict):
        # Textual fields only: never substitute IDs, ratios or boolean flags in prose.
        return [part for key, item in value.items() if key in ('description', 'color', 'name')
                for part in _fragments(item)]
    return []


def _goal_fragments(path: str, value: Any) -> list[str]:
    """Path-owned literal visual text; do not scan arbitrary nested keys or IDs."""
    fragments = _fragments(value)
    if path == "light" and isinstance(value, dict):
        # The legacy structured light contract admits these top-level visual
        # descriptors explicitly. Their authored phrases have the same
        # ownership as light.description, unlike numeric rig coordinates or
        # unknown metadata. Do not reinterpret opaque IDs or other leaves.
        for key in ("quality", "direction"):
            if isinstance(value.get(key), str):
                fragments.extend(_fragments(value[key]))
    return list(dict.fromkeys(fragments))


GOAL_LITERAL_REVIEW_MESSAGE = (
    "本次选择会移除 goal 明确引用的已有描述，但不会擅自改写目标。"
    "请先用 ds revise 明确修订 goal（必要时同时修订字段；换景可用 relocate），再应用素材或手法。"
)


def goal_literal_review(before: dict, after: dict) -> dict | None:
    """Detect exact, unquoted, removed goal fragments in an atomic proposal.

    Only existing active textual values and descriptive leaves count. This
    is not semantic contradiction detection: a retained exact fragment (e.g.
    append) is not stale by this rule. No goal or provenance is modified.
    """
    from .goal_claims import control_value, equivalent, goal_claims
    goal = before["goal"]
    current_goal = after["goal"]
    bindings = current_bindings = None
    conflicts = []
    for path, old in sorted(before["fields"].items()):
        new = after["fields"].get(path, {})
        if old.get("status") not in _ACTIVE:
            continue
        old_value = old.get("value")
        new_value = new.get("value") if new.get("status") in _ACTIVE else None
        if old_value == new_value:
            continue
        old_control = control_value(path, old)
        new_control = control_value(path, new)
        if old_control is not None and equivalent(path, old_control, new_control) and not isinstance(old_value, dict):
            # A different spelling of the same control (4:5 vs 8:10)
            # is not a changed visual fact or permission to edit free prose.
            continue
        if old_control is not None and not equivalent(path, old_control, new_control):
            if bindings is None:
                bindings = goal_claims(before)
                current_bindings = bindings if current_goal == goal else goal_claims(after)
            removed = list(dict.fromkeys(
                claim.phrase for claim in bindings
                if claim.path == path and equivalent(path, claim.value, old_control)
                and any(current.path == path and equivalent(path, current.value, old_control) for current in current_bindings)
            ))
            # Keep existing protection for descriptive leaves of a typed field;
            # never treat a known shot token inside an unrelated garment as
            # a claim about the camera.
            if isinstance(old_value, dict):
                removed.extend(part for part in _goal_fragments(path, old_value)
                               if _contains_unquoted(goal, part) and _contains_unquoted(current_goal, part)
                               and not any(_contains_unquoted(value, part) for value in _goal_fragments(path, new_value)))
            if removed:
                conflicts.append({"path": path, "previous_fragments": list(dict.fromkeys(removed))})
            continue
        retained = _goal_fragments(path, new_value)
        removed = list(dict.fromkeys(
            fragment for fragment in _goal_fragments(path, old_value)
            if _contains_unquoted(goal, fragment)
            and (current_goal == goal or _contains_unquoted(current_goal, fragment))
            and not any(_contains_unquoted(value, fragment) for value in retained)
        ))
        if removed:
            conflicts.append({"path": path, "previous_fragments": removed})
    if not conflicts:
        return None
    return {"related_path": conflicts[0]["path"], "conflicts": conflicts,
            "next_action": "revise_goal_or_field_explicitly"}


def _location_evidence(text: object) -> set[str]:
    """Bounded, physical setting cues; do not infer a new location from prose."""
    from .author_facts import scoped_matches, scoped_clauses, non_location_domain
    from .intent_planner import _ENVIRONMENT, _IDENTITY, _actor_location, _predicate_place, _request_actor_start, _front_actor_place, _bare_relative_place
    # Finite equivalent setting names used by the existing planner/catalog.
    aliases = {
        "海边": r"海边|海岸|临海|海滨|海滩|沙滩",
        "窗边": r"窗边|窗畔|窗前|窗旁",
        "街道": r"街道|街角|步行街",
        "屋顶": r"屋顶|天台|楼顶",
        "咖啡馆": r"咖啡馆|咖啡厅",
        "湖岸": r"湖岸|湖边|湖畔",
        "旋梯": r"螺旋楼梯|旋梯",
        "温室": r"玻璃温室|玻璃花房|温室",
    }
    lookup = {label: key for key, pattern in aliases.items() for label in pattern.split("|")}
    pattern = r"(?:" + "|".join(aliases.values()) + r"|" + _ENVIRONMENT.pattern + r")"
    clauses = scoped_clauses(text)
    scene_clauses = [row for row in clauses if not non_location_domain(row[1])]
    result = {lookup.get(span.text, span.text) for span in scoped_matches(
        text, pattern, physical_owner=True, clauses=scene_clauses) if span.state == "affirmed"}
    # Consume the same registered/open place arbitration as the intent parser.
    # A novel place remains an author fact, but a shorter open noun must not
    # truncate a complete registered witness (e.g. 在雨后屋顶).
    # Only a clause-leading or unique actor-leading locative is admitted;
    # a gaze destination or represented/quoted location is not a setting.
    for origin, clause, uncertain in clauses:
        if uncertain:
            continue
        request_start = _request_actor_start(clause)
        identity = _IDENTITY.match(clause, request_start)
        start = identity.end() if identity else 0
        place = _predicate_place(clause, start)
        if (front := _front_actor_place(clause)) is not None:
            start,end=0,front[1]
            witness=clause[:end]
            name=re.sub(r"^(?:在|位于|于)","",witness)
        elif (bare := _bare_relative_place(clause)) is not None:
            name,start,end=bare
            witness=name
        elif place is not None:
            witness = place.group()
            name = re.sub(r"^(?:在|位于|于)", "", witness)
            end = place.end()
        elif (relation := _actor_location(clause, start)) and not (
                relation.role == "停在" and result):
            start, end = relation.predicate
            left, right = relation.anchor
            witness = clause[start:end]
            name = clause[left:right]
        else:
            continue
        spans = scoped_matches(text, re.compile(re.escape(witness)),
                              physical_owner=True, clauses=clauses)
        if any(span.start == origin + start and span.end == origin + end
               and span.state == "affirmed" for span in spans):
            # A real leading place may coexist with a later independent
            # optical/color relation. Keep only the proven place's aliases,
            # never the other noun that belongs to that residual domain.
            known = set(re.findall(pattern, name))
            if known:
                result.update(lookup.get(noun,noun) for noun in known)
            else:
                result.add("literal:" + name)
    return result



def _setting_families(locations: set[str]) -> set[str]:
    """A station platform can refine a station, not prove a different site."""
    return {"车站" if token in {"车站", "站台", "地铁站", "火车站"} else token
            for token in locations}


def _goal_location_claims(goal: str) -> list[tuple[str, set[str]]]:
    """Explicit actor/scene locatives only, never loose scene-word matches.

    Reuse the planner's open noun and actor boundaries and source polarity.
    A remembered, quoted or represented setting cannot force relocation.
    """
    from .author_facts import _EMBEDDED, scoped_clauses, scoped_matches
    from .intent_planner import _actor_location, _IDENTITY, _label, _predicate_place, _request_actor_start, _front_actor_place
    claims = []
    clauses = scoped_clauses(goal)
    for origin, clause, uncertain in clauses:
        if uncertain:
            continue
        labelled = _label(clause)
        if labelled:
            if labelled[0] != "scene":
                continue
            name = labelled[1]
            if not name or _EMBEDDED.search(name):
                continue
            start = clause.index(name)
            end = start + len(name)
        else:
            request_start = _request_actor_start(clause)
            actor = _IDENTITY.match(clause, request_start)
            start = actor.end() if actor else request_start
            if (front := _front_actor_place(clause)) is not None:
                start,end=0,front[1]
                name=clause[:end]
            elif place := _predicate_place(clause, start):
                start, end = place.span()
                name = place.group()
            elif relation := _actor_location(clause, start):
                start, end = relation.predicate
                left, right = relation.anchor
                name = clause[left:right]
            else:
                continue
        witness = clause[start:end]
        # A topical image is still represented content (e.g. 在车站主题海报中),
        # not a literal physical location. Reuse the existing media vocabulary.
        if re.match(r"(?:的)?(?:主题|题材|风格)(?:的)?(?:" + _EMBEDDED.pattern + r")", clause[end:]):
            continue
        if not any(span.start == origin + start and span.end == origin + end and span.state == "affirmed"
                   for span in scoped_matches(goal, re.compile(re.escape(witness)), physical_owner=True,
                                              clauses=clauses)):
            continue
        locations = _setting_families(_location_evidence(name))
        if locations:
            claims.append((goal[origin + start:origin + end], locations))
    return claims


def _declared_style_medium(value: Any) -> str | None:
    """Only a typed whole-frame medium or an exact recognized style clause."""
    from .coherence import _MEDIUM_NAMES, _MEDIUM_RULES
    from .intent_planner import _STYLE_CLAUSE
    if isinstance(value, dict):
        medium = value.get("render_medium")
        return medium if value.get("scope") == "whole_frame" and isinstance(medium, str) and medium in _MEDIUM_NAMES else None
    if not isinstance(value, str):
        return None
    word = "".join(value.split())
    for medium, pattern in _MEDIUM_RULES.items():
        if pattern.fullmatch(word):
            return medium
    if not re.fullmatch(_STYLE_CLAUSE, word, re.I):
        return None
    if word.endswith("摄影"):
        return "photography"
    if word.lower().endswith("3d渲染"):
        return "3d"
    if word.endswith(("水彩画", "水彩插画", "平面插画", "油画")):
        return "illustration"
    return None


def edited_goal_conflicts(scene: dict, *, prior_goal: str | None = None) -> list[dict]:
    """Strict delivery cannot treat a changed brief as unbound prose.

    A draft may still go through the intentional two-step edit/catalog flow.
    Compare only exact scoped location/medium/control evidence with active
    stored fields; free narrative, missing fields and uncertain interpretations
    are not contradictions. Do not automatically rewrite an authored value.
    """
    from .author_facts import scoped_clauses
    from .goal_claims import control_value, equivalent, goal_claims
    from .intent_planner import _label

    provenance = scene.get("provenance", {})
    if prior_goal is None:
        prior_goal = provenance.get("original_goal") if isinstance(provenance, dict) else None
    if not isinstance(prior_goal, str):
        return []
    goal = scene.get("goal")
    fields = scene.get("fields")
    if not isinstance(goal, str) or not isinstance(fields, dict):
        return []
    conflicts = []

    def add(path, witness, value, message):
        conflicts.append({"code": "request_conflict", "path": path, "message": message,
                          "values": [witness, value]})

    scene_row = fields.get("scene", {})
    if isinstance(scene_row, dict) and scene_row.get("status") in _ACTIVE:
        actual = _setting_families(_location_evidence(scene_row.get("value")))
        desired = _goal_location_claims(goal)
        # A multi-location statement can be an explicitly composed setting;
        # never assume the first one defines the whole frame if others match.
        if actual and len(desired) == 1 and not actual & desired[0][1]:
            add("scene", desired[0][0], scene_row.get("value"),
                "当前目标的明确位置与保留场景不一致；请同时修订场景和 goal，或使用 relocate 明确换景。")

    style = fields.get("style", {})
    if isinstance(style, dict) and style.get("status") in _ACTIVE:
        actual_medium = _declared_style_medium(style.get("value"))
        desired_media = []
        for _, clause, uncertain in scoped_clauses(goal):
            if uncertain:
                continue
            label = _label(clause)
            if label and label[0] != "style":
                continue
            text = label[1] if label else clause
            if medium := _declared_style_medium(text):
                desired_media.append((text, medium))
        if actual_medium and len({mode for _, mode in desired_media}) == 1:
            text, requested = desired_media[0]
            if actual_medium != requested:
                add("style", text, style.get("value"),
                    "当前目标的明确整幅媒介与保留风格不一致；请明确修订 style 与 goal 或选择适用的新方向。")

    for claim in goal_claims(scene):
        current = control_value(claim.path, fields.get(claim.path))
        if current is None:
            continue
        if claim.path == "camera.angle":
            # A complete stored angle can satisfy separate height and pitch
            # claims. Reuse the delivery check instead of treating different
            # textual forms of the two independent axes as contradictions.
            from .goal_semantics import _conflicts
            from .optics import numeric_pitch
            mismatch = _conflicts(claim, fields[claim.path], numeric_pitch(fields))
        else:
            mismatch = not equivalent(claim.path, claim.value, current)
        if mismatch:
            if not any(row["path"] == claim.path for row in conflicts):
                add(claim.path, claim.phrase, current,
                    "当前目标的明确控制值与保留字段不一致；请明确修订相关字段与 goal，画幅变化使用 reframe 或同时修订 layout。")
    return conflicts


def _r15_enclosing_place(goal: str, source: str, proposed: set[str]) -> set[str]:
    """An exact unquoted, affirmative enclosing-place relation, not geography."""
    from .author_facts import scoped_matches
    child_patterns = {
        "asset:scene-covered-arcade": r"(?:有顶|有顶连续)?拱廊",
        "asset:scene-spiral-stair": r"旋梯|螺旋楼梯|楼梯",
        "asset:scene-glass-greenhouse": r"玻璃温室|玻璃花房|温室",
        "asset:scene-canyon-floor": r"峡谷(?:谷底)?",
        "asset:scene-lake-shore": r"湖岸|湖边|湖畔",
    }
    child=child_patterns.get(source)
    if not child:return set()
    # The enclosing entity must itself be a recognized setting, in an
    # explicit grammatical relationship with the selected physical site.
    # A vague adjacency, multiple separate settings or mere conjunction
    # doesn't authorize a relocation.
    parent = r"图书馆|博物馆|美术馆|展厅|商场|车站|地铁站|植物园|公园|城堡|教堂|校园|古镇|庭院|工作室|游乐园|山谷"
    pattern = r"(?:"+parent+r")(?:的|里(?:面)?的?|内(?:部)?的?|中(?:间)?的?)(?:"+child+r")"
    owners=set()
    for span in scoped_matches(goal,pattern,physical_owner=True):
        if span.state!="affirmed":continue
        locations=_location_evidence(span.text)
        if locations & proposed:
            owners.update(locations-proposed)
    return owners if len(owners)==1 else set()


def scene_replacement_review(before: dict, after: dict, *, goal_decision: str | None = None,
                             catalog=False) -> dict | None:
    """One final-scene decision contract shared by edits and catalog applies.

    Unknown-to-known fill and literal additive elaboration are not relocation.
    An explicit simultaneous goal decision, proven textual synchronization, or
    a catalog application matching an already revised goal can authorize a
    replacement. An old scene mentioned solely in quoted text is not a goal
    claim. No free-prose goal is silently rewritten by catalog application.
    """
    old=before["fields"].get("scene",{})
    current=after["fields"].get("scene",{})
    if old.get("value")==current.get("value") or (goal_decision and goal_decision==after["goal"]):
        return None
    if old.get("status") not in _ACTIVE:
        # These reviewed scene selections establish complete physical settings.
        # Filling a blank scene is not permission to silently move a stated
        # author location. Limit this admission to the exact new scene rows;
        # a generic free-text/unknown scene edit has a separate contract.
        from .global_vocabulary import R15_SCENE_COMPONENTS
        if catalog and current.get("source") in {"asset:"+key for key in R15_SCENE_COMPONENTS}:
            desired=_location_evidence(before["goal"])
            proposed=_location_evidence(current.get("value"))
            # A reviewed selected subtype refines a generic location.
            # An explicit enclosing place remains an authored goal fact;
            # do not accept two unrelated site names as proof of containment.
            source = current.get("source")
            if source == "asset:scene-spiral-stair":
                proposed.add("楼梯")
            proposed.update(_r15_enclosing_place(before["goal"], source, proposed))
            if desired and not desired <= proposed:
                return {"related_path":"scene","next_action":"confirm_or_replace_goal"}
        return None
    old_value=old.get("value")
    new_value=current.get("value") if current.get("status") in _ACTIVE else None
    goal=before["goal"]; new_goal=after["goal"]
    if isinstance(old_value,str) and isinstance(new_value,str) and _contains_unquoted(new_value,old_value):
        # The registered place-use method declares what the space actually
        # is ("这是{area}"), rather than weather or material elaboration.
        # Retaining an old sentence does not authorize an unbound new place.
        method="method:atl-24-890dc49af7a2"
        old_sources=str(old.get("source","")).split(" + ")
        new_sources=str(current.get("source","")).split(" + ")
        if new_sources.count(method)>old_sources.count(method):
            tail=new_value[new_value.index(old_value)+len(old_value):]
            areas=re.findall(r"(?:^|；)这是([^。]+)。(?:把)",tail)
            if not areas or any(not (_contains_unquoted(old_value,area) or _contains_unquoted(goal,area))
                                for area in areas):
                return {"related_path":"scene","next_action":"bind_scene_use_or_confirm_goal"}
        return None
    pairs=_text_changes(old_value,new_value)
    if new_goal!=goal and any(_contains_unquoted(goal,a) and _contains_unquoted(new_goal,b)
                             for a,b in pairs if b.strip()):
        return None
    if catalog:
        desired=_location_evidence(goal)
        old_locations=_location_evidence(old_value)
        proposed=_location_evidence(new_value)
        # The current explicit physical location, not the first-ever
        # original_goal, can authorize a matching new catalog setting. A
        # deliberately revised goal remains usable across successive edits.
        if desired and not desired&old_locations and desired <= proposed:
            return None
        prior=before.get("provenance",{}).get("original_goal")
        if (isinstance(prior,str) and prior!=goal and desired and desired <= proposed
                and any(_contains_unquoted(prior,f) and not _contains_unquoted(goal,f)
                        for f in _fragments(old_value))):
            return None
        # A quote-only old setting does not waive an affirmative current
        # location. The latter still has to match the proposed scene.
        if not desired and any(f in goal and not _contains_unquoted(goal,f)
                               for f in _fragments(old_value)):
            return None
    return {"related_path":"scene","next_action":"confirm_or_replace_goal"}


def _synchronize_goal(goal: str, replacements: list[tuple[str, str, str]], *,
                      qualified: list[tuple[str, int, int, str]] = ()) -> tuple[str, dict]:
    """Match only the original prose. Ambiguous spans need an authored goal."""
    from .core.literal_text import _unquoted_characters

    eligible = {index for index, _ in _unquoted_characters(goal)}
    spans = {}
    for path, start, end, new in qualified:
        if all(index in eligible for index in range(start, end)):
            spans.setdefault((start, end, new), []).append(path)
    for path, old, new in replacements:
        start = goal.find(old)
        while start >= 0:
            end = start + len(old)
            if all(index in eligible for index in range(start, end)):
                spans.setdefault((start, end, new), []).append(path)
            start = goal.find(old, end)

    # Coalesce identical edits. Leave an entire overlapping group untouched,
    # including chains of overlaps, so every field can be reviewed together.
    edits = sorted(spans)
    parts, pending = [], {}
    cursor = i = 0
    while i < len(edits):
        start, end, new = edits[i]
        j = i + 1
        while j < len(edits) and edits[j][0] < end:
            end = max(end, edits[j][1])
            j += 1
        if j == i + 1:
            parts.extend((goal[cursor:start], new))
            cursor = end
        else:
            for edit in edits[i:j]:
                for path in spans[edit]:
                    pending[path] = [goal[edit[0]:edit[1]]]
        i = j
    parts.append(goal[cursor:])
    return ''.join(parts), pending


def _text_changes(old, new):
    """Pair explicit descriptive leaves, not IDs, parameter values or list indices."""
    if isinstance(old, str) and isinstance(new, str):
        if old != new and len(old.strip()) >= 2:
            yield old, new
        return
    if isinstance(old, str) and isinstance(new, dict):
        yield from _text_changes(old, new.get('description'))
    elif isinstance(old, dict) and isinstance(new, str):
        yield from _text_changes(old.get('description'), new)
    elif isinstance(old, dict) and isinstance(new, dict):
        for key in ('description', 'color', 'name'):
            if key in old and key in new:
                yield from _text_changes(old[key], new[key])


def reconcile_field_edits(before: dict, after: dict) -> None:
    """Use one goal transaction for command-generated changes to existing facts."""
    changes = {p: row.get('value') for p, row in after['fields'].items()
               if p in before['fields'] and row.get('value') != before['fields'][p].get('value')}
    if changes:
        revise_goal_context(before, after, changes)


def revise_goal_context(before: dict, after: dict, changes: dict) -> None:
    """Preserve the original goal and synchronize an edit as a single operation."""
    goal = changes.get('goal', before['goal'])
    provenance = deepcopy(before.get('provenance', {}))
    reviews = provenance.get('goal_review', [])
    pending = {}
    if 'goal' in changes:
        reviews = [row for row in reviews if any(_contains_unquoted(goal,item) for item in row['previous_fragments'])]
    else:
        from .goal_claims import control_value, equivalent, goal_claims, replacement
        bindings = None
        replacements = []
        qualified = []
        for path, new in changes.items():
            old_record = before['fields'][path]
            old = old_record.get('value')
            if old == new:
                continue
            new_record = after['fields'].get(path, {})
            old_control = control_value(path, old_record)
            new_control = control_value(path, new_record)
            if old_control is not None and equivalent(path, old_control, new_control) and not isinstance(old, dict):
                continue
            if old_control is not None and not equivalent(path, old_control, new_control):
                if bindings is None:
                    bindings = goal_claims(before)
                for claim in bindings:
                    if claim.path != path or not equivalent(path, claim.value, old_control):
                        continue
                    revised = replacement(claim, new_record)
                    if revised is None:
                        pending.setdefault(path, []).append(claim.phrase)
                    elif revised != claim.token:
                        qualified.append((path, claim.start, claim.end, revised))
                # A typed control may also carry old descriptive prose. If it
                # disappeared, require author review rather than guessing a
                # new description or rewriting some other field's word.
                if isinstance(old, dict):
                    leftovers = [part for part in _fragments(old) if _contains_unquoted(goal, part)
                                 and not any(_contains_unquoted(now, part) for now in _fragments(new))]
                    if leftovers:
                        pending.setdefault(path, []).extend(leftovers)
                continue
            pairs = [(a, b) for a, b in _text_changes(old, new) if _contains_unquoted(goal,a)]
            if path == 'palette' and not (isinstance(old, str) and isinstance(new, str)):
                pairs = []  # No inferred pairing of palette entries.
            unique = [(a,b) for a,b in pairs if not any(
                other != path and other not in changes and a in _fragments(record.get('value'))
                for other,record in before['fields'].items() if record.get('status') in _ACTIVE)]
            replacements.extend((path, a, b) for a,b in unique)
            paired = {a for a, _ in unique}
            leftovers = [item for item in _fragments(old)
                         if _contains_unquoted(goal,item) and item not in _fragments(new) and item not in paired]
            if leftovers:
                pending[path] = leftovers
        if replacements or qualified:
            goal, ambiguous = _synchronize_goal(goal, replacements, qualified=qualified)
            for path, fragments in ambiguous.items():
                pending.setdefault(path, []).extend(fragments)
        reviews = [row for row in reviews if any(_contains_unquoted(goal,item) for item in row['previous_fragments'])]
        if pending:
            reviews = [row for row in reviews if row['path'] not in pending]
            reviews.extend({'path': path, 'previous_fragments': list(dict.fromkeys(pending[path]))} for path in sorted(pending))

    after['goal'] = goal
    if goal != before['goal']:
        provenance.pop('author_subject_bindings', None)
    if goal != before['goal'] or pending or provenance:
        provenance.setdefault('original_goal', before['goal'])
        if reviews:
            provenance['goal_review'] = reviews
        else:
            provenance.pop('goal_review', None)
        after['provenance'] = provenance
    from .flow_contract import refresh_intent_review
    refresh_intent_review(before, after, synchronized='goal' not in changes and not pending and not reviews)
