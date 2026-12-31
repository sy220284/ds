"""A durable author-intent review handoff, separate from image evidence.

Pending literal prose remains editable and renderable as a draft. Delivery
requires explicit acknowledgement, bound to the exact current goal. The
ordinary scene validator still owns all conflicts and required fields.
"""
from copy import deepcopy

from .core.domain_errors import OperationError


def intent_review(scene):
    value = scene.get("provenance", {})
    return value.get("intent_review") if isinstance(value, dict) else None


def attach_intent_review(scene, questions):
    if not questions:
        return scene
    result = deepcopy(scene)
    prov = result.setdefault("provenance", {"original_goal": result["goal"]})
    prov.setdefault("original_goal", result["goal"])
    prior = prov.get("intent_review", {})
    messages = list(dict.fromkeys([*prior.get("questions", []), *(q["message"] for q in questions)]))
    prov["intent_review"] = {"goal": result["goal"], "questions": messages, "state": "pending"}
    return result


def _unresolved_identity_alternatives(scene, goal, actors):
    """A single physical actor's mutually exclusive identity alternatives
    require a choice, even if the planner retains the second as soft prose.
    Reuse scoped, unquoted identity evidence, not a general 'or' heuristic.
    """
    if len(actors) != 1:
        return []
    import re
    from .actor_applicability import stored_actor_path
    from .author_facts import scoped_matches
    from .person_defaults import _IDENTITY_PHRASE, identity_conflicts
    atom = _IDENTITY_PHRASE.pattern
    alternatives = re.compile(r"(?P<left>" + atom + r")\s*(?:或者|还是|或)\s*(?:一位|一个|一名)?(?P<right>" + atom + r")")
    issues = []
    for span in scoped_matches(goal, alternatives, physical_owner=True):
        if span.state == "negated":
            continue
        match = alternatives.fullmatch(span.text)
        if match and identity_conflicts(match["left"], match["right"]):
            issues.append({"code": "request_conflict",
                           "path": stored_actor_path(scene["fields"], f"subjects.{actors[0]}.appearance"),
                           "message": "同一主体的年龄或性别备选尚未选定；请明确一个身份并同步修订 goal。",
                           "values": [match["left"], match["right"]]})
    return issues


def _unresolved_visual_alternatives(goal, scene):
    """Exact unquoted choice syntax; an accepted field is not a branch choice."""
    if not isinstance(goal, str) or not any(token in goal for token in ("或", "还是", "也可", "也可能")):
        return []
    from .author_facts import scoped_clauses, clause_modality, alternative_arms
    hard = []
    for offset, value, pending in scoped_clauses(goal):
        original = goal[offset:offset + len(value)]
        if pending and clause_modality(original) == "alternative" and (arms := alternative_arms(original)):
            # A pair explicitly distributed across two declared actors is
            # not a choice of two identities for the same physical person.
            # Preserve the existing authored multi-actor DSL boundary; do
            # not treat a free "或" or a modal distribution as proof.
            if not (arms["prefix"] or arms["suffix"]) and "分别" in arms["left"]:
                import re
                from .actor_applicability import scene_actor_ids
                from .person_defaults import _IDENTITY_PHRASE
                pair = re.fullmatch(r"(?:两位|两名|两个)?(?:人物|主体)分别(?:为|是)(.+)", arms["left"])
                if (pair and len(scene_actor_ids(scene)) == 2 and _IDENTITY_PHRASE.fullmatch(pair[1])
                        and _IDENTITY_PHRASE.fullmatch(arms["right"])):
                    continue
            hard.append({"code": "request_conflict", "path": "goal",
                         "message": "原文含尚未选定的备选画面；请明确一个方案并同步修订 goal。",
                         "values": [arms["left"], arms["right"]], "span": [offset, offset + len(value)]})
    return hard


def _intent_assessment(scene, goal):
    """Parse a brief against the known roster, not against proposed field values.

    Intrinsic alternative/identity/count conflicts are still hard conflicts.
    A hand-authored scene's more detailed values are not a second competing
    natural-language brief.
    """
    from .actor_applicability import scene_actor_ids
    from .intent_planner import plan_intent
    try:
        actors = sorted(scene_actor_ids(scene))
        from .mature_prompt import mature_scene
        request = {"text": goal, "profile": scene["profile"],"subjects":actors}
        if actors:
            from .visual_method_witness import visible_actors
            if not visible_actors(scene):
                # An explicitly outside-frame cast is physical visibility
                # evidence, not a proposed replacement for author's facts.
                request["fields"]={"framing":deepcopy(scene["fields"]["framing"])}
        if mature_scene(scene):
            request["mode"] = "mature"
            if "refs" in scene:
                request["refs"] = scene["refs"]
        plan = plan_intent(request, _include_choices=False)
        questions = list(dict.fromkeys(q["message"] for q in plan["questions"]))
        receipt = plan.get("fact_receipt")
        residual = tuple((row["state"], row["text"]) for row in receipt["spans"]
                         if row["state"] != "structured") if receipt else None
        eligible = (residual is not None and not receipt["discarded"]
                    and not plan["conflicts"] and not any(q.get("blocking") for q in plan["questions"]))
        hard = [row for row in plan["conflicts"]
                if row["code"] in {"request_conflict", "subject_count_conflict"}]
        if mature_scene(scene):
            hard.extend({"code":"request_conflict","path": "refs","message":q["message"]}
                        for q in plan["questions"] if q.get("blocking") and q["path"]=="refs")
        hard.extend(row for row in _unresolved_identity_alternatives(scene, goal, actors)
                    if not any(old["path"] == row["path"] for old in hard))
        # Preserving unresolved author prose is not a choice between two
        # alternatives. Reuse the same unquoted modal scope as the parser;
        # retain editable draft previews, but don't let --accept-prose turn
        # a pending action/prop into a delivery-ready image instruction.
        hard.extend(_unresolved_visual_alternatives(goal, scene))
        eligible = eligible and not hard
        has_fact = bool(receipt and any(row["state"] == "structured" for row in receipt["spans"]))
        return questions, residual, eligible, hard, has_fact
    except (ValueError, OperationError):
        return [], None, False, [], False


def refresh_intent_review(before, after, *, synchronized=False, explicit_purpose=False):
    """Rebind accepted residual evidence, or start review for a new literal brief.

    Do not force the natural-language planner onto unchanged handwritten scene
    summaries. A changed intent-owned goal or a purpose with actual parsed
    facts and unanswered literal content needs a fresh receipt.
    """
    review = intent_review(before)
    had_review = valid_intent_review(review)
    changed = before["goal"] != after["goal"]
    if not changed and had_review and review["goal"] == after["goal"]:
        # Independent rounds may remove old transaction provenance, but they
        # cannot erase the pending/accepted state bound to this exact goal.
        provenance = after.setdefault("provenance", {"original_goal": before["goal"]})
        provenance["intent_review"] = deepcopy(review)
        return
    if not changed and not had_review and not explicit_purpose:
        return
    if not had_review:
        owned = any("intent:literal" in str(row.get("source", "")).split(" + ")
                    for row in before["fields"].values() if isinstance(row, dict))
        if not owned and not explicit_purpose:
            return
    questions, residual, eligible, hard, has_fact = _intent_assessment(after, after["goal"])
    if not had_review and (not (questions or hard) or (not owned and not has_fact and not hard)
                           or (not changed and not hard)):
        return
    exact = False
    if (had_review and synchronized and eligible and review["state"] == "accepted"
            and review["goal"] == before["goal"] and questions == review["questions"]):
        old_questions, old_residual, old_eligible, _, _ = _intent_assessment(before, before["goal"])
        exact = old_eligible and old_questions == questions and old_residual == residual
    if hard:
        questions = list(dict.fromkeys([*questions, *(row["message"] for row in hard)]))
    provenance = after.setdefault("provenance", {"original_goal": before["goal"]})
    provenance["intent_review"] = {
        "goal": after["goal"],
        "questions": questions or ["创作目标已变化；请核对当前目标与镜头规格后明确确认。"],
        "state": "accepted" if exact else "pending",
    }


def preview_scene(scene):
    """Private preview only; return the detached review so callers restore it."""
    draft = deepcopy(scene)
    prov = draft.get("provenance", {})
    if not isinstance(prov, dict) or ("intent_review" in prov and not valid_intent_review(prov["intent_review"])):
        raise OperationError("intent_invalid_provenance", "场景意图回执无效。")
    review = prov.pop("intent_review", None)
    if review and set(prov) == {"original_goal"} and prov["original_goal"] == draft["goal"]:
        draft.pop("provenance")
    return draft, review


def _require_intent_resolution(scene):
    from .scene_context import edited_goal_conflicts
    _, _, _, hard, _ = _intent_assessment(scene, scene["goal"])
    hard.extend(edited_goal_conflicts(scene))
    from .mature_prompt import mature_scene, mature_visual_conflicts
    if mature_scene(scene):
        from .intent_planner import _owners
        hard += mature_visual_conflicts(scene,_owners(scene))
    if hard:
        raise OperationError("intent_delivery_blocked", "原文存在明确的语义冲突；请先修订 goal 和相关字段，不能仅确认保留原文。",
                             details={"conflicts": hard})


def confirm_intent(scene):
    from .validation.scene_validation import validate_scene
    from .compiler import compile_scene
    from .frame_coordination import require_coordination
    if not validate_scene(scene)["ok"]:
        raise OperationError("intent_invalid_scene", "先修正原规格，再确认意图。")
    review = intent_review(scene)
    if not review:
        raise OperationError("intent_no_pending", "该规格没有待确认的意图。")
    _require_intent_resolution(scene)
    result = deepcopy(scene)
    result["provenance"]["intent_review"] = {**review, "goal": result["goal"], "state": "accepted"}
    # Explicit prose acceptance is not a waiver of semantic contradictions.
    compiled = require_coordination(compile_scene(result, delivery=True))
    if not compiled["ok"]:
        raise OperationError("intent_delivery_blocked", "意图已检查，但仍有交付冲突；先修正规格。",
                             details={"issues": compiled["issues"]})
    return result


def valid_intent_review(review):
    from .scene_context import _text
    return (type(review) is dict and set(review) == {"goal", "questions", "state"}
            and _text(review["goal"])
            and review["state"] in ("pending", "accepted")
            and type(review["questions"]) is list and 0 < len(review["questions"]) <= 256
            and all(_text(q) for q in review["questions"]))


def intent_delivery_issue(scene, *, delivery=False, _draft_intent_preview=False):
    # Private candidate preview may only bypass the unresolved choice gate.
    # Edited goal conflicts and all other strict constraints remain in force.
    from .scene_context import edited_goal_conflicts
    if hard := edited_goal_conflicts(scene):
        return [{"severity":"error" if delivery else "warning", "code":"INTENT_HARD_CONFLICT",
                 "path":"goal", "related_path":hard[0]["path"], "conflicts":hard,
                 "message":"当前目标与保留的明确画面字段冲突；请修订 goal 与相关字段，不能仅确认原文。"}]
    if delivery:
        from .actor_roster import source_binding_issues
        if bound_issues := source_binding_issues(scene):
            return bound_issues
        from .mature_prompt import mature_scene, mature_visual_conflicts
        if mature_scene(scene):
            from .intent_planner import _owners
            if hard := mature_visual_conflicts(scene,_owners(scene)):
                return [{"severity":"error","code":"INTENT_HARD_CONFLICT","path":"goal",
                         "related_path":hard[0]["path"],"conflicts":hard,
                         "message":"成熟提示词的明确媒介、可见范围或接触要求互斥；请修订后交付。"}]
    review = intent_review(scene)
    if not review or not valid_intent_review(review):
        if delivery:
            # A handcrafted or old specification need not carry a review
            # receipt. Its exact mutually exclusive single-actor identity
            # choices are still hard facts, not an optional prose review.
            from .actor_applicability import scene_actor_ids
            hard = _unresolved_identity_alternatives(scene, scene["goal"], sorted(scene_actor_ids(scene)))
            if hard:
                return [{"severity": "error", "code": "INTENT_HARD_CONFLICT", "path": "goal",
                         "related_path": hard[0]["path"], "conflicts": hard,
                         "message": "原文含明确互斥身份；请先修订 goal 和相关字段。"}]
        if not _draft_intent_preview and (hard := _unresolved_visual_alternatives(scene.get("goal"), scene)):
            return [{"severity": "error" if delivery else "warning", "code": "INTENT_HARD_CONFLICT",
                     "path": "goal", "related_path": "goal", "conflicts": hard,
                     "message": "原文含未选定的备选画面；请先明确一个方案并修订 goal，不能直接交付。"}]
        return []
    if review["state"] == "accepted" and review["goal"] == scene.get("goal"):
        if delivery:
            # A previously validly shaped receipt may predate a known hard
            # conflict guard. Reassess only the exact current literal brief
            # against its known roster; _intent_assessment builds a fresh
            # candidate without accepted provenance or recommendation choices,
            # so this check cannot recursively re-admit this same receipt.
            _, _, _, hard, _ = _intent_assessment(scene, scene["goal"])
            if hard:
                return [{"severity": "error", "code": "INTENT_HARD_CONFLICT",
                         "path": "provenance.intent_review", "related_path": hard[0]["path"],
                         "conflicts": hard,
                         "message": "已确认的原文仍有明确互斥事实；请修订 goal 与相关字段，不能仅确认保留原文。"}]
        elif hard := _unresolved_visual_alternatives(scene.get("goal"), scene):
            return [{"severity": "warning", "code": "INTENT_HARD_CONFLICT", "path": "provenance.intent_review",
                     "related_path": "goal", "conflicts": hard,
                     "message": "已确认原文仍含未选定的备选画面；本提示词仅供预览。"}]
        return []
    return [{"severity": "error" if delivery else "warning", "code": "INTENT_CONFIRMATION_REQUIRED",
             "path": "provenance.intent_review",
             "message": "仍有未核实的作者文字；阅读待确认项，修订原请求或显式使用 ds confirm-intent SCENE --accept-prose 后再交付。"}]


def scene_digest(scene):
    from hashlib import sha256
    import json
    return sha256(json.dumps(scene, ensure_ascii=False, allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def seal_report(report):
    report["candidate_report_version"] = 1
    for option in report["options"]:
        option["scene_sha256"] = scene_digest(option["scene"])
    return report


def candidate_summary(report, saved_path):
    from shlex import quote
    rows = []
    for n, option in enumerate(report["options"], 1):
        fields = option["scene"]["fields"]
        layout = fields.get("layout", {}).get("value", {})
        anchor = next((x for x in layout.get("anchors", []) if x.get("subject")), {})
        rank = option.get("ranking", {})
        rows.append({"number": n, "id": option["id"],
                     **{p: fields.get(p, {}).get("value") for p in
                        ("framing", "composition", "aspect_ratio", "camera.angle", "light", "style")},
                     "planned_box": anchor.get("box"),
                     "prompt_scope": option.get("prompt_scope"),
                     "warnings": option["policy"].get("portrait_warnings", []),
                     "ranking": {key: rank[key] for key in ("score", "decision", "reasons") if key in rank}})
    return {"view": "summary", "saved_report": saved_path,
            "status": report["status"], "delivery_status": report["delivery_status"],
            "requested_count": report["requested_count"], "shortfall": report["shortfall"],
            "questions": report["questions"], "options": rows,
            "excluded_count": len(report["excluded"]), "actual_image": "not_inspected",
            "next_commands": ([f"ds choose {quote(saved_path)} --number 1 --out scene.json"]
                              if rows else []),
            "delivery_hint": "先按实际序号选择，输出摘要给出后续命令。精修后使用最新已选规格；有待确认原文时先核对。"}


def choose_candidate(report, *, identity=None, number=None, accept_prose=False):
    from .validation.scene_validation import validate_scene
    from .frame_coordination import require_coordination
    if (type(report) is not dict or report.get("candidate_report_version") != 1
            or type(report.get("options")) is not list or not 1 <= len(report["options"]) <= 8
            or (identity is None) == (number is None)):
        raise OperationError("choose_report", "使用 ds create --out 保存的完整候选报告；明确一个 ID 或序号。")
    options = report["options"]
    if not all(type(row) is dict and isinstance(row.get("id"), str) for row in options):
        raise OperationError("choose_report", "候选记录格式错误；重新预览。")
    if len({row["id"] for row in options}) != len(options):
        raise OperationError("choose_report", "候选 ID 重复；重新预览。")
    selected = (next((row for row in options if row["id"] == identity), None)
                if identity is not None else options[number-1] if 1 <= number <= len(options) else None)
    if not selected:
        raise OperationError("choose_missing", "所选候选不存在；使用报告中的序号或完整 ID。")
    scene = selected.get("scene")
    if not isinstance(scene, dict) or scene_digest(scene) != selected.get("scene_sha256"):
        raise OperationError("choose_changed", "候选场景与预览指纹不同；重新预览或通过 revise 修改所选规格。")
    if not validate_scene(scene, strict=True)["ok"]:
        raise OperationError("choose_invalid", "候选未通过规格检查。")
    review = intent_review(scene)
    if accept_prose and review:
        # Confirmation already proves the final accepted scene against the
        # full coordinated delivery gate. Do not strip that proof and compile
        # the same approved candidate a second time as a preview.
        return confirm_intent(scene)
    # Pending drafts remain editable. A ready selection, including an
    # accepted review receipt, must replay the actual scene, not a copy with
    # its current intent proof removed.
    pending = bool(review and (review["state"] != "accepted" or review["goal"] != scene["goal"]))
    candidate = preview_scene(scene)[0] if pending else scene
    from .compiler import _compile_with_projection
    compiled = require_coordination(_compile_with_projection(
        candidate, delivery=True, _draft_intent_preview=pending)[0])
    if not compiled["ok"]:
        raise OperationError("choose_invalid", "候选不再满足交付条件；重新预览。",
                             details={"issues": compiled["issues"]})
    return deepcopy(scene)


def recommendation_summary(report):
    """Keep actionable status, exact IDs and reason codes; never invent a winner."""
    def row(value):
        if not isinstance(value, dict):
            return value
        summary = {key: deepcopy(value[key]) for key in (
            "id", "name", "target", "dimension", "status", "reasons", "subject", "recommended", "flow_replay_unavailable", "next_command", "binding_parameters", "binding_hint", "binding_schema_command", "binding_options", "applicability", "family", "same_effect_reference_ids", "camera_look_selected_effect"
        ) if key in value}
        hints={name:deepcopy(row["scene_carrier_candidates"]) for name,row in value.get("parameters",{}).items()
               if isinstance(row,dict) and row.get("scene_carrier_candidates")}
        if hints or value.get("scene_carrier_candidates"):
            summary["scene_carrier_candidates"]=hints or deepcopy(value["scene_carrier_candidates"])
        return summary
    results = report.get("results", [])
    disabled = report.get("disabled", [])
    preferred = report.get("preferred", next((x for x in results if isinstance(x,dict) and x.get("status")=="ready"),None))
    return {"view": "summary", "status": report.get("status"), "applied": False,
            "actual_image": "not_inspected", **{k: report[k] for k in ("total_matches", "available_total", "available_effect_total", "same_effect_reference_count", "reference_only_total", "unexamined", "note", "reasons", "current_plan") if k in report},
            **({"search":{k:report["search"][k] for k in ("static_evaluated","static_disabled","evaluated","max_candidates","bounded")
                          if k in report["search"]}} if "static_evaluated" in report.get("search",{}) else {}),
            "results": [row(x) for x in results[:12]] if isinstance(results, list) else [],
            "reference_only": [row(x) for x in report.get("reference_only", [])],
            **({"unexamined_examples":[row(x) for x in report["unexamined_candidates"][:6]]}
               if report.get("unexamined_candidates") else {}),
            "disabled_count": len(disabled) if isinstance(disabled, list) else 0,
            "disabled": [row(x) for x in disabled[:6]] if isinstance(disabled, list) else [],
            "preferred": row(preferred), "alternatives": [row(x) for x in report.get("alternatives", [])],
            "next": (report["current_plan"]["note"] if "current_plan" in report
                     else "先按 reasons 检查原场景和检索条件，再重新运行 recommend；可用 ds validate SCENE --json 检查原场景。"
                     if report.get("status") == "disabled" and not results and report.get("reasons")
                     else "若无 ready 首选，保持原方案；根据原因补真实绑定，或用 method schema ID / recommend SCENE --method ID 查看精确参数；完整报告可省略 --summary。")}


def _binding_guidance(report, row, source_path):
    """Commands are argv, not shell snippets; placeholders are explicitly marked."""
    if row.get("status") != "conditional" or not isinstance(row.get("id"), str):
        return {}
    reasons = row.get("reasons", [])
    reasons = reasons if isinstance(reasons, list) else []
    codes = {"CATALOG_BINDING_REQUIRED", "ATLAS_VISIBLE_BINDING_REQUIRED", "ATLAS_BINDING_ROLE_REQUIRED", "ATLAS_BINDING_LABEL_REQUIRED", "CATALOG_TEMPLATE_REVIEW_REQUIRED", "ATLAS_VISIBLE_ACTOR_REQUIRED", "ATLAS_VISIBLE_FACE_REQUIRED"}
    pending = sorted({r["path"].split(".", 1)[1] for r in reasons
                      if isinstance(r, dict) and isinstance(r.get("code"), str) and r["code"] in codes and isinstance(r.get("path"), str)
                      and r["path"].startswith("params.")})
    source = source_path if source_path != "-" else "scene.json"
    import re
    missing_subject = any(isinstance(r,dict) and r.get("code")=="method_subject_required" for r in reasons)
    subject_ids = sorted({actor for r in reasons if isinstance(r,dict) and r.get("code")=="method_subject_required"
                          and isinstance(r.get("subjects"),list) for actor in r["subjects"]
                          if isinstance(actor,str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}",actor)})
    subject_hint = ("请从已声明主体 " + "、".join(subject_ids) + " 中明确选择一个真实归属。"
                    if subject_ids else "请先明确已声明主体 ID。")
    if report.get("preset") is not None:
        # Bound preset request is not a flat method parameter object.
        command = ["ds", "recommend", source, "--preset", report["preset"], "--bindings", "bindings.json"]
        pending = sorted({r["path"].split(".", 1)[1] for r in reasons if isinstance(r, dict)
                          and isinstance(r.get("path"), str) and r["path"].startswith(("bindings.","params."))})
        hint = "保留原预设分支和其他绑定，在 bindings.json 的 branch/bindings/params 中补齐所列证据。"
        schema = ["ds", "style-preset", "show", report["preset"], "--json"]
    elif report.get("report_kind")=="scheme" or report.get("selected_scheme") is not None:
        # Preserve the whole authored transaction: a single method command
        # would discard the previous selections and mislead the user.
        command = ["ds", "recommend", source, "--selections", "selection.json"]
        failing = report.get("steps", [])
        identity = (failing[-1]["method_id"] if failing and isinstance(failing[-1], dict)
                    and isinstance(failing[-1].get("method_id"), str) else row["id"])
        hint = f"保留原组合，在 selection.json 的 selections 中补齐 {identity} 的确认后 params，再复核完整组合；不得丢弃前缀。"
        if missing_subject:
            hint += " 在对应 selection 的 subject 字段填写主体 ID。" + subject_hint
        schema = ["ds", "method", "schema", identity, "--scene", source, "--json"]
    else:
        command = ["ds", "recommend", source, "--method", row["id"]]
        subject_only = missing_subject and not report.get("selected") and all(
            isinstance(r,dict) and r.get("code")=="method_subject_required" for r in reasons)
        if not subject_only:
            command += ["--params", "bindings.json"]
        if isinstance(row.get("subject"), str):
            command += ["--subject", row["subject"]]
        elif missing_subject:
            command += ["--subject", "SUBJECT_ID"]
        if report.get("parameter_mode") == "bundle":
            command.append("--bundle")
        hint = "bindings.json 是扁平参数对象；保留已明确的参数，补真实值。若缺可见实体，先在原规格明确声明，禁止编造。"
        if not pending:
            hint = "先按 reasons 修订原规格或选择相容参数；bindings.json 为已确认的扁平参数对象。"
        schema = ["ds", "method", "schema", row["id"], "--scene", source, "--json"]
        if missing_subject:
            hint = subject_hint + (" 将命令中的 SUBJECT_ID 替换为所选 ID。" + ("" if subject_only else " " + hint))
            schema += ["--subject", "SUBJECT_ID"]
    # Preserve the advisor's existing, typed, scene-grounded selectors in the
    # actionable summary.  In particular, do not replace declared anchor
    # references with scene-word hints: only these selectors carry the actual
    # identity and role needed to complete a strict recommendation.
    parameters = row.get("parameters", {})
    if report.get("report_kind") == "method":
        parameters = report.get("parameters", {})
    elif report.get("report_kind") == "scheme" and report.get("steps"):
        failing_report = report["steps"][-1].get("report")
        parameters = failing_report.get("parameters", {}) if isinstance(failing_report, dict) else {}
    options = {}
    # choose also receives external saved JSON: malformed advisory metadata
    # must not crash the structured binding-guidance error path.
    if isinstance(parameters, dict):
        for key in pending:
            record = parameters.get(key)
            candidates = record.get("binding_options") if isinstance(record, dict) else None
            if not isinstance(candidates, list):
                continue
            visible = [{k: deepcopy(candidate[k]) for k in (
                "id", "label", "value", "reference", "kind", "role", "source", "binding", "status", "reason"
            ) if k in candidate and isinstance(candidate[k], str)}
                for candidate in candidates[:24] if isinstance(candidate, dict)
                and isinstance(candidate.get("reference"), str)]
            if visible:
                options[key] = visible
    if "atlas" in report:
        command.append("--atlas")
    command += ["--out", "bound-recommendation.json"]
    command.append("--json")
    return {"next_command": command, "binding_parameters": pending, "binding_hint": hint,
            "binding_schema_command": schema,
            **({"binding_options": options} if options else {})}


def _single_method_report(report):
    """Keep the existing advisor API while exposing one canonical selectable row."""
    from .methods import _get
    identity = report["method_id"]
    method = _get(identity)
    hints={name:deepcopy(row["scene_carrier_candidates"]) for name,row in report.get("parameters",{}).items()
           if isinstance(row,dict) and row.get("scene_carrier_candidates")}
    return {**report, "results": [{
        "id": identity, "name": method["name"], "target": method["target"],
        **{key: deepcopy(report[key]) for key in ("status", "reasons", "subject", "recommended") if key in report},
        **({"scene_carrier_candidates":hints} if hints else {}),
    }], "disabled": []}


def _standalone_report(report):
    """One selectable row for each single recipe, whole scheme or preset.
    Keep original advisor fields for existing API consumers.
    """
    if "results" in report:
        return report, "list"
    if "method_id" in report:
        return _single_method_report(report), "method"
    if "preset" in report:
        identity, name, kind = report["preset"], report["name"], "preset"
    else:
        identity = report["selected"]["selections"][-1]["id"]
        name, kind = "完整手法组合", "scheme"
    row = {"id": identity, "name": name,
           **{k: deepcopy(report[k]) for k in ("status","reasons","recommended") if k in report}}
    return {**report, "results": [row], "disabled": []}, kind


def _selection_for_row(report, row, *, bundle=False):
    from .atlas_recommendation import method_selection
    if report.get("report_kind") in {"scheme","preset"}:
        return (row.get("recommended") or {}).get("selection")
    if report.get("selected_scheme") is not None:
        return (row.get("whole_scheme") or {}).get("selection")
    return method_selection(row["id"], row, bundle=bundle)


def _replay_catalog_digest(selection):
    from .methods import _get
    return scene_digest([_get(item["id"]) for item in selection["selections"]])


def _replay_digest(report, row, replay):
    return scene_digest({"kind":report.get("report_kind"), "id":row["id"],
                        "atlas":"atlas" in report, "source":report["source_scene_sha256"],
                        "selection":replay["selection"], "result":replay["scene_sha256"],
                        "registry":replay["registry_sha256"], "recommended":row.get("recommended"),
                        "whole_scheme":row.get("whole_scheme"), "preset_catalog":report.get("catalog_sha256"),
                        "preset_request":report.get("selected") if report.get("report_kind")=="preset" else None})


def seal_recommendations(scene, report, *, source_path="scene.json", bundle=False):
    """Store only real replay witnesses; conditional rows remain read-only."""
    from .method_application import compose_methods
    from .methods import render_method
    from .validation.scene_validation import validate_scene
    from .frame_coordination import require_coordination
    wrapped,kind=_standalone_report(report)
    sealed=deepcopy(wrapped)
    sealed["recommendation_report_version"] = 1
    sealed["report_kind"] = kind
    sealed["source_scene_sha256"] = scene_digest(scene)
    # The bounded search reports its actual unchecked methods. Expose exact
    # expansion commands without inventing availability or adding another
    # search/paging engine. A prefix search must preserve its original scheme.
    source = "scene.json" if source_path=="-" else source_path
    if plan:=sealed.get("current_plan"):
        plan["next_command"][2]=source
    for row in sealed.get("unexamined_candidates", []):
        command=["ds","recommend",source,"--query",row["id"]]
        if sealed.get("subject") is not None:
            command += ["--subject", sealed["subject"]]
        if sealed.get("selected_scheme") is not None:
            command += ["--selections","selection.json"]
            row["binding_hint"]="在 selection.json 保留原组合 selections，再检查这个未检索手法。"
        if "atlas" in sealed:
            command.append("--atlas")
        row["next_command"]=[*command,"--out","expanded-recommendation.json","--json"]
    for row in sealed.get("results", []):
        if row.get("status") != "ready":
            row.update(_binding_guidance(sealed, row, source_path))
            continue
        selection = _selection_for_row(sealed,row,bundle=bundle)
        if not selection:
            row["flow_replay_unavailable"] = "未保存完整可重放参数。"
            continue
        # Re-run the same canonical operation, not inferred parameters.
        try:
            candidate = compose_methods(scene, selection, render_method)
            if ("atlas" in report or kind=="preset") and not require_coordination(validate_scene(candidate, delivery=True))["ok"]:
                row["flow_replay_unavailable"] = "完整重放未通过交付或协调检查。"
                continue
            replay = {"selection": selection, "scene_sha256": scene_digest(candidate),
                      "registry_sha256": _replay_catalog_digest(selection)}
        except (ValueError, OperationError) as exc:
            row["flow_replay_unavailable"] = str(exc)
            continue
        replay["contract_sha256"] = _replay_digest(sealed,row,replay)
        row["flow_replay"] = replay
    return sealed




def recommendation_response(scene, report, *, source_path="scene.json", output_path=None, bundle=False):
    """Use one replay envelope for stdout and saved CLI recommendations."""
    sealed = seal_recommendations(scene, report, source_path=source_path, bundle=bundle)
    if output_path is not None:
        from .intent_planner import write_new_json
        write_new_json(output_path, sealed)
        return recommendation_report_summary(sealed,output_path,source_path)
    return sealed


def choose_recommendation(report, scene, *, identity=None, number=None, source_path="scene.json"):
    from .method_application import compose_methods
    from .methods import render_method
    from .validation.scene_validation import validate_scene
    from .frame_coordination import require_coordination
    if (type(report) is not dict or report.get("recommendation_report_version") != 1
            or report.get("source_scene_sha256") != scene_digest(scene)):
        raise OperationError("recommendation_stale", "当前规格与推荐预览来源不一致；重新运行 recommend --out。")
    rows = report.get("results")
    if (not isinstance(rows, list) or len(rows)>12 or not all(isinstance(row,dict) for row in rows)
            or (identity is None)==(number is None)):
        raise OperationError("recommendation_report", "推荐报告格式错误。")
    # A saved scheme report is untrusted input. Check the step records before
    # the conditional-selection error can construct its binding guidance from
    # the last step. Malformed steps must not crash or produce a bogus command.
    if "steps" in report:
        steps = report["steps"]
        if (type(steps) is not list or not all(type(step) is dict
                and isinstance(step.get("method_id"), str) and step["method_id"].strip()
                for step in steps)):
            raise OperationError("recommendation_report", "推荐组合步骤格式错误；重新运行 recommend --out。")
    row = (next((r for r in rows if r.get("id")==identity), None) if identity is not None
           else rows[number-1] if 1 <= number <= len(rows) else None)
    if row is not None and (not isinstance(row.get("reasons", []), list)
                            or not all(isinstance(r, dict) and isinstance(r.get("code"), str) for r in row.get("reasons", []))):
        raise OperationError("recommendation_report", "推荐原因格式错误；重新运行 recommend --out。")
    if not row or row.get("status") != "ready" or not isinstance(row.get("flow_replay"), dict):
        raise OperationError("recommendation_not_ready", "该项没有完整可复用的共同见证；按原因补真实绑定、修订场景或选择其他手法。",
                             reasons=(row or {}).get("reasons", []),
                             **_binding_guidance(report, row or {}, source_path))
    replay = row["flow_replay"]
    selection = replay.get("selection")
    steps = selection.get("selections") if type(selection) is dict else None
    if (type(steps) is not list or not steps
            or not all(type(step) is dict and type(step.get("params")) is dict for step in steps)):
        raise OperationError("recommendation_report", "推荐报告未保存完整明确参数；重新运行 recommend --out。")
    kind = report.get("report_kind", "list")
    if not isinstance(kind,str) or kind not in {"list","method","scheme","preset"}:
        raise OperationError("recommendation_report", "推荐报告类别错误。")
    if kind == "preset":
        if row.get("id") != report.get("preset") or not isinstance(report.get("selected"),dict):
            raise OperationError("recommendation_report", "预设身份或绑定请求与当前选择不一致；重新推荐。")
        from .style_presets import recommend_style_preset
        fresh = recommend_style_preset(scene,row["id"],report["selected"])
        if "atlas" in report:
            from .atlas_recommendation import atlas_scheme
            atlas_scheme(scene,fresh,preset=True)
        if (fresh["status"] != "ready" or fresh.get("catalog_sha256") != report.get("catalog_sha256")
                or (fresh.get("recommended") or {}).get("selection") != selection):
            raise OperationError("recommendation_changed", "预设绑定或登记约束已变化；重新推荐。")
    elif (steps[-1].get("id") != row.get("id") or (kind=="method" and len(steps)!=1)):
        raise OperationError("recommendation_report", "所选推荐 ID 与末级手法见证不一致；重新推荐。")
    # All new reports include a deterministic contract digest that covers the
    # selected row, ordered witness, registry, source, result and admission
    # policy. Existing version-1 reports remain replayable under current
    # checks, but never conflate a displayed method with another recipe.
    if "report_kind" in report:
        if not all(isinstance(replay.get(k),str) and len(replay[k])==64
                   for k in ("scene_sha256","registry_sha256","contract_sha256")):
            raise OperationError("recommendation_report", "保存的见证指纹格式错误；重新推荐。")
        if not isinstance(row.get("recommended"),dict):
            raise OperationError("recommendation_report", "推荐预览格式错误；重新推荐。")
        try:
            current_registry = _replay_catalog_digest(selection)
        except (ValueError, KeyError, TypeError):
            raise OperationError("recommendation_report", "见证手法或参数格式错误；重新推荐。") from None
        if current_registry != replay.get("registry_sha256"):
            raise OperationError("recommendation_changed", "登记手法规约或报告见证发生变化；重新推荐。")
        if _replay_digest(report,row,replay) != replay.get("contract_sha256"):
            raise OperationError("recommendation_changed", "选择、重放见证或当前校验策略已变化；重新推荐。")
        try:
            expected = _selection_for_row(report,row,bundle=report.get("parameter_mode")=="bundle")
        except (ValueError,KeyError,TypeError,AttributeError):
            raise OperationError("recommendation_report","推荐预览格式错误；重新推荐。") from None
        if expected != selection:
            raise OperationError("recommendation_report", "推荐预览与保存的完整见证不一致；重新推荐。")
    candidate = compose_methods(scene, selection, render_method)
    if scene_digest(candidate) != replay.get("scene_sha256"):
        raise OperationError("recommendation_changed", "规则或预览结果已变化；重新推荐，不应用未审阅的新方案。")
    if "atlas" in report:
        from .atlas_recommendation import admit_report, classify_for_recommend
        checked = admit_report(scene, {"status": "ready", "reasons": []},
                               classify_for_recommend(scene), selection,preset=kind=="preset")
        if checked["status"] != "ready" or not require_coordination(validate_scene(candidate, delivery=True))["ok"]:
            raise OperationError("recommendation_invalid", "当前完整方案未通过交付与协调门禁；从原规格重新推荐。",
                                 reasons=checked["reasons"])
    return candidate


def recommendation_report_summary(report, saved_path, source_path):
    from shlex import quote
    summary = recommendation_summary(report)
    summary["saved_report"] = saved_path
    summary["source_scene_sha256"] = report["source_scene_sha256"]
    summary["results"] = [
        {**row, "number": n, "replay_ready": bool(original.get("flow_replay"))}
        for n, (row, original) in enumerate(zip(summary["results"], report.get("results", [])), 1)]
    if source_path == "-":
        source_path = "scene.json"
    summary["next_commands"] = [
        f"ds choose {quote(saved_path)} --number {r['number']} --scene {quote(source_path)} --out revised.json"
        for r in summary["results"] if r["replay_ready"]]
    summary["next_commands"] += [" ".join(quote(arg) for arg in r["next_command"])
                                 for r in summary["results"] if r.get("next_command")]
    if plan:=summary.get("current_plan"):
        summary["next_commands"].insert(0," ".join(quote(arg) for arg in plan["next_command"]))
    return summary
