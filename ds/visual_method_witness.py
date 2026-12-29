"""Finite scene-side pre/postconditions for registered visual recipes.

This is a specification witness, not a source of inferred geometry or lamps.
Only explicit anchors and affirmative literal light declarations can serve as
proof. Unknown geometry or light sources remain a review, never pixels.
"""
from __future__ import annotations

import re

from .actor_applicability import scene_actor_ids
from .author_facts import scoped_matches, field_text
from .frame_visibility import _scopes

EYE_THIRDS = "atl-04-cf9e3946d821"
EMPTY_SHOT = "atl-11-50e36abc7cc1"
PRACTICAL = "atl-05-4d25c7c404fb"
_STUDIO = frozenset((
    "atl-05-1d520a8d7878",  # butterfly light requires a named artificial key
    "atl-05-6abebc6447ca",  # split key
    "atl-05-8da5252e6c84",  # back light rig
    "atl-05-c808a8a8d8cf",  # Rembrandt key
    "atl-05-e732d82bc90e",  # physical flag
))
_FACE_NAMES = frozenset(("脸", "脸部", "面部", "人物面部", "人物脸部", "脸部特写", "面部特写", "双眼", "眼部", "眼睛"))


def visible_actors(scene):
    scopes = _scopes(scene)
    return {actor for actor in scene_actor_ids(scene) if scopes.get(actor, {}).get("mode") != "offscreen"}


def _anchors(scene):
    row = scene["fields"].get("layout", {})
    layout = row.get("value")
    if row.get("status") not in ("specified", "inherited", "variable") or not isinstance(layout, dict):
        return []
    from .frame_visibility import excluded_anchor_ids
    excluded = set(excluded_anchor_ids(scene))
    return [a for a in layout.get("anchors", []) if a["id"] not in excluded]


EYE_LINES = ("左侧纵向三分线", "右侧纵向三分线")


def opposite_eye_lines(first, second):
    """One registered principal eye position cannot be on both lines."""
    return first in EYE_LINES and second in EYE_LINES and first != second


def eye_room_conflict(scene, line):
    """The same author gaze direction used to place shot candidates.

    Only a unique visible owner and a supported explicit horizontal direction
    establish which wider half the recipe must open towards. No object,
    camera heading, negation or unknown target is turned into a direction.
    """
    if line not in EYE_LINES:
        return None
    actors = visible_actors(scene)
    if len(actors) != 1:
        return None
    actor = next(iter(actors))
    path = f"subjects.{actor}.gaze"
    fields = scene["fields"]
    row = fields.get(path, {})
    value = row.get("value") if row.get("status") in ("specified", "inherited", "variable") else None
    from .relations import explicit_gaze_target
    from .shot_language import gaze_column
    target = explicit_gaze_target(fields, path)
    column = gaze_column(target if target is not None else value)
    if column == .5:
        return None
    required = EYE_LINES[0 if column < .5 else 1]
    if opposite_eye_lines(line, required):
        return {"subject": actor, "requested": line, "required_line": required,
                "related_path": "fields." + path}
    return None


def eye_line_conflict(scene, line):
    """A line outside a declared face/eye box cannot contain that eye.

    A whole-body box alone is not a measurement of the eyes. No precise eye
    anchor is invented. A 1% frame tolerance represents the recipe's word
    '附近', not a measured pixel guarantee.
    """
    if line not in EYE_LINES:
        return None
    actors = visible_actors(scene)
    if len(actors) != 1:
        return None
    actor = next(iter(actors))
    anchors = [a for a in _anchors(scene) if a.get("subject") == actor
               and any(a.get(key) in _FACE_NAMES for key in ("role", "label"))]
    if not anchors:
        return None
    x = 1 / 3 if line.startswith("左") else 2 / 3
    # An eye-specific box narrows the witness; all declared face boxes that
    # are not proven mutually exclusive remain candidates for this one owner.
    eyes = [a for a in anchors if any(a.get(key) in {"双眼", "眼部", "眼睛"} for key in ("role", "label"))]
    boxes = eyes or anchors
    if not any(a["box"][0]-.01 <= x <= a["box"][0]+a["box"][2]+.01 for a in boxes):
        return {"subject": actor, "line": line, "anchor_ids": [a["id"] for a in boxes]}
    return None


def lead_priority_anchor(scene, inventory):
    """Resolve the existing first reader for both recommendation and review."""
    from .frame_coordination import controls_for, goal_primary_resolution, priority_claims
    row=scene["fields"].get("layout",{})
    layout=row.get("value")
    if not isinstance(layout,dict):
        return None
    anchors={a["id"]:a for a in _anchors(scene)}
    claims,unbound=goal_primary_resolution(scene.get("goal"),anchors)
    if len(claims)>1 or unbound:
        return None  # Existing independent coordination gate owns these.
    value=scene["fields"].get("visual_priority",{})
    priority,unresolved=priority_claims(value.get("value"),anchors)
    if unresolved and value.get("value") is not None:
        return None
    first=(claims or priority or layout.get("attention",[]))[:1]
    duties=[r for r in controls_for(scene).get("element_duties",[]) if r.get("role")=="primary"]
    if duties:
        if len(duties)!=1:
            return None
        duty=duties[0]
        if "anchor" in duty:
            ids=[duty["anchor"]] if duty["anchor"] in anchors else []
        else:
            ids=[a["id"] for a in inventory if a["kind"]=="layout_anchor" and not a["hidden"]
                 and a.get("binding")=="object:"+duty["object"] and a["id"] in anchors]
        if len(ids)!=1 or first and first!=ids:
            return None  # Existing coordination gate owns the explicit conflict.
        first=ids
    if not first or first[0] not in anchors:
        return None
    anchor=next((a for a in inventory if a["reference"]=="anchor:"+first[0] and not a["hidden"]),None)
    if not anchor:
        return None
    return anchor,bool(claims or priority or duties)


def lead_priority_review(scene, destination, inventory):
    """The leading-line endpoint cannot displace the existing first reader."""
    if primary:=lead_priority_anchor(scene,inventory):
        anchor, authored = primary
        expected=anchor.get("binding") or anchor["reference"]
        if expected != destination:
            return {"required_anchor":anchor["id"], "required_label":anchor["label"],
                    "requested_reference":destination,"author_primary":authored}
    return None


def scene_carrier_candidates(scene, method_id, role):
    """Use the R3 scene/role evidence as *suggestions*, never geometrical
    witnesses. The scene noun can help users name a carrier; only a declared
    typed anchor can certify an opening/line and its role.
    """
    if role not in ("line","opening"):
        return []
    from .scene_visual_effects import scene_visual_evidence
    from .shot_language import _CARRIER_PATTERNS
    pattern=_CARRIER_PATTERNS.get(method_id)
    if pattern is None:
        # A photographed container uses the same visible-opening vocabulary.
        pattern=_CARRIER_PATTERNS.get("atl-04-f67358ac8452") if role=="opening" else None
    if pattern is None:
        return []
    evidence=scene_visual_evidence(scene)
    # The director groups a compound scene (e.g. 鸟居长廊) under a single
    # component and retains its first cue. Match related declared carrier
    # nouns in the *same* affirmed clause, with their actual source spans.
    from .author_facts import remove_excluded_carriers, scoped_clauses
    text=evidence["scene_text"]
    allowed=remove_excluded_carriers(text,scene.get("fields",{}),scene.get("goal"))
    clauses=scoped_clauses(text)
    found=[]
    for hit in scoped_matches(allowed,pattern,physical_owner=True):
        if hit.state!="affirmed":
            continue
        component=next((part for part in evidence["components"] if part["state"]=="affirmed"
                        and any(origin<=hit.start<origin+len(clause)
                                and origin<=part["span"][0]<origin+len(clause)
                                for origin,clause,_ in clauses)),None)
        if component:
            found.append({**component,"cue":hit.text,"span":[hit.start,hit.end],
                          "state":"conditional","required_role":role,
                          "reason":"已声明场景元素，未证明本镜可见边线或开口；先确认载体及锚点。"})
    return found



def _authored_light_texts(scene):
    fields = scene["fields"]
    # Goal is preserved author wording (including accepted residual text).
    # Generated light proposals and directions cannot witness a physical lamp.
    texts = [scene.get("goal", ""), field_text(fields, "scene")]
    light = fields.get("light", {})
    if not str(light.get("source", "")).startswith(("default:", "direction:", "shot:", "method:")):
        texts.append(field_text(fields, "light"))
    return texts


def _affirmative(texts, cue):
    return any(span.state == "affirmed" for text in texts for span in scoped_matches(text, cue, physical_owner=True))


def light_source_review(scene, identity, params, inventory):
    """Named physical fixtures require real declarations; an abstract lighting
    resemblance is not permission to invent the pictured fixture.
    """
    texts = _authored_light_texts(scene)
    # Authored labels of explicit visible entities are also exact source names.
    labels = {o["label"] for o in inventory if o["kind"] in {"declared_object", "layout_anchor"}}
    exclusion = field_text(scene["fields"], "negative")
    if identity == PRACTICAL:
        value = params.get("visible_fixture")
        if isinstance(value, str) and (_affirmative(texts, re.escape(value)) or value in labels):
            if not re.search(re.escape(value), exclusion):
                return None
        return {"source": value, "reason": "visible_fixture_requires_affirmed_declaration"}
    if identity in _STUDIO:
        # A declared studio/rig is necessary, but not sufficient to replace
        # an affirmative natural source in a single-frame light instruction.
        natural = _affirmative(texts, r"阳光|日光|日落|日出|天光|窗光|月光")
        studio = _affirmative(texts, r"影棚|棚拍|摄影棚|主灯|柔光箱|聚光灯|哑黑旗|黑旗")
        if not studio or natural:
            return {"reason": "studio_light_requires_affirmed_compatible_source",
                    "natural_source_declared": natural, "studio_source_declared": studio}
    return None

def broad_light_role_review(scene, identity, policy):
    """Review a large visual-design change before broad recommendation.

    These are design revisions, not bans on deliberate named techniques.
    Do not let a generic ready template erase an already coherent geometric
    light relationship merely because that relationship was auto-proposed.
    """
    if not visible_actors(scene):
        return None
    next_command=["ds","recommend","SCENE.json","--method",identity,"--atlas"]
    if identity=="atl-05-64180b8145da":
        from .scene_visual_effects import specific_light
        current=scene["fields"].get("light",{})
        plan=specific_light(scene)
        if (plan and plan[0]!="structure:中心对称"
                and current.get("source")=="default:atlas-quality-v1" and current.get("value")==plan[1]):
            return {"reason":"generic_primary_replaces_joint_scene_lighting","current_light":plan[1],
                    "next_command":next_command,
                    "message":"当前地标或结构已有联合明暗设计；直接改成正面柔光会移除该受光关系。若确实要更换主光，以方法名称/编号明确选择后重新检查构图和光影协调。"}
        return None
    if identity!="atl-05-e7e9ee49d08d":
        return None
    texts=_authored_light_texts(scene)
    if _affirmative(texts,r"剪影"):
        return None
    role=(policy or {}).get("role")
    if role in {"back_view","environment_establishing"} and _affirmative(texts,r"逆光|背光"):
        return None
    return {"reason":"silhouette_changes_subject_reading","next_command":next_command,
            "message":"剪影改为轮廓优先并压暗人物正面细节，不作为普通人像默认精修；若确实需要剪影，以方法名称/编号明确选择，并确认相容的背景亮场和主体轮廓。"}
