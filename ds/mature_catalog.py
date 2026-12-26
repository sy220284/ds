"""Source-bounded catalog discovery for the opt-in mature receipt.

These are selectable candidates, never a mutation or a readiness witness. All
identities are resolved through the real registries; the ordinary author
locks, binding gates and validation still govern any later selection.
"""
from __future__ import annotations

import re

_REGION = r"画面左边缘|画面右边缘|画面上边缘|画面下边缘|背景空隙|前景非主体空隙"
_LEAK = re.compile(rf"(?:(?P<region>{_REGION})的?)?(?P<strength>轻度|微弱)?(?:局部(?:成像)?漏光|成像漏光|漏光)")
_MIST = re.compile(rf"(?:(?P<region>{_REGION})的?)?(?:低饱和暗红雾感|红朦雾感|暗红雾感|红雾)")
_ANALOGIES = (
    (r"lomo\s*效果", "ds-post-retro-edge-falloff", "复古边缘观感近似，不代表真实相机或校准滤镜。"),
    (r"hdr效果", "ds-aesthetic-contrast-latitude", "只表示亮暗细节与反差观感，不是 HDR 文件或真实曝光。"),
    (r"ue渲染", "cinematic-realistic-cg", "轻写实三维观感候选，不承诺真实 UE 引擎或物理摄影。"),
)


def effect_hint(phrase: str) -> tuple[str, dict, str, str] | None:
    """Only complete positive phrases; parameter hints are not bindings."""
    if hit := _LEAK.fullmatch(phrase):
        params = {k:v for k,v in hit.groupdict().items() if v}
        if params.get("region") not in (None, "画面左边缘", "画面右边缘", "画面上边缘", "画面下边缘"):
            return None
        return "ds-post-film-edge-leak", params, "conditional", "必须明确选用实际可用画边；不新增现场光源。"
    if hit := _MIST.fullmatch(phrase):
        params = {"tint":"低饱和暗红"}
        if hit["region"]:
            if hit["region"] not in ("背景空隙", "画面左边缘", "画面右边缘", "前景非主体空隙"):
                return None
            params["region"] = hit["region"]
        return "ds-post-local-colour-mist", params, "conditional", "暗红仅为目录可选的近似雾色，确认实际区域、色倾向与浓度，不推断物理烟雾。"
    for pattern, identity, note in _ANALOGIES:
        if re.fullmatch(pattern, phrase, re.I):
            return identity, {}, "analogical", note
    return None


def registry_index() -> dict:
    from .assets import load_asset_catalog, list_assets
    from .methods import load_methods
    from .wardrobe_items import wardrobe_options
    from .directions import list_directions
    # Keep registry namespaces distinct: wardrobe sometimes reuses an asset.
    return {
        "method":load_methods(),
        "asset":{row["id"]:row for row in list_assets(load_asset_catalog())},
        "wardrobe":{row["id"]:row for row in wardrobe_options()},
        "direction":{row["id"]:row for row in list_directions()},
    }


def existing_kind(index: dict, identity: str) -> str | None:
    for family in ("method", "asset"):
        if identity in index[family]:
            return family
    return None


def _option(index, identity, kind, relation, path, *, hints=None, note="", bindings=()):
    if identity not in index[kind]:
        return None
    row = index[kind][identity]
    if kind == "asset":
        next_action = f"ds assets show {identity} --json"
        owner = path.split(".")[1] if path.startswith("subjects.") else None
        subject = f" --subject {owner}" if owner and row.get("target","").startswith("subjects.") else ""
        application = f"ds assets apply SCENE.json {identity}{subject} --json"
        target = row["target"]
    elif kind == "method":
        next_action = f"ds method schema {identity} --json"
        application = f"ds recommend SCENE.json --method {identity} --params PARAMS.json --atlas --json"
        target = row["target"]
    elif kind == "wardrobe":
        next_action = f"ds wardrobe list --query {identity} --json"
        application = "ds wardrobe preview SCENE.json --plan WARDROBE.json --json"
        bucket = "accessories" if row["kinds"] == ["accessory"] else "garments"
        target = "production.look.subjects.{subject}." + bucket + ".{item}"
        note += " 在 WARDROBE.json 的 subject、items[].id、kind、" + ("location" if bucket=="accessories" else "region") + " 中绑定真实项目，把该 ID 放进 items[].options，先 preview，保留作者未确认属性。"
        bindings = ("subject","item","region_or_location")
    else:
        next_action = "ds directions --json"
        application = f"ds switch-direction SCENE.json --direction {identity} --json"
        target = "style"
    return {"catalog_id":identity,"catalog_kind":kind,"relation":relation,
            "source_field":path,"catalog_target":target,"applied":False,
            "parameters_bound":False,"requires_confirmation":True,
            "required_bindings":list(bindings),"parameter_hints":dict(hints or {}),
            "next_action":next_action,"selection_command":application,
            "parameter_hint_scope":"author_or_analogical_suggestion_only_not_binding",
            "parameters_to_review":list(row.get("params",{})) if kind=="method" else [],
            "note":note or "仅候选；核对现有字段、适用条件和锁，再显式选择。无需或不相容时继续保留原文。"}


def catalog_options(index: dict, word: str, path: str, identity: str | None, *, candidate: dict | None = None) -> list[dict]:
    """Use the actual routed field, not loose substring hits in arbitrary text."""
    result = []
    def add(key, kind, relation="exact", **kw):
        option = _option(index,key,kind,relation,path,**kw)
        if option and not any(r["catalog_id"]==key and r["catalog_kind"]==kind for r in result):
            result.append(option)
    axis = path.rsplit(".",1)[-1]
    # Prefer the narrow new asset when it matches the authored visual cue;
    # no inferred gaze direction, hand side, hair color or environmental wind.
    if axis == "gaze_expression" and re.fullmatch(r"(?:双眼|眼神|目光)(?:锐利有神|锐利|凌厉有神|凌厉)",word):
        add("mature-gaze-sharp-alert","asset")
    if axis == "hair":
        if re.fullmatch(r"浓密(?:凌乱|散乱)(?:飘逸|飘动)?(?:的)?(?:长发|黑发)(?:自然垂落)?(?:、发丝随风扬起)?",word) and "长发" in word:
            add("mature-hair-dense-loose-flow","asset")
        if word == "发丝肌理真实、根根分明":
            add("mature-hair-distinct-strands","asset")
    if axis == "skin_tone":
        add("mature-skin-pale-natural","asset")
    if axis == "skin_finish":
        add("mature-skin-real-microtexture","asset")
    if axis == "pose" and "慵懒" in word:
        add("mature-pose-languid-poised","asset",note="肩颈姿态候选；不推断坐卧、方向或位置。")
    if axis == "hand_gesture" and re.search(r"下(?:嘴)?唇",word):
        add("mature-contact-fingertip-lower-lip","asset",
            "conditional" if re.search(r"左手|右手|食指",word) else "exact",
            bindings=("subject","visible_mouth","visible_hand"),
            note="须明确实际唇部和至少一只手入画；若已有具体手侧，保留原文，不以无侧别素材覆盖。")
    if axis == "mood" and all(c in word for c in ("忧郁","慵懒","优雅")):
        add("mature-mood-melancholic-poised","asset",note="组合情绪候选；保留明确眼神和姿势，不自动引入事件。")
    if axis == "ornament":
        if re.search(r"发饰|头饰",word):
            add("ornament-hair-decorative","wardrobe","conditional")
        if "金属雕花" in word:
            add("ornament-material-carved-metal","wardrobe","conditional")
        if "宝石" in word and "流苏" in word:
            add("ornament-detail-gem-tassel","wardrobe","conditional")
        if "金属" in word and "高光锐利" in word:
            add("ornament-finish-sharp-specular","wardrobe","conditional")
    if axis == "clothing" and "层叠垂坠" in word:
        add("cut-layered-ancient-drape","wardrobe","conditional")
    if axis == "clothing_detail" and "褶皱" in word:
        add("fold-response-fine-drape","wardrobe","conditional")
    if axis == "clothing_detail" and re.search(r"叠领|衣领",word):
        add("collar-layered-drape","wardrobe","conditional",note="仅在已声明可见的实际衣领上绑定。")
    if axis == "garment_pattern" and word in ("刺绣","衣领边缘刺绣","衣缘刺绣"):
        add("pattern-border-embroidery","wardrobe","conditional",note="仅在作者明确选择入画衣缘后适用。")
    if axis == "light" and "高反差" in word:
        add("ds-aesthetic-contrast-latitude","method","analogical",note="整体影调处理候选，不替代已写明的光位。")
    if axis == "style" and re.fullmatch(r"3d摄影|3d渲染|轻写实3d摄影|轻写实三维摄影",word,re.I):
        add("cinematic-realistic-cg","direction","analogical",note="摄影观感的三维方向，而非宣称使用实际渲染引擎。")
    if identity:
        kind = existing_kind(index,identity)
        if kind:
            add(identity,kind)
    fields = (candidate or {}).get("fields", {})
    for option in result:
        if option["catalog_kind"] == "asset":
            owner = path.split(".")[1] if path.startswith("subjects.") else "main"
            target = option["catalog_target"].replace("{subject}", owner)
            row = fields.get(target)
            # Source literal facts are already projected. Selecting a
            # different canonical phrase may need explicit author review;
            # do not imply that an apply command will replace them safely.
            if isinstance(row,dict) and row.get("status") in ("specified","inherited","variable"):
                option["existing_target_requires_review"] = True
                option["note"] += " 当前目标已有文字/值；先核对作者已写明的原文、锁与目标范围。如选择会覆盖既有事实，应保留原文或显式 revise 后再选择，不绕过保护。"
    return result


def pending_catalog_options(index: dict, word: str) -> list[dict]:
    if effect := effect_hint(word):
        identity, hints, relation, note = effect
        family = "direction" if identity=="cinematic-realistic-cg" else "method"
        required = ("region",) if identity in ("ds-post-film-edge-leak","ds-post-local-colour-mist") else ()
        option = _option(index,identity,family,relation,"request",hints=hints,note=note,bindings=required)
        return [option] if option else []
    if word == "裙摆层次":
        option = _option(index,"detail-tiered","wardrobe","conditional","request",
                         note="只有明确下身衣装项目实际可见时才选择，不要求近景强行入画。")
        return [option] if option else []
    return []
