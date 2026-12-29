"""Small source-qualified catalog contradictions, never a prose interpreter.

Only a registered fact still present in its field and an exact authored or
typed competing fact are evidence. Generic shot words do not identify actors;
when more than one actor is visible, their respective crops are unresolved.
"""
from __future__ import annotations

from collections.abc import Iterable
import re
from typing import Any

from .actor_applicability import scene_actor_ids
from .coherence import _active, _clauses, _descriptions
from .frame_visibility import _scopes, _token, _owners, field_frame_visible
from .shot_semantics import BODY_SHOT_LABELS as _SHOT_LABELS, TYPED_SHOTS as _TYPED_SHOTS, exact_frame_axes

_FULL = "atl-02-3daa593fc128"
_HEAD = "atl-02-d75a4d2a92ee"
_EMPTY = "atl-11-50e36abc7cc1"
_PONY_SOURCE = "asset:hair-style-soft-high-ponytail"
_PONY_VALUE = "发束固定在后脑上部，长马尾后垂，顶发不贴成整体硬壳。"
_LOOSE = re.compile(
    r"(?:(?:黑色|深棕色|棕色)?长发)?完全(?:披肩散发|散落|散开)"
    r"(?:[，,](?:未扎起|没有扎起|从不扎起|没有任何束发))?[。.]?"
)
_NEVER_TIED = frozenset(("全头长发未扎起", "所有头发均未扎起", "所有头发都未扎起", "头发完全散落，未扎起"))
# These are affirmative current-shot declarations, not words inside an
# action, sign, reflection, future sequence or arbitrary description.
_AUTHORED_SHOT = re.compile(
    r"(?:竖幅|横幅)?(?:单人|人物)?(?P<shot>全身|全身人像|七分身|膝上景|膝上|半身|半身人像|头肩近景|头肩特写|面部特写|脸部特写)"
    r"(?:[，,]保留.+)?"
)
_HEAD_CLAUSE = re.compile(r"画框收紧为(?P<crop>头肩近景|脸部特写|脸和一侧肩部)")
_FULL_CONTINUATION = re.compile(
    r"头顶余量约占画高 [0-9]+%，鞋底以下约占 [0-9]+%，横向(?:朝行进方向多留一些|两侧均衡，保留完整站姿|朝正在交流的对象多留一些)"
)
_HEAD_CONTINUATION = re.compile(
    r"注视方向前方留约画宽 [0-9]+% 的空间，把(?:眼睛|视线所及的侧脸|嘴角及其附近表情)设为第一清晰区，放弃无关背景"
)


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _sources(entry: dict) -> set[str]:
    value = entry.get("source")
    return {part.strip() for part in value.split(" + ")} if isinstance(value, str) else set()


def _current(fields: dict, path: str) -> dict:
    entry = fields.get(path)
    return entry if _active(entry) else {}


def _text_clauses(entry: dict) -> Iterable[str]:
    for text in _descriptions(entry.get("value")):
        yield from _clauses(text)


def _issue(code: str, path: str, message: str, related: Iterable[str]) -> dict:
    return {"severity":"error", "code":code, "path":path, "message":message,
            "related_paths":sorted(set(related) - {path})}


def _shot_facts(entry: dict) -> tuple[dict[str, set[str]], set[str], bool]:
    value = entry.get("value")
    typed = _object(value)
    paths: dict[str, set[str]] = {}
    affirmative: set[str] = set()

    def mark(shot: str, path: str) -> None:
        paths.setdefault(shot, set()).add(path)
        affirmative.add(path)

    for prefix, container in (("framing.value", typed), ("framing.value.controls", _object(typed.get("controls")))):
        for key in ("shot", "shot_size", "scale"):
            hint = container.get(key)
            if isinstance(hint, str) and hint in _TYPED_SHOTS:
                mark(_TYPED_SHOTS[hint], prefix+"."+key)
    clauses = list(_text_clauses(entry))
    # Only a current framing clause anchored to a named shot type, not
    # occurrences of a body word in another field (e.g. "半身侧向窗").
    for clause in clauses:
        if found := _AUTHORED_SHOT.fullmatch(clause):
            mark(_TYPED_SHOTS[found["shot"]], "framing")
        elif (axis := exact_frame_axes(clause)) and axis.body:
            mark(axis.body, "framing")
    sources = _sources(entry)
    registered = False
    for first, second in zip(clauses, clauses[1:]):
        if ("method:"+_FULL in sources and first == "把人物从发顶取到鞋底并保留脚下落点"
                and _FULL_CONTINUATION.fullmatch(second)):
            mark("full", "framing")
            registered = True
        if ("method:"+_HEAD in sources and (near := _HEAD_CLAUSE.fullmatch(first))
                and _HEAD_CONTINUATION.fullmatch(second)):
            mark(_TYPED_SHOTS.get(near["crop"], "head"), "framing")
            registered = True
    return paths, affirmative, registered


def _visual_recipe_conflicts(scene, visible, *, strict=False):
    """Only intact source-qualified registered prose can imply a recipe.
    The same known geometry/role predicates used for Atlas also reject old
    persisted hard contradictions; unknown legacy prose remains editable.
    """
    from .adaptive_bindings import slot_evidence, actual_slot_blockers, TRIANGLE, COUNTERWEIGHT, RATIO_METHODS
    from .linked_method_contract import _matches
    from .visual_method_witness import EYE_THIRDS, eye_line_conflict, opposite_eye_lines, _anchors
    from .adaptive_bindings import project_registered_binding_text, validate_filtered_patch_value
    from .core.domain_errors import OperationError
    issues = []
    for path, row in scene["fields"].items():
        if not _active(row):
            continue
        try:
            if isinstance(row.get("value"),str):
                project_registered_binding_text(scene, path, row["value"], row.get("source"))
            elif path == "light":
                validate_filtered_patch_value(scene, row.get("value"), row.get("source"))
        except OperationError as exc:
            error=exc.data["error"]
            issues.append(_issue(error["code"], path,error["message"],("fields.layout.value","framing")))
    from .actor_applicability import actor_path_parts
    from .method_observable_parts import POSE_RECIPES, check_observable_method_parts
    for path,row in scene["fields"].items():
        owner=actor_path_parts(path)
        if not owner or owner[1]!="pose" or not _active(row) or not isinstance(row.get("value"),str):
            continue
        for identity in sorted(POSE_RECIPES & {tok.removeprefix("method:") for tok in _sources(row) if tok.startswith("method:")}):
            matches,complete=_matches(identity,row["value"],parameters=True)
            if not complete or not matches:
                if strict:
                    issues.append(_issue("method_pose_recipe_review_required",path,
                        "登记姿势来源已不能精确重放；请明确重新选择姿势或修订为作者文字。",("fields.framing.value","fields.scene")))
                continue
            for _,_,params in matches:
                try:
                    check_observable_method_parts(scene,{"id":identity,"parameters":params},[owner[0]],owner[0])
                except OperationError as exc:
                    error=exc.data["error"]
                    issues.append(_issue(error["code"],path,error["message"],("fields.framing.value","fields.scene","fields."+path.rsplit(".",1)[0]+".action")))
    from .local_light_refinement import LOCAL_LIGHT_RECIPES, split_light, local_light_check
    light = _current(scene["fields"],"light")
    if any("method:"+identity in _sources(light) for identity in LOCAL_LIGHT_RECIPES):
        try:
            _,_,details=split_light(light)
            for identity,params,_ in details:
                local_light_check(scene,identity,params)
        except OperationError as exc:
            error=exc.data["error"]
            issues.append(_issue(error["code"],"light",error["message"],("fields.framing.value","fields.scene")))
    from .catchlight_contract import FRONT_SOFT, front_reflection_issue
    from .local_light_refinement import description
    if "method:"+FRONT_SOFT in _sources(light):
        matches,complete=_matches(FRONT_SOFT,description(light.get("value")),parameters=True)
        if complete and len(matches)==1:
            if issue:=front_reflection_issue(scene,matches[0][2]):
                issues.append(_issue(issue["code"],"light",issue["message"],("fields.scene","goal")))
        elif strict:
            issues.append(_issue("method_light_recipe_review_required","light",
                "登记的正面柔光无法唯一重放；请用当前方法重新选择，或明确修订为作者文字。",("goal",)))
    # A registered full primary recipe must satisfy the same facial-light
    # relationships as an explicit prose technique, including in draft edits.
    if len(visible)==1 and len(scene_actor_ids(scene))==1:
        from .portrait_cues import registered_portrait_light_evidence, portrait_light_conflicts
        actor=next(iter(visible))
        if registered:=registered_portrait_light_evidence(scene,actor):
            names={name for name,_,_ in registered}
            from .fact_closure import _clauses as literal_clauses
            from .author_facts import field_text,scoped_matches
            for name in sorted(names):
                pattern=re.escape(name)
                # A named method cannot circumvent an author exclusion just
                # because its model-facing literal omits the technique name.
                if (any(h.state=="negated" for h in scoped_matches(scene.get("goal",""),pattern,physical_owner=True))
                        or any(h.state in ("affirmed","negated") for h in scoped_matches(
                            field_text(scene["fields"],"negative"),pattern,physical_owner=True))):
                    issues.append({**_issue("REGISTERED_LIGHT_ROLE_CONFLICT","light",
                        "当前明确排除了此光影手法；请保留排除项或显式修订原意。",("goal","negative")),"values":[name,"排除"]})
            def conflict(axis,first,second,message):
                if axis=="light" and (first in names or second in names):
                    issues.append({**_issue("REGISTERED_LIGHT_ROLE_CONFLICT","light",message,("goal","focus","framing")),
                                   "values":[first,second]})
            def position_conflict(axis,first,second,message):
                # Unlike a different primary mechanism, a position conflict
                # may be resolved by a different parameter on the same method.
                # Do not dispatch it to the advisor's fixed-role early exit.
                issues.append({**_issue("REGISTERED_KEY_POSITION_CONFLICT","light",message,("goal","framing")),
                               "values":[first,second]})
            portrait_light_conflicts([*literal_clauses(scene.get("goal")),
                                      *literal_clauses(field_text(scene["fields"],"light"))],
                                     conflict,scene=scene,actor=actor,registered=registered,add_position=position_conflict)
    composition = _current(scene["fields"], "composition")
    text = composition.get("value")
    if not isinstance(text, str):
        return issues
    sources = _sources(composition)
    for identity in (TRIANGLE, COUNTERWEIGHT, "atl-04-05aa77ec19ba", "atl-04-7d2bebc94d76",
                     "atl-04-f67358ac8452", EYE_THIRDS, _EMPTY, *RATIO_METHODS):
        if "method:"+identity not in sources:
            continue
        matches, complete = _matches(identity, text, parameters=True)
        if not complete:
            continue
        if identity == EYE_THIRDS:
            # A free description may also swallow another complete clause.
            # Like append, reject incompatible distinct source-backed clauses
            # even when this introduces another ambiguous parse. Do not count
            # an overlapping alternative or a quoted example as a second layer.
            count = composition["source"].split(" + ").count("method:"+identity)
            if count >= 2 and any((a[1] <= b[0] or b[1] <= a[0])
                                  and opposite_eye_lines(a[2].get("subject_line"), b[2].get("subject_line"))
                                  for i, a in enumerate(matches) for b in matches[i+1:]):
                issues.append(_issue("ATLAS_EYE_LINE_CONFLICT", "composition",
                    "同一主体不能同时落在左右两条纵向三分线；请明确替换原手法。", ("fields.layout.value", "framing")))
        for _, _, params in matches:
            related = ("fields.layout.value", "framing")
            if identity == EYE_THIRDS and eye_line_conflict(scene, params.get("subject_line")):
                issues.append(_issue("ATLAS_GEOMETRY_REFRAME_REQUIRED", "composition",
                    "指定眼位不在已声明面部框内；请选择相容三分线或明确重新构图。", related))
            elif identity == _EMPTY:
                actors = sorted({a.get("subject") for a in _anchors(scene) if a.get("subject") in visible})
                if actors:
                    issues.append(_issue("FRAME_EMPTY_SHOT_ACTOR_CONFLICT", "composition",
                        "空镜与当前明确可见人物锚点冲突；请选择含人物构图或明确修订本镜。", related))
            else:
                blockers, reviews = slot_evidence(scene, identity, params)
                for blocker in actual_slot_blockers(scene, identity, params):
                    if blocker not in blockers:
                        blockers.append(blocker)
                # A declared author first-read point is hard evidence for
                # an intact leading-line recipe. Unknown roles and merely
                # generated attention are not upgraded to hard conflicts.
                proven_priority=[r for r in reviews if r["code"]=="ATLAS_PRIORITY_TARGET_REVIEW" and r.get("author_primary")]
                for blocker in blockers + proven_priority:
                    issues.append(_issue(blocker["code"], "composition", blocker["message"], related))
    return issues


def validate_catalog_semantics(scene: dict, *, strict: bool = False) -> list[dict]:
    """Check only the normalized scene after typed visibility has been validated."""
    fields = scene["fields"]
    scopes = _scopes(scene)
    owners = scene_actor_ids(scene)
    visible = {actor for actor in owners if _object(scopes.get(actor)).get("mode") != "offscreen"}
    issues = _visual_recipe_conflicts(scene, visible, strict=strict)
    from .bound_surface_identity import primary_surface_conflicts
    for owner, path, witness in primary_surface_conflicts(scene):
        issues.append(_issue("BOUND_SURFACE_AUTHOR_MATERIAL_CONFLICT", "material",
                             f"物件 {owner} 的主要表面材质与作者原有说明「{witness}」冲突；请保留原材质，或明确修订该物件。",
                             (path,)))

    # Global, unowned shot dimensions are independent of actor count. Named
    # actor-specific wording remains outside the exact frame-axis grammar.
    from .shot_semantics import frame_axes, frame_direction
    framing = _current(fields, "framing").get("value")
    axes = frame_axes(framing)
    if axes and axes.distance_conflict:
        issues.append(_issue("FRAME_DISTANCE_CONFLICT", "framing",
                             "同一画面的明确景别距离不一致；请选择一个距离轴。", ()))
    if axes and axes.body_conflict:
        issues.append(_issue("FRAME_SHOT_SCALE_CONFLICT", "framing",
                             "同一画面的全局身体裁切声明不一致；请明确各主体的裁切归属。", ()))
    directions = frame_direction(framing)
    ratio = _current(fields, "aspect_ratio").get("value")
    if isinstance(ratio, str) and (matched := re.fullmatch(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})", ratio)):
        width, height = map(int, matched.groups())
        if len(directions) > 1 or ("横幅" in directions and width <= height) or ("竖幅" in directions and width >= height):
            # Reframe can preview the transitional specification so the
            # author can explicitly correct wording. No strict prompt is
            # admitted from that conflicting preview.
            issue = _issue("FRAME_ASPECT_DIRECTION_CONFLICT", "framing",
                           "明确景别画幅方向与当前宽高比矛盾，请统一取景与输出画幅。", ("aspect_ratio",))
            issues.append({**issue, "severity": "error" if strict else "warning"})

    for actor in sorted(visible):
        prefix = "character" if actor == "main" and any(path.startswith("character.") for path in fields) else "subjects."+actor
        hair_path, style_path = prefix+".hair", prefix+".hair_style"
        hair, style = _current(fields, hair_path), _current(fields, style_path)
        value = hair.get("value")
        if (isinstance(value, str) and (_LOOSE.fullmatch(value.strip()) or value.strip().rstrip("。") in _NEVER_TIED)
                and style.get("source") == _PONY_SOURCE and style.get("value") == _PONY_VALUE
                and field_frame_visible(scene, hair_path) and field_frame_visible(scene, style_path)):
            issues.append(_issue("COHERENCE_HAIR_TIE_CONFLICT", style_path,
                f"主体 {actor} 的发型同时要求头发完全散开且使用高束马尾；请保留散发，或在原发型字段明确改为束发。",
                (hair_path,)))

    if len(visible) != 1 or len(owners) != 1:
        return issues  # A group roster alone does not bind unqualified recipes to one actor.
    actor = next(iter(visible))
    entry = _current(fields, "framing")
    shots, affirmative, registered = _shot_facts(entry)
    if len(shots) > 1 and not (axes and axes.body_conflict):
        labels = "、".join(_SHOT_LABELS[key] for key in sorted(shots))
        issues.append(_issue("FRAME_SHOT_SCALE_CONFLICT", "framing",
            f"同一在画人物同时被指定为不同景别（{labels}）；请选择一种裁切，替换旧景别而非 append 叠加。",
            set().union(*shots.values())))

    if scene.get("profile") != "portrait":
        return issues  # No evidence that a lone scene bystander is its action protagonist.

    composition = _current(fields, "composition")
    clauses = list(_text_clauses(composition))
    if "method:"+_EMPTY not in _sources(composition) or not any(
        re.fullmatch(r"用(?:能看清出入口关系的远景|顺着纵深展开的全景|标清路径转向的广角视野)交代.+，把.+当作人物还未出现的线索", first)
        and second == "画面不纳入正在行动的主角，留出可推断的进出方向"
        for first, second in zip(clauses, clauses[1:])
    ):
        return issues

    # Typed visibility explicitly requires this actor to appear; a retained
    # cast by itself does not. The known single-person current shot is also an
    # affirmative visible statement.
    framing = _object(entry.get("value"))
    if _object(scopes.get(actor)).get("mode") in {"full", "partial"}:
        affirmative.add("framing.value.subject_visibility."+actor)
    for index, mapping in enumerate((framing, _object(framing.get("controls")))):
        prefix = "framing.value" + (".controls" if index else "")
        if isinstance(mapping.get("visible"), list):
            for token in mapping["visible"]:
                if (owner := _token(token, _owners(scene))) and owner[0] == actor:
                    affirmative.add(prefix+".visible")
    if affirmative and not any(i["code"] == "FRAME_EMPTY_SHOT_ACTOR_CONFLICT" for i in issues):
        issues.append(_issue("FRAME_EMPTY_SHOT_ACTOR_CONFLICT", "composition",
            f"空镜手法要求行动主角不入画，但人物 {actor} 被明确要求入画；请选择含人物的构图，或在 framing 明确出画并更新旧景别／构图说明。",
            affirmative))
    return issues
