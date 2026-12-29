"""Compile independent single-frame prompts for a portrait light study."""

from __future__ import annotations

from copy import deepcopy
from math import gcd
import re
from typing import Any, NamedTuple

from .compiler import compile_scene
from .frame_coordination import require_coordination
from .render.render_service import prepare_render_prompt
from .validation.scene_validation import validate_scene
from .delivery_contract import expected_manifest
from .workflow import WorkflowError

__all__ = ["LightStudyError", "build_light_study"]

_RECIPE = "portrait-light-study"
_ASPECT = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")


class LightStudyError(WorkflowError):
    """Invalid light-study specification, with a stable code and field path."""


class _LightVariant(NamedTuple):
    shot_id: str
    label: str
    azimuth_deg: int
    elevation_deg: int
    role: str
    description: str
    check: str


# Comparison order: frontal/off-axis, shadow
# patterns, then top/back contours. All angles use ds.lighting coordinates.
_VARIANTS = (
    _LightVariant(
        "front-soft", "正面柔光", 0, 8, "key",
        "正前光均匀照到两侧面颊，鼻影很浅，眼窝保留层次",
        "对照两侧面颊的亮度是否接近，肤质是否仍可辨认",
    ),
    _LightVariant(
        "loop", "环形鼻影光", -30, 27, "key",
        "左前上方主光在鼻翼右下方投短弧影，鼻影与面颊暗部之间留一线亮区",
        "观察短鼻影是否与面颊暗部保持分离",
    ),
    _LightVariant(
        "rembrandt", "伦勃朗光", -55, 35, "key",
        "较偏侧的上方主光让鼻影接入右颊暗部，右眼下留一小块三角亮面",
        "观察三角亮面是否局限在暗侧眼下",
    ),
    _LightVariant(
        "split", "分割光", -90, 5, "key",
        "侧面主光明确区分左右半脸，明暗交界靠近鼻梁，暗侧五官轮廓仍能辨认",
        "观察左右半脸是否读成两块明暗，而非只在鼻下形成局部阴影",
    ),
    _LightVariant(
        "butterfly", "蝴蝶光", 0, 45, "key",
        "正前上方主光照亮额头与颧骨，鼻下形成居中、近对称的小阴影",
        "观察鼻影是否居中，未向左或向右拖成长影",
    ),
    _LightVariant(
        "rim", "逆向轮廓光", 145, 22, "rim",
        "右后上方主光沿发丝和肩线勾出窄亮边，正面保持较暗但五官可读",
        "观察亮边是否集中在发丝和肩线，暗部脸部层次是否保留",
    ),
)


def _aspect(value: Any) -> tuple[int, int]:
    match = _ASPECT.fullmatch(value) if type(value) is str else None
    if match is None:
        raise LightStudyError("LIGHT_STUDY_ASPECT_RATIO", "画幅请用两个正整数，例如 4:5。", "aspect_ratio")
    width, height = int(match[1]), int(match[2])
    factor = gcd(width, height)
    return width // factor, height // factor


def _light_field(subject_id: str, variant: _LightVariant) -> dict[str, Any]:
    target = {"kind": "subject", "id": subject_id}
    return {
        "status": "variable",
        "source": f"{_RECIPE}:v1:{variant.shot_id}",
        "value": {
            "description": variant.description,
            "reference_light": "study-light",
            "lights": [
                {
                    "id": "study-light", "role": variant.role, "target": target,
                    "azimuth_deg": variant.azimuth_deg, "elevation_deg": variant.elevation_deg,
                    "distance_m": 1.6, "size_m": 0.8, "modifier": "softbox",
                    "quality": "soft", "kelvin": 5200, "relative_ev": 0,
                },
                {
                    "id": "base-fill", "role": "fill", "target": dict(target),
                    "azimuth_deg": 0, "elevation_deg": 0, "modifier": "bounce",
                    "quality": "diffuse", "kelvin": 5200, "relative_ev": -3,
                },
            ],
            "checks": [variant.check],
        },
    }


def _check_study_scene(scene: Any, mode: str) -> tuple[str, dict[str, Any]]:
    status = validate_scene(scene, strict=True, delivery=True)
    if not status["ok"]:
        raise LightStudyError(
            "LIGHT_STUDY_SCENE", "请先修正底稿的场景规格。", "scene", details={"issues": status["issues"]},
        )
    fields = scene["fields"]
    subjects = {
        path.split(".")[1] if path.startswith("subjects.") else "main"
        for path in fields if path.startswith(("subjects.", "character."))
    }
    if scene["profile"] != "portrait" or len(subjects) != 1:
        raise LightStudyError("LIGHT_STUDY_SUBJECTS", "首版布光配方需要且只接受一个人像主体。", "fields")
    from .frame_visibility import subject_part_visible
    if mode == "light" and not subject_part_visible(scene, next(iter(subjects)), "face"):
        raise LightStudyError("LIGHT_STUDY_FACE_OUTSIDE_FRAME", "面部明确不在本镜范围，不能进行面部布光对照。", "fields.framing")
    from .figure_scale import full_figure
    layout = fields.get("layout", {}).get("value")
    if mode == "light" and isinstance(layout, dict) and any(
            full_figure(row) and row["box"][3] <= .15 for row in layout.get("anchors", [])):
        raise LightStudyError("LIGHT_STUDY_FACE_TOO_SMALL", "人物在画面中很小；面部局部布光对照需更近的取景。", "fields.layout")
    if mode == "light" and fields.get("light", {}).get("status") == "not_applicable":
        raise LightStudyError("LIGHT_STUDY_NOT_APPLICABLE", "底稿明确布光不适用，不能自动改成布光对照。", "fields.light")
    if mode == "light" and (fields.get("light", {}).get("locked")
                            or "light" in scene.get("coherence", {}).get("fixed", {})):
        raise LightStudyError("LIGHT_STUDY_LOCKED_LIGHT", "底稿已固定布光；请另做可变布光底稿。", "fields.light")

    for index, ref in enumerate(scene.get("refs", [])):
        if mode == "light" and ref["role"] == "light":
            raise LightStudyError(
                "LIGHT_STUDY_LIGHT_REFERENCE", "底稿不能沿用固定光线参考；请保留人物和取景参考。",
                f"refs[{index}]",
            )
    production = scene.get("production", {})
    for index, binding in enumerate(production.get("reference_bindings", [])):
        if mode == "light" and {"light", "lighting"}.intersection(binding["parts"]):
            raise LightStudyError(
                "LIGHT_STUDY_LIGHT_REFERENCE", "底稿不能沿用含布光部位的绑定；请另做可变布光底稿。",
                f"production.reference_bindings[{index}].parts",
            )
    delivery = production.get("delivery", {"count": 1, "independent": True})
    if delivery["count"] != 1 or not delivery["independent"]:
        raise LightStudyError(
            "LIGHT_STUDY_DELIVERY", "底稿可以不声明交付；声明时须为一张独立图。",
            "production.delivery",
        )
    return next(iter(subjects)), delivery


def build_light_study(scene: Any, *, mode: str = "light") -> dict[str, Any]:
    """Expand a portrait into independent light or tonal studies.

    Full-frame tonal layers track the selected grading. Every other authored value, lock and
    reference binding is copied as-is; a single-frame contract is added
    only if missing. No image generator, file or reference is used.
    """
    if mode not in {"light", "tonality"}:
        raise LightStudyError("LIGHT_STUDY_MODE", "对照模式只能是 light 或 tonality。", "mode")
    from .scene_context import reconcile_field_edits
    subject_id, delivery = _check_study_scene(scene, mode)
    if mode == "tonality":
        fields = scene["fields"]
        if fields.get("grading", {}).get("status") == "not_applicable":
            raise LightStudyError("LIGHT_STUDY_NOT_APPLICABLE", "底稿明确影调不适用，不能自动改成影调对照。", "fields.grading")
        if fields.get("grading", {}).get("locked") or "grading" in scene.get("coherence", {}).get("fixed", {}):
            raise LightStudyError("LIGHT_STUDY_LOCKED_GRADING", "底稿已固定影调；请另做可变影调底稿。", "fields.grading")
        tonal_variants = (
            ("high-long", "高长调", "高长调：主体和亮场保持丰富层次，黑位只落在少量深处；让光区连接空间，保留一处清晰边缘，避免全幅均匀泛白。"),
            ("mid-long", "中长调", "中长调：黑位、白位与连续中间调完整，主体靠局部明暗差领先；保留材质响应差异，不把调色当作全局滤镜。"),
            ("low-short", "低短调", "低短调：大面积暗部集中在相近明度，有限亮区揭示行动或物证；保留出入口和材质边界，避免无细节死黑。"),
        )
        base = deepcopy(scene)
        base.setdefault("production", {}).setdefault("delivery", delivery)
        shots = []
        for shot_id, label, value in tonal_variants:
            shot = deepcopy(base)
            shot["fields"]["grading"] = {"status": "variable", "source": f"portrait-tonality-study:v1:{shot_id}", "value": value}
            composition = shot["fields"].get("composition", {})
            plan = composition.get("value")
            if isinstance(plan, dict) and "plan" in plan:
                for layer in plan["plan"]["layers"]:
                    if layer["method"] == "ds-aesthetic-tonal-scale" and layer.get("scope", "frame") == "frame":
                        if composition.get("locked") or "composition" in shot.get("coherence", {}).get("fixed", {}):
                            raise LightStudyError("LIGHT_STUDY_LOCKED_TONE", "全幅影调层已固定。", "fields.composition")
                        layer.setdefault("params", {})["scale"] = label
            reconcile_field_edits(base, shot)
            result = require_coordination(compile_scene(shot, delivery=True))
            if not result["ok"]:
                raise LightStudyError("LIGHT_STUDY_SCENE", "影调变体未通过完整交付与协调检查。", f"shots.{shot_id}", details={"issues": result["issues"]})
            rendered = prepare_render_prompt(result, "unified", None)
            shots.append({"shot_id": shot_id, "label": label, "scene": shot, "prompt": rendered["prompt"],
                          "prompt_style": rendered["prompt_style"],
                          "manifest": expected_manifest(shot), "issues": result["issues"],
                          "review_cue": "对照整体明暗区间、主体分离与暗部可读性；参数通过不代表成图通过。"})
        width, height = _aspect(scene["fields"]["aspect_ratio"]["value"])
        return {
            "schema_version": 2, "kind": "ds-portrait-tonality-study", "recipe": "portrait-tonality-study",
            "subject_id": subject_id, "source_aspect_ratio": f"{width}:{height}",
            "variation_field": "fields.grading", "shots": shots,
            "budget": {"planned_images": len(shots), "actual_generated_images": 0, "actual_model_calls": 0, "actual_cost": None},
            "assessment": {"specification": "passed", "generator_compliance": "not_tested", "actual_image_quality": "not_inspected"},
        }
    width, height = _aspect(scene["fields"]["aspect_ratio"]["value"])
    base = deepcopy(scene)
    base.setdefault("production", {}).setdefault("delivery", delivery)
    shots = []
    for variant in _VARIANTS:
        shot = deepcopy(base)
        shot["fields"]["light"] = _light_field(subject_id, variant)
        reconcile_field_edits(base, shot)
        result = require_coordination(compile_scene(shot, delivery=True))
        if not result["ok"]:
            raise LightStudyError(
                "LIGHT_STUDY_SCENE", "布光变体未通过完整交付与协调检查。", f"shots.{variant.shot_id}",
                details={"issues": result["issues"]},
            )
        rendered = prepare_render_prompt(result, "unified", None)
        shots.append({
            "shot_id": variant.shot_id, "label": variant.label, "scene": shot,
            "prompt": rendered["prompt"], "prompt_style": rendered["prompt_style"], "manifest": expected_manifest(shot), "issues": result["issues"],
        })
    return {
        "schema_version": 2, "kind": "ds-portrait-light-study", "recipe": _RECIPE,
        "subject_id": subject_id, "source_aspect_ratio": f"{width}:{height}",
        "variation_field": "fields.light", "shots": shots,
        "budget": {
            "planned_images": len(shots), "actual_generated_images": 0, "actual_model_calls": 0,
            "actual_cost": None,
        },
        "assessment": {
            "specification": "passed", "generator_compliance": "not_tested",
            "actual_image_quality": "not_inspected",
        },
    }
