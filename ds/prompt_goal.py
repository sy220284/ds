"""Shared model-only goal projection. SceneSpec and source trace stay intact."""
from __future__ import annotations
import re
from .core.scene_contract import _ALIAS_RE, _SUBJECT_RE
from .core.literal_text import _connected_clause_indices, _unquoted_characters
from .core.scene_types import GoalOmission

def _goal_clauses(text: str) -> list[tuple[str, str]]:
    """Preserve literal/parenthetical text and comma lists owned by a label."""
    from .intent_planner import _label
    result = []
    starts = [0]
    endings = []
    for index, char in _unquoted_characters(text):
        if char in "。；;！？!?\n":
            endings.append(index + 1)
    for end in [*endings, len(text)]:
        start = starts[-1]
        if end <= start:
            continue
        chunk = text[start:end]
        clean = chunk.strip().rstrip("。；;！？!?").strip()
        if _label(clean):
            result.append((clean, chunk))
        else:
            offset = 0
            boundaries = [i + 1 for i, c in _unquoted_characters(chunk) if c in "，,"]
            for limit in [*boundaries, len(chunk)]:
                piece = chunk[offset:limit]
                if piece.strip():
                    result.append((piece.strip().rstrip("，,。；;！？!?").strip(), piece))
                offset = limit
        starts.append(end)
    return result


def _exact_figure_goal_projection(goal: str, required: list[str], rendered: str) -> tuple[str, list[GoalOmission]]:
    """Move only complete, independently proved scale wording to its hard row.

    The general goal parser preserves labelled comma-list clauses as a unit.
    A source-grounded figure claim may be a separately recognised clause
    within such a list; use its actual span, never a substring replacement.
    The source goal remains unchanged and the exact phrase is rendered under
    the strongest existing hard constraint label.
    """
    from .goal_claims import figure_height_claims, goal_pieces
    from .joint_geometry import ranged_height
    hard_rows = [row for row in rendered.splitlines() if row.startswith("必须遵守的精确约束：")]
    if not required or not hard_rows:
        return goal, []
    context = {"goal": goal}
    pieces = goal_pieces(context)
    connected = _connected_clause_indices([piece for _, piece in pieces])
    by_span = {(start, start+len(piece)): i for i, (start, piece) in enumerate(pieces)}
    removed = []
    separators = "，,；;。"
    for claim in figure_height_claims(context, pieces=pieces):
        index = by_span.get((claim.start, claim.end))
        if ((claim.height is None and not ranged_height(claim.constraint)) or claim.text not in required or index is None or index in connected
                or goal.count(claim.text) != 1
                or not any(claim.text in row for row in hard_rows)):
            continue
        left, right = goal[:claim.start].rstrip(), goal[claim.end:].lstrip()
        if (left and left[-1] not in separators or right and right[0] not in separators):
            continue
        # Remove the separator on just one side. Do not consume authored
        # adjacent clauses, question/exclamation punctuation or connectors.
        start, end = claim.start, claim.end
        if left:
            start = len(left)-1
        elif right:
            end = len(goal)-len(right)+1
        removed.append((start,end,claim.text))
    if not removed:
        return goal, []
    omissions: list[GoalOmission] = [{"path":"goal", "reason":"exact_literal_already_rendered", "value": text,
                  "represented_by":["layout"]} for _,_,text in removed]
    for start,end,_ in reversed(removed):
        goal = goal[:start] + goal[end:]
    return goal.strip(" ，,；;。"), omissions


def _literal_goal_projection(goal: str, fields: dict, model: dict, rendered: str | None, *,
                             declared_fields: dict | None = None, professional: bool = False) -> tuple[str, list[GoalOmission]]:
    """Deduplicate only exact planner literals with current emitted evidence.

    No fuzzy similarity, substring erasure, or re-parsing into new scene facts.
    Original goal and all full compilation sections remain unchanged in trace.
    """
    from .mature_prompt import MATURE_SOURCE, compound_parts, mature_scene
    from .intent_planner import MAX_CLAUSES, MAX_TEXT, _HELD_OBJECT, _label, _SUBJECT_LABELS, _parse_text, _token_run
    if rendered is None:
        # A non-strict draft can have no other emitted blocks. No evidence of duplication.
        return goal, []
    represented = {
        path: entry["value"] for path, entry in fields.items()
        if entry.get("source") in ("intent:literal", "intent:literal + default:person", MATURE_SOURCE) and model.get(path)
        and model[path] in rendered and entry.get("value") is not None
    }
    if not represented:
        return goal, []
    # Ownership comes from every declared subject, not just fields of literal
    # provenance or the cropped/visible subset. Otherwise a manual/offscreen
    # second person could silently turn an ambiguous goal into person A's goal.
    declared_fields = fields if declared_fields is None else declared_fields
    owners = {match[1] for path in declared_fields if (match := _SUBJECT_RE.fullmatch(path))}
    aliases = any(_ALIAS_RE.fullmatch(path) for path in declared_fields)
    unique_subject = (len(owners) == 1 and not aliases) or (aliases and not owners)
    literals: dict[str, list[str]] = {}
    for path, value in represented.items():
        if not unique_subject and (_SUBJECT_RE.fullmatch(path) or _ALIAS_RE.fullmatch(path)):
            continue
        if type(value) is str:
            for clause, _ in _goal_clauses(value):
                literals.setdefault(clause, []).append(path)
    def evidence_rendered(item: dict[str, str]) -> bool:
        if item["phrase"] in rendered:
            return True
        # An exact wearing verb is syntax for the clothing field. The
        # actual emitted garment noun is sufficient only for a single
        # independently repeated garment, not layer/position relations.
        path=item["path"]
        if path.endswith(".clothing") and path in represented:
            from .intent_planner import _WEAR
            from .semantic_domains import garment_atoms
            phrase=item["phrase"]
            if re.match(_WEAR,phrase):
                atoms=garment_atoms(phrase)
                if len(atoms)==1 and path in literals.get(atoms[0][0],[]) and atoms[0][0] in model[path]:
                    return True
        return False

    retained: list[str] = []
    omissions: list[GoalOmission] = []
    # The selected predicate must be the exact value actually emitted.
    # Retire the verified contiguous temporal source interval only from
    # the model-facing goal, including a fused identity/place suffix.
    # Raw SceneSpec.goal and per-stage witnesses remain unchanged.
    from .temporal_capture import has_temporal_syntax
    if has_temporal_syntax(goal) and len(owners)==1 and not aliases:
        from .intent_planner import _clause_sources
        from .temporal_capture import matching_frames
        owner=next(iter(owners))
        for group in matching_frames(goal,_clause_sources(goal),[owner],declared_fields):
            current=group.current
            if not current:
                continue
            path=f"subjects.{owner}.{current.axis}"
            if represented.get(path)!=current.raw:
                continue
            for part_start,part_end in group.parts:
                historical=any(part_start<=stage.span[0]<part_end and stage!=current for stage in group.stages)
                omissions.append({"path":"goal","reason":"non_current_temporal_phase" if historical else "exact_literal_already_rendered",
                                  "value":goal[part_start:part_end],"represented_by":[path],
                                  "source_span":[part_start,part_end]})
            left=goal[:group.parts[0][0]].rstrip()
            right=goal[group.parts[-1][1]:].lstrip()
            if not right or right[0] in "，,；;。":
                left=left.rstrip(" ，,；;。")
            if not left:
                right=right.lstrip(" ，,；;。")
            goal=left+right
    clauses = _goal_clauses(goal)
    connected = _connected_clause_indices([clause for clause, _ in clauses])
    # The same complete correction decision used by the author parser can
    # retire the old clause only if the new literal is actually emitted.
    # A source-only correction, a changed field, or ambiguous ownership
    # cannot authorize deleting the author's words.
    revisions = {}
    from .intent_planner import has_wardrobe_revision
    if has_wardrobe_revision(goal) and len(owners)==1 and not aliases:
        path=f"subjects.{next(iter(owners))}.clothing"
        if isinstance(represented.get(path),str):
            from .intent_planner import _clause_sources, _wardrobe_corrections
            sources = _clause_sources(goal)
            corrections = _wardrobe_corrections(goal,sources,sorted(owners))
            for source_slice in sources:
                c=corrections.get(source_slice.offsets[0])
                if (c and c.replacement_text==represented[path] and not c.contradictory
                        and sum(phrase==source_slice.text for phrase,_ in clauses)==1):
                    revisions[source_slice.text]=(path,c)
    for index, (clause, source) in enumerate(clauses):
        if clause in revisions:
            path,c=revisions[clause]
            omissions.append({"path":"goal","reason":"superseded_author_correction" if c.superseded else "exact_literal_already_rendered",
                              "value":clause,"represented_by":[path]})
            continue
        if index in connected:
            retained.append(source)
            continue
        paths = list(literals.get(clause, []))
        # An exact positioned inscription already emitted on its actual
        # carrier is duplicated prose, not a second camera/shot control.
        from .intent_planner import _visible_text_clause, qualified_exterior
        if (clause.startswith(("画面","画内")) and _visible_text_clause(clause)=="scene"
                and "scene" in paths and clause in model.get("scene","")):
            omissions.append({"path":"goal","reason":"exact_literal_already_rendered",
                              "value":clause,"represented_by":["scene"]})
            continue
        if len(owners)==1 and not aliases and (qualified:=qualified_exterior(clause)):
            identity,relation,_=qualified
            owner=next(iter(owners))
            pose=f"subjects.{owner}.pose"
            appearance=f"subjects.{owner}.appearance"
            actual={"scene":(relation["venue"],relation["outer"]),
                    "negative":(relation["excluded"],),
                    pose:(relation["verb"][0]+"着",),appearance:(identity.group(),)}
            if all(path in represented and all(token in model.get(path,"") for token in tokens)
                   for path,tokens in actual.items()):
                omissions.append({"path":"goal","reason":"exact_literal_already_rendered",
                                  "value":clause,"represented_by":list(actual)})
                continue
        if len(owners)==1 and not aliases:
            from .author_facts import chair_book_activity
            from .semantic_domains import page_corner_claim, page_corner_value, current_book_turn
            owner=next(iter(owners)); pose=f"subjects.{owner}.pose"; action=f"subjects.{owner}.action"; hand=f"subjects.{owner}.hand_gesture"
            if ((activity:=chair_book_activity(clause)) and
                    all(path in represented and clause[slice(*span)] in model.get(path,"")
                        for path,span in ((pose,activity[0]),(action,activity[1])))):
                omissions.append({"path":"goal","reason":"exact_literal_already_rendered","value":clause,
                                  "represented_by":[pose,action]})
                continue
            if ((corner:=page_corner_claim(clause)) and hand in represented
                    and page_corner_value(clause) in model.get(hand,"")
                    and ("书页" in corner["target"] or (action in represented and current_book_turn(represented[action])))):
                omissions.append({"path":"goal","reason":"exact_literal_already_rendered","value":clause,
                                  "represented_by":[hand] if "书页" in corner["target"] else [hand,action]})
                continue
        # Quoted text and design notes are not redundant control settings.
        if source.rstrip().endswith(("?", "？", "!", "！")) or any(ch in clause for ch in "“”‘’「」『』《》`\"'（）()【】〔〕[]{}"):
            retained.append(source)
            continue
        if not paths:
            from .camera_intent import camera_control, emitted_camera_literal
            if control:=camera_control(clause):
                row=fields.get(control.path,{})
                literal=emitted_camera_literal(control,row.get("value"))
                # A typed source is removable from the model goal only
                # when its exact numeric witness is actually emitted in
                # the camera hard row, not quoted on a represented sign.
                if literal and row.get("source")=="intent:literal":
                    if control.path=="camera.distance":
                        if control.path in represented and literal in model.get(control.path,""):
                            paths=[control.path]
                    elif control.axis=="camera.placement":
                        # The authored horizontal component must actually
                        # be printed; do not treat it as an optical angle.
                        if control.path in represented and literal in rendered:
                            paths=[control.path]
                    elif any(literal in line for line in rendered.splitlines()
                             if line.startswith("必须遵守的精确约束：")):
                        paths=[control.path]
                    elif control.path in represented:
                        # The full trace/model view prints typed camera
                        # fields via their canonical formatter instead of
                        # the unified hard row. Match the emitted field, not
                        # a number that happens to occur elsewhere.
                        from .optics import format_camera_field
                        formatted=format_camera_field(control.path,row["value"])
                        if formatted in model.get(control.path,""):
                            paths=[control.path]
        if not paths and isinstance(represented.get("camera.orientation"),dict):
            from .shot_semantics import FRAME_LEVEL_ROLL
            orientation=represented["camera.orientation"]
            # Frame-rotation wording is a synonym only when actually
            # rendered as zero roll. A horizontal horizon is a distinct
            # visual request and its authored phrase must remain.
            if (FRAME_LEVEL_ROLL.fullmatch(clause) and "地平线" not in clause
                    and orientation.get("roll_deg")==0 and "不旋转画框" in rendered):
                paths=["camera.orientation"]
        if not paths and isinstance(represented.get("palette"),(str,dict)):
            from .palette_intent import regional_palette_represented
            if regional_palette_represented(clause,represented["palette"],model.get("palette")):
                paths=["palette"]
        if not paths and mature_scene({"fields":declared_fields}):
            # Opt-in mature compounds may join two explicitly emitted axes.
            # A partial match or an omitted visible field never proves away
            # the complete original clause.
            parts = compound_parts(clause)
            if parts and all(part in literals for part in parts):
                paths = list(dict.fromkeys(p for part in parts for p in literals[part]))
            # A source wardrobe list may include a skirt which is not
            # guaranteed to be visible in a portrait crop. Preserve that
            # requirement conditionally, while removing only independently
            # rendered exact terms. The complete goal remains in SceneSpec.
            elif clause == "刺绣、裙摆层次、金属饰品高光锐利" and all(
                    part in literals for part in ("刺绣","金属饰品高光锐利")):
                for part in ("刺绣","金属饰品高光锐利"):
                    omissions.append({"path":"goal","reason":"exact_literal_already_rendered",
                                      "value":part,"represented_by":literals[part]})
                retained.append("裙摆层次（仅在实际入画范围内保留）。")
                continue
        if not paths and (label := _label(clause)):
            path, value = label
            if path in _SUBJECT_LABELS:
                path = (f"subjects.{next(iter(owners))}.{path}" if len(owners) == 1 and not aliases
                        else f"character.{path}" if aliases and not owners else "")
            if path and represented.get(path) == value:
                paths = [path]
            elif (path and mature_scene({"fields":declared_fields})
                  and fields.get(path, {}).get("source") == MATURE_SOURCE
                  and path in literals.get(value, [])):
                # A mature exact literal can append another independent
                # clause to a labelled field. The exact current rendered
                # component still proves the original labelled slice.
                paths = [path]
            elif (professional and path in ("camera.lens_mm", "camera.equivalent_focal_mm") and path in represented
                  and any(row.startswith("必须遵守的精确约束：") and model[path] in row
                          for row in rendered.splitlines())):
                # The label supplies the optical axis: a numeric value under
                # 等效焦距 is not a physical focal-length token. Re-use the
                # complete label parser and current *emitted* exact value.
                # Never remove a suffix, a compound, or a numeric mention in
                # another field solely because its number matches.
                parsed = _parse_text(clause, [])
                matched = parsed["fields"]
                if (set(matched) == {path} and not parsed["unresolved"] and not parsed["conflicts"]
                        and matched[path]["value"] == represented[path]):
                    paths = [path]
            elif (label[0] == 'appearance' and path in represented
                    and fields[path].get("source") == "intent:literal + default:person"):
                from .person_defaults import complete_identity
                # This exact, source-owned identity clause is already present
                # with a missing-axis default appended. Retain it if the
                # current field differs from the recomputed specific value.
                if represented[path] == complete_identity(value,goal=goal):
                    paths=[path]
            elif label[0] == 'clothing' and _HELD_OBJECT.match(str(value)):
                # 手持物件被路由拒绝进服装：保留物件意图与原子句分隔，剥掉误导性的「服装：」前缀。
                retained.append(re.sub(r'^[^，,；;。]{1,6}[：:]\s*', '', source))
                continue
        if not paths and len(clause) <= MAX_TEXT:
            # A fully consumed global token run can normalize numbers or
            # combine distinct axes, so its original spelling need not appear
            # verbatim in the rendered prompt. Each exact axis/value must
            # instead be present in the current, actually emitted literal
            # fields (represented above); no partial run can justify omission.
            label = _label(clause)
            run = _token_run(label[1] if label else clause)
            if run and run[1] is None and len(run[0]) <= MAX_CLAUSES:
                axes = set().union(*(axes for _, _, axes in run[0]))
                global_axes = {"framing", "aspect_ratio", "camera.lens_mm", "camera.equivalent_focal_mm", "camera.angle", "light", "style"}
                if axes <= global_axes and (not label or label[0] in axes):
                    parsed = _parse_text(clause, [])
                    matched = parsed["fields"]
                    if (set(matched) == axes and not parsed["unresolved"] and not parsed["conflicts"]
                            and all(represented.get(path) == row["value"] for path, row in matched.items())):
                        paths = list(matched)
        # The parser may divide one literal facial clause into these two axes.
        if not paths and len(owners) == 1 and not aliases:
            owner = next(iter(owners))
            a, b = f"subjects.{owner}.expression", f"subjects.{owner}.gaze"
            if all(type(represented.get(p)) is str for p in (a, b)) and clause == represented[a] + represented[b]:
                paths = [a, b]
        # A compound may consist entirely of already-emitted literal subject,
        # action and head signals. Prove complete coverage, never delete a
        # mixed clause just because its subject or one verb was recognized.
        if not paths and len(owners) == 1 and not aliases:
            parsed = _parse_text(clause, [next(iter(owners))])
            matched = parsed['fields']
            if (matched and not parsed['unresolved'] and not parsed['conflicts']
                    and all(represented.get(path) == row['value']
                            or (isinstance(row['value'], str)
                                and path in literals.get(row['value'], []))
                            for path, row in matched.items())
                    and all(evidence_rendered(item) for item in parsed['evidence'])):
                paths = list(matched)
        # This is the planner's bounded no-person prefix, not arbitrary synonyms.
        if not paths and not owners and not aliases and represented.get("negative") == "不出现人物":
            match = re.match(r"^(?:无人(?!机|车|船|驾驶)|没有人物|不出现人物|不要人物|空镜)(?:的)?", clause)
            if match and clause[match.end():].strip() in literals:
                paths = ["negative", *literals[clause[match.end():].strip()]]
        if paths:
            omissions.append({"path": "goal", "reason": "exact_literal_already_rendered",
                              "value": clause, "represented_by": paths})
        else:
            retained.append(source)
    return "".join(retained).strip(" \t\r\n，,。；;"), omissions
