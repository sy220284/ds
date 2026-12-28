"""Plan and validate manual checks of a single still. Never read media."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re
from typing import Any
from urllib.parse import quote

__all__ = ["FrameReviewError", "frame_review_plan", "frame_review_schema", "review_frame", "review_frame_pair"]

_VERSION = 1
_SCOPE = "manual_visual_observations"
_STATES = ("pass", "fail", "unknown", "not_applicable")
_ACTIVE = {"specified", "inherited", "variable"}
_GLOBAL_VISIBILITY = {"framing", "composition", "interaction", "scene", "product"}
_LOCAL_VISIBILITY = re.compile(r"(?:subjects\.([a-z0-9][a-z0-9_-]{0,47})|character)\.(?:clothing|pose|action|interaction)")
_RELATION_LABELS = {
    "in_front_of": "在前", "occludes": "遮挡", "left_of": "在左",
    "no_overlap": "不重叠", "touch": "边缘相接",
}
_EDGE_LABELS = {"left": "左", "right": "右", "top": "上", "bottom": "下"}
_EXPECTATION_NOTE_LIMIT = 2048
# The distinction is evidence-based, not a distinction between geometric
# numbers and every qualitative check. A visible light direction, selected
# composition carrier, or declared event/reaction is an authored/admitted
# requirement even when the observation is qualitative. Only holistic
# aesthetic attainment is evaluated on the artistic axis.
_ARTISTIC_KINDS = frozenset({"aesthetic_attainment"})


def _acceptance_axis(row: dict) -> str:
    if not row["required"]:
        return "optional"
    return "artistic" if row["kind"] in _ARTISTIC_KINDS else "hard_goal"


def _observation_template(plan: dict) -> dict:
    template = {"plan_id": plan["plan_id"],
                "items": [{"id": row["id"], "state": "unknown"} for row in plan["requirements"]]}
    if plan.get("media_read"):
        template["artifact_sha256"] = plan["artifact"]["sha256"]
    return template



class FrameReviewError(ValueError):
    def __init__(self, code: str, message: str, path: str, *, details: dict | None = None):
        self.code = code
        self.path = path
        self.details = details or {}
        super().__init__(message)


def frame_review_schema() -> dict[str, Any]:
    return {
        "version": _VERSION,
        "scope": _SCOPE,
        "media_read": False,
        "states": list(_STATES),
        "observation": {"required": ["plan_id", "items"], "optional": ["frame_id"],
                        "item_required": ["id", "state"], "item_optional": ["note", "measured (explicit quantitative criteria only)", "resolution (declared rounding step)", "group_box (held group criteria only)", "failure_scope (failed anchors only)"]},
        "artifact_binding": {"optional": True, "handoff_required": True,
                             "aspect_policy": ["exact", "nearest-pixel"],
                             "observation_required": ["artifact_sha256"],
                             "scope": "local_container_metadata_and_manual_observation_not_pixel_analysis"},
        "measurements": {"optional": True, "example": {"anchors": {"tpl-stair-person": {"height_fraction": 0.02}}},
                         "metrics": ["height_fraction", "width_fraction", "center_x", "center_y", "area_fraction"],
                         "unit": "fraction of frame; tolerance is absolute difference"},
        "status": ["passed", "failed", "incomplete", "not_configured", "not_reviewable"],
        "rules": [
            "每项由观察者填写；缺项和 unknown 不算通过。直接复制 observation_template 后按实际图像填写，不从 SceneSpec 推断 pass。",
            "hard_goal、artistic、optional 分开报告。明确光线、构图手法及事件证据即使是定性观察也属于硬目标；整体审美达成不能抵消硬目标失败。前后轮使用同一计划。",
            "mood、grading 和 secondary_read 只在作者明确声明时生成审美达成检查，pass 须附可见依据 note，不把主观词自动当成成图事实。",
            "事件/主次/元素职责使用观察者的可见依据验收；evidence_required 项仅填 pass 而无 note 按 unknown；无事件的静态画面不强制剧情。",
            "只有可选项允许 not_applicable，并须说明原因。",
            "显式可见的已锁定身份、参考编辑、身体接触、支撑和动作阶段须提供人工依据；明确绑定可见道具的材质与纹理单独核查可见表面，不鉴定真实成分。未覆盖的作者字段及已确认原文另列。",
            "状态只反映配置的检查项及提交的观察，不代替完整交付、文件规格验收或自动识图。",
        ],
    }


def _obj(item: Any) -> dict:
    return item if type(item) is dict else {}


def _arr(item: Any) -> list:
    return item if type(item) is list else []


def _text(item: Any, maximum: int) -> bool:
    if type(item) is not str or not item.strip() or len(item) > maximum:
        return False
    try:
        item.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _active_value(fields: dict, path: str) -> dict:
    entry = _obj(fields.get(path))
    return _obj(entry.get("value")) if entry.get("status") in _ACTIVE else {}


def _id(namespace: str, *parts: str) -> str:
    return ":".join((namespace, *(quote(part, safe="-_.") for part in parts)))


def _compact_json(node: Any) -> bytes:
    return json.dumps(node, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _handoff_admission(source: dict, compiled: dict, handoff: Any,
                      backend_profile: Any = None) -> tuple[dict, list[dict]]:
    """Replay a supplied receipt's source-derived admission, without calling a backend.

    A saved policy can constrain production but can never relax the current
    production floor (delivery + coordination). Replaying a backend preflight
    requires the original caller-supplied profile; only its canonical digest
    is stored in the receipt. Offline replay never proves renderer execution.
    """
    from .compiler import compile_scene
    from .frame_coordination import require_coordination
    from .render.handoff_receipt import HANDOFF_VERSION, _source_sha256, handoff_receipt
    from .render.render_service import prepare_render_prompt

    def reject(code, message, path="handoff"):
        raise FrameReviewError("FRAME_REVIEW_HANDOFF_" + code, message, path)

    policy = _obj(_obj(handoff).get("policy"))
    if (type(handoff) is not dict or type(handoff.get("handoff_version")) is not int
            or handoff["handoff_version"] not in (1, 2, HANDOFF_VERSION) or type(handoff.get("ok")) is not bool
            or handoff.get("backend_called") is not False or handoff.get("actual_image") != "not_inspected"
            or handoff.get("source_hash_basis") != "canonical_input_json_utf8"
            or set(policy) != {"delivery", "require_coordination", "layout_control"}
            or type(policy["delivery"]) is not bool or type(policy["require_coordination"]) is not bool
            or type(policy["layout_control"]) is not dict
            or any(type(key) is not str or type(value) is not str
                   for key, value in policy["layout_control"].items())):
        reject("INVALID", "需要有效的 compile --handoff JSON 及其绑定策略。")
    if handoff["handoff_version"] == 2:
        reject("STALE_VERSION", "旧统一提示词回执无法按当前投影复核；请从原场景重新 compile --handoff。", "handoff.handoff_version")
    if handoff["handoff_version"] == HANDOFF_VERSION and handoff["ok"]:
        from .render.unified_prompt import PROMPT_PROJECTION_VERSION
        projection_version = _obj(handoff.get("prompt_projection")).get("version")
        if type(projection_version) is int and 1 <= projection_version < PROMPT_PROJECTION_VERSION:
            reject("STALE_VERSION", "旧统一提示词投影无法按当前版本复核；请从原场景重新 compile --handoff。", "handoff.prompt_projection.version")
    if handoff.get("source_scene_sha256") != _source_sha256(source):
        reject("SOURCE_MISMATCH", "交付回执不对应当前场景；请重新编译。", "handoff.source_scene_sha256")

    try:
        receipt_digest = _source_sha256(handoff)
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as error:
        raise FrameReviewError("FRAME_REVIEW_HANDOFF_INVALID", "交付回执必须是有效 JSON。", "handoff") from error
    info = {"policy": deepcopy(policy), "receipt_sha256": receipt_digest,
            "prompt_replayed": False, "structured_replayed": False, "preflight_replayed": False,
            "preflight_present": "render_preflight" in handoff,
            "recorded_scope": handoff.get("prompt_scope")}
    issues = []
    def issue(code, message):
        issues.append({"severity": "error", "code": "FRAME_REVIEW_HANDOFF_" + code,
                       "path": "handoff", "message": message})

    if not handoff["ok"]:
        if handoff.get("status") != "blocked" or handoff.get("prompt_scope") != "blocked" or handoff.get("prompt"):
            reject("INVALID", "未准入回执不得携带已准入提示词。")
        issue("NOT_ADMITTED", "保存的交付回执已被阻断，须重新编译；人工检查不能解除该阻断。")
        return info, issues

    bound_profile = handoff.get("backend_profile_sha256")
    if "backend_profile_sha256" in handoff and (
            not isinstance(bound_profile, str) or not re.fullmatch(r"[0-9a-f]{64}", bound_profile)
            or not info["preflight_present"]):
        reject("INVALID", "保存的生成端档案摘要无效或缺少对应预检，须重新编译。", "handoff.backend_profile_sha256")
    if backend_profile is not None:
        if not bound_profile:
            reject("BACKEND_UNBOUND", "此回执没有绑定生成端档案摘要；使用原场景与原档案重新 compile --out 后再复核。",
                   "handoff.backend_profile_sha256")
        try:
            digest = _source_sha256(backend_profile)
        except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as error:
            raise FrameReviewError("FRAME_REVIEW_HANDOFF_BACKEND_INVALID", "生成端档案必须是有效 JSON。", "backend") from error
        if digest != bound_profile:
            reject("BACKEND_MISMATCH", "生成端档案不是原始预检使用的档案；请提供原档案或重新编译。", "backend")

    # Recompute exactly the recorded text policy, then separately enforce the
    # strict production floor in frame_review_plan. Never trust the saved ok.
    saved = compiled if policy["delivery"] else compile_scene(source, strict=True)
    if policy["require_coordination"]:
        saved = require_coordination(saved)
    style = handoff.get("prompt_style")
    historical = handoff["handoff_version"] == 1
    valid_styles = {"full", "layered", "compact", "legacy"} if historical else {"unified"}
    if (not saved["ok"] or handoff.get("status") != "admitted" or "error" in handoff
            or type(style) is not str
            or style not in valid_styles):
        reject("REPLAY_MISMATCH", "保存的回执准入状态或样式与当前场景不符；请重新编译。")
    style = "full" if style == "layered" else style
    from .core.domain_errors import OperationError
    try:
        rendered = prepare_render_prompt(saved, style, backend_profile, layout_policy=policy["layout_control"],
                                         historical=historical)
    except OperationError as error:
        raise FrameReviewError("FRAME_REVIEW_HANDOFF_PREFLIGHT_BLOCKED",
                               "重放原生成端档案的预检失败；请修正档案或规格后重新编译。",
                               "backend", details=error.data) from error
    expected = handoff_receipt(rendered, source, prompt_style=style,
                               delivery=policy["delivery"],
                               require_coordination=policy["require_coordination"],
                               layout_policy=policy["layout_control"], historical=historical,
                               backend_profile=backend_profile)
    # Compare against the constructor's exact JSON projection, including
    # absent versus explicit null and bool versus numeric values. If the
    # original profile is unavailable, only its digest and preflight cannot be
    # reconstructed; their presence blocks production admission below.
    unverifiable = {"render_preflight", "backend_profile_sha256"} if backend_profile is None else set()
    for key in sorted((expected.keys() | handoff.keys()) - unverifiable):
        if (key not in expected or key not in handoff
                or _compact_json(expected[key]) != _compact_json(handoff[key])):
            reject("REPLAY_MISMATCH", "保存的回执字段与当前场景和策略重编译结果不符；请重新编译。",
                   "handoff." + key)
    info["prompt_replayed"] = True
    info["structured_replayed"] = True
    scope = expected["prompt_scope"]
    if scope != "delivery_admitted":
        issue("NOT_ADMITTED", "保存的回执仅用于预览；须重新使用 --delivery 导出正式回执。")
    if backend_profile is not None:
        info["preflight_replayed"] = True
    elif info["preflight_present"] or policy["layout_control"]:
        issue("PREFLIGHT_UNVERIFIED", "当前只复核提示词和规格；请保留原回执，提供 compile 使用的原始 --backend 档案重放预检。")
    return info, issues


def frame_review_plan(scene: Any, *, measurements: Any = None, handoff: Any = None,
                      artifact_image: Any = None, artifact_aspect: Any = None,
                      backend_profile: Any = None) -> dict[str, Any]:
    """Return stable criterion identifiers and a fingerprint of this scene plan."""
    from .validation.scene_validation import validate_scene
    from .global_layout_controls import global_layout_report, layout_for_global_prompt

    validated = validate_scene(scene, strict=False)
    if not validated["ok"]:
        raise FrameReviewError(
            "FRAME_REVIEW_INVALID_SCENE", "先修正场景规格，再做成图验收。", "scene",
            details={"issues": [row for row in validated["issues"] if row["severity"] == "error"]},
        )
    # Fingerprint the authoring source; review only the facts present in the same
    # frame projection used for prompt and structured conditioning.
    source_scene = scene
    from .frame_artifact import artifact_contract, inspect_frame_artifact
    file_contract = artifact_contract(handoff, artifact_image, artifact_aspect)
    from .frame_visibility import project_frame
    scene, _ = project_frame(scene)
    fields = scene["fields"]
    requirements = {}

    def add(identity, kind, label, expected, path, *, required=True, evidence_required=False):
        requirements.setdefault(identity, {
            "id": identity, "kind": kind, "label": label, "expected": deepcopy(expected),
            "source": path, "required": required,
            **({"evidence_required": True} if evidence_required else {}),
        })

    layout = _active_value(fields, "layout")
    anchors = {item["id"]: item for item in _arr(layout.get("anchors"))}
    visual_anchors = {item["id"]: item for item in _arr(layout_for_global_prompt(scene).get("anchors"))}
    layout_report = global_layout_report(scene)
    lp = "fields.layout.value"
    framing = _active_value(fields, "framing")
    for key, kind, desc in (("visible", "visible", "可见"), ("excluded", "excluded", "不入画")):
        for token in _arr(framing.get(key)):
            pretty = anchors.get(token.removeprefix("anchor:"), {}).get("label", token)
            add(_id("framing." + key, token), kind, f"{pretty}{desc}", {"target": token},
                "fields.framing.value." + key)

    original_framing = _active_value(source_scene["fields"], "framing")
    for actor, spec in _obj(original_framing.get("subject_visibility")).items():
        if spec["mode"] != "full":
            add(_id("framing.subject_scope", actor), "subject_visibility",
                f"{actor}逐镜可见范围", {"subject": actor, **spec},
                "fields.framing.value.subject_visibility")

    attention = _arr(layout.get("attention"))
    visible = set(_arr(framing.get("visible")))
    for identity, anchor in visual_anchors.items():
        required = anchor.get("keep", True) is True or identity in attention or identity in visible
        expected = {"anchor": identity, "box": anchor["box"], "keep": required}
        expected.update({key: anchor[key] for key in ("subject", "layer") if key in anchor})
        label = f"{anchor['label']}位置与{'完整入画' if required else '可选构图'}"
        add(_id("layout.anchor", identity), "anchor", label, expected, lp + ".anchors", required=required)
    for region in _arr(layout.get("reserved")):
        add(_id("layout.reserved", region["id"]), "reserved", f"{region['label']}保持预留",
            {"region": region["id"], "box": region["box"]}, lp + ".reserved")
    for side, fraction in _obj(layout.get("safe")).items():
        if fraction > 0:
            add(_id("layout.safe", side), "safe_margin", f"{_EDGE_LABELS[side]}侧安全边距",
                {"side": side, "minimum_fraction": fraction}, lp + ".safe")
    for rel in _arr(layout.get("relations")):
        kind = rel["kind"]
        a, b = rel["a"], rel["b"]
        if kind in {"touch", "no_overlap"}:
            a, b = sorted((a, b))
        label = f"{anchors[a]['label']} / {anchors[b]['label']}：{_RELATION_LABELS[kind]}"
        add(_id("layout.relation", kind, a, b), "spatial_relation", label,
            {**rel, "a": a, "b": b}, lp + ".relations")
    if attention:
        add("layout.attention", "attention_order", "主要视觉焦点顺序",
            {"anchors": attention, "labels": [anchors[k]["label"] for k in attention]}, lp + ".attention")

    from .composition_plan import composition_checks
    for index, layer, checks in composition_checks(scene):
        for n, check in enumerate(checks):
            add(_id("composition.check", layer["id"], str(n)), "composition_check", check,
                {k: layer[k] for k in ("method", "scope", "params", "bindings")},
                f"fields.composition.value.plan.layers.{index}", required=True, evidence_required=True)

    for route in _arr(layout_report.get("gaze")):
        actor, origin = route["actor"], route["origin"]
        expected = {key: value for key, value in route.items() if key != "geometry"}
        add(_id("layout.gaze", actor), "gaze", f"{anchors[origin]['label']}的视线指向约定目标",
            expected, lp + ".controls.gaze")
    for clearance in _arr(_obj(layout_report.get("controls")).get("outline_clearance")):
        a, b = sorted((clearance["a"], clearance["b"]))
        add(_id("layout.clearance", a, b), "outline_clearance",
            f"{anchors[a]['label']}与{anchors[b]['label']}的轮廓留距",
            {**clearance, "a": a, "b": b}, lp + ".controls.outline_clearance")

    layout_controls = _obj(layout_report.get("controls"))
    for name, label in (("geometry", "构图骨架"), ("grouping", "视觉分组")):
        for row in _arr(layout_controls.get(name)):
            add(_id("layout." + name, row["id"]), name, f"{label}：{row['id']}",
                row, f"{lp}.controls.{name}")

    scene_controls = _obj(_active_value(fields, "scene").get("controls"))
    for index, light_route in enumerate(_arr(scene_controls.get("light_interactions"))):
        add(_id("scene.light_interaction", str(index)), "light_interaction",
            f"{light_route['receiver']}的可见光效", light_route,
            f"fields.scene.value.controls.light_interactions.{index}")
    # This carrier-bound light selection does not require a portrait or an
    # authored atmospheric medium. Export its distinct evidence checks for
    # every profile; the checked scene has already validated the exact IDs.
    from .adaptive_bindings import FILTERED_PATCHES, registered_binding_matches, project_bound_method
    from .methods import render_method
    light = fields.get("light", {})
    if light.get("status") in _ACTIVE:
        for _, _, method_id, params in registered_binding_matches("light",light.get("value"),light.get("source")):
            if method_id != FILTERED_PATCHES:
                continue
            rendered = project_bound_method(scene,render_method(method_id,params))
            for index, check in enumerate(rendered["checks"]):
                add(_id("light.filtered_patches",str(index)),"shot_light_evidence",check,
                    {"method":method_id,"parameters":params,"declared":rendered["instruction"]},
                    "fields.light",evidence_required=True)
    for index, story in enumerate(_arr(scene_controls.get("story_relations"))):
        label = anchors[story["cue_anchor"]]["label"]
        add(_id("scene.story_relation", str(index)), "story_relation",
            f"{label}及人物的当下反应", story,
            f"fields.scene.value.controls.story_relations.{index}")

    if scene_controls.get("event_beat") or scene_controls.get("story_relations") or scene_controls.get("causal_actions"):
        add("harmony.event", "event_coherence", "当前瞬间的事件、触发线索和反应相互解释；不是不相关的摆拍元素",
            {"event": scene_controls.get("event_beat"), "relations": scene_controls.get("story_relations", []),
             **({"causal_actions":scene_controls["causal_actions"]} if scene_controls.get("causal_actions") else {})},
            "fields.scene.value.controls", evidence_required=True)
    duties = scene_controls.get("element_duties")
    composition = _active_value(fields, "composition")
    if (duties or _obj(composition.get("plan")).get("intent") or scene_controls.get("event_beat")
            or scene_controls.get("story_relations") or scene_controls.get("causal_actions") or len(attention) > 1
            or validated["coordination_status"] == "needs_review"):
        add("harmony.visual_unity","aesthetic_attainment","整体主次、动作、空间、光色与元素职责协调；次要细节不抢第一阅读点",
            {"duties": duties or [], "attention": attention,
             "aesthetics": fields.get("aesthetics", {}).get("value"),
             "check": "持物、姿态、视线和场景细节不是互相无关的拼凑；静态画面可由形式关系成立。"},
            "fields.composition.value", evidence_required=bool(duties or scene_controls.get("event_beat")
                or scene_controls.get("story_relations") or scene_controls.get("causal_actions") or validated["coordination_status"] == "needs_review"))
    # Aesthetic attainment is observed separately from structural compliance.
    # These rows exist only when the author opted into the corresponding field.
    for path, label in (("mood", "情绪基调"), ("grading", "影调与调色"), ("secondary_read", "第二阅读点")):
        entry = _obj(fields.get(path))
        if entry.get("status") not in _ACTIVE or entry.get("value") in (None, "", {}, []):
            continue
        expected = {"declared": deepcopy(entry["value"])}
        if path == "mood":
            question = "画面读感与已声明情绪一致；能指出动作、空间、光色或物证中的具体依据"
        elif path == "grading":
            question = "整体影调、黑白场和色彩处理与声明一致；主体与材质没有被全局处理抹掉"
        else:
            question = "第一落点之后才读到第二处线索；第二处没有以同亮度、同饱和或同锐度抢焦点"
        add(_id("aesthetic", path), "aesthetic_attainment", question, expected, f"fields.{path}",
            evidence_required=True)

    for path in sorted(fields):
        match = _LOCAL_VISIBILITY.fullmatch(path)
        if path not in _GLOBAL_VISIBILITY and match is None:
            continue
        for token in _arr(_active_value(fields, path).get("must_show")):
            if not _text(token, 256):
                continue  # Only explicitly named targets, never parse descriptions.
            subject = (match[1] or "main") if match else None
            expected = {"target": token, **({"subject": subject} if subject is not None else {})}
            pretty = anchors.get(token, {}).get("label", token)
            add(_id("must_show", path, token), "must_show", f"{pretty}必须可见",
                expected, f"fields.{path}.value.must_show")

    production = _obj(scene.get("production"))
    text = _obj(_obj(production.get("delivery")).get("text"))
    if text.get("mode") in {"none", "exact"}:
        label = "画面无文字" if text["mode"] == "none" else "画面文字内容、字序和换行符合原文"
        add("delivery.text", "visible_text", label, text, "production.delivery.text")

    from .frame_evidence import (blocking_checks, accepted_goal_checks, reference_checks,
                                 lower_lip_touch_checks, bound_surface_checks)
    from .compiler import compile_scene
    strict = compile_scene(source_scene, delivery=True)
    from .frame_coordination import require_coordination
    admission = require_coordination(strict)
    if backend_profile is not None and handoff is None:
        raise FrameReviewError("FRAME_REVIEW_HANDOFF_BACKEND_REQUIRED", "生成端档案需配合原交付回执。", "handoff")
    handoff_info, handoff_issues = (_handoff_admission(source_scene, strict, handoff, backend_profile)
                                   if handoff is not None else (None, []))
    uncovered_evidence = []
    blocking_checks(source_scene, scene, add, _id, uncovered_evidence)
    covered_contact_sources = lower_lip_touch_checks(source_scene, scene, add, _id, uncovered_evidence)
    accepted_goal_checks(source_scene, strict, visual_anchors, add, _id, uncovered_evidence)
    reference_checks(source_scene, scene, visual_anchors, add, _id, uncovered_evidence)
    bound_surface_checks(source_scene, scene, visual_anchors, add, _id, uncovered_evidence)

    from .look_review import look_checks
    look_checks(scene, add, _id, uncovered_evidence)


    # Fixed identity facts are not satisfied just because an unrelated text or
    # layout checkbox passed. Keep the criterion scoped to the projected frame.
    from .appearance_controls import APPEARANCE_AXES
    from .wardrobe_controls import WARDROBE_AXES
    from .visual_locks import direct_lock_owner, field_lock_owner, protected_reference_bindings
    from .frame_visibility import reference_part_visible

    for path, entry in fields.items():
        if not (path.startswith('subjects.') or path.startswith('character.')):
            continue
        axis = path.rsplit('.', 1)[-1]
        if (entry.get('status') not in _ACTIVE
                or axis not in {'appearance', 'hair', 'clothing', *APPEARANCE_AXES, *WARDROBE_AXES}):
            continue
        # Frame projection can hide a broad locked descriptor (e.g. appearance)
        # while leaving one finer, inherited locked detail (e.g. the eyes).
        # Resolve the leaf's owner against the complete source, but only add
        # currently projected leaves; a narrow lock is not a mandate to review
        # every unrelated detail in broad prose.
        owner = (direct_lock_owner(source_scene, path) if axis in {'appearance', 'hair', 'clothing'}
                 else field_lock_owner(source_scene, path))
        if not owner:
            continue
        wardrobe = axis in {'clothing', *WARDROBE_AXES}
        from .core.scene_contract import _field_label
        add(_id('locked.field', path), 'locked_wardrobe' if wardrobe else 'locked_identity',
            f'{_field_label(path)}的可见固定细节与本轮规格相符', {'declared': entry.get('value')},
            f'fields.{path}', evidence_required=True)

    cast = _obj(production.get('cast'))
    for subject, record in cast.items():
        fixed = set(_arr(record.get('fixed')))
        approved = record.get('approved_changes')
        for axis in ('face', 'body', 'hair', 'marks'):
            if axis not in record or not (axis in fixed or type(approved) is list and axis not in approved):
                continue
            add(_id('locked.cast', subject, axis), 'locked_identity',
                f'{subject} 的固定身份细节（{axis}）可见部分与本轮规格相符',
                {'subject':subject, 'feature':axis, 'declared':record[axis]},
                f'production.cast.{subject}.{axis}', evidence_required=True)

    for subject, refs in protected_reference_bindings(source_scene, source_scene).items():
        for ref_id, binding in refs.items():
            for part in binding['parts']:
                if reference_part_visible(source_scene, subject, part):
                    add(_id('locked.reference', subject, ref_id, part), 'reference_fidelity',
                        f'{subject} 的 {part} 可见部分与明确绑定参考一致，由观察者比对',
                        {'subject':subject, 'reference_id':ref_id, 'part':part,
                         **({'region':binding['regions'][part]} if part in binding['regions'] else {})},
                        'production.reference_bindings', evidence_required=True)

    from .portrait_review import add_portrait_checks, add_shot_visual_facts
    gaze_field_sources = {path for row in requirements.values() if row["kind"] == "blocking_gaze"
                          for path in row["expected"].get("authored_sources", [])}
    add_portrait_checks(scene, visual_anchors, add, _id, gaze_field_sources, covered_contact_sources)
    add_shot_visual_facts(scene, add, _id, {row["source"] for row in requirements.values()})
    from .literal_portrait_review import add_literal_portrait_checks
    add_literal_portrait_checks(scene, source_scene, add, _id,
                                {row["source"] for row in requirements.values()}, covered_contact_sources)

    # Review only source-grounded relationships actually delivered by this
    # admitted prompt. Conditional suggestions are never review requirements.
    from .render.director_projection import ready_relations
    delivered_prompt = strict.get("prompt") if handoff_info is None else (
        handoff["prompt"] if handoff_info["prompt_replayed"]
        and handoff_info["recorded_scope"] == "delivery_admitted" else None)
    if admission["ok"] and isinstance(delivered_prompt, str):
        for relation in ready_relations(strict.get("director_plan")):
            if relation["cue"] in delivered_prompt:
                add(_id("director", relation["id"]), "aesthetic_attainment",
                    relation["observation"],
                    {"relation_id": relation["id"], "cue": relation["cue"],
                     "declared": relation["cue"],
                     "evidence": relation["evidence"]}, relation["evidence"][0]["path"],
                    evidence_required=True)

    from .frame_measurements import requirements as numeric_requirements
    numeric = numeric_requirements(measurements, visual_anchors, scene=source_scene)
    for row in numeric:
        requirements[row["id"]] = row
    from .held_geometry import add_group_requirements
    add_group_requirements(scene, visual_anchors, numeric, add, _id)
    rows = [requirements[k] for k in sorted(requirements)]
    sources = {row['source'] for row in rows if not row['id'].startswith('director:')}
    # A cross-element relationship is not a replacement for an atomic fact check.
    for row in rows:
        if row["kind"] in {"blocking_action_stage", "blocking_gaze"}:
            sources.update(row["expected"].get("authored_sources", []))
    authored_paths = {f'fields.{path}' for path, record in fields.items() if record.get('status') in _ACTIVE}
    uncovered = sorted(path for path in authored_paths
                       if not any(source == path or source.startswith(path + '.') for source in sources))
    uncovered = sorted(set(uncovered) | {item["path"] for item in uncovered_evidence})
    coverage = {'scope': 'configured_criteria_not_full_image_verification',
                'configured_criteria': len(rows), 'uncovered_authored_paths': uncovered,
                'coverage_complete': not uncovered,
                'actual_image_quality': 'not_inspected',
                'uncovered_evidence': uncovered_evidence}
    # Match the submitted checklist to the current authored scene. The digest
    # is an opaque identity, never a claim that a particular image was read.
    substantive = {key: source_scene[key] for key in ("schema_version", "goal", "profile", "fields", "production", "coherence", "provenance")
                   if key in source_scene}
    if "refs" in scene:
        substantive["refs"] = [{k: v for k, v in row.items() if k != "note"}
                                for row in scene["refs"]]
    try:
        identity_input = [_VERSION, substantive, rows]
        # Existing manual-only receipts retain their identifiers. A review
        # explicitly bound to a handoff cannot be reused under a different one.
        if handoff_info is not None:
            identity_input.append(handoff_info["receipt_sha256"])
        # Same author plan and acquisition policy support comparing rounds.
        # Each observation separately binds the particular image bytes.
        if file_contract is not None:
            identity_input.append(file_contract)
        identity = sha256(_compact_json(identity_input)).hexdigest()
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as error:
        raise FrameReviewError("FRAME_REVIEW_INVALID_SCENE", "场景必须是有效 JSON。", "scene") from error
    # Acceptance axis is a derived view, not a change to authored criteria or
    # existing receipt identity. Optional criteria are not hard author goals.
    for row in rows:
        row["acceptance_axis"] = _acceptance_axis(row)
    artifact, artifact_issues = (inspect_frame_artifact(source_scene, artifact_image, file_contract)
                                 if file_contract is not None else (None, []))
    plan = {"version": _VERSION, "scope": _SCOPE, "plan_id": identity,
            "media_read": bool(artifact and artifact["status"] == "inspected"),
            "pixel_analysis": False, "backend_called": False,
            **({"artifact_contract": file_contract, "artifact": artifact,
                "artifact_issues": artifact_issues} if file_contract is not None else {}),
            "requirements": rows, "coverage": coverage,
            "admission_policy": {"delivery": True, "require_coordination": True},
            "coordination_status": admission["coordination_status"],
            "coordination_issues": [row for row in admission["issues"]
                                    if row["code"].startswith("HARMONY_") or row["code"] == "COORDINATION_REVIEW_REQUIRED"],
            "spec_ready": admission["ok"] and not handoff_issues,
            "spec_issues": [row for row in admission["issues"] if row["severity"] == "error"] + handoff_issues,
            **({"handoff_admission": handoff_info} if handoff_info is not None else {})}
    plan["observation_template"] = _observation_template(plan)
    return plan


def _observation(node: Any, plan: dict) -> tuple[dict, str | None, str | None]:
    allowed = {"plan_id", "items", "frame_id"}
    if "artifact_contract" in plan:
        allowed.add("artifact_sha256")
    if type(node) is not dict or not {"plan_id", "items"} <= node.keys() or node.keys() - allowed:
        raise FrameReviewError("FRAME_REVIEW_INVALID_RECEIPT", "观察记录须包含 plan_id 和 items，可附 frame_id；绑定本地图像时须附 artifact_sha256。", "observations")
    image_digest = node.get("artifact_sha256")
    if "artifact_contract" in plan and (not isinstance(image_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", image_digest)):
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_INVALID_DIGEST",
                               "绑定本地图像须填写观察时从计划取得的 artifact_sha256。", "observations.artifact_sha256")
    if node["plan_id"] != plan["plan_id"]:
        raise FrameReviewError("FRAME_REVIEW_STALE_PLAN", "观察记录不对应当前场景及检查项；请先重新导出计划。", "observations.plan_id")
    if "frame_id" in node and not _text(node["frame_id"], 160):
        raise FrameReviewError("FRAME_REVIEW_INVALID_FRAME", "frame_id 须是 1 至 160 字符的成图标记。", "observations.frame_id")
    lookup = {row["id"]: row for row in plan["requirements"]}
    raw_items = node["items"]
    if type(raw_items) is not list or len(raw_items) > 2 * max(1, len(lookup)) + 1:
        raise FrameReviewError("FRAME_REVIEW_INVALID_ITEMS", "items 须为当前检查项的有界数组。", "observations.items")
    records = {}
    for index, item in enumerate(raw_items):
        path = f"observations.items.{index}"
        if type(item) is not dict or not {"id", "state"} <= item.keys() or item.keys() - {"id", "state", "note", "measured", "resolution", "group_box", "failure_scope"}:
            raise FrameReviewError("FRAME_REVIEW_INVALID_ITEM", "观察项须包含 id、state，可附 note。", path)
        identity, state = item["id"], item["state"]
        if type(identity) is not str or identity not in lookup:
            raise FrameReviewError("FRAME_REVIEW_UNKNOWN_ITEM", "找不到该检查项 ID。", path + ".id")
        if identity in records:
            raise FrameReviewError("FRAME_REVIEW_DUPLICATE_ITEM", "同一检查项只能提交一次。", path + ".id")
        if type(state) is not str or state not in _STATES:
            raise FrameReviewError("FRAME_REVIEW_INVALID_STATE", "state 须为 pass、fail、unknown 或 not_applicable。", path + ".state")
        if "note" in item and not _text(item["note"], _EXPECTATION_NOTE_LIMIT):
            raise FrameReviewError("FRAME_REVIEW_INVALID_NOTE", "note 须是非空、最多 2048 字符的说明。", path + ".note")
        if state == "not_applicable":
            if lookup[identity]["required"]:
                raise FrameReviewError("FRAME_REVIEW_REQUIRED_NA", "必须验收的要求不能标记为不适用；不确定请填 unknown。", path + ".state")
            if "note" not in item:
                raise FrameReviewError("FRAME_REVIEW_NA_REASON_REQUIRED", "不适用项须写清理由。", path + ".note")
        from .frame_measurements import validate_item
        validate_item(item, lookup[identity], path)
        if "failure_scope" in item and (lookup[identity]["kind"]!="anchor" or state!="fail" or
                not isinstance(item["failure_scope"],str) or item["failure_scope"] not in ("geometry","visibility","unknown") or not item.get("note")):
            raise FrameReviewError("FRAME_REVIEW_INVALID_ITEM","failure_scope 只用于有说明的失败锚点，填写 geometry、visibility 或 unknown。",path+".failure_scope")
        if "group_box" in item:
            from .held_geometry import valid_group_box
            if lookup[identity]["kind"]!="held_group" or not valid_group_box(item["group_box"]):
                raise FrameReviewError("FRAME_REVIEW_INVALID_MEASUREMENT","group_box 仅用于联合持物观察，填写画内非空归一化 [x,y,宽,高]。",path+".group_box")
        records[identity] = dict(item)
    return records, node.get("frame_id"), image_digest


def review_frame(scene: Any, observations: Any, *, measurements: Any = None, handoff: Any = None,
                 artifact_image: Any = None, artifact_aspect: Any = None,
                 backend_profile: Any = None) -> dict[str, Any]:
    """Summarize supplied observations. Omitted checks are explicitly unknown."""
    plan = frame_review_plan(scene, measurements=measurements, handoff=handoff,
                             artifact_image=artifact_image, artifact_aspect=artifact_aspect,
                             backend_profile=backend_profile)
    return _review_with_plan(scene, observations, plan, measurements=measurements)


def review_frame_pair(scene: Any, observations: Any, previous: Any, *, measurements: Any = None,
                      handoff: Any = None, artifact_image: Any = None, previous_artifact_image: Any = None,
                      artifact_aspect: Any = None, backend_profile: Any = None) -> tuple[dict, dict]:
    """Evaluate two observations under one source-derived plan, binding each file independently."""
    from .frame_artifact import inspect_frame_artifact
    plan = frame_review_plan(scene, measurements=measurements, handoff=handoff,
                             artifact_image=artifact_image, artifact_aspect=artifact_aspect,
                             backend_profile=backend_profile)
    earlier = deepcopy(plan)
    if "artifact_contract" in plan:
        artifact, issues = inspect_frame_artifact(scene, previous_artifact_image, plan["artifact_contract"])
        earlier.update(artifact=artifact, artifact_issues=issues, media_read=artifact["status"] == "inspected")
        earlier["observation_template"] = _observation_template(earlier)
    return (_review_with_plan(scene, observations, plan, measurements=measurements),
            _review_with_plan(scene, previous, earlier, measurements=measurements))


def _review_with_plan(scene: Any, observations: Any, plan: dict, *, measurements: Any = None) -> dict:
    records, frame_id, image_digest = _observation(observations, plan)
    from .frame_measurements import impossible_figures, observed_joint_issues, observed_occlusion_uncertainties
    invalid_figures = impossible_figures(plan["requirements"], records)
    joint_issues = observed_joint_issues(plan["requirements"], records, invalid_figures)
    uncertain_occlusions = observed_occlusion_uncertainties(plan["requirements"], records, invalid_figures)
    counts = {state: 0 for state in (*_STATES, "missing")}
    results = []
    issues = []
    for requirement in plan["requirements"]:
        identity = requirement["id"]
        record = records.get(identity)
        state = record["state"] if record else "unknown"
        from .frame_measurements import evaluate
        numerical = evaluate(record, requirement)
        if numerical is not None:
            state = numerical["state"]
            invalid_reason = invalid_figures.get(requirement["expected"]["anchor"])
            if invalid_reason and state != "unknown":
                state = numerical["state"] = "fail"
                numerical["invalid_observation"] = invalid_reason
            if invalid_figures:
                for key in ("correction", "target_to_observed_ratio", "delta_percentage_points"):
                    numerical.pop(key, None)
        if identity in joint_issues:
            state = "fail"
        elif identity in uncertain_occlusions and state == "pass":
            state = "unknown"
        if state=="pass" and requirement["kind"]=="held_group" and "group_box" not in (record or {}):
            state="unknown"
        if state == "pass" and requirement.get("evidence_required") and not record.get("note"):
            state = "unknown"
        counts[state] += 1
        counts["missing"] += int(record is None)  # Counts as a subset of unknown.
        result = {**requirement, "state": state, "submitted": record is not None}
        if record and "note" in record:
            result["note"] = record["note"]
        if numerical is not None:
            result["measurement"] = numerical
        if identity in joint_issues:
            result["geometry_evidence"] = joint_issues[identity]
        elif identity in uncertain_occlusions:
            result["geometry_evidence"] = uncertain_occlusions[identity]
        if requirement["kind"]=="held_group" and record and "group_box" in record:
            result["group_box"]=record["group_box"]
        if requirement["kind"]=="anchor" and record and "failure_scope" in record:
            result["failure_scope"]=record["failure_scope"]
        results.append(result)
        if state in {"fail", "unknown"}:
            issues.append({
                "severity": "error" if state == "fail" else "warning",
                "code": ("FRAME_REVIEW_FAILED" if state == "fail" else
                         "FRAME_REVIEW_UNKNOWN" if record else "FRAME_REVIEW_MISSING"),
                "path": requirement["source"], "requirement_id": identity,
                "message": (
                    joint_issues[identity] if identity in joint_issues else
                    uncertain_occlusions[identity] if identity in uncertain_occlusions else
                    numerical["invalid_observation"] if numerical is not None and "invalid_observation" in numerical
                    else f"{requirement['label']}：作者区间{numerical['hard_bounds'][0]:.2%}–{numerical['hard_bounds'][1]:.2%}，本计划接受区间{numerical['acceptance_interval'][0]:.2%}–{numerical['acceptance_interval'][1]:.2%}，手工观测{numerical['measured']:.2%}。"
                    if numerical is not None and "hard_bounds" in numerical and not numerical.get("within_tolerance") and state=="fail"
                    else f"{requirement['label']}：目标 {numerical['target']:.2%}，手工观测 {numerical['measured']:.2%}，"
                    f"允许偏差 ±{numerical['tolerance']*100:g} 个百分点，实际偏差 {numerical['absolute_error']*100:g} 个百分点。"
                    if numerical is not None and numerical.get("within_tolerance") is False and state == "fail"
                    else f"{requirement['label']}：{'未通过' if state == 'fail' else '待确认'}。"
                ),
            })
    status = ("not_configured" if not results else "failed" if counts["fail"] else "incomplete" if counts["unknown"]
              else "passed" if counts["pass"] else "not_reviewable")
    artistic = [row for row in results if row["kind"] in _ARTISTIC_KINDS]
    structural = [row for row in results if row["kind"] not in _ARTISTIC_KINDS]
    def group_status(rows):
        states = [row["state"] for row in rows]
        return ("not_configured" if not rows else "failed" if "fail" in states
                else "incomplete" if "unknown" in states else "passed" if "pass" in states else "not_reviewable")
    from .frame_measurements import figure_correction, custom_correction, visible_full_figure_ids, joint_soft_replan
    feedback = ({"measurement_review": invalid_figures} if invalid_figures else
                figure_correction(results) if measurements == "figures" else
                custom_correction(results, figure_anchors=visible_full_figure_ids(scene)) if measurements else {})
    if "correction_prompt" not in feedback and "measurement_review" not in feedback:
        if proposal := joint_soft_replan(scene, results, joint_issues):
            feedback["joint_replan"] = proposal
    if feedback.get("measurement_review"):
        # Individual axis suggestions are not actionable when their joint
        # constraints cannot be satisfied. Retain measurements and errors.
        for row in results:
            for key in ("correction", "target_to_observed_ratio", "correction_scale", "correction_target"):
                row.get("measurement", {}).pop(key, None)
    from .portrait_review import correction_for, geometry_duplicate_ids, rounded_geometry_goals
    duplicate_ids = geometry_duplicate_ids(results) if "correction_prompt" in feedback else set()
    if "joint_replan" in feedback:
        # The solver has proved this single spatial relation is the only
        # required failure; do not issue a second generic repair for it.
        duplicate_ids |= set(joint_issues)
    bound_observations = ("artifact_contract" not in plan or
                          plan["media_read"] and image_digest == plan["artifact"]["sha256"])
    rounded_goals = (rounded_geometry_goals(scene, results)
                     if bound_observations and not feedback and not invalid_figures and
                     not joint_issues and not uncertain_occlusions else {})
    failures = [r for r in results if r["state"] == "fail"]
    stage = next((axis for axis in ("hard_goal", "artistic", "optional")
                  if any(r["acceptance_axis"] == axis for r in failures)), "none")
    deferred = {r["id"] for r in failures if r["acceptance_axis"] != stage}
    portrait_feedback = correction_for(results, ignore_failures=duplicate_ids, defer_failures=deferred,
                                       rounded_goals=rounded_goals)
    if duplicate_ids and "correction_prompt" in feedback:
        feedback["correction_prompt"] += " 同一锚点已声明仅位置/尺度失败，与数值纠偏一起复核；完成后重新验证完整可见和接触端点。"
    if portrait_feedback and ("correction_prompt" in feedback or "joint_replan" in feedback):
        # Existing geometric repair protects original pose/appearance. If a
        # portrait criterion failed, that blanket instruction can preserve an
        # error. Re-measure after the scoped qualitative repair instead.
        feedback.pop("correction_prompt", None)
        feedback.pop("joint_replan", None)
        feedback.pop("correction_actions", None)
        portrait_feedback["portrait_correction"]["geometry_recheck_required"] = True
        portrait_feedback["portrait_correction"]["prompt"] += "\n完成上述局部修正后重新测量框位；本轮暂不执行可能与动作修正冲突的尺度编辑。"
    manual = plan["spec_ready"] and status == "passed" and plan["coverage"]["coverage_complete"]
    artifact_mode = "artifact_contract" in plan
    artifact_binding = "not_requested"
    artifact_issues = list(plan.get("artifact_issues", []))
    if artifact_mode:
        if not plan["media_read"]:
            artifact_binding = "not_inspected"
            artifact_issues.append({"severity": "error", "code": "FRAME_REVIEW_ARTIFACT_NOT_PROVIDED",
                                    "path": "artifact_image", "message": "请提供实际图像文件再核对摘要和元数据。"})
        elif image_digest != plan["artifact"]["sha256"]:
            artifact_binding = "stale_artifact"
            artifact_issues.append({"severity": "error", "code": "FRAME_REVIEW_ARTIFACT_STALE_DIGEST",
                                    "path": "observations.artifact_sha256",
                                    "message": "文件内容与观察时绑定的摘要不同，请查看当前图像后重交。"})
        else:
            artifact_binding = "local_digest_match"
    # Unbound/stale bytes cannot support a repair recommendation. Keep
    # review results and diagnostics so the user can correct the observation.
    if artifact_mode and (artifact_binding != "local_digest_match" or artifact_issues):
        feedback.pop("correction_prompt", None)
        feedback.pop("correction_actions", None)
        feedback.pop("joint_replan", None)
        portrait_feedback = {}
        for row in results:
            for key in ("correction", "target_to_observed_ratio", "correction_scale", "correction_target"):
                row.get("measurement", {}).pop(key, None)
        stage = "verify_artifact"
        deferred = {r["id"] for r in failures}
    artifact_ready = bool(artifact_binding == "local_digest_match" and not artifact_issues and manual)
    return {**plan, **feedback, **portrait_feedback,
            "correction_priority": {"stage": stage, "deferred": sorted(deferred)},
            "ok": status == "passed", "ready": status == "passed", "ready_scope": "configured_manual_checks_only", "frame_id": frame_id,
            "manual_production_ready": manual, "artifact_delivery_ready": artifact_ready,
            "observation_binding": artifact_binding,
            **({"artifact_issues": artifact_issues} if artifact_mode else {}),
            "production_ready": artifact_ready if artifact_mode else manual,
            "production_ready_scope": ("strict_delivery_coordination_local_container_metadata_and_configured_manual_checks_only"
                                       if artifact_mode else "strict_delivery_coordination_and_configured_manual_checks_only"),
            "backend_called": False,
            "assessment": {"structural_observations": group_status(structural),
                           "artistic_observations": group_status(artistic),
                           "hard_goals": group_status([r for r in results if r["acceptance_axis"] == "hard_goal"]),
                           "artistic_goals": group_status([r for r in results if r["acceptance_axis"] == "artistic"]),
                           "optional_observations": group_status([r for r in results if r["acceptance_axis"] == "optional"]),
                           "actual_image_quality": "not_inspected"},
            "status": status, "counts": counts, "results": results, "issues": issues}


def compare_observations(previous: dict, current: dict) -> dict:
    """Compare actual submitted states, not inferred changes in image pixels."""
    if previous["plan_id"] != current["plan_id"]:
        raise FrameReviewError("FRAME_REVIEW_STALE_PLAN", "两轮须对应同一验收计划。", "observations.plan_id")
    if any("artifact_contract" in report and
           (report.get("observation_binding") != "local_digest_match" or report.get("artifact_issues"))
           for report in (previous, current)):
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_COMPARISON_UNVERIFIED",
                               "前后轮必须各自核对图像摘要和容器元数据。", "artifact_image")
    before = {r["id"]: r["state"] for r in previous["results"]}
    after = {r["id"]: r["state"] for r in current["results"]}
    changed = [{"id":key,"before":before[key],"after":after[key]}
               for key in sorted(before) if before[key] != after[key]]
    by_axis = {r["id"]: r.get("acceptance_axis") or _acceptance_axis(r) for r in current["results"]}
    hard_changes = [r for r in changed if by_axis[r["id"]] == "hard_goal"]
    return {"scope":"manual_observation_state_comparison",
            "hard_goal_regressions": [r["id"] for r in hard_changes if r["before"] == "pass" and r["after"] == "fail"],
            "hard_goal_evidence_lost": [r["id"] for r in hard_changes if r["before"] == "pass" and r["after"] != "pass" and r["after"] != "fail"],
            "previous_frame_id":previous.get("frame_id"),"current_frame_id":current.get("frame_id"),
            "changed":changed,
            "improved":[r["id"] for r in changed if r["before"]=="fail" and r["after"]=="pass"],
            "regressed":[r["id"] for r in changed if r["before"]=="pass" and r["after"]=="fail"],
            "lost_evidence":[r["id"] for r in changed if r["before"]=="pass" and r["after"] not in ("pass","fail")]}
