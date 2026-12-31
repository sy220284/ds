"""Derive a few cross-element visual relationships from the current scene.

This is a read-only design aid. No cue creates a physical source, an anchor,
a new aesthetic field or a verified observation. A ready relationship is an
instruction whose prerequisites are present, not a judgment on generated pixels.
"""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .actor_applicability import scene_actor_ids, stored_actor_path
from .author_facts import (excluded_carriers, excluded_local_objects, goal_primary_targets, night_evidence,
                           scoped_clauses, scoped_matches, visual_exclusion, visual_positive)
from .frame_coordination import goal_primary_resolution, priority_claims
from .frame_visibility import excluded_anchor_ids, literal_body_part_exclusions, motion_part_visible, project_frame
from .scene_visual_effects import effect_value
from .shot_semantics import frame_axes
from .portrait_cues import FACE_SHARP_CLAIM

_ACTIVE = {"specified", "inherited", "variable"}
_MAX_READY = 4

_SHARP = r"(?:双眼|眼神|目光|眼睛).{0,6}(?:锐利|凌厉|有神|清晰|坚定)|(?:锐利|凌厉|有神)(?:的)?眼神"
_FOCUS = r"(?:面部|脸部|眼部|眼睛|双眼)(?:精准|清晰|精确)?(?:对焦|合焦|清晰)|"+FACE_SHARP_CLAIM.pattern
_RELAX = r"慵懒|松弛|悠然"
_TOUCH = r"(?:指尖|食指|手指|手部|手).{0,12}(?:触|放在|抵|贴)(?:在|着)?(?:下嘴唇|下唇|嘴唇|唇部|唇)"
_HAIR_STILL = r"(?:静止|纹丝不动|不飘动|不扬起|整齐贴服|禁止风吹|无风)"
_ASYM = r"非对称|不对称|斜向构图|对角线构图"
_DIRECTIONAL_LIGHT = r"伦勃朗(?:式)?光|侧光|侧上方|斜侧光|侧逆光|从画面一侧.{0,12}照亮"
_SIDE_LIGHT = _DIRECTIONAL_LIGHT + r"|单一主光|单光源|高反差明暗"
_METAL = r"金属(?:发饰|饰品|配饰|雕花|纹理)|金属质感|雕花金属|金属材质"
_CLOTH = r"丝绸|丝缎|绸缎|织物|布料|衣料|衣襟|刺绣|棉麻|褶皱"
_HAIR_TEXTURE = r"发丝|长发|头发|发梢"
_COOL = r"低饱和|冷色调|冷调|冷灰|暗调|冷色"
_MONO = r"纯黑白|黑白(?:纪实|摄影|人像|灰阶|画面|风格)|灰度影像|无局部彩色|单色灰阶"
_FLOWERS = r"繁花|花朵|花瓣|花卉|花枝"
_EDGE = r"画(?:面)?(?:边缘|边侧|缘)|画边|前景"
_RED_HAZE = r"暗红(?:色)?(?:的)?雾(?:感|气)?|红色(?:的)?雾(?:感|气)?|红朦雾感|红雾"
_WARM = r"暖色|暖铜|暖金|暖黄|红色|暗红"
# Entire local exclusion clauses, rather than substring negation over unrelated facts.
_EXCLUDE_PREFIX = r"(?:不要|不许|禁止|避免|排除|不得|别|勿|不能|无)(?:任何|所有|再|出现|使用|添加|显示|拍到|拍摄|展示|看见|露出|让|保留|表现|佩戴)*"
_EXCLUDE_SUFFIX = r"(?:不入画|不要入画|不出现|不要出现|不可见|不显示|出画|在画外)"
_FORBIDDEN = {
    "hair": r"头发|发丝|长发|发梢",
    "wind": r"风|风动|风吹头发|风吹发丝|吹动发丝|吹动头发|头发飘动|发丝飘动",
    "sharp": r"锐利眼神|锐利的眼神|凌厉眼神|有神眼神",
    "touch": r"触唇|触碰下唇|指尖触唇|触摸嘴唇",
    "asym": r"非对称构图|不对称构图|斜向构图|对角线构图",
    "pose": r"慵懒姿态|慵懒|松弛姿态",
    "slant": r"斜射阳光|阳光斜射",
    "metal": r"金属|金属发饰|金属饰品|发饰|头饰|饰品|首饰|配饰",
    "cloth": r"衣料|衣襟|服装|刺绣|织物",
    "flowers": _FLOWERS,
    "red": r"红色|暗红|红雾|红朦雾感|暗红雾感|红色雾感",
    "umbrella": r"伞|透明伞|雨伞|透明雨伞",
    "neon": r"霓虹|霓虹光|霓虹反光",
    "pillar": r"立柱|柱子|建筑柱列|鸟居|柱廊",
    "stair_shadow": r"阴影|投影|硬光|直射阳光|斜射阳光|阴影条纹",
}


# This is a shot-owned design choice (not an author fact). Keep the exact
# source and value together so transactions can retire or claim it.
BODY_DIAGONAL_SOURCE = "shot:director-body-diagonal"
BODY_DIAGONAL_ACTION = "迈步"


def diagonal_body_plan(scene, *, propose=False):
    """A finite, visible walking-axis alternative to a physical scene edge.

    Do not use this to infer an actual pose from a method name. The pre-shot
    route may propose a walk only in an open action slot. The final witness
    requires that action to exist and fit the chosen full-figure geometry.
    """
    from . import portrait_motion as motion
    from .author_facts import field_text
    from .actor_applicability import scene_actor_ids, stored_actor_path
    from .figure_scale import full_figure
    from .optics import is_overhead
    from .scene_context import nonphotographic_medium
    from .shot_semantics import READABLE_FULL_FIGURE_HEIGHT
    from .visual_locks import field_lock_owner
    from .fact_closure import _BACK, _FACE_ABSENT

    fields = scene.get("fields", {})
    composition = fields.get("composition", {})
    if (composition.get("value") != "对角线构图" or
            composition.get("status") not in _ACTIVE or
            str(composition.get("source", "")).startswith(("shot:", "default:", "direction:"))):
        return None
    actors = scene_actor_ids(scene)
    production = scene.get("production", {})
    if (scene.get("profile") not in (None, "portrait") or len(actors) != 1
            or nonphotographic_medium(fields) or is_overhead(fields)
            or scene.get("refs") or production.get("cast") or production.get("blocking")
            or production.get("reference_edits")):
        return None
    actor = next(iter(actors))
    path = stored_actor_path(fields, f"subjects.{actor}.action")
    prefix = path.rsplit(".", 1)[0]
    if path not in fields and prefix + ".pose" in fields:
        # A literal walking pose and an action are equivalent evidence;
        # never duplicate a supplied pose into a second action field.
        path = prefix + ".pose"
    # A body-axis design needs lower-body support and a readable torso.
    if not all(motion_part_visible(scene, actor, part) for part in ("head", "torso", "legs", "feet")):
        return None
    frame = _value(scene, "framing")
    axes = frame_axes(frame)
    if (frame is not None and (not axes or axes.body != "full"
                              or axes.body_conflict or axes.distance_conflict)):
        return None
    # Do not redirect authored joint/weight/bearing axes or explicit locks.
    for axis in ("pose", "body_orientation", "body_balance", "footwork", "interaction", "hand_gesture"):
        other = prefix + "." + axis
        if other != path and (other in fields or field_lock_owner(scene, other) or other in scene.get("prepare", [])):
            return None
    if (path in scene.get("prepare", [])
            or _BACK.search(field_text(fields, prefix + ".head_pose"))
            or _FACE_ABSENT.search(field_text(fields, prefix + ".head_pose"))
            or motion._scoped_motion_cue(scene, _BACK.pattern + "|" + _FACE_ABSENT.pattern,
                                         ("affirmed", "uncertain"))):
        return None
    # Bare walking prohibitions must be whole clauses, not a substring of
    # "不要头发飘动". Use the existing scope scanner for both author sources.
    if any(re.fullmatch(r"(?:人物|主体|她|他)?(?:" + _EXCLUDE_PREFIX + r"|不)(?:动|走|站立|站着)", clause.strip())
           for text in (scene.get("goal"), field_text(fields, "negative"))
           for _, clause, _ in scoped_clauses(text)):
        return None
    from .author_facts import STATIC_STANDING
    if (motion._scoped_motion_cue(scene, motion._WALK + r"|步伐|走动|移动|动身|行动|动作",
                                 ("negated", "uncertain"))
            or motion._scoped_motion_cue(scene, r"静止|站立不动|双脚不动|保持原地|保持不动|"+STATIC_STANDING.pattern,
                                        ("affirmed", "uncertain"))):
        return None
    row = fields.get(path)
    generated = row is not None and row.get("source") == BODY_DIAGONAL_SOURCE
    if row is None:
        if not propose or field_lock_owner(scene, path):
            return None
        # Unresolved intent never authorizes filling a pose slot.
        if motion._scoped_motion_cue(scene, r"坐|蹲|躺|跪|停步|静止|跑|跳|走|迈步|跨步|"+STATIC_STANDING.pattern,
                                    ("affirmed", "uncertain")):
            return None
        action = BODY_DIAGONAL_ACTION
        generated = True
    else:
        action = row.get("value")
        if (row.get("status") not in _ACTIVE or not isinstance(action, str)
                or not re.fullmatch(motion._WALK, motion.manner_core(action))
                or generated and (action != BODY_DIAGONAL_ACTION or field_lock_owner(scene, path))):
            return None
    if not propose:
        layout = _value(scene, "layout")
        if (not axes or axes.body != "full" or not isinstance(layout, dict)
                or not str(fields.get("layout", {}).get("source", "")).startswith("shot:")):
            return None
        own = [a for a in layout.get("anchors", []) if a.get("subject") == actor]
        if (len(own) != 1 or not full_figure(own[0]) or not own[0].get("keep", True)
                or own[0].get("id") != "figure"):
            return None
        box = own[0].get("box")
        ratio = _value(scene, "aspect_ratio")
        from .core.numeric import finite_number
        if (not isinstance(box, list) or len(box) != 4 or not all(finite_number(n) for n in box)
                or not isinstance(ratio, str) or not re.fullmatch(r"[1-9]\d*:[1-9]\d*", ratio)):
            return None
        x, y, w, h = box
        rw, rh = map(int, ratio.split(":"))
        # Fit uses the same walking envelope as actual candidate synthesis.
        _, required, _ = motion.geometry("stride", "portrait-center", rw/rh,
                                         x+w/2, y+h/2, h, "全身", True)
        forward_space = 1-x-w if x+w/2 <= .5 else x
        if (h < READABLE_FULL_FIGURE_HEIGHT or w+1e-8 < required or
                min(x, y, 1-x-w, 1-y-h) < .02 - 1e-8 or forward_space < .06 - 1e-8):
            return None
    return {"actor": actor, "path": path, "action": action, "generated": generated}


def _obj(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _value(scene: dict, path: str) -> Any:
    row = _obj(_obj(scene.get("fields")).get(path))
    return row.get("value") if row.get("status") in _ACTIVE else None


def _text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("description")
    return value if isinstance(value, str) else ""


def _affirmed(text: object, pattern: str) -> bool:
    hits = scoped_matches(text, pattern, physical_owner=True)
    if not hits or any(hit.state != "affirmed" for hit in hits):
        return False
    # Additional whole-clause guards for visual instructions whose
    # negation can be separated from the matched noun by a modifier.
    for hit in hits:
        clause = next((raw.strip() for origin, raw, _ in scoped_clauses(text)
                       if origin <= hit.start < origin + len(raw)), "")
        if re.match(r"^(?:不要|不希望|不需要|不考虑|不想|禁止|避免|不许|不得|没有|不拍|勿|别)", clause):
            return False
        if re.search(r"(?:不入画|不出现|不可见|在画外|出画)$", clause):
            return False
    return True


def _forbidden(scene: dict, key: str) -> bool:
    if key in ("touch", "wind", "metal", "flowers") and visual_exclusion(scene,key):
        return True
    pattern = _FORBIDDEN[key]
    negative = _text(_value(scene, "negative"))
    for text, typed in ((negative, True), (scene.get("goal"), False),
                        (_text(_value(scene, "framing")), False)):
        if not isinstance(text, str):
            continue
        for start, clause, uncertain in scoped_clauses(text):
            if uncertain or text[start:start+len(clause)] != clause:
                continue
            phrase = clause.strip()
            labelled = bool(re.match(r"^(?:排除项|排除|负面提示)[:：]", phrase))
            phrase = re.sub(r"^(?:排除项|排除|负面提示)[:：]\s*", "", phrase)
            name = r"(?:" + pattern + r")"
            names = name + r"(?:(?:、|和|与|及|以及)" + name + r")*"
            if (re.fullmatch(_EXCLUDE_PREFIX + names + r"(?:入画|出现|可见|显示|拍到)?", phrase)
                    or re.fullmatch(names + _EXCLUDE_SUFFIX, phrase)
                    or ((typed or labelled) and re.fullmatch(names, phrase))):
                return True
    framing = _obj(_value(scene, "framing"))
    for group in (framing, _obj(framing.get("controls"))):
        if any(isinstance(token, str) and re.fullmatch(pattern, token)
               for token in group.get("excluded", [])):
            return True
    return False


def _evidence(scene: dict, visible: dict, path: str, pattern: str | None = None) -> dict | None:
    authored, projected = _value(scene, path), _value(visible, path)
    # Exact unchanged visible values are the only witnesses for these
    # prose rules. Narrow typed projection may remove part of a field;
    # conservatively do not borrow the original unprojected prose.
    typed_sharp = (path.endswith(".gaze_expression") and pattern == _SHARP
                   and isinstance(projected,dict) and projected.get("attention") == "sharp")
    if authored is None or projected != authored or (pattern is not None and not typed_sharp and not _affirmed(_text(projected), pattern)):
        return None
    return {"path": "fields." + path + ".value", "value": deepcopy(projected)}


def _confirmed_goal(scene: dict, pattern: str) -> dict | None:
    review = _obj(_obj(scene.get("provenance")).get("intent_review"))
    goal = scene.get("goal")
    if review.get("state") != "accepted" or review.get("goal") != goal or not isinstance(goal, str):
        return None
    hits = scoped_matches(goal, pattern, physical_owner=True)
    if not hits or any(hit.state != "affirmed" for hit in hits):
        return None
    hit = hits[0]
    return {"path": "goal", "value": hit.text, "span": [hit.start, hit.end]}


# An actor ID proves ownership, not which part receives first attention.
# Only complete, widely used figure/face/eyes labels qualify for this
# particular family. Mixed or unknown fine-grained labels are not guessed.
_PORTRAIT_PRIMARY = re.compile(
    r"(?:人物|主体|主角|人像|女生|女子|女孩|女性|男生|男子|男性|访客|旅行者|"
    r"(?:人物(?:的)?|主体(?:的)?)?(?:全身|半身|上半身|大腿以上|头肩(?:近景|特写)?|"
    r"脸部(?:特写)?|面部(?:特写)?|双眼|眼睛|眼部(?:特写)?|眼神|头部))"
)


def _portrait_primary(anchor: dict | None, actor: str) -> bool:
    if anchor is None:
        return True
    if anchor.get("subject") != actor:
        return False
    labels = [anchor[key].strip() for key in ("role", "label")
              if isinstance(anchor.get(key), str) and anchor[key].strip()]
    from .portrait_motion import LABELS
    return bool(labels) and all(_PORTRAIT_PRIMARY.fullmatch(label) or label in LABELS.values() for label in labels)


def _empty() -> dict:
    return {"version": 1, "scope": "source_grounded_visual_relations_not_image_verification",
            "primary": None, "relations": [], "counts": {"ready": 0, "conditional": 0}}


_PRODUCT_GLOSS = r"光滑(?:亮釉)?|亮釉|镜面|光泽"
_PRODUCT_MATTE = r"哑光|磨砂|无釉"
_PRODUCT_LIGHT = r"柔光|漫射光|侧光|斜侧光|硬光|单一主光"
_OTHER_SURFACE = r"背景|台面|地面|墙面|桌面|衬布|倒影"
_SURFACE_NEGATIVE = r"不(?:要|许|可|应|能|得|用|是|保留|显示|出现|呈现)|避免|禁止|无高光|无反光"
_PRODUCT_SUBSTANCE = r"陶器|粗陶|陶瓷|陶|瓷器|玻璃|金属|塑料|石材|木材"
_PRODUCT_LIGHT_DIRECTION = r"(?:从)?(?:左上方|右上方|左侧|右侧|正前方|侧上方|上方)?(?:大面积|小面积)?(?:的)?"


def _product_finish(text, label, finish, *, material=False):
    """Closed, local attribution grammar, not co-occurrence of nouns.

    An exact primary object may have an adjectival finish or explicit
    subject/predicate finish. A material-only noun phrase can corroborate
    the single product, but another named item cannot.
    """
    token = re.escape(label)
    finish = r"(?:" + finish + r")"
    substance = r"(?:" + _PRODUCT_SUBSTANCE + r")"
    predicate = r"(?:表面)?(?:为|呈|是|采用|具有)"
    if material:
        pattern = (rf"(?:{finish}(?:{substance}|{token})|"
                   rf"{token}{predicate}{finish}(?:{substance})?)")
    else:
        pattern = rf"(?:{finish}{token}|{token}{predicate}{finish})"
    return bool(re.fullmatch(pattern, text.strip()) and _affirmed(text, finish))


def _product_light_bound(text, label):
    """A single unqualified light or one explicitly illuminating this item.

    No arbitrary prose, another receiver, negative illumination or background
    light can establish a physical relationship for this product.
    """
    token = re.escape(label)
    source = _PRODUCT_LIGHT_DIRECTION + r"(?:" + _PRODUCT_LIGHT + r")"
    return bool(re.fullmatch(rf"(?:{source}(?:照亮{token}|照射{token}|照在{token}(?:表面)?|投向{token})?|"
                             rf"{token}(?:表面)?受(?:到)?{source})", text.strip())
                and _affirmed(text, _PRODUCT_LIGHT))


def _product_relations(scene, visible, head, field, add):
    # A product anchor is not any vaguely named nonperson region. Require
    # product role and the literal object label in the actual product field.
    label = head.get("label", "")
    if (head.get("subject") or head.get("role") not in {"产品", "物品", "商品"}
            or label in {"产品", "物品", "商品", "主体"} or not label
            or re.search(r"[与和及、，；,;]|以及|旁边|两件|一组", label)
            or not field("product", re.escape(label))):
        return
    surface = field("product")
    material = field("material")
    light = field("light", _PRODUCT_LIGHT)
    if not material or not light or not surface or not _product_light_bound(_text(light["value"]), label):
        return
    material_text = _text(material["value"])
    product_text = _text(surface["value"])
    others = [anchor for anchor in _obj(_value(visible, "layout")).get("anchors", [])
              if isinstance(anchor, dict) and anchor.get("id") != head.get("id")
              and anchor.get("id") not in excluded_anchor_ids(scene)
              and anchor.get("role") in {"道具", "物品", "物件", "产品", "商品"}]
    # With multiple concrete receivers, a bare material or light phrase no
    # longer unambiguously belongs to the selected product.
    if others and (label not in material_text or label not in _text(light["value"])):
        return
    # No ownership transfer from a background surface or reflection.
    if any(re.search(_OTHER_SURFACE + "|" + _SURFACE_NEGATIVE, text)
           for text in (material_text, product_text)):
        return
    negative = _text(_value(scene, "negative"))
    framing = _text(_value(visible, "framing"))
    goal = scene.get("goal", "")
    if not isinstance(goal, str):
        goal = ""
    for text in (negative, framing, goal):
        # An exact product-level no-light statement defeats a generic source
        # even if the latter is active and the object is otherwise visible.
        if any(hit.state == "affirmed" for hit in scoped_matches(
                text, re.escape(label) + r"(?:表面)?(?:完全|始终)?(?:不受光|无光照|未受光|没有光照)",
                physical_owner=True)):
            return
        if text and re.search(r"高光|反光|反射|颗粒|纹理|质感|表面|釉面|" + re.escape(label),
                              text) and (text == negative or re.search(_SURFACE_NEGATIVE + r"|不入画|不可见|出画", text)):
            return
    glossy = (_product_finish(product_text, label, _PRODUCT_GLOSS)
              and _product_finish(material_text, label, _PRODUCT_GLOSS, material=True))
    matte = (_product_finish(product_text, label, _PRODUCT_MATTE)
             and _product_finish(material_text, label, _PRODUCT_MATTE, material=True))
    # Mixed finishes or additional items do not match the local syntax;
    # subregion ownership cannot be resolved by this deliberately small family.
    if glossy == matte:
        return
    witnesses = [surface, material, light, field("layout"), field("visual_priority")]
    if glossy:
        cue = "用已有光线在产品光滑表面形成可辨的高光与明暗转折，不让亮区吞没产品轮廓。"
        observation = "指出实际产品表面高光、明暗交界和可辨轮廓，核对它们与已有光线一致。"
    else:
        texture = field("texture", r"颗粒|微纹理|粗糙|细纹")
        if not texture or not re.fullmatch(
                rf"(?:{re.escape(label)}(?:表面)?(?:有|呈|为))?(?:细|微)?(?:颗粒(?:纹理)?|纹理|粗糙(?:纹理)?|细纹)",
                _text(texture["value"]).strip()):
            return
        if others and label not in _text(texture["value"]):
            return
        witnesses.append(texture)
        detail = "纹理颗粒" if _affirmed(_text(texture["value"]), "颗粒") else "纹理"
        cue = f"让已有光线的明暗层次表现产品哑光表面与原有{detail}，不磨平表面，不改变产品轮廓。"
        observation = f"指出实际产品表面的{detail}、明暗层次与可辨轮廓，核对哑光质感仍可读。"
    add("product.surface-light", "light_material", witnesses, cue, observation)


_PAIR_EYE_CLOSED = r"闭眼|闭目|合眼|闭着眼|(?:双眼|双目|眼睛|眼睑)(?:完全)?(?:闭合|紧闭|闭上|闭着)|闭上(?:双眼|眼睛)|合上(?:双眼|眼睛)"
_PAIR_MUTUAL = r"对视|互看|相互注视|互相注视|相互凝视|相互看向|看向对方|看对方|眼神交流"
_PAIR_CAMERA = r"(?:看向|看着|直视|注视|凝视|望向|看)(?:镜头|相机)"
_PAIR_FACE_PARTS = {"face", "head", "eyes", "left_eye", "right_eye"}


def _pair_text_blocks(text, *, negative=False, target_pattern):
    if not isinstance(text, str):
        return False
    # For a relation requiring both visible eye directions, a genuine but
    # unbound exclusion on the frame cannot prove both actors are observable.
    if literal_body_part_exclusions(text, negative_field=negative) & _PAIR_FACE_PARTS:
        return True
    if not negative and any(hit.state == "affirmed" for hit in scoped_matches(
            text, _PAIR_EYE_CLOSED + "|" + _PAIR_CAMERA, physical_owner=True)):
        return True
    for _, clause, uncertain in scoped_clauses(text):
        if uncertain:
            continue
        clause = clause.strip()
        excluded = (r"(?:从不|不(?:要|许|能|可|得|再|会)?|避免|禁止|无)"
                    r"(?:彼此|双方|两人|两位人物)?(?:" + target_pattern + r")")
        if re.search(excluded, clause) or (
                negative and re.fullmatch(r"(?:" + target_pattern + r")", clause)):
            return True
    return False


def _pair_relations(scene, visible, owners, anchors, head, field, add):
    # Only explicitly typed gaze of two separately declared visible actors.
    # Free prose or adjacent figures cannot authorize a new interaction.
    if not all(any(row.get("subject") == actor and row.get("role") in
                   {"人物", "主体", "面部", "眼睛", "头肩"} for row in anchors.values())
               for actor in owners):
        return
    interaction = field("interaction")
    if not interaction:
        return
    relation = _obj(interaction["value"])
    targets = _obj(relation.get("gaze_targets"))
    if set(relation.get("participants", [])) != owners or set(targets) != owners:
        return
    a, b = sorted(owners)
    mutual = targets == {a: "subject:" + b, b: "subject:" + a}
    target = targets.get(a)
    shared_object = (isinstance(target, str) and target.startswith("object:")
                     and targets.get(b) == target)
    if mutual:
        if head.get("subject") not in owners or head.get("role") not in {"人物", "主体", "面部", "眼睛", "头肩"}:
            return
        if not _PORTRAIT_PRIMARY.fullmatch(head["label"]):
            return
    elif shared_object:
        layout = _obj(_value(visible, "layout"))
        bindings = _obj(_obj(layout.get("controls")).get("bindings"))
        # The primary object anchor itself binds the exact typed gaze target;
        # an identical label elsewhere is not sufficient ownership.
        if (head.get("subject") or bindings.get(head["id"]) != target
                or head.get("role") not in {"道具", "物件", "物品", "产品", "商品"}
                or not head.get("label") or head["label"] in
                {"道具", "物件", "物品", "产品", "商品", "背景", "前景", "远景", "场景", "空间", "主体"}):
            return
    else:
        return
    if any(not motion_part_visible(s, actor, part) for s in (scene, visible)
           for actor in owners for part in ("left_eye", "right_eye")):
        return
    axes = frame_axes(_value(visible, "framing"))
    if axes and (axes.body_conflict or axes.distance_conflict or axes.distance in {"远景", "全景"}):
        return
    pattern = _PAIR_MUTUAL if mutual else (
        r"(?:看向|看着|观察|注视|凝视|望向|看)" + re.escape(head["label"]))
    if any(_pair_text_blocks(text, negative=negative, target_pattern=pattern)
           for text, negative in ((_text(_value(scene, "negative")), True),
                                  (_text(_value(scene, "framing")), False),
                                  (_text(_value(scene, "interaction")), False),
                                  (scene.get("goal"), False))):
        return
    witnesses = [interaction, field("layout"), field("visual_priority")]
    for actor in (a, b):
        gaze = field(stored_actor_path(scene["fields"], f"subjects.{actor}.gaze"))
        if not gaze or _obj(gaze["value"]).get("target") != targets[actor]:
            return
        blocking = _obj(_obj(scene.get("production")).get("blocking"))
        blocked_gaze = _obj(_obj(_obj(blocking.get("actors")).get(actor)).get("gaze"))
        extra = blocked_gaze.get("target")
        if extra is not None and extra != targets[actor]:
            return
        from .face_guards import _actor_facts
        prefix = stored_actor_path(scene["fields"], f"subjects.{actor}.gaze").rsplit(".", 1)[0]
        if _actor_facts(scene["fields"], prefix, blocked_gaze,
                        f"production.blocking.actors.{actor}.gaze")["closed_eyes"]:
            return
        if any(_pair_text_blocks(_text(_value(scene, prefix + "." + axis)),
                                 target_pattern=pattern)
               for axis in ("pose", "head_pose", "gaze", "expression", "gaze_expression",
                            "eyelids", "interaction", "action")):
            return
        witnesses.append(gaze)
    if mutual:
        add("actors.mutual-gaze", "interaction", witnesses,
            "保留两位人物已声明的相互视线关系，让眼睛方向各自可读，保持原有第一阅读点，不把另一位人物变成无关背景。",
            "分别指出两位人物实际视线的方向与所指对象，核对相互注视关系和声明的第一阅读点。")
    else:
        label = head["label"]
        add("actors.shared-object-gaze", "interaction", witnesses,
            f"保留两位人物各自指向{label}的已声明视线，使共同观察对象和两位人物的视线方向均可辨。",
            f"分别指出两位人物实际视线方向并核对是否都指向可见的{label}，以及物件第一阅读点是否保持。")


def _atlas_portrait_relations(scene, body, field, subj, part, add):
    """Only derive marks that can be read at the actual crop and pose."""
    from .portrait_cues import GROUND, WIND, DRIFT
    from .shot_semantics import LEVEL_VIEW
    frame = field("framing")
    if body == "full" and part("head") and part("left_foot") and part("right_foot"):
        from .goal_claims import goal_pieces, local_question
        ground = next(({"path": "goal", "value": token, "span": [start, start + len(token)]}
                       for start, token in goal_pieces(scene) if token in GROUND
                       and not local_question(scene["goal"], start, token)), None)
        if ground and field("layout"):
            add("camera.ground", "environment", [ground, frame, field("layout")],
                "脚底与画面下沿之间保留一段连续地面，鞋底轮廓完整。",
                "脚底和下边框之间是否还能看见地面？")
        if (composition := field("composition")) and composition["value"] == "广角环境人像":
            add("camera.wide-portrait", "environment", [composition, frame],
                "用广角展开周围空间，头和脚避开画幅角落，不把近端肢体贴近镜头。",
                "环境纵深是否清楚，人物头脚有无边缘拉伸？")
        angle = field("camera.angle")
        if angle and isinstance(angle["value"], str) and re.fullmatch(LEVEL_VIEW, angle["value"]):
            add("camera.level", "environment", [angle, frame],
                "镜头不向上或向下倾斜，保持垂直线平行，在同一画幅内收全头脚。",
                "竖线有无向上或向下汇聚，头顶和脚底是否完整？")
        weather, motion = field("weather"), field("motion")
        if (weather and motion and part("hair") and part("legs")
                and not _forbidden(scene, "hair") and not _forbidden(scene, "wind")
                and not _forbidden(scene, "cloth") and not subj("hair", _HAIR_STILL)
                and not subj("hair_style", _HAIR_STILL)):
            wind = WIND.fullmatch(_text(weather["value"]))
            drift = DRIFT.fullmatch(_text(motion["value"]))
            from .portrait_cues import drift_targets
            if (wind and drift and drift_targets(drift)=={"hair","garment"} and "裙摆" in drift["targets"]
                    and wind[1] != wind[2] == drift["direction"]):
                add("motion.wind", "motion_composition", [weather, motion, frame],
                    f"发根贴合头部，细发梢先向{drift['direction']}扬起，裙摆同向稍滞后，褶皱从腰部向下展开。",
                    "发梢与裙摆是否顺风同向，轻重两种材质的响应有无差别？")
    angle = field("camera.angle")
    if (angle and body in ("half", "full", "three_quarter") and part("head") and part("face")
            and not subj("body_orientation", "背对镜头") and not field("light", "剪影")):
        if angle["value"] == "低机位仰拍" and part("nose"):
            add("camera.low-up", "environment", [angle, frame],
                "由低处向上取景，保留下颌转折，控制鼻底露出的面积，避免近端肢体过度放大。",
                "仰角能否从下颌和肩部读出，鼻底与前景肢体是否抢眼？")
        elif angle["value"] == "高机位俯拍":
            add("camera.high-down", "environment", [angle, frame],
                "从斜上方看见头顶与肩面，额头和双肩保持自然比例，避免头部因贴近镜头而膨大。",
                "俯视角是否明确，额头是否过大、肩颈是否过度缩短？")
    if (body not in ("half", "head", "three_quarter") or not part("face")
            or subj("body_orientation", "背对镜头") or subj("head_pose", "头顶朝向镜头|后脑")
            or field("focus", "(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:虚化|失焦)")):
        return
    profile = subj("head_pose", "正侧面")
    if profile and part("nose") and part("mouth") and part("neck"):
        add("portrait.profile", "environment", [profile, frame],
            "鼻尖前留出空隙，下颌与颈部轮廓分开，背景边缘避开侧脸。",
            "鼻尖、嘴唇和下颌是否形成连续清晰的侧面轮廓？")



# A frame-derived attention cue uses a *visible carrier*, not a scene-name
# template.  Symmetric architecture offers two existing side structures;
# a window frame offers one existing local edge.  The surrounding composition
# stays fixed while the person's head and shoulders have a reason to move.
def _affordance_attention(context, side):
    """Read-time acting based on the admitted location and planned free space.

    Do not create contact targets, prop bindings or new coordinates. An
    indoor browsing context need not prescribe a lateral side in a centered
    frame; traversing/looking across other spaces requires the actual side.
    """
    if not context:
        return None
    kind, place = context["kind"], context["cue"]
    if kind == "record_shop":
        return (place+"已有陈列范围",
                f"在{place}现有陈列范围内停留，头部轻倾，视线略低沿陈列方向浏览，"
                "肩线随观察方向轻微错开，双脚稳落。")
    if not side:
        return None
    if kind == "street" and place in {"车站", "站台"}:
        return (place+"已有的通行方向",
                f"沿{place}已有通行方向，脚步刚停稳，双脚前后错开、重心落于前脚；"
                f"头部轻转向画面{side}，视线越过近处空间，肩线仍保留停步前的方向。")
    if kind in {"garden", "flower_garden"}:
        carrier = place+"植被"
        return (carrier,
                f"身体略向画面{side}的{carrier}倾近，头部微低，视线落向近处植被，"
                "重心稳落支撑脚，另一脚略偏开，保留自然的肩颈弧度。")
    if kind == "greenhouse":
        return ("近远植被层次",
                f"双脚稳定支撑，胸肩自然展开，头部略抬，视线越过近层植被落向画面{side}的较远植被，"
                "身体不跨入植被所在区域。")
    return None


def _context_attention(scene, visible, actor, axes, field, part, add, context=None):
    # Do not perform another visibility/author-fact pass on ordinary
    # shots without one of the supported, already selected methods.
    from .shot_language import METHODS
    composition = _value(visible, "composition")
    if (not isinstance(composition, str) or not axes or axes.body not in ("half","three_quarter","full")
            or axes.distance in ("远景", "全景") or axes.body_conflict or axes.distance_conflict
            or not all(part(name) for name in ("head", "face", "left_eye", "right_eye", "shoulders", "neck"))):
        return
    full = axes.body == "full"
    if not full and METHODS.get(composition) not in ("atl-04-82cdb3b49e65","atl-04-f67358ac8452"):
        return
    if full:
        from .scene_visual_effects import site_exclusion_unbound
        if site_exclusion_unbound(scene):
            return
        # An authored depth/first-reader relationship is not permission to
        # assign a different environmental attention target.
        if (any(target not in ("人物","主体","人物全身") for target in goal_primary_targets(scene.get("goal")))
                or _value(scene,"visual_priority") is not None
                or _value(scene,"depth") is not None
                and scene["fields"].get("depth",{}).get("source")!="default:atlas-quality-v1"):
            return
        from .figure_scale import full_figure
        frame = _obj(_value(visible,"layout"))
        anchors = frame.get("anchors",[])
        box = _obj(anchors[0]).get("box",[]) if len(anchors)==1 else []
        if (len(anchors)!=1 or not full_figure(anchors[0]) or not isinstance(box,list) or len(box)!=4
                or not all(type(v) in (int,float) for v in box) or box[3]<.5
                or not str(scene["fields"].get("layout",{}).get("source","")).startswith("shot:")
                or not all(part(name) for name in ("torso","left_foot","right_foot"))):
            return
    production = _obj(scene.get("production"))
    if scene.get("refs") or any(production.get(k) for k in ("cast", "blocking", "reference_edits", "timeline", "look")):
        return
    from .scene_context import nonphotographic_medium
    if nonphotographic_medium(scene["fields"]):
        return
    # Explicit current acting/attention, even unknown or not_applicable,
    # takes precedence over a proposal. The only exception is our existing
    # neutral hand-gesture default, which is not an action.
    fields = scene["fields"]
    fixed = _obj(_obj(scene.get("coherence")).get("fixed"))
    from .appearance_controls import appearance_lock_owner
    from .composition_policy import SOURCE, owned_default_value, _author_cue_evidence
    prefix = stored_actor_path(fields, f"subjects.{actor}.gaze").rsplit(".", 1)[0] + "."
    for axis in ("pose","action","interaction","gaze","gaze_expression","head_pose","body_balance",
                 "body_orientation","expression","eyelids","physiology","mouth_expression",
                 "brow_expression","cheek_expression","jaw_expression","footwork","hand_gesture"):
        path = prefix + axis
        row = _obj(fields.get(path))
        if path in fixed or appearance_lock_owner(scene,path) or row.get("locked"):
            return
        if path in fields and not (axis == "hand_gesture" and row.get("source") == SOURCE
                                   and owned_default_value(path, row.get("value"))):
            return
    # Reuse the existing bounded author-fact matcher rather than classify
    # the same scene again. Negated and uncertain cues also veto a suggestion.
    if _author_cue_evidence(scene, fields, prefix,
            {"special", "back", "offscreen", "detail", "action", "hands", "eyes",
             "mask", "gaze", "expression", "environment_first", "nonphoto"}):
        return
    # "静态" and explicitly posed/camera-facing intent do not have to be
    # stored as a facial field to stop a context-generated motion proposal.
    negative = _text(_value(scene, "negative"))
    from .author_facts import HEAD_ORIENTATION_CUE
    if any(scoped_matches(source, HEAD_ORIENTATION_CUE + r"|视线|眼神|目光|看向|注视|肩|姿态|动作|表情|神情", physical_owner=True)
           for source in (negative, scene.get("goal"))):
        return
    static = r"静态|静止|不动|正面摆拍|摆拍肖像|只看镜头|面向镜头|面对镜头|固定姿势"
    if any(scoped_matches(source, static, physical_owner=True) for source in
           (scene.get("goal"), _text(_value(scene, "style")), _text(_value(scene, "aesthetics")))):
        return
    from .portrait_cues import face_receiver_state, has_explicit_light_receiver, light_cue
    if face_receiver_state(scene, actor, visible_face=part("face")) != "visible":
        return
    # Do not change the head axis of a physical facial lighting recipe, a
    # local receiver arrangement or a deliberately hidden/defocused face.
    # An unqualified side light has no fixed left/right source, so a small
    # head movement can preserve its side incidence. A more specific side
    # recipe or structured light geometry is not ours to redirect.
    light_value = _value(scene, "light")
    if light_value is not None and not isinstance(light_value, str):
        return
    facial = light_cue(light_value) if light_value else None
    if (has_explicit_light_receiver(scene)
            or (facial and facial[0] == "side" and light_value != "侧光")
            or scoped_matches(_text(light_value), r"伦勃朗|蝴蝶光|侧光分割|正面柔光|剪影|百叶窗硬光", physical_owner=True)
            or _value(scene, "focus") is not None):
        return
    from .shot_language import method_for_frame
    # This returns the same geometric method/actual carrier shown in the
    # prompt, including exclusion and source checks. No method or carrier
    # means no new target, and no arbitrary fixed left/right.
    method = method_for_frame(visible["fields"], goal=scene.get("goal"))
    if full:
        # Reuse the current physical context and actual asymmetric frame.
        # This is a single read-time acting proposal, not an identity fact
        # or an extra scene asset; no walking route or object contact is
        # manufactured from a location name.
        from .scene_visual_effects import reader_side, _SPACE_CARRIERS, _near_curve_view
        side_info = reader_side(visible)
        side = side_info[0] if side_info else None
        kind = context["kind"] if context else None
        carrier = method.get("carrier") if method else None
        if _near_curve_view(scene) and kind == "stairs" and side:
            carrier = context["cue"]
            cue = (f"在{carrier}当前踏面短暂停留，双脚各有稳定支撑，身体略朝弧线延展的一侧转向，"
                   "视线随高处曲线自然轻抬，保持头肩与踏面边缘分开。")
        elif method and method["id"] == "atl-04-82cdb3b49e65" and carrier:
            cue = (f"视线在一侧已有的{carrier}结构上短暂停留，头部随之轻转，"
                   "双脚稳落当前支撑面，肩颈自然松开，站位不偏离中轴。")
        elif (not method or method["id"] not in {"atl-04-f67358ac8452", "atl-04-05aa77ec19ba"}) and (
                affordance := _affordance_attention(context, side)):
            carrier, cue = affordance
            if light_value == "侧光":
                cue += "保留原有侧向受光。"
        elif side and (carrier or kind in _SPACE_CARRIERS):
            if method and method["id"]=="atl-04-f67358ac8452":
                cue = (f"肩线与{carrier}开口边缘错开，身体微侧向画面{side}，视线越过近处开口边缘，"
                       "重心自然落在支撑脚，另一脚放松。")
            elif method and method["id"]=="atl-04-05aa77ec19ba":
                cue = (f"身体沿{carrier}连续边缘的方向微转，视线顺着已有线索望向画面{side}深处，"
                       "一脚稳稳支撑，另一脚放松，保持完整轮廓。")
            else:
                carrier = carrier or _SPACE_CARRIERS[kind]
                if kind in ("garden","flower_garden"):
                    carrier = context["cue"]+"植被"
                elif kind=="mountain":
                    carrier = context["cue"]+"轮廓"
                cue = (f"身体微侧向画面{side}的{carrier}，视线在该侧短暂停留，"
                       "肩线随观察方向自然错开，重心稳落支撑脚，另一脚放松。")
        elif method and method["id"] == "atl-04-05aa77ec19ba" and carrier:
            cue = (f"视线沿已有{carrier}的连续边缘向纵深方向短暂停留，头肩随之轻转，"
                   "双脚稳定接地，人物轮廓与通路边缘错开。")
        else:
            return
    elif not method or not method.get("carrier"):
        return
    elif method["id"] == "atl-04-82cdb3b49e65":
        carrier = method["carrier"]
        cue = (f"视线在一侧已有的{carrier}结构上短暂停留，头部随之轻转，双眼仍可辨，"
               "肩颈自然松开，站位不随转头偏离中轴。")
    elif method["id"] == "atl-04-f67358ac8452" and method["carrier"] in ("窗边", "窗框", "窗前", "窗畔", "落地窗"):
        carrier = method["carrier"]
        cue = ("视线自然落向已有窗面的一侧，头部随观察方向轻转，双眼仍可辨，"
               "靠窗一侧肩颈放松，不刻意朝镜头摆姿。")
    else:
        return
    if light_value == "侧光":
        cue = cue.replace("双眼仍可辨", "保留原有侧向受光，双眼仍可辨")
    witnesses = [field(path) for path in ("scene", "layout", "composition", "framing")]
    if light_value == "侧光":
        witnesses.append(field("light"))
    if not all(witnesses):
        return
    add("portrait.context-attention", "motion_composition", witnesses, cue,
        (f"核对人物朝向与已有{carrier}的空间关系、脚下支撑和完整轮廓，是否保留可辨环境。"
         if full else f"核对视线是否落在已有{carrier}的方向，头部与肩颈是否自然响应，双眼是否仍可辨，构图主轴有无保留。"))


def _select_relations(result: dict, scene: dict) -> dict:
    """One bounded selection after all eligible relations have been collected.

    Explicit goal evidence outranks derived advice. Within that tier, protect
    the named focal point, then concrete cross-element mechanisms before
    support/ambient cues. The ID is only a stable tie-break, not registration
    order. Conditional facts never spend the model-facing budget.
    """
    goal = scene.get("goal")
    primary = result["primary"]

    def rank(row):
        goal_paths = set()
        authored_paths = set()
        locked_paths = set()
        primary_witness = False
        for witness in row["evidence"]:
            path = witness["path"]
            value = _text(witness["value"])
            if path == "goal":
                goal_paths.add(path)
            elif path.startswith("fields."):
                entry = _obj(scene["fields"].get(path[7:-6]))
                source = entry.get("source")
                fixed = _obj(_obj(scene.get("coherence")).get("fixed"))
                if entry.get("locked") or path[7:-6] in fixed:
                    locked_paths.add(path)
                elif (isinstance(source, str) and source
                        and not source.startswith(("default:", "direction:", "policy:", "scene-effect:",
                                                   "shot:", "create:", "plan:"))):
                    authored_paths.add(path)
            if value:
                # Match affirmative, intact clauses, not generic word overlap
                # or a negated/quoted occurrence of a witness.
                for _, clause, uncertain in scoped_clauses(value):
                    clause = clause.strip()
                    if not uncertain and clause and _affirmed(goal, re.escape(clause)):
                        goal_paths.add(path)
                if primary and _affirmed(value, re.escape(primary)):
                    primary_witness = True
        identity = row["id"]
        direct = (row["kind"] in {"focus_gesture", "interaction"}
                  or identity == "product.surface-light"
                  or identity.startswith("light."))
        concrete = (identity.startswith("environment.") or row["kind"] == "light_material"
                    or identity.startswith("camera.")
                    or identity in {"color.edge-depth", "color.bound-haze", "focus.foreground", "motion.wind", "portrait.profile"})
        return (-len(goal_paths), not (primary_witness or (primary and direct)),
                not (direct or concrete), not locked_paths, -len(authored_paths), identity)

    ready = sorted((r for r in result["relations"] if r["status"] == "ready"), key=rank)[:_MAX_READY]
    conditional = sorted((r for r in result["relations"] if r["status"] == "conditional"), key=lambda r:r["id"])

    # One system owner for a contact's readability. Keep the hair-specific
    # occlusion instruction and retain contact advice if its principal relation
    # did not win budget. No authored field or clause is rewritten.
    selected = {r["id"]:r for r in ready}
    focus = selected.get("portrait.focus-gesture")
    hair = selected.get("portrait.hair-rhythm")
    if focus and hair and "触唇" in focus["cue"]:
        hair["cue"] = hair["cue"].replace("触唇接触点与周围轮廓清楚可辨。", "")
    # A selected named principal already owns facial shaping; keep only
    # the complementary visible-material response from the general relation.
    material = selected.get("portrait.light-material")
    if material and set(selected) & {"light.rembrandt", "light.butterfly", "light.front-soft",
                                      "light.split", "light.negative-fill", "light.side"}:
        _, _, material["cue"] = material["cue"].partition("。")
    result["relations"] = ready + conditional
    result["counts"] = {"ready": len(ready), "conditional": len(conditional)}
    return result


def _subject_key(light: dict, actor: str) -> dict | None:
    """Resolve one actual key, never borrow a background or prop's direction."""
    keys = [item for item in light.get("lights", []) if isinstance(item, dict)
            and item.get("role") == "key"]
    keys = [item for item in keys if (target := _obj(item.get("target"))).get("kind") == "scene"
            or (target.get("kind") == "subject" and target.get("id") == actor)
            or (target.get("kind") == "subjects" and actor in target.get("ids", []))]
    if len(keys) != 1:
        return None
    key = keys[0]
    azimuth, elevation = key.get("azimuth_deg"), key.get("elevation_deg")
    if type(azimuth) not in (int, float) or type(elevation) not in (int, float):
        return None
    if not (15 <= abs(azimuth) <= 105 and -60 <= elevation <= 60):
        return None
    return key



def prepare_visual_design(scene, *, policy=None, unresolved=False):
    """One ephemeral scene design for create, candidate expansion and ranking.

    Physical evidence is reused only while its source inputs remain unchanged.
    Actual first-reader/geometry and motion visibility are resolved anew for
    each selected frame, including strict compilation.
    """
    from .scene_visual_effects import prepare_scene_context
    from .composition_policy import classify_scene
    policy = policy if policy is not None else classify_scene(scene)
    physical = prepare_scene_context(scene)
    return {"physical": physical,
            "primary_targets": tuple(goal_primary_targets(scene.get("goal"))),
            "walk_space": walking_space_intent(scene, policy) if not unresolved and not physical["context"] else None}


def walking_space_intent(scene, policy):
    """A bounded walking relationship, not inferred venue furniture or action."""
    from .author_facts import WALK_ACTIVITY, manner_core
    from .portrait_motion import pose_kind
    from .optics import is_overhead
    from .default_visual_vetoes import frame_clearance_vetoes
    from .author_facts import field_text
    fields = scene.get("fields", {})
    prefix = policy.get("prefix")
    if (not prefix or policy["blocked"] or policy["role"] not in ("action", "full_figure")
            or policy["facts"]["back"] or policy["exact_scale"] is not None
            or scene.get("refs") or scene.get("production", {}).get("cast")
            or scene.get("production", {}).get("blocking")
            or is_overhead(fields) or pose_kind(fields) != "stride"
            or any(path in fields for path in ("visual_priority", "focus", prefix+"gaze",
                prefix+"body_orientation", prefix+"footwork", prefix+"body_balance", prefix+"interaction"))
            or goal_primary_targets(scene.get("goal"))):
        return None
    if {"frame_left_space","frame_right_space"} & frame_clearance_vetoes(scene).keys():
        return None
    # A plain walking verb cannot override another clause about space or
    # travel direction. Unrecognized directions remain with the author.
    if any(re.search(r"留白|留空|留边|行进方向|(?:向|朝|往)(?:画面)?[左右]|背对|迎面|朝向|走向|走来|走远", clause)
           for text in (scene.get("goal"),field_text(fields,"negative"))
           for _,clause,_ in scoped_clauses(text)):
        return None
    comp = fields.get("composition", {})
    if comp and comp != {"status":"unknown","value":None,"source":"plan:open"} and not str(comp.get("source", "")).startswith("shot:"):
        return None
    for axis in ("action", "pose"):
        path = prefix + axis
        row = fields.get(path, {})
        value = row.get("value")
        if (row.get("status") in _ACTIVE and isinstance(value, str)
                and not str(row.get("source", "")).startswith(("shot:", "default:"))
                and re.fullmatch(WALK_ACTIVITY, manner_core(value))):
            return path
    return None


def build_visual_director(scene: dict, *, visible_scene: dict | None = None) -> dict:
    """Bounded deterministic relationship plan, sharing the frame's actual projection."""
    result = _empty()
    if not isinstance(scene.get("fields"), dict):
        return result
    owners = scene_actor_ids(scene)
    profile = scene.get("profile")
    portrait = profile == "portrait" and len(owners) == 1
    product = profile == "product" and not owners
    pair = profile in {"portrait", "scene"} and len(owners) == 2
    if not (portrait or product or pair):
        return result
    visible = project_frame(scene)[0] if visible_scene is None else visible_scene
    if not owners <= scene_actor_ids(visible):
        return result
    review = _obj(_obj(scene.get("provenance")).get("intent_review"))
    # A stale or pending source receipt is not enough to turn literal prose
    # into art direction. Structured constraints still exist in the scene.
    if review and (review.get("state") != "accepted" or review.get("goal") != scene.get("goal")):
        return result

    def field(path: str, regex: str | None = None) -> dict | None:
        return _evidence(scene, visible, path, regex)

    def subj(axis: str, regex: str | None = None) -> dict | None:
        return field(stored_actor_path(scene["fields"], f"subjects.{actor}.{axis}"), regex)

    def part(name: str) -> bool:
        return motion_part_visible(scene, actor, name) and motion_part_visible(visible, actor, name)

    def add(identity: str, kind: str, witnesses: list[dict | None],
            cue: str | None, observation: str | None, reason: str | None = None) -> None:
        evidence = [w for w in witnesses if w is not None]
        # Deduplicate path/span without inventing a second evidence field.
        unique = []
        for row in evidence:
            if row not in unique:
                unique.append(row)
        status = "ready" if cue and observation else "conditional"
        if len({w["path"] for w in unique}) < (2 if status == "ready" else 1):
            return
        relation = {"id": identity, "kind": kind, "status": status,
                    "evidence": unique, "cue": cue, "observation": observation}
        if reason:
            relation["reason"] = reason
        result["relations"].append(relation)

    # Respect every actually declared first-read source. Unbound, conflicting
    # or projected-out anchors cannot authorize a competing focal relationship.
    layout = _obj(_value(scene, "layout"))
    visible_layout = _obj(_value(visible, "layout"))
    hidden_anchors = excluded_anchor_ids(scene)
    anchors = {row["id"]: row for row in visible_layout.get("anchors", [])
               if isinstance(row, dict) and isinstance(row.get("id"), str)
               and row["id"] not in hidden_anchors and isinstance(row.get("label"), str)}
    priority = _value(scene, "visual_priority")
    priority_ids, unresolved = priority_claims(priority, anchors)
    goal_ids, goal_unbound = goal_primary_resolution(scene.get("goal"), anchors)
    if goal_primary_targets(scene.get("goal")) and (goal_unbound or len(goal_ids) != 1):
        unresolved = True
    candidates = list(priority_ids[:1]) + goal_ids
    attention = layout.get("attention", [])
    if attention:
        candidates.append(attention[0])
    scene_controls = _obj(_obj(_value(scene, "scene")).get("controls"))
    duties = [row for row in scene_controls.get("element_duties", [])
              if isinstance(row, dict) and row.get("role") == "primary"]
    if duties:
        if any(not isinstance(row.get("anchor"), str) for row in duties):
            unresolved = True
        else:
            candidates.extend(row["anchor"] for row in duties)
    if (unresolved or len(set(candidates)) > 1 or
            any(identity not in anchors for identity in candidates)):
        priority_goal = None
        if goal_primary_targets(scene.get("goal")):
            from .author_facts import FIRST_READ
            priority_goal = _confirmed_goal(scene, FIRST_READ.pattern)
        add("primary.unresolved", "priority", [field("visual_priority"), field("layout"), priority_goal],
            None, None, "当前声明的第一阅读点尚未唯一对应可见目标或与现有顺序冲突，不能改指定另一重心。")
        return _select_relations(result, scene)
    head = anchors.get(candidates[0]) if candidates else None
    if head:
        result["primary"] = head["label"]
    if product or pair:
        # No portrait-style inferred focal centre. These families need an
        # explicitly visible first read with its own source receipt.
        if head and field("layout"):
            if product:
                _product_relations(scene, visible, head, field, add)
            else:
                _pair_relations(scene, visible, owners, anchors, head, field, add)
        return _select_relations(result, scene)

    actor = next(iter(owners))
    actor_primary = _portrait_primary(head, actor)

    axes = frame_axes(_value(visible, "framing"))
    close = bool(axes and not (axes.body_conflict or axes.distance_conflict)
                 and axes.distance not in {"远景", "全景"}
                 and (axes.body == "head" or axes.distance == "近景"))
    from .optics import is_overhead
    overhead = is_overhead(visible["fields"])
    from .scene_context import nonphotographic_medium
    if (actor_primary and not overhead and axes and not axes.body_conflict and not axes.distance_conflict
            and axes.distance not in ("远景", "全景") and field("framing")
            and not nonphotographic_medium(scene["fields"])):
        _atlas_portrait_relations(scene, axes.body, field, subj, part, add)
    # An actual walking action plus an admitted asymmetric complete-figure
    # box can create directional negative space with or without a known
    # venue. No invented leading line or action. Re-derive after every edit.
    from .author_facts import WALK_ACTIVITY
    from .figure_scale import full_figure
    planned_depth = _value(scene,"depth")
    if (actor_primary and head and full_figure(head) and axes and axes.body == "full" and not overhead
            and (subj("action", WALK_ACTIVITY) or subj("pose", WALK_ACTIVITY))
            and not nonphotographic_medium(scene["fields"]) and part("torso")
            and part("left_foot") and part("right_foot")
            and (not planned_depth or scene["fields"].get("depth",{}).get("source")=="default:atlas-quality-v1")
            and not (isinstance(planned_depth,str) and "不指定行进方向" in planned_depth) and field("layout")
            and field("composition") and str(scene["fields"]["composition"].get("source","")).startswith("shot:")):
        from .composition_policy import classify_scene
        if walk_path := walking_space_intent(scene, classify_scene(scene)):
            x, _, width, height = head["box"]
            left, right = x, 1-x-width
            if height >= .50 and abs(left-right) >= .08:
                side = "右" if right > left else "左"
                add("motion.walk-space", "environment", [field(walk_path), field("layout")],
                    f"人物行进方向朝画面{side}侧较宽的空间，脚步和身体朝向呼应留白。",
                    "检查较宽一侧是否留在实际行进方向前方，双脚完整且步伐自然。")
    if overhead and actor_primary and part("head") and field("framing"):
        from .optics import numeric_pitch
        optical_witness = field("camera.orientation") if numeric_pitch(visible["fields"]) is not None else None
        add("camera.overhead", "environment", [field("camera.angle"), optical_witness, field("framing")],
            "视轴垂直向下，按头肩的俯视投影组织遮挡，避免把人物压成远处的小点。" if axes and axes.body in ("half", "head") else
            "视轴垂直向下，按俯视投影处理头肩与躯干的遮挡。",
            "检查画面是否正顶拍，身体可见范围是否符合指定裁切。")
    if (not overhead and actor_primary and axes and axes.body in ("half", "head")
            and part("face") and field("scene", "窗边|窗前|窗畔")
            and field("light", "百叶窗硬光投影") and field("light", "光带避开(?:眼睛|双眼)")
            and part("left_eye") and part("right_eye")):
        add("light.blind-band", "environment", [field("scene"), field("light")],
            "窗缝亮带随面颊起伏转折，投影边缘清晰，两眼留在同一片暗部。",
            "光带是否贴合面部转折，明暗边界是否避开双眼？")
    from .portrait_cues import partial_silhouette_with_face
    partial_silhouette=bool(field("light") and partial_silhouette_with_face(_text(field("light")["value"])))
    if actor_primary and field("light", "剪影") and field("framing") and partial_silhouette:
        add("light.partial_silhouette", "environment", [field("light"),field("framing")],
            "局部剪影：用较亮背景衬出其余深暗轮廓，明确指定的受光面保留可读细节，明暗在轮廓与受光面之间自然过渡。",
            "脸部受光区与深暗轮廓是否各自可辨？")
    if actor_primary and field("light", "剪影") and field("framing") and not partial_silhouette:
        add("light.silhouette", "environment", [field("light"), field("framing")],
            "让主体暗面连成完整形状，以较亮的背景衬出朝向，避免正面补光冲淡轮廓。",
            "缩小后能否从外轮廓判断主体朝向？")
    if (actor_primary and not overhead and part("face") and (part("left_hand") or part("right_hand"))
            and (held := subj("hand_gesture", "手持"))
            and (near_focus := field("focus", r"手[里中]的.+(?:清晰|合焦|对焦)"))):
        match = re.fullmatch(r"手持(钥匙|吊坠|戒指|手机|水杯|咖啡杯|花束)", _text(held["value"]))
        if match and re.fullmatch(r"手[里中]的" + match[1] + r"(?:清晰|合焦|对焦)；(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:虚化|失焦)", _text(near_focus["value"])):
            add("focus.foreground", "color_depth", [held, near_focus],
                "把焦面放在前景物件与手指接触处，后方脸部柔化，物件轮廓与眼睛错开。",
                "物件边缘是否比后方脸部清楚，接触点是否可辨？")
    from .portrait_cues import face_receiver_state, has_explicit_light_receiver, light_cue, named_light_tokens
    from .scene_context import nonphotographic_medium
    named = field("light")
    silhouette = bool(named and not partial_silhouette and any("剪影" in token for token in named_light_tokens(named["value"])))
    visible_face = part("face")
    face_readable = (visible_face and face_receiver_state(scene, actor, visible_face=visible_face) == "visible"
                     and not silhouette)
    face = face_readable and close and not overhead
    eyes = face and part("left_eye") and part("right_eye")
    # The named recipe comes from the same #58 owner as its hard conflict
    # rules, and receives only actual visible endpoints. A named face mode
    # cannot borrow visibility from a back-facing or defocused face.
    named_frame = bool(axes and not (axes.body_conflict or axes.distance_conflict)
                       and axes.body in ("half", "head", "head_shoulders", "three_quarter")
                       and axes.distance not in ("远景", "全景"))
    body_frame = bool(axes and not (axes.body_conflict or axes.distance_conflict)
                      and axes.body in ("full", "half", "three_quarter")
                      and axes.distance not in ("远景", "全景")
                      and part("shoulders") and part("torso"))
    if actor_primary and not overhead and named and (named_frame or body_frame) and field("framing") and not nonphotographic_medium(scene["fields"]) and not has_explicit_light_receiver(scene):
        clothing = subj("clothing") if body_frame and not _forbidden(scene, "cloth") else None
        profile_pose = subj("head_pose", r"正侧面|侧脸|侧面")
        profile_visible = bool(named_frame and profile_pose and face_readable and not field(
            "focus", r"(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:虚化|失焦)"))
        profile_cue = (light_cue(named["value"], receiver="profile", include_body=body_frame,
                                 clothed=bool(clothing)) if profile_visible else None)
        face_cue = profile_cue or (light_cue(named["value"]) if named_frame else None)
        if face_cue:
            name = face_cue[0]
            if name == "rim":
                applicable = bool(axes is not None and axes.body != "head" and part("hair") and part("torso")
                                  and not _forbidden(scene, "hair") and not subj("hair", r"光头|秃头|无头发|没有头发"))
            elif name == "profile-side":
                applicable = profile_visible
            else:
                applicable = (face_readable and part("left_eye") and part("right_eye") and part("nose") and part("mouth")
                              and not subj("head_pose", r"正侧面|侧脸|侧面")
                              and not field("focus", r"(?:脸|脸部|面部)(?:在后面|在后方|在背景)?(?:虚化|失焦)"))
            if not applicable:
                face_cue = None
        body_cue = light_cue(named["value"], receiver="body", clothed=bool(clothing)) if body_frame and not face_cue and not silhouette else None
        if cue := face_cue or body_cue:
            name, instruction, observation = cue
            add("light." + name, "environment", [named, field("framing"),
                profile_pose if name == "profile-side" else None,
                clothing if body_cue or name == "profile-side" and body_frame else None], instruction, observation)
    # A named physical source alone leaves the receiver open. Use only
    # currently visible and explicitly bound surfaces for the proposed
    # picture. This is an observable design cue, not a fabricated source,
    # measured shadow map, or assignment to the main-light role.
    from .portrait_cues import source_origin_relation
    if (actor_primary and not overhead and named and (named_frame or body_frame)
            and not nonphotographic_medium(scene["fields"]) and not has_explicit_light_receiver(scene)
            and (origin:=source_origin_relation(named["value"]))):
        from .portrait_motion import local_object_capture, local_capture_protections
        witnesses=[named,field("framing")]
        clothes=body_frame and part("clothing") and not _forbidden(scene,"cloth")
        if "后" in origin["direction"]:
            surface="朝光的头肩轮廓" if body_frame else "朝光的头部轮廓"
            if clothes:
                surface+="与衣缘"
            instruction=f"让{surface}形成可辨的亮边，非受光面保留自然暗部层次。"
        elif face_readable and named_frame:
            surface="可见面颊与肩部" if body_frame else "可见面部"
            instruction=f"受光侧的{surface}沿同一光向呈现明暗过渡，背光侧保留自然层次。"
        elif body_frame:
            surface="肩臂轮廓与衣面" if clothes else "肩臂与躯干轮廓"
            instruction=f"受光侧的{surface}沿同一光向展开亮暗转折，背光轮廓清楚。"
        else:
            instruction=None
        if instruction:
            capture=local_object_capture(scene,actor) if body_frame else None
            if ("书本与阅读关系完整入画" in local_capture_protections(capture)
                    and (action:=subj("action"))):
                from .author_facts import book_turn_hands
                from .semantic_domains import pieces
                if any(book_turn_hands(token) for token,_,_ in pieces(action["value"])):
                    instruction+="书页与正在操作书页的手保持同向受光层次，避免亮面淹没手部动作。"
                else:
                    instruction+="书本受光与人物保持同一方向，书页明暗不掩盖阅读关系。"
                witnesses.append(action)
            add("light.source-origin","environment",witnesses,instruction,
                "核对已声明的光向是否与可见人物及实际阅读物的亮暗一致，暗侧是否仍可辨。"
                if len(witnesses)>2 else "核对已声明的光向与主体可见亮暗形状是否一致。")
    if actor_primary and head and not overhead and face_readable:
        # Resolve physical site once for the acting and wardrobe decisions.
        from .scene_visual_effects import context_for
        context = context_for(scene) if body_frame else None
        _context_attention(scene, visible, actor, axes, field, part, add, context)
        if (scene.get("provenance",{}).get("content_authority")!="author"
                and body_frame and context and part("clothing") and not _forbidden(scene,"cloth")
                and not nonphotographic_medium(scene["fields"])
                and not any(target not in ("人物","主体","人物全身") for target in goal_primary_targets(scene.get("goal")))
                and _value(scene,"visual_priority") is None
                and all(field(path) for path in ("scene","layout","framing"))):
            from .wardrobe_recommendations import automatic_wardrobe_cue
            if wardrobe := automatic_wardrobe_cue(scene, actor, context):
                witnesses=[field(path) for path in ("scene","layout","framing")]
                for row in wardrobe["evidence"]:
                    path=row["source"]
                    if path.startswith("fields.") and path.endswith(".value"):
                        witnesses.append(field(path[7:-6]))
                    elif path=="goal":
                        # The shared wardrobe context has already scoped this
                        # fact. Bind the exact original affirmative span, not
                        # an inferred weather type or a loose substring.
                        hits=scoped_matches(scene.get("goal"),re.escape(row["cue"]),physical_owner=True)
                        if hits and all(hit.state=="affirmed" for hit in hits):
                            hit=hits[0]
                            witnesses.append({"path":"goal","value":hit.text,"span":[hit.start,hit.end]})
                add("portrait.context-wardrobe","wardrobe_design",witnesses,
                    wardrobe["cue"],wardrobe["observation"])
    sharp = subj("gaze_expression", _SHARP) if eyes and not _forbidden(scene, "sharp") else None
    focus = field("focus", _FOCUS) if face else None
    # An explicitly different or unresolved focus is not permission to
    # substitute the eyes as an independent primary.
    if _value(visible, "focus") is not None and field("focus", _FOCUS) is None and not head:
        actor_primary = False
    gaze = sharp or focus
    pose = subj("pose", _RELAX) if close and part("shoulders") and not _forbidden(scene, "pose") else None
    gesture = subj("hand_gesture", _TOUCH) if face and part("mouth") and not _forbidden(scene, "touch") else None
    if gesture and not visual_positive(_text(gesture["value"]), "touch"):
        gesture = None
    if gesture:
        hand_text = _text(gesture["value"])
        left, right = bool(re.search("左手", hand_text)), bool(re.search("右手", hand_text))
        if not ((not right and part("left_hand")) or (not left and part("right_hand"))):
            gesture = None
    if actor_primary and gaze and (gesture or (sharp and pose)):
        if not result["primary"]:
            result["primary"] = "眼神" if sharp else "面部"
        if sharp and pose and gesture:
            cue = "慵懒姿态保持松弛，眼神依然锐利有神，虹膜与眼睑边缘清楚；触唇动作轻而清楚，作为眼神之外的细小节奏，不遮住眼睛。"
        elif gesture:
            cue = ("锐利眼神保持清楚，虹膜与眼睑边缘可辨；触唇动作作为细小的第二重节奏，接触点不被眼部重心吞没。"
                   if sharp else "面部保持清晰焦点，触唇动作保留细小的接触节奏，不遮挡面部。")
        else:
            cue = "姿态的松弛与眼神的锐利形成张力，虹膜和眼睑边缘清楚，不随慵懒姿态变得困倦。"
        add("portrait.focus-gesture", "focus_gesture", [gaze, pose if sharp else None, gesture],
            cue, "观察眼神或面部的清晰性、已声明的姿态或触唇动作是否各自可辨，并说明它们的视觉主次。")

    # Use the same affirmative physical fact as the conflict gate. A broad
    # identity hairstyle must not override separately declared current motion.
    hair_witnesses = [w for axis in ("hair", "hair_style") if (w := subj(axis))]
    hair = next((w for w in hair_witnesses if visual_positive(_text(w["value"]), "wind")), None)
    moving_hair = hair is not None
    if not hair:
        hair = next((w for w in hair_witnesses if visual_positive(_text(w["value"]), "hair_shape")), None)
    asym = field("composition", _ASYM) if not _forbidden(scene, "asym") else None
    if (actor_primary and close and part("hair") and hair and not _forbidden(scene, "hair")
            and not _forbidden(scene, "wind") and not _affirmed(_text(hair["value"]), _HAIR_STILL)
            and subj("hair_style", _HAIR_STILL) is None and subj("hair", _HAIR_STILL) is None
            and (asym or gesture or pose)):
        secondary = "眼神" if sharp else "面部" if focus else None
        if moving_hair:
            cue = ("保留发丝原有的动势，让发丝与不对称构图形成有节奏的疏密。"
                   if asym else "让原有发丝动势与人物姿态相互呼应，保持自然的不规则节奏。")
            observation = "指出实际可见的发丝动势与构图或动作之间的节奏，并核对已声明的关键可见部位。"
        else:
            cue = ("发丝保留原有形态，让发丝轮廓与不对称构图形成有节奏的疏密。"
                   if asym else "发丝保留原有形态，与人物姿态相互呼应，形成自然的轮廓节奏。")
            observation = "指出实际可见的发丝轮廓与构图或动作之间的疏密节奏，并核对已声明的关键可见部位。"
        if secondary:
            cue += "发丝不遮住" + secondary + "。"
        if gesture:
            cue += "触唇接触点与周围轮廓清楚可辨。"
        add("portrait.hair-rhythm", "motion_composition", [hair, asym, gesture, pose, gaze],
            cue, observation)

    light = field("light", _SIDE_LIGHT)
    typed = field("light")
    key = _subject_key(_obj(typed["value"]), actor) if typed else None
    if key:
        light = typed
    elif typed and "lights" in _obj(typed["value"]):
        light = None
    if light and (effect_value("light", light["value"]) or has_explicit_light_receiver(scene)):
        light = None
    if light and not key and re.search(r"(?:背景|道具|墙面|地面|窗帘).{0,5}(?:受光|侧光)|(?:侧光|主光).{0,5}(?:只照|仅照|照亮)(?:背景|道具|墙面|地面|窗帘)", _text(light["value"])):
        light = None
    ornament = subj("ornament", _METAL) if part("accessories") and not _forbidden(scene, "metal") else None
    if ornament and not visual_positive(_text(ornament["value"]), "metal"):
        ornament = None
    cloth = (subj("garment_material", _CLOTH) or subj("clothing", _CLOTH)
             or subj("clothing_detail", _CLOTH) or subj("garment_pattern", _CLOTH))
    if not part("clothing") or _forbidden(scene, "cloth"):
        cloth = None
    # A generic face-only crop does not establish a visible garment region.
    ftext = _text(_value(visible, "framing"))
    if axes and axes.body == "head" and not _affirmed(ftext, "头肩|领口|衣襟"):
        cloth = None
    texture = subj("hair", _HAIR_TEXTURE) if part("hair") and not _forbidden(scene, "hair") else None
    if actor_primary and face and light and (ornament or cloth or texture):
        directional = bool(key or _affirmed(_text(light["value"]), _DIRECTIONAL_LIGHT))
        if key:
            from .lighting import _direction_parts
            direction, _ = _direction_parts(key["azimuth_deg"], key["elevation_deg"])
            transition = "柔和" if key.get("quality") in {"soft", "diffuse"} else "清楚"
            cue = f"现有主光从{direction}照向人物，迎光侧面颊较亮，背光侧保留{transition}明暗转折。"
        else:
            cue = ("沿已声明的光向表现脸部明暗转折，暗侧保留可辨细节。"
                   if directional else "让已有明暗反差在脸部形成清晰转折，暗侧保留可辨细节。")
        if ornament:
            cue += "金属饰品的高光保持局部、清楚，不压住脸部明暗。"
        if cloth:
            if directional and _affirmed(_text(cloth["value"]), r"丝绸|丝缎|绸缎"):
                cue += "可见丝绸受光面呈柔和延伸的光泽，与金属局部亮点区分。" if ornament else "可见丝绸受光面呈柔和延伸的光泽。"
            else:
                cue += ("可见衣料表面明暗随同一受光方向变化。"
                        if directional else "可见衣料纹理保留其原有明暗层次。")
        if texture:
            cue += "可见发束在受光侧较亮，暗侧保持发束间的层次。" if directional else "可见发丝保留原有明暗层次。"
        add("portrait.light-material", "light_material", [light, ornament, cloth, texture],
            cue, "指出脸部与各实际可见材质的受光面、暗部及高光，核对它们共享光向而仍有不同质感。")

    cool = field("palette", _COOL) or field("grading", _COOL)
    mono = any(_affirmed(_text(_value(visible, p)), _MONO) for p in ("style", "palette", "grading"))
    flowers = field("scene", _FLOWERS) if not _forbidden(scene, "flowers") else None
    if flowers and not visual_positive(_text(flowers["value"]), "flowers"):
        flowers = None
    if flowers and not (_affirmed(_text(flowers["value"]), _EDGE)
                        and not excluded_carriers(scene.get("fields", {}), scene.get("goal")) & {"树木"}):
        flowers = None
    warm = field("palette", _WARM) or field("grading", _WARM)
    red = field("post", _RED_HAZE) or field("grading", _RED_HAZE) or _confirmed_goal(scene, _RED_HAZE)
    from .post_method_contract import post_recipe_parameters
    recipes, complete = post_recipe_parameters(scene["fields"].get("post"), "ds-post-local-colour-mist")
    bound = bool(field("post") and complete and any(r.get("region") and r.get("region") != "画边可见空隙"
                                                  and "红" in str(r.get("tint")) for r in recipes))
    if bound:
        red = field("post")
    if not mono and not _forbidden(scene, "red") and red:
        # A named flower at an edge proves its own placement, not the location
        # of colored haze. Only an actual exact recipe binds that effect.
        if not bound:
            add("color.red-region", "color_depth", [red, cool, flowers], None, None,
                "已明确红雾观感，但区域尚未明确绑定；不能把画边繁花当作红雾的实际位置。")
        elif face and actor_primary and cool:
            add("color.bound-haze", "color_depth", [field("post"), cool],
                "红雾在已绑定区域保留已声明的色彩强度与浓度，渐退边界与面部清晰层次分开。",
                "指出已绑定红雾区域与面部之间的颜色分离，并确认没有全画面色罩。")
    if not mono and actor_primary and face and cool and flowers and _affirmed(_text(flowers["value"]), "虚化|模糊"):
        if not any(row["id"] == "color.bound-haze" for row in result["relations"]):
            skin = subj("skin_tone") or subj("skin_finish")
            # The global palette does not own a separately declared accent.
            # Preserve its authored strength rather than suggesting all flowers
            # become muted; even an unbound or unspecified flower hue remains
            # unspecified. Virtual depth is the actual relationship here.
            spot = any(_affirmed(_text(w["value"]), r"高饱和|鲜红|点色")
                       for w in (flowers, cool))
            colour = ("画边虚化繁花保留原有点色强度，与人物清晰面部形成虚实和色彩分离。"
                      if spot else "画边繁花维持原有配色与虚化层次，与人物清晰面部形成虚实和色彩分离。")
            if skin:
                colour += "肤色保留其自然层次。"
            add("color.edge-depth", "color_depth", [cool, flowers, skin], colour,
                "指出画边花朵、清晰面部之间的色彩与虚实层次，并说明人物细节是否仍可辨。")
    elif not mono and face and actor_primary and cool and warm and red is None and not _forbidden(scene, "red"):
        add("color.warm-cool", "color_depth", [cool, warm, subj("skin_tone")],
            "冷暖色的交界保持清楚，但不把人物肤色统一压成同一种冷色，已有暖色不夺走主体层次。",
            "指出画面中实际的冷暖关系与人物颜色层次，避免以全幅色罩代替局部色彩。")

    # Ordinary briefs: derive relations only from actual carriers/action/light.
    # Existing R3 exact scene effects already own depth and light proposals.
    night = field("scene", "雨夜|夜雨")
    umbrella = subj("action", "撑(?:开)?透明(?:雨)?伞|打透明(?:雨)?伞")
    turn = subj("head_pose", "回头|转头") or subj("action", "回头|转头")
    neon = field("light", "霓虹反光|霓虹反射")
    if (actor_primary and night and umbrella and turn and neon and part("head")
            and not _forbidden(scene, "umbrella") and not _forbidden(scene, "neon")
            and "umbrella" not in excluded_local_objects(scene["fields"], scene.get("goal"))):
        add("environment.rain-umbrella", "environment", [night, umbrella, turn, neon],
            "让透明伞的透光与已有霓虹反光相呼应，回头的人物仍清楚可辨，亮点不吞没伞缘和面部轮廓。",
            "指出透明伞上的透光或反射与回头人物轮廓之间的关系，核对主体仍清楚可辨。")

    pillar_goal = _confirmed_goal(scene, "斜射阳光穿过立柱|阳光斜穿立柱")
    pillars = field("scene", "柱廊|柱列|立柱") or (field("scene", "鸟居长廊") if pillar_goal else None)
    sunlight = field("light", "斜射阳光|阳光斜射") or pillar_goal
    if (actor_primary and pillars and sunlight and not _forbidden(scene, "pillar")
            and not excluded_carriers(scene["fields"], scene.get("goal")) & {"鸟居", "柱廊"}
            and not _forbidden(scene, "slant")
            and not night_evidence(scene)):
        add("environment.pillar-rhythm", "environment", [pillars, sunlight, subj("action", "漫步|走过|行走")],
            "立柱与斜射阳光形成交替的受光、阴影节奏，人物行动的可辨轮廓与柱列节奏保持分离。",
            "指出斜射光在柱列间的明暗节奏及人物轮廓与结构的关系。")

    # Unlike general sunlight, paired rail geometry gives a real occluder and
    # the current treads a receiver. A short authored slanted-sun brief permits
    # a light design, not an assertion of a new lamp or measured light ratio.
    from .scene_visual_effects import _near_curve_view, paired_rail_evidence, rail_aperture_evidence, weather_evidence, _RAIL_PAIR
    sunlight_text = _text(_value(scene,"light"))
    slanted_sun = re.fullmatch(r"(?P<side>(?:画面)?(?:左上方|右上方|侧上方))?(?:的)?(?:(?:明亮|强烈|温暖|午后|清晨|正午|自然)\s*)?(?:斜射阳光|阳光斜射)",sunlight_text.strip())
    if (actor_primary and part("head") and _near_curve_view(scene) and paired_rail_evidence(scene)
            and slanted_sun
            and not _forbidden(scene,"stair_shadow") and not night_evidence(scene)
            and weather_evidence(scene)["kind"] != "overcast"):
        receiver = "石阶" if field("scene",r"石质(?:旋梯|楼梯|台阶)|石砌(?:旋梯|楼梯|台阶)|石质阶面") else "阶面"
        apertures=rail_aperture_evidence(scene)
        side=slanted_sun["side"] or "侧上方"
        opposite="画面右下" if "左上" in side else "画面左下" if "右上" in side else "离开光源一侧"
        cast=(f"栏杆间隙形成的条状投影沿{opposite}延伸在扇形{receiver}上，疏密有节奏" if apertures else
              f"栏杆已有实体轮廓的投影沿{opposite}在扇形{receiver}上展开，受光面与遮挡暗面明确，不假定不存在的镂空间隙")
        observation=("核对栏杆的实际间隙与条状投影是否对应" if apertures else "核对实体栏边的投影与遮挡区域，不把不明间隙当作通光证据")
        add("environment.curve-stair-sunlight", "environment",
            [field("scene",_RAIL_PAIR),field("light","斜射阳光|阳光斜射"),field("layout"),field("camera.angle")],
            f"从{side}引入已声明的斜射阳光，让脸部受光面、衣物受光侧与{receiver}的亮面清楚，暗侧保留真实质感；{cast}，影线不切过眼睛，{receiver}高光不发白。",
            f"核对脸部及衣物的实际亮暗边界，{receiver}是否仍有纹理；{observation}，方向一致并落在阶面上。")

    coast = field("scene", "海边|海岸|海滨")
    distant = field("framing", "远景|全景")
    landmark = next((row for row in anchors.values()
                     if row.get("role") == "地标完整可辨" and row.get("label") == "灯塔"), None)
    if (coast and distant and landmark and (actor_primary or head is landmark)
            and any(row.get("subject") == actor for row in anchors.values())
            and not night_evidence(scene) and "灯塔" not in excluded_carriers(scene["fields"], scene.get("goal"))):
        backlight = field("light", "逆光")
        if backlight:
            add("environment.coastal-landmark", "environment", [coast, distant, field("layout"), backlight],
                "已有灯塔轮廓与人物共同建立海岸尺度，逆光下两者各自的轮廓保持可辨，不用单一亮面吞没远近层次。",
                "指出实际灯塔、人物与海岸的尺度关系，核对逆光下两者的轮廓仍可读。")
    window = field("scene", "窗边|窗前|窗畔|窗户|落地窗")
    reading = subj("action", "阅读|看书|读书")
    if (actor_primary and window and reading and field("light", "窗光|窗边光")
            and "窗框" not in excluded_carriers(scene["fields"], scene.get("goal"))
            and "book" not in excluded_local_objects(scene["fields"], scene.get("goal"))):
        add("environment.window-reading", "environment", [window, reading, field("light")],
            "已有窗光保持阅读动作与书页关系清楚，人物和窗边空间的明暗层次呼应，不引入额外持物姿势。",
            "指出可见阅读关系和窗边光线在人物及书页上的实际表现。")
    # These are cross-element relations, not a new claim about the
    # physical location of a light source. The actual window gaze and
    # low-key light already exist independently in the brief.
    window_gaze = subj("gaze", "望向窗外|看向窗外|注视窗外")
    side_face = subj("head_pose", "侧脸|侧面")
    existing_key = field("light", "小面积主光|有限亮区|硬光|侧光")
    if (actor_primary and face and window and window_gaze and side_face and existing_key
            and "窗框" not in excluded_carriers(scene["fields"], scene.get("goal"))):
        add("environment.window-gaze", "environment", [window, window_gaze, side_face, existing_key],
            "侧脸的明暗轮廓与望向窗外的视线互相呼应，已有亮区留住面部的细节，视线所向仍有空间。",
            "指出侧脸明暗、目光方向与窗边空间如何相互呼应；不要把窗户当作未验证的物理光源。")

    stairs = field("scene", "楼梯|阶梯|台阶")
    walking = subj("action", "走过|走路|行走|漫步")
    slant = field("light", "斜射阳光|阳光斜射") or _confirmed_goal(scene, "斜射阳光|阳光斜射")
    if (actor_primary and stairs and walking and slant and mono
            and "楼梯" not in excluded_carriers(scene["fields"], scene.get("goal"))
            and not _forbidden(scene, "slant") and not night_evidence(scene)):
        add("environment.stair-motion", "environment", [stairs, walking, slant, field("style") or field("palette")],
            "楼梯平台的受光与阴影节奏衬托走过的人物，在黑白灰阶中用轮廓明暗而不是色彩保持动作可读。",
            "指出平台实际受光、阴影以及人物行动轮廓的关系，核对黑白画面中动作清楚可辨。")

    return _select_relations(result, scene)
