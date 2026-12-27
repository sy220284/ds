"""Additional manual criteria for explicit, frame-visible author commitments."""
from __future__ import annotations

from collections import Counter
import re

from .action_stages import _stage_claims, stage_text
from .blocking_contract import _label, _PHASES, _WEIGHTS, _DIRECTIONS, _LIDS, _MOUTH, _canonical_existing_target
from .body_contacts import describe_contacts
from .frame_visibility import (
    _contact_part_visible, _contact_target_visible, _excluded_objects, _lists,
    _stage_visible, field_frame_visible, subject_part_visible, excluded_anchor_ids, support_visibility,
)
from .person_labels import actor_display_names
from .flow_contract import intent_review
from .intent_planner import _owners, _parse_text
from .prompt_goal import _goal_clauses


_LOWER_LIP_TOUCH = re.compile(
    r"(?:一只手的)?(?:手指|指尖)(?:轻轻|轻)?(?:接触|触碰|触及|触|放在|贴在)"
    r"(?:自己的)?(?:下嘴唇|下唇)(?:上)?"
)


def lower_lip_touch_checks(source, projected, add, identity, uncovered):
    """Exact authored, side-neutral lip gesture: manual contact, not inferred anatomy."""
    from .author_facts import scoped_clauses
    from .frame_visibility import _subject, _owners as frame_owners, _scopes, _token, _covers, motion_part_visible
    owners = frame_owners(source)
    scopes = _scopes(source)
    framing = source["fields"].get("framing", {}).get("value")
    framing = framing if isinstance(framing, dict) else {}
    tokens = [token for raw in _lists(framing, "visible") if (token := _token(raw, owners))]
    covered = set()
    for path, row in projected["fields"].items():
        owner = _subject(path)
        value = row.get("value")
        if (not owner or owner[1] != "hand_gesture"
                or row.get("status") not in {"specified", "inherited", "variable"}
                or str(row.get("source", "")).startswith("default:") or not isinstance(value, str)
                or not any(not question and _LOWER_LIP_TOUCH.fullmatch(clause.strip())
                           for _, clause, question in scoped_clauses(value))):
            continue
        actor, _ = owner
        scope = scopes.get(actor, {})
        parts = {part for who, part in tokens if who == actor and part}
        if scope.get("mode") == "partial":
            parts.update(scope.get("parts", []))

        def visible(part):
            # A generic face framing label alone is not enough: require an
            # explicit visible part/group and honor source-side exclusions.
            return _covers(parts, part) and motion_part_visible(source, actor, part)

        if not field_frame_visible(source, path):
            continue
        where = "fields." + path
        from .literal_portrait_review import lip_visibility_declared
        if not (visible("mouth") and any(visible(part) for part in ("left_hand", "right_hand"))
                or lip_visibility_declared(source, actor)):
            uncovered.append({"path": where, "reason": "明确触唇动作仍在当前画面规格，但未确认唇部与至少一只手实际可见；不能仅凭手势描述验收接触。"})
            continue
        add(identity("portrait.contact", actor, "lower_lip"), "contact",
            "核对可见指尖实际轻触下唇、手指位置与接触点；无法辨别时填待确认，不推断左右手",
            {"subject": actor, "declared": value, "target": "lower_lip", "contact": "fingertip_touch"},
            where, evidence_required=True)
        covered.add(where)
    return covered


def blocking_checks(source, projected, add, identity, uncovered):
    blocking = projected.get("production", {}).get("blocking", {})
    objects = blocking.get("objects", {})
    names = actor_display_names(projected)
    excluded = _excluded_objects(source)
    for actor, value in sorted(blocking.get("actors", {}).items()):
        prefix = f"production.blocking.actors.{actor}"
        name = names.get(actor, actor)
        detailed = {row["part"]: row for row in value.get("contacts", [])}
        for side, target in sorted(value.get("hands", {}).items()):
            if side + "_hand" in detailed:
                continue
            if _contact_part_visible(source, actor, side + "_hand") and _contact_target_visible(source, target, excluded):
                label = f"{name}的{'左' if side == 'left' else '右'}手接触{_label(target, objects, names)}"
                add(identity("blocking.hand", actor, side), "contact", label + "；核对可见接触",
                    {"subject": actor, "hand": side, "target": target}, prefix + ".hands." + side,
                    evidence_required=True)
        for part, row in sorted(detailed.items()):
            if not _contact_part_visible(source, actor, part) or not _contact_target_visible(source, row["target"], excluded):
                continue
            declared = describe_contacts({"contacts": [row]}, objects, names)[0]
            is_hand = part in {"left_hand", "right_hand"}
            key = identity("blocking.hand", actor, part.split("_")[0]) if is_hand else identity("blocking.contact", actor, part)
            add(key, "contact" if is_hand else "blocking_contact", f"{name}的{declared}（核对可见接触、手型与姿势）",
                {"subject": actor, **row, "declared": declared,
                 **({"hand": part.split("_")[0]} if is_hand else {})}, prefix + ".contacts", evidence_required=True)
        if support := value.get("support"):
            original = source.get("production", {}).get("blocking", {}).get("actors", {}).get(actor, {})
            visibility = support_visibility(source, actor, original)
            if visibility == "uncertain":
                uncovered.append({"path": prefix + ".support",
                                  "reason": "裁切后缺少明确可见承重接触部位；不能从支撑物名称推定负重端点"})
            elif visibility == "visible":
                declared = f"{_WEIGHTS[support['weight']]}，支撑来自{_label(support['target'], objects, names)}"
                # A still can show a plausible supporting posture/contact, not measure physical forces.
                add(identity("blocking.support", actor), "blocking_support",
                    f"{name}：{declared}；核对可见身体姿势和支撑接触，不测量受力",
                    {"subject": actor, **support, "declared": declared}, prefix + ".support", evidence_required=True)
        gaze = value.get("gaze", {})
        mappings = {"head_direction": ("头部转向", _DIRECTIONS), "eye_direction": ("眼睛朝", _DIRECTIONS),
                    "lids": ("眼睑", _LIDS), "mouth": ("嘴唇", _MOUTH)}
        for key, actual in sorted(gaze.items()):
            path = prefix + ".gaze." + key
            if (key in ("target", "eye_direction") and gaze.get("lids") == "closed"
                    or key == "target" and not _contact_target_visible(source, actual, excluded)):
                uncovered.append({"path": path, "reason": "目标或眼部方向不可可靠观察；保留原文但不能视为成图已验证"})
                continue
            declared = ("视线落在" + _label(actual, objects, names) if key == "target"
                        else mappings[key][0] + mappings[key][1][actual])
            authored_sources = []
            if key == "target":
                paths = [f"subjects.{actor}.gaze"] + (["character.gaze"] if actor == "main" else [])
                for field in paths:
                    entry = projected["fields"].get(field, {})
                    raw = entry.get("value")
                    target = raw.get("target") if isinstance(raw, dict) and set(raw) == {"target"} else raw if raw == "camera:lens" else None
                    if (entry.get("status") in {"specified", "inherited", "variable"} and isinstance(target, str)
                            and _canonical_existing_target(target, set(names), source) == actual):
                        authored_sources.append("fields." + field)
            add(identity("blocking.gaze", actor, key), "blocking_gaze",
                f"{name}：{declared}；核对可见眼、头或唇部线索，无法辨别填待确认",
                {"subject": actor, key: actual, "declared": declared,
                 **({"authored_sources": authored_sources} if authored_sources else {})}, path, evidence_required=True)
        phase = value.get("phase")
        if phase in _PHASES:
            add(identity("blocking.phase", actor), "blocking_phase", f"{name}：{_PHASES[phase]}；核对可见姿势",
                {"subject": actor, "phase": phase, "declared": _PHASES[phase]}, prefix + ".phase", evidence_required=True)
        if value.get("airborne") is True and phase != "airborne":
            add(identity("blocking.airborne", actor), "blocking_phase", f"{name}身体腾空，核对与地面可见间隙",
                {"subject": actor, "airborne": True, "declared": "身体腾空"}, prefix + ".airborne", evidence_required=True)

    for hold in blocking.get("shared_holds", []):
        if not _contact_target_visible(source, hold["object"], excluded) or not all(
                _contact_part_visible(source, grip["actor"], grip["hand"] + "_hand")
                and _contact_target_visible(source, grip["part"], excluded) for grip in hold["grips"]):
            continue
        links = [f"{names.get(grip['actor'], grip['actor'])}的{'左' if grip['hand'] == 'left' else '右'}手握住"
                 + _label(grip["part"], objects, names) for grip in hold["grips"]]
        declared = "共同持稳" + _label(hold["object"], objects, names) + "；" + "；".join(links)
        add(identity("blocking.shared_hold", hold["object"]), "blocking_shared_hold",
            declared + "；核对同一物件和各自握位", {**hold, "declared": declared},
            "production.blocking.shared_holds", evidence_required=True)

    # Match the compiler's owner-neutral stage identity and prefer field ownership.
    grouped = {}
    for path, raw, actor, _ in sorted(_stage_claims(projected), key=lambda row: (not row[0].startswith("fields."), row[0])):
        if not _stage_visible(source, actor, raw):
            continue
        key = (actor, raw["action"], raw["phase"], raw["target"], raw.get("destination"))
        group = grouped.setdefault(key, (path, dict(raw), []))
        group[2].append(path)
        if raw.get("part"):
            group[1]["part"] = raw["part"]
    for (actor, action, phase, target, destination), (path, raw, sources) in sorted(grouped.items(), key=lambda item: str(item[0])):
        label = stage_text(projected, raw)
        if label:
            add(identity("blocking.action_stage", actor, action, phase, target, destination or ""),
                "blocking_action_stage", f"{names.get(actor, actor)}：{label}；核对可见动作与相关物件",
                {**raw, "subject": actor, "declared": label, "authored_sources": sources},
                path, evidence_required=True)
        else:
            uncovered.append({"path": path, "reason": "可见动作没有可执行的验收描述"})


def _accepted_light_witness(source, text):
    """Only exact visible source descriptions, never a physical-light inference."""
    if text not in {"斜射阳光", "斜射阳光穿过立柱"}:
        return None
    has_pillar = text == "斜射阳光穿过立柱"
    relevant = {"阳光", "斜射阳光"} | ({"立柱", "柱子"} if has_pillar else set())
    fields = source["fields"]

    def value(path):
        entry = fields.get(path, {})
        return entry.get("value") if entry.get("status") in {"specified", "inherited", "variable"} else None

    framing = value("framing")
    framing_map = framing if isinstance(framing, dict) else {}
    excluded = _lists(framing_map, "excluded")
    if any(isinstance(token, str) and token in relevant for token in excluded):
        return None

    # A named carrier can be excluded by its exact typed entity ID even if
    # the residual uses a human label. Never guess IDs from the noun itself.
    objects = source.get("production", {}).get("blocking", {}).get("objects", {})
    hidden_objects = _excluded_objects(source)
    if any(obj.get("label") in relevant for key, obj in objects.items() if key in hidden_objects):
        return None
    layout = value("layout")
    hidden_anchors = excluded_anchor_ids(source)
    if isinstance(layout, dict) and any(
            row.get("label") in relevant and row["id"] in hidden_anchors
            for row in layout.get("anchors", [])):
        return None

    # Exact negative clauses and explicit negative field labels are not
    # evidence of a positive light/carrier depiction.
    prohibited = {prefix + label for prefix in ("不出现", "不要", "不要出现", "不显示", "不拍",
                  "禁止出现", "避免出现", "不允许出现", "不得出现", "无", "没有") for label in relevant}
    prohibited |= {label + suffix for label in relevant for suffix in ("不入画", "出画", "在画外")}
    for raw, is_negative_field in ((source.get("goal"), False), (value("negative"), True),
                                   (value("light"), False), (framing_map.get("description", framing), False)):
        if isinstance(raw, str):
            forbidden = prohibited | (relevant if is_negative_field else set())
            if any(clause in forbidden for clause, _ in _goal_clauses(raw)):
                return None

    cue = ("核对斜向受光和亮暗交界的可见方向"
           + ("，立柱可辨且其受光面、遮挡或阴影与斜向光影关联清楚" if has_pillar else "")
           + "；无法辨别填待确认；不证明物理光源的位置或光线传播路径")
    return cue


def accepted_goal_checks(source, compiled, visual_anchors, add, identity, uncovered):
    goal = source.get("goal")
    review = intent_review(source) or {}
    if review.get("state") != "accepted" or review.get("goal") != goal or not isinstance(goal, str):
        return
    owners = _owners(source)
    unresolved = _parse_text(goal, owners)["unresolved"]
    omitted = Counter(row["value"] for row in compiled.get("goal_projection", {}).get("omitted", []))
    retained, removed = [], []
    for clause, _ in _goal_clauses(goal):
        if omitted[clause]:
            omitted[clause] -= 1
            removed.append(clause)
        else:
            retained.append(clause)
    for fragment in unresolved:
        text = fragment["text"]
        # Only compiler proof can remove a goal commitment from review.
        # Parser segmentation may differ from prompt segmentation.
        if any(text in clause for clause in removed) and not any(text in clause for clause in retained):
            continue
        # Deliberately bounded: an accepted free-text clause does not create
        # invented anatomy, object identity or an observable mental state.
        if (fragment.get("clause", text) == text and text in retained
                and compiled.get("prompt") and text in compiled["prompt"]
                and (cue := _accepted_light_witness(source, text))):
            add(identity("goal.visible", "light", text), "accepted_goal_visual",
                cue, {"declared": text, "visible_cue": cue}, "goal", evidence_required=True)
            continue
        facial_cues = {"嘴角凝住": "mouth", "嘴角微抿": "mouth", "嘴角下垂": "mouth",
                       "眼睑半垂": "eyes", "眉头微蹙": "brows"}
        part = facial_cues.get(text)
        if (part and fragment.get("clause", text) == text and len(owners) == 1
                and compiled.get("prompt") and text in compiled["prompt"]):
            actor = "main" if owners[0] == "character." else owners[0]
            from .composition_policy import classify_scene
            policy = classify_scene(source)
            from .figure_scale import full_figure
            far = any(anchor.get("subject") == actor and full_figure(anchor) and anchor["box"][3] < .25
                      for anchor in visual_anchors.values())
            facts = policy["facts"]
            if (subject_part_visible(source, actor, part) and not far and not facts["back"] and not facts["mask"]
                    and policy.get("role") != "environment_establishing"):
                add(identity("goal.visible", actor, text), "accepted_goal_visual",
                    f"核对「{text}」的可见形态与原文一致；不能从确认原文推断成图",
                    {"subject": actor, "declared": text}, "goal", evidence_required=True)
                continue
        uncovered.append({"path": "goal", "text": text,
                          "reason": "已确认原文仍需可见、具体验收依据；当前未建立可靠可观察项"})


def reference_checks(source, projected, visual_anchors, add, identity, uncovered):
    from .core.scene_contract import _field_label
    from .visual_locks import reference_binding_rows
    from .reference_edit import _targets
    production = source.get("production", {})
    rows = production.get("reference_edits", [])
    targets, _ = _targets(source, production)
    projected_rows = projected.get("production", {}).get("reference_edits", [])
    excluded_anchors = excluded_anchor_ids(source)
    for index, row in enumerate(rows):
        if row not in projected_rows:
            continue
        target = row["target"]
        kind, ident = target.split(":", 1)
        policy = row["policy"]
        visible = True
        if kind == "field":
            if not field_frame_visible(source, ident):
                continue
            # File/optical settings cannot all be verified from pixels.
            visible = (ident.startswith(("subjects.", "character.")) or ident in {
                "scene", "composition", "framing", "interaction", "product", "light",
                "grading", "mood", "secondary_read", "style", "background", "foreground"})
        elif kind == "object":
            if policy != "remove" and ident in _excluded_objects(source):
                continue
        elif kind == "anchor":
            if policy != "remove" and ident in excluded_anchors:
                continue
            visible = policy == "remove" or ident in visual_anchors
        elif kind == "region":
            related = [(actor, binding) for rid, actor, _, binding in reference_binding_rows(source)
                       if rid == row["ref_id"] and ident in binding.get("regions", {})]
            if related and not any(subject_part_visible(source, actor, ident) for actor, _ in related):
                continue
            visible = bool(related) and ident in {"face", "eyes", "brows", "nose", "mouth", "hair", "body",
                                                   "skin", "clothing", "hands", "accessories", "background",
                                                   "scene", "composition", "style", "lighting"}
        path = f"production.reference_edits[{index}]"
        if not visible or row["evidence"] != "observed":
            uncovered.append({"path": path, "reason": "参考目标缺少明确的可见作者依据或不属于图像可观察项"})
            continue
        label = _field_label(ident) if kind == "field" else targets.get(kind, {}).get(ident, {}).get("label", ident)
        declared = {"preserve": f"保留{label}", "change": f"只在授权范围内调整{label}；并非必须改变",
                    "remove": f"移除{label}"}[policy]
        add(identity("reference.edit", row["ref_id"], target), "reference_edit",
            f"{declared}；人工比对声明参考及当前画面",
            {"reference_id": row["ref_id"], "target": target, "policy": policy, "declared": declared},
            path, evidence_required=True)


def bound_surface_checks(source, projected, visual_anchors, add, identity, uncovered):
    """Review typed surfaces bound to a declared, explicitly visible prop.

    Match the bound-content asset contract by exact IDs, not by material names,
    region prose or an untyped layout label. A still supplies appearance
    evidence only, never chemical composition or physical surface measurements.
    """
    from .global_layout_controls import _bindings, _structure

    fields, _, anchors, blocking, _, controls = _structure(source)
    framing = fields.get("framing", {})
    framing = framing.get("value") if framing.get("status") in {"specified", "inherited", "variable"} else {}
    framing = framing if isinstance(framing, dict) else {}
    visible = set(_lists(framing, "visible"))
    excluded = _excluded_objects(source)
    excluded |= {row["target"].removeprefix("object:") for row in source.get("production", {}).get("reference_edits", [])
                 if row["policy"] == "remove" and row["target"].startswith("object:")}
    binding = _bindings(anchors, controls)
    # Match explicit kept-anchor proof, honoring the same projected exclusions.
    visible.update(target for key, target in binding.items()
                   if key in visual_anchors and anchors[key].get("keep", True) is True)
    visible_props = {key: row for key, row in blocking.get("objects", {}).items()
                     if row["kind"] == "prop" and key not in excluded and "object:" + key in visible}

    def surfaces(axis):
        entry = projected["fields"].get(axis, {})
        value = entry.get("value")
        if entry.get("status") in {"specified", "inherited", "variable"} and isinstance(value, dict):
            return value.get("controls", {}).get("surfaces", [])
        return []

    bound = {}
    for index, row in enumerate(surfaces("material")):
        path = f"fields.material.value.controls.surfaces.{index}"
        obj = row["id"]
        if obj not in visible_props:
            uncovered.append({"path": path, "reason": "未明确绑定当前可见道具表面，不能从表面名称推断入画。"})
            continue
        bound[obj] = row
        add(identity("material.surface", obj), "bound_material",
            f"{row['region']}的材质与表层处理呈现明确可见依据；不鉴定真实成分或测定物理参数",
            {"object": obj, "declared": row}, path, evidence_required=True)
    for index, row in enumerate(surfaces("texture")):
        path = f"fields.texture.value.controls.surfaces.{index}"
        obj = row.get("surface_id")
        if obj not in bound:
            uncovered.append({"path": path, "reason": "纹理未明确引用当前可见的已绑定道具表面，不能从描述推断。"})
            continue
        add(identity("texture.surface", obj, str(index)), "bound_texture",
            f"{bound[obj]['region']}的纹理形态和声明细节可辨；无法辨别时填待确认",
            {"object": obj, "region": bound[obj]["region"], "declared": row}, path, evidence_required=True)
