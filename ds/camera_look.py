"""Explicit rendered-look references within the existing grading axis.

No camera hardware, RAW calibration, pixels, or scene lighting is changed.
The registered method's bounded parameters are the single source of truth.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .core.domain_errors import OperationError

_PREFIX = "ds-camera-look-"
_BASELINE = _PREFIX + "neutral-baseline"
_GRAIN = "ds-aesthetic-grain-halation"
_PATH = "fields.grading.value.camera_look"
_ACTIVE = {"specified", "inherited", "variable"}

# Ordinal, natural-language creative intentions, not manufacturer settings.
_VISUAL = {
    "contrast": ("整体反差明显收敛，保持可读层次", "整体反差稍收敛", "沿用既有反差",
                 "未固定的局部反差稍鲜明", "未固定的局部反差较鲜明，保留纹理"),
    "midtone": ("中间调相对沉静，保留层次", "中间调稍收低", "沿用既有中间调",
                 "已有中间调稍明净", "已有中间调较明净，不能增添照明"),
    "saturation": ("未固定彩区的呈现彩度明显收敛", "未固定彩区的呈现彩度稍收敛", "沿用现有彩度",
                   "未固定彩区的呈现彩度略鲜明", "未固定彩区的呈现彩度较鲜明"),
    "highlight": ("亮部转折较明晰，仍保留表面纹理", "亮部过渡稍明确", "保留既有亮部层次",
                  "亮部过渡较柔，保留高光细节", "高光肩部柔和，尽量保留现有亮部细层"),
    "shadow": ("暗部更加密实但关键纹理仍可辨", "暗部稍密实，保持受光关系", "保留既有暗部层次",
               "暗部纹理稍易读，不抬平原阴影", "暗部层次较完整，不抬平原阴影"),
    "sharpness": ("减少人工锐化感，原有关键边缘仍清楚", "边缘过渡稍柔而不失焦", "沿用既有边缘清晰度",
                  "边缘区分稍清楚，不加硬晕", "关键边缘较明确，保留原有自然微纹理"),
    "skin_detail": ("减少过强表面锐化，保留皮肤痕迹", "皮肤微纹理过渡略柔，毛孔与痕迹仍保留",
                    "保持已有皮肤微纹理", "已有皮肤细纹理略明确", "已有皮肤微纹理较明确，不造新纹理"),
}
_SKIN = {"face": "面部", "neck": "颈部", "hands": "手部"}
_GLOBAL = ("contrast", "midtone", "saturation", "highlight", "shadow", "sharpness")
_BOUNDARY = ("仅调整已允许的成像明暗、彩度与边缘观感，原有配色(包括已定彩度)、固有色、"
             "天气与已有光线优先；保留景别、材质、肤色和身份，不添加光源、天气、反光或新细节")


def is_camera_look_id(identity: Any) -> bool:
    return isinstance(identity, str) and identity.startswith(_PREFIX)


def validate_method_metadata(record: dict) -> None:
    """Validate optional source reference and full parameter/field contract."""
    meta = record.get("camera_look")
    if not is_camera_look_id(record.get("id")) and "camera_look" not in record:
        return
    if not is_camera_look_id(record.get("id")) or type(meta) is not dict:
        raise ValueError("相机观感来源须属于已登记 camera-look 方法。")
    required = {"maker", "model_reference", "mode_reference", "scope", "evidence", "required_explicit_parameters"}
    if not required <= meta.keys() or meta.keys() - (required | {"source_url", "model_source_url"}):
        raise ValueError("相机观感来源元数据字段无效。")
    if (any(type(meta[k]) is not str or not meta[k].strip() for k in required - {"required_explicit_parameters"})
            or meta["scope"] != "visual_intent_only"
            or meta["evidence"] not in {"manufacturer_documentation", "authored_neutral_baseline"}):
        raise ValueError("相机观感仅为有来源的视觉参考。")
    baseline = record["id"] == _BASELINE
    if baseline != (meta["evidence"] == "authored_neutral_baseline"):
        raise ValueError("只有原创中性基准不引用厂商说明。")
    if not baseline and "source_url" not in meta:
        raise ValueError("厂商参考须记录第一方说明链接。")
    if any(type(meta[k]) is not str or not meta[k].startswith("https://")
           for k in ("source_url", "model_source_url") if k in meta):
        raise ValueError("相机观感来源须为 HTTPS 文档链接。")
    if (record["target"] != "grading" or record.get("writes") or record.get("gaze")
            or record.get("parameter_policy")):
        raise ValueError("相机观感只能写 grading，不联动实体、镜头和布光。")
    params = record["params"]
    portrait = "skin_detail" in params
    expected = set(_GLOBAL) | ({"actor_a", "skin_region", "skin_detail"} if portrait else set())
    if set(params) != expected or meta["required_explicit_parameters"] != (["actor_a", "skin_region"] if portrait else []):
        raise ValueError("须使用登记的观感档和明确肤质区域。")
    if any(params[k]["type"] != "integer" or params[k].get("min") != -2 or params[k].get("max") != 2
           for k in (*_GLOBAL, *(("skin_detail",) if portrait else ()))):
        raise ValueError("DS 观感意图档须为 -2 至 2 的整数。")
    if portrait and (params["actor_a"]["type"] != "string"
                     or params["skin_region"]["type"] != "enum"
                     or set(params["skin_region"]["choices"]) != set(_SKIN)
                     or record.get("requirements", {}).get("actor_parameters") != ["actor_a"]):
        raise ValueError("人像局部必须绑定已登记人物及明确区域。")
    if baseline and any(params[k]["default"] != 0 for k in _GLOBAL):
        raise ValueError("中性基准不得默认施加任一观感调整。")


def camera_look_schema() -> dict:
    return {
        "field": _PATH, "optional": True, "defaults": None,
        "keys": {"method": "registered ds-camera-look-* method ID",
                 "parameters": "complete validated canonical method parameters; see method schema"},
        "independent_grading_keys": ["grain"],
        "scope": "visual_intent_only; no physical camera, RAW calibration or pixels",
        "selection": "ds method list --query 相机观感 --json; recommend / method schema / method apply",
        "preservation": "Existing grading is not silently replaced. Explicit palette, intrinsic color, weather, light, identity and locks take priority.",
        "numeric_reference": "integer -2..2 DS creative ordinal; zero preserves authored appearance; not vendor camera controls",
    }


def _value(fields: dict, path: str):
    row = fields.get(path, {})
    return row.get("value") if row.get("status") in _ACTIVE else None


def marker(value: Any) -> dict | None:
    return value.get("camera_look") if isinstance(value, dict) and isinstance(value.get("camera_look"), dict) else None


def independent_grain_method(identity: Any) -> bool:
    return identity == _GRAIN


def _issue(code: str, path: str, message: str) -> dict:
    return {"severity": "error", "code": code, "path": path, "message": message}


# Restricted, exact direct-post declarations only. This is an ownership review,
# not a parser for arbitrary prose, local effects, quoted artwork or negation.
_POST_SCOPE = ("全画面", "整幅", "整体", "全局", "整个画面")
_POST_ACTIONS = {
    "收敛反差": ("contrast", -1), "降低反差": ("contrast", -1),
    "增强反差": ("contrast", 1), "提高反差": ("contrast", 1),
    "降低彩度": ("saturation", -1), "降低饱和度": ("saturation", -1),
    "收敛彩度": ("saturation", -1),
    "提高彩度": ("saturation", 1), "提高饱和度": ("saturation", 1),
    "增强彩度": ("saturation", 1), "增强饱和度": ("saturation", 1),
}
_POST_AXES = {"反差": "contrast", "彩度": "saturation", "饱和度": "saturation"}


def _post_scope_axis(clause: str) -> str | None:
    # A known explicit adjacent whole-frame description can scope the very
    # next direct action: e.g. 极强全画面反差和浓重暗部，严禁收敛反差.
    for axis, key in _POST_AXES.items():
        suffixes = (axis, axis + "和浓重暗部") if key == "contrast" else (axis,)
        if any(clause == degree + scope + suffix for degree in ("", "极强", "强烈", "高", "低", "柔和")
               for scope in _POST_SCOPE for suffix in suffixes):
            return key
    return None


def _post_adjustment_conflicts(value, params):
    from .core.literal_text import _unquoted_characters
    typed_frame = isinstance(value, dict) and value.get("scope") == "whole_frame"
    if isinstance(value, dict):
        if value.get("scope") not in (None, "whole_frame"):
            return []
        value = value.get("description")
    if not isinstance(value, str):
        return []
    clauses = []
    sentence = []
    start = 0
    for index, char in _unquoted_characters(value):
        if char in "，,。；;！？!?\n":
            sentence.append(value[start:index].strip())
            if char not in "，,":
                # Discard the complete question, including its comma clauses.
                clauses.extend(sentence if char not in "？?" else [""])
                sentence = []
            start = index + 1
    clauses.extend([*sentence, value[start:].strip()])
    found = []
    previous_axis = None
    for clause in clauses:
        scope = next((mark for mark in _POST_SCOPE if clause.startswith(mark)), None)
        operation = clause[len(scope):] if scope else clause
        prohibition = next((word for word in ("严禁", "禁止") if operation.startswith(word)), None)
        if prohibition:
            operation = operation[len(prohibition):]
        if action := _POST_ACTIONS.get(operation):
            key, sign = action
            param = params.get(key)
            if ((typed_frame or scope or previous_axis == key)
                    and type(param) is int and param and (param * sign > 0 if prohibition else param * sign < 0)):
                if key not in found:
                    found.append(key)
        # No distant scope propagation across unrelated text.
        previous_axis = _post_scope_axis(clause)
    return found


def _compatibility_issues(scene: dict, identity: str, params: dict) -> list[dict]:
    """Shared compatibility facts; missing proposal parameters are not facts."""
    from .actor_applicability import scene_actor_ids
    from .coherence import _COLOR_FIELDS, _color_modes
    from .frame_visibility import subject_part_visible
    from .scene_context import nonphotographic_medium

    fields = scene["fields"]
    issues = []
    declared_nonphoto = any(isinstance(v := _value(fields, key), dict)
                            and v.get("scope") == "whole_frame"
                            and v.get("render_medium") in ("illustration", "3d")
                            for key in ("style", "aesthetics", "post"))
    if declared_nonphoto or nonphotographic_medium(fields):
        issues.append(_issue("CAMERA_LOOK_MEDIUM_CONFLICT", "style", "此相机观感参考用于摄影画面；已有整幅非摄影媒介不能冒充相机成像。"))
    explicit_mono = any(
        any(mode == "mono" for mode, _ in _color_modes(fields[path], path))
        for path in _COLOR_FIELDS if _value(fields, path) is not None
    )
    # Only the selected appearance vector has an observable implication.
    # Manufacturer metadata is a reference for the initial preset, never
    # an independent hue change. A zero-saturation adjustment preserves an
    # authored grey frame, regardless of which reference supplied the other
    # tonal controls. Missing controls are not evidence.
    color_conflict = "saturation" in params and params["saturation"] != 0
    if explicit_mono and color_conflict:
        issues.append(_issue("CAMERA_LOOK_COLOR_CONFLICT", "palette", "已有明确整幅灰阶；彩度调整必须为零，其他影调和明确可见局部肤质可独立保留。"))

    # Only an explicit valid pair can establish exclusion in a partial
    # advisor request; full canonical render already validates both.
    actor, region = params.get("actor_a"), params.get("skin_region")
    if type(actor) is str and type(region) is str and region in _SKIN:
        if actor not in scene_actor_ids(scene):
            issues.append(_issue("CAMERA_LOOK_ACTOR_UNDECLARED", _PATH + ".parameters.actor_a", "局部肤质参考须明确绑定已有主体；不增加人物。"))
        elif not subject_part_visible(scene, actor, region):
            issues.append(_issue("CAMERA_LOOK_REGION_EXCLUDED", _PATH + ".parameters.skin_region", "所选人物皮肤部位明确不入画，不能为此部位叠加相机观感。"))

    for key in _post_adjustment_conflicts(_value(fields, "post"), params):
        label = "反差" if key == "contrast" else "彩度"
        issues.append(_issue("CAMERA_LOOK_POST_REVIEW_REQUIRED", "post",
                             f"已有明确整幅后期{label}要求与本相机观感档相反；请先复核唯一影调指令或保留原档，不叠加覆盖。"))

    # A whole-frame composition-plan grading layer is another active tone
    # owner. The one registered grain/halation look is separate texture intent.
    from .methods import _get, MethodError
    composition = _value(fields, "composition")
    plan = composition.get("plan") if isinstance(composition, dict) else None
    layers = plan.get("layers", []) if isinstance(plan, dict) else []
    if isinstance(layers, list):
        for index, layer in enumerate(layers):
            if not isinstance(layer, dict) or layer.get("scope", "frame") != "frame":
                continue
            try:
                rule = _get(layer.get("method"))
            except MethodError:
                continue  # Malformed composition plans have their own validator.
            if rule["target"] == "grading" and not independent_grain_method(rule["id"]):
                issues.append(_issue("CAMERA_LOOK_PLAN_GRADING_REVIEW_REQUIRED", f"fields.composition.value.plan.layers.{index}",
                                     "已有整幅构图影调层；请先确认二者是否能合并为唯一影调，不重复生成互相覆盖的观感指令。"))
            if rule["id"] == "atl-06-b5a77a947e00" and color_conflict:
                issues.append(_issue("CAMERA_LOOK_COLOR_CONFLICT", f"fields.composition.value.plan.layers.{index}", "已有整幅黑白明度层；不能附加非零彩度调整。"))
    return issues


def camera_look_context_conflicts(scene: dict, method: dict, selected: dict) -> list[dict]:
    """Prove hard conflicts before bounded search using canonical facts only.

    Missing bindings and competing whole-frame grade need review, not a
    blanket prohibition. Do not fill absent parameters with catalog defaults.
    """
    if "camera_look" not in method:
        return []
    proven = {"CAMERA_LOOK_MEDIUM_CONFLICT", "CAMERA_LOOK_COLOR_CONFLICT",
              "CAMERA_LOOK_ACTOR_UNDECLARED", "CAMERA_LOOK_REGION_EXCLUDED"}
    issues = _compatibility_issues(scene, method["id"], selected)
    # A selected preset's non-zero initial colour adjustment may not be
    # silently replaced by the advisor. The user may explicitly choose zero;
    # doing so makes all manufacturer references with the same vector equally
    # admissible. This is a default-admission check, not a claim that every
    # parameter combination of a reference is impossible.
    if ("saturation" not in selected
            and method["params"]["saturation"]["default"] != 0):
        default_check = _compatibility_issues(scene, method["id"],
                                              {**selected, "saturation": method["params"]["saturation"]["default"]})
        for issue in default_check:
            if issue["code"] == "CAMERA_LOOK_COLOR_CONFLICT" and not any(
                    current["path"] == issue["path"] and current["code"] == issue["code"] for current in issues):
                issues.append({**issue, "message":"灰阶画面的该观感参考默认彩度非零；请明确选择 saturation=0 保留灰阶，避免自动替换参考档。"})
    return [{k:v for k,v in issue.items() if k != "severity"}
            for issue in issues if issue["code"] in proven]


def validate_camera_look(scene: dict) -> list[dict]:
    """Check authored marker independently of its source or entry route."""
    from .methods import MethodError, render_method

    current = _value(scene["fields"], "grading")
    if not isinstance(current, dict) or "camera_look" not in current:
        return []
    data = current["camera_look"]
    if set(current) - {"camera_look", "grain"}:
        return [_issue("CAMERA_LOOK_GRADING_REVIEW_REQUIRED", "fields.grading.value",
                       "已有多个未核对的整幅影调声明；只保留一个相机观感或明确的独立 grain。")]
    if "grain" in current and (type(current["grain"]) is not str or not current["grain"].strip()):
        return [_issue("CAMERA_LOOK_GRAIN_INVALID", "fields.grading.value.grain", "独立颗粒要求须为有效文字。")]
    if type(data) is not dict or set(data) != {"method", "parameters"} or not is_camera_look_id(data.get("method")) or type(data.get("parameters")) is not dict:
        return [_issue("CAMERA_LOOK_INVALID", _PATH, "使用完整登记 camera-look 方法与参数；不能写厂商物理校准数据。")]
    try:
        rendered = render_method(data["method"], data["parameters"])
    except MethodError as exc:
        return [_issue("CAMERA_LOOK_INVALID_PARAMETERS", _PATH + ".parameters", f"相机观感参数无效：{exc}")]
    if data["parameters"] != rendered["parameters"]:
        return [_issue("CAMERA_LOOK_INCOMPLETE", _PATH + ".parameters", "保存完整的已确认参数，不在编译时隐式补相机风格。")]
    return _compatibility_issues(scene, data["method"], data["parameters"])


def camera_look_visual_signature(parameters: Any) -> tuple | None:
    """Exact normalized visible intent, independent of manufacturer labels.

    Local skin-detail zero still declares a region-specific preservation
    instruction, so a local reference cannot collapse into a global one.
    This compares authored/rendered control vectors, not resulting pixels.
    """
    if type(parameters) is not dict:
        return None
    local = {"actor_a", "skin_region", "skin_detail"}
    keys = set(parameters)
    if keys not in (set(_GLOBAL), set(_GLOBAL) | local):
        return None
    if any(type(parameters[key]) is not int or parameters[key] not in range(-2,3)
           for key in _GLOBAL):
        return None
    vector = tuple(parameters[key] for key in _GLOBAL)
    if keys == set(_GLOBAL):
        return ("global", *vector)
    if (type(parameters["actor_a"]) is not str or not parameters["actor_a"]
            or type(parameters["skin_region"]) is not str or parameters["skin_region"] not in _SKIN
            or type(parameters["skin_detail"]) is not int or parameters["skin_detail"] not in range(-2,3)):
        return None
    return ("skin_region", *vector, parameters["actor_a"], parameters["skin_region"], parameters["skin_detail"])


def camera_look_effect_summary(parameters: Any) -> dict | None:
    """Human-readable differences among actual normalized intention vectors."""
    signature=camera_look_visual_signature(parameters)
    if signature is None:return None
    effects=[_VISUAL[k][parameters[k]+2] for k in _GLOBAL if parameters[k]!=0]
    if not effects:effects=["沿用现有全局影调与边缘，不额外套入调色"]
    local=(None if signature[0]=="global" else {
        "region":parameters["skin_region"],
        "effect":_VISUAL["skin_detail"][parameters["skin_detail"]+2],
        "requires_explicit_actor_region":True})
    return {"scope":signature[0],"visible_default_or_selected_effects":effects,
            "local_skin_reference":local,"effect_equivalence":"exact_control_vector_not_pixels",
            "brand_role":"reference_metadata_not_rendered_instruction","actual_image":"not_inspected"}


def camera_look_preset_summary(record: dict) -> dict | None:
    if "camera_look" not in record:return None
    values={key:spec["default"] for key,spec in record["params"].items()}
    return camera_look_effect_summary(values)


def merge_camera_look(scene: dict, current: Any, result: dict, overrides: dict | None = None) -> dict:
    """No silent replacement of an authored grade, even when append is requested."""
    from .methods import render_method

    rendered = render_method(result["id"], result["parameters"])
    meta = rendered["camera_look"]
    explicit = set(overrides) if overrides is not None else {
        key for key, source in result.get("parameter_sources", {}).items() if source == "explicit"
    }
    if not set(meta["required_explicit_parameters"]) <= explicit:
        raise OperationError("camera_look_binding_required", "请明确选择已声明人物与具体皮肤区域，不能自动把局部观感强加给主体。", path="params")
    new = {"method": rendered["id"], "parameters": rendered["parameters"]}
    if current is None:
        candidate = {"camera_look": new}
    elif isinstance(current, dict) and not set(current) - {"camera_look", "grain"}:
        existing = marker(current)
        signature = camera_look_visual_signature(new["parameters"])
        if existing is None:
            candidate = {**deepcopy(current), "camera_look": new}
        elif (signature is not None and signature == camera_look_visual_signature(existing.get("parameters"))):
            # Identical actual controls do not make a second grade. Preserve
            # the existing registry reference, value, and provenance unchanged.
            candidate = deepcopy(current)
        else:
            raise OperationError("camera_look_grading_review_required", "已有明确的整幅影调或不同观感参数；请先复核并明确 revise 原 grading，不替换或叠加。", path="grading")
    else:
        raise OperationError("camera_look_grading_review_required", "已有明确的整幅影调或其他相机观感；请先复核并明确 revise 原 grading，不替换或叠加。", path="grading")
    if issues := _compatibility_issues(scene, new["method"], new["parameters"]):
        first = issues[0]
        code = "camera_look_grading_review_required" if first["code"].endswith("REVIEW_REQUIRED") else first["code"]
        raise OperationError(code, first["message"], path=first["path"])
    return candidate


def merge_independent_grain(current: dict, value: str) -> dict:
    if "grain" in current and current["grain"] != value:
        raise OperationError("camera_look_grading_review_required", "已有明确的独立颗粒要求；先复核并明确修订，不自动替换。", path="grading.grain")
    return {**deepcopy(current), "grain": value}


def format_camera_look(scene: dict, value: dict) -> str:
    """The model receives only visual language, never camera brand or IDs."""
    from .person_labels import actor_display_names, cast_label
    data = value["camera_look"]
    params = data["parameters"]
    parts = [_VISUAL[key][params[key] + 2] for key in _GLOBAL if params[key] != 0]
    if not parts:
        parts = ["沿用现有中间调、反差、彩度、亮暗层次与边缘，不额外套用调色效果"]
    if "skin_detail" in params:
        actor = params["actor_a"]
        labels = actor_display_names(scene)
        label = "人物" if len(labels) == 1 and cast_label(scene, actor) is None else labels.get(actor, f"主体 {actor}")
        parts.append(f"「{label}」的既有{_SKIN[params['skin_region']]}肤质：{_VISUAL['skin_detail'][params['skin_detail'] + 2]}，只限原本露出的皮肤，不改变遮挡或露肤范围")
    parts.append(_BOUNDARY)
    return "；".join(parts)
