"""Versioned, deliberately partial read-only projection of admitted author facts.

Unlike a second natural-language parser, this adapter starts only from
path-bound parser witnesses corroborated by the actual literal candidate
and its receipt. It never interprets defaults, links or unresolved clauses.
"""
from __future__ import annotations

from fractions import Fraction
from math import isfinite
import re

from .author_facts import AuthorAtom, AuthorSpan, clause_modality, leg_flex_atom, foot_support_atom, valid_foot_support_atom, BODY_KNEE_TARGETS
from .semantic_domains import field_atoms, pose_atom, location_atom, garment_atoms, physical_object, pieces
from .core.literal_text import _unquoted_characters
from .literal_polarity import literal_polarities
from .shot_semantics import camera_axes, exact_frame_axes, frame_axes, HEIGHT, directional_frame, camera_height_entails
from .typed_values import canonical_ratio, focal_number, NUMBER_TOKEN
from .portrait_cues import light_relation_atoms, valid_light_relation_atom

VERSION = "ds-semantic-facts-v1"
AXES = ("aspect_ratio","framing","camera.height","camera.pitch","camera.lens_mm",
        "camera.equivalent_focal_mm","camera.placement","camera.distance","camera.focus_distance_m","camera.yaw","camera.roll","pose","head_pose","expression","gaze","scene","clothing","hand_gesture","body_support","light.direction","light.source","light.receiver","shadow","identity.gender","gaze.target","wardrobe.color","wardrobe.garment","object","figure.frame_height","contact.support","hold","contact.pinch","contact.touch","direct.receiver","indirect.receiver","action","hair_motion","garment_motion","body_balance")
_HEIGHT = {"低":"low","高":"high","腰":"waist","胸":"chest","眼":"eye",
           "略低于腰":{"relative_to":"waist","relation":"slightly_below"},
           "略高于眼":{"relative_to":"eyes","relation":"slightly_above"},
           "高于头顶":{"relative_to":"head_top","relation":"above"}}
_ATOMS = {"微笑":"smile","camera:lens":"camera","左侧":"left","右侧":"right",
          "上方":"up","下方":"down"}


def _ratio(value):
    try:
        a,b = str(value).split(":")
        q=Fraction(int(a),int(b))
        if q > 0:
            return f"{q.numerator}:{q.denominator}"
    except (TypeError,ValueError,ZeroDivisionError):
        pass
    return None


def _pitch(axes):
    if axes.direction == "level":
        return "level"
    if axes.direction and axes.degrees is not None:
        return {"direction":axes.direction,"degrees":axes.degrees}
    return axes.direction


def _camera_atoms(text, value):
    a,b=camera_axes(text),camera_axes(value)
    if not a or not b or a.conflict or b.conflict:
        return []
    rows=[]
    # Strip a redundant field prefix only for locating a proven height
    # token. Keep the prefix as part of a standalone pitch source phrase.
    from .shot_semantics import camera_angle_offset, camera_pitch_offset
    shift=camera_angle_offset(text)
    from .shot_semantics import metric_camera_height_match, metric_height_fact
    height=re.match(HEIGHT,text[shift:]) if a.height or a.metric_height else None
    if a.metric_height and (metric := metric_camera_height_match(text)) and a.metric_height == b.metric_height:
        rows.append(("camera.height", metric_height_fact(a), *metric.span("measure"), "affirmed"))
    elif height and camera_height_entails(b.height,a.height) and a.height in _HEIGHT:
        rows.append(("camera.height",_HEIGHT[a.height],0,shift+height.end(),"affirmed"))
    start=shift+height.end() if height else 0
    start=camera_pitch_offset(text,start) if height else start
    if a.direction and _pitch(a)==_pitch(b):
        # The exact direction/angle operand starts after a proven optical
        # owner in this numeric syntax; preserve that source subspan.
        if a.degrees is not None and re.match(r"镜头向(?:上|下)(?:倾斜)?", text[start:]):
            start += 2
        rows.append(("camera.pitch",_pitch(a),start,len(text),"affirmed"))
    return rows


def _motion_atoms(text):
    from .portrait_cues import DRIFT, drift_targets
    if drift := DRIFT.fullmatch(text):
        direction={"左":"left","右":"right","前":"forward","后":"backward"}[drift["direction"]]
        # The passive predicate starts after its explicit receiver. A bare
        # predicate is not itself a motion fact; its receiver must be in the
        # same complete source/field clause.
        start=drift.start("passive") if drift["passive"] else 0
        return [(target+"_motion",direction,start,len(text)) for target in sorted(drift_targets(drift))]
    return []


def _exact_atoms(path, text, value):
    """Interpret only a complete witness. Return axis/value/local bounds/polarity."""
    from .camera_intent import camera_control, camera_control_matches
    if path in ("camera.angle","camera.distance","camera.focus_distance_m","camera.orientation"):
        control=camera_control(text)
        if control and control.path==path and camera_control_matches(control,value):
            return [(control.axis,control.canonical,0,len(text),"affirmed")]
        if path!="camera.angle":
            return []
    from .intent_planner import _label, _FRAME_PAIRS, _LENS_CLAUSE, _equivalent_lens_match
    label=_label(text)
    offset=0
    if label:
        axis,token=label
        label_match = re.fullmatch(r"([^:：]+)[:：]\s*(.*)",text)
        if not label_match or not token:
            return []
        offset=label_match.start(2) + len(label_match[2])-len(label_match[2].lstrip())
        text=token
    else:
        axis=None
    def atom(kind,canonical,start=0,end=None,polarity="affirmed"):
        return [(kind,canonical,offset+start,offset+(len(text) if end is None else end),polarity)]
    if path in ("aspect_ratio","framing"):
        pair=next((m for p in _FRAME_PAIRS if (m:=p.fullmatch(text))),None)
        token=pair["ratio" if path=="aspect_ratio" else "shot"] if pair else text
        bounds=pair.span("ratio" if path=="aspect_ratio" else "shot") if pair else (0,len(text))
        if path=="aspect_ratio":
            ratio=_ratio(canonical_ratio(token,explicit=axis=="aspect_ratio"))
            if ratio is None:
                from .delivery_contract import delivery_pixel_claim, delivery_pixel_dimensions
                if (claim := delivery_pixel_claim(token, allow_bare=True)) and (size := delivery_pixel_dimensions(claim)):
                    ratio = _ratio(f'{size["width_px"]}:{size["height_px"]}')
            from .typed_values import output_ratio_literal_match
            if output:=output_ratio_literal_match(token):
                bounds=(bounds[0]+output.start("ratio"),bounds[0]+output.end("ratio"))
            return atom(path,ratio,*bounds) if ratio and ratio==_ratio(value) else []
        shot=directional_frame(token)
        a,b=exact_frame_axes(shot[2] if shot else token),frame_axes(value)
        return atom(path,a.body,*bounds) if a and b and a.body and not b.body_conflict and a.body==b.body else []
    if path.startswith("camera."):
        equivalent=_equivalent_lens_match(text)
        lens=equivalent or re.fullmatch(_LENS_CLAUSE,text,re.I)
        if axis in ("camera.lens_mm","camera.equivalent_focal_mm") and not lens:
            lens=re.fullmatch(rf"({NUMBER_TOKEN})\s*(?:mm|毫米)?(?:定焦)?(?:镜头)?()",text,re.I)
        if path=="camera.angle":
            if label:
                from .shot_semantics import CAMERA_HEIGHT_LABELS, CAMERA_PITCH_LABELS, labeled_camera_value
                key=label_match[1].strip()
                if key in CAMERA_HEIGHT_LABELS | CAMERA_PITCH_LABELS:
                    normalized=labeled_camera_value(key,text)
                    a,b=camera_axes(normalized),camera_axes(value)
                    if a and b and not a.conflict and not b.conflict:
                        if key in CAMERA_HEIGHT_LABELS:
                            from .shot_semantics import metric_height_fact
                            if a.metric_height and a.metric_height == b.metric_height:
                                return atom("camera.height",metric_height_fact(a))
                            if camera_height_entails(b.height,a.height) and a.height in _HEIGHT:
                                return atom("camera.height",_HEIGHT[a.height])
                        if key in CAMERA_PITCH_LABELS and _pitch(a)==_pitch(b):
                            return atom("camera.pitch",_pitch(a))
                    return []
            if lens and lens[2]:
                offset+=lens.start(2)
                text=lens[2]
            return [(a,v,offset+s,offset+e,p) for a,v,s,e,p in _camera_atoms(text,value)]
        if path not in ("camera.lens_mm","camera.equivalent_focal_mm"):
            return []
        lens_path="camera.equivalent_focal_mm" if equivalent or axis=="camera.equivalent_focal_mm" else "camera.lens_mm"
        number=focal_number(lens[1]) if lens else None
        if lens and lens_path==path and type(value) in (int,float) and number is not None and number==value:
            return atom(path,number,0,lens.start(2) if lens[2] else len(text))
        return []
    if path == "light":
        if text in {part for part,_,_ in pieces(value)}:
            return [row for relation in light_relation_atoms(text) for row in atom(*relation)]
        return []
    if path == "motion":
        if text in {part for part,_,_ in pieces(value)}:
            return [row for a,v,s,e in _motion_atoms(text) for row in atom(a,v,s,e)]
        return []
    actor_axis=path.rsplit(".",1)[-1]
    if actor_axis == "footwork":
        if text in {part for part,_,_ in pieces(value)}:
            if contact:=foot_support_atom(text):
                return atom("body_support",contact)
            if flex:=leg_flex_atom(text):
                return atom("body_support",flex)
        return []
    if actor_axis in ("scene","clothing","hand_gesture"):
        return [(actor_axis,v,offset+lo,offset+hi,"affirmed") for v,lo,hi in field_atoms(actor_axis,text,value)]
    if actor_axis=="gaze":
        from .goal_claims import _gaze_literal, control_value
        from .gaze_semantics import pronoun_gaze_fact
        bound = pronoun_gaze_fact(text)
        target=bound[1] if bound and bound[2] else _gaze_literal(text)
        actual=control_value(path,{"status":"specified","value":value})
        if target is not None and target==actual:
            return atom("gaze",_ATOMS.get(target,target))
    # Verify the same exact, individual literal is present in the actual
    # field, instead of assigning every appended field value to each atom.
    if not isinstance(value,str) or text not in [s.strip() for s in re.split(r"[，,；;。]",value)]:
        return []
    if actor_axis == "expression":
        from .temporal_capture import expression_phase
        if phase:=expression_phase(text):
            return atom("expression",phase)
    if actor_axis in ("gaze","expression","negative"):
        facts=literal_polarities(text)
        if len(facts)==1:
            a,canonical,affirmed,raw=facts[0]
            if raw==text and ((actor_axis==a and affirmed) or (actor_axis=="negative" and not affirmed)):
                return atom(a,_ATOMS.get(canonical,canonical),polarity="affirmed" if affirmed else "negative")
    if actor_axis=="head_pose":
        from .author_facts import head_facing_literal
        if direction:=head_facing_literal(text):
            return atom("head_pose",direction)
    if actor_axis=="pose" and (pose:=pose_atom(text)):
        return atom("pose",pose)
    if actor_axis=="action":
        from .author_facts import walking_atom, BOOK_PAGE_TURN
        if BOOK_PAGE_TURN.fullmatch(text):
            return atom("action","turn_page")
        if gait:=walking_atom(text):
            return atom("action",gait)
    if actor_axis=="body_balance":
        from .author_facts import balance_direction_atom
        if (balance:=balance_direction_atom(text)) and balance[0] in ("weight_depth","weight_lateral","support_leg"):
            return atom("body_balance",balance[1])
    return []


def _covered(receipt,lo,hi,path):
    pos=lo
    for row in receipt.get("spans",[]):
        a,b=row["span"]
        if b<=pos:
            continue
        if a>pos or row["state"]!="structured" or path not in row["paths"]:
            return False
        pos=min(hi,b)
        if pos==hi:
            return True
    return False


def _source_atom_row(atom, text, outside, unique, owners, roster_bindings, pair_graph=None, side_roster=(), side_gaze=None):
    """Validate the parser's original witness independently of scene admission."""
    if not isinstance(atom,AuthorAtom):
        return None
    witness = atom.witness
    lo,hi = witness.start,witness.end
    if (witness.state not in ("affirmed","negated") or not 0 <= lo < hi <= len(text)
            or text[lo:hi] != witness.text or not all(i in outside for i in range(lo,hi))
            or clause_modality(witness.text)):
        return None
    if atom.axis=="identity.gender" and witness.text in ("她","他"):
        from .intent_planner import initial_locative_actor, _clause_sources
        parts=_clause_sources(text)
        initial=initial_locative_actor([part.text for part in parts])
        if (not initial or not parts or lo!=parts[0].offsets[0] or hi!=lo+1
                or initial[0]!=witness.text or atom.canonical!=("female" if witness.text=="她" else "male")):
            return None
    entity = atom.entity
    source_relation=None
    if entity is not None:
        if (entity.state != "affirmed" or not 0 <= entity.start < entity.end <= len(text)
                or text[entity.start:entity.end] != entity.text
                or not all(i in outside for i in range(entity.start,entity.end))
                or clause_modality(entity.text)):
            return None
        source_id=f"entity:{entity.start}"
        axis_path="appearance"
        if atom.axis=="gaze.target":
            graph=pair_graph
            actor=next((r for r in graph.actors if r.entity==entity),None) if graph else None
            if actor and actor.predicate==witness and actor.target==atom.target:
                target_entity=graph.target_entity(actor)
            elif (side_gaze and side_gaze==(witness,atom.target)
                  and len(side_roster)==2 and entity in tuple(r.entity for r in side_roster)):
                target_entity=next(r.entity for r in side_roster if r.entity!=entity)
            else:
                return None
            if atom.target_entity!=target_entity:
                return None
            if target_entity is not None:
                target_id=f"entity:{target_entity.start}"
                mapped=roster_bindings.get(target_id)
                canonical=f"subject:{mapped}" if atom.path is not None and mapped else target_id
                if atom.path is not None and not mapped:
                    return None
                role="live_subject"
            else:
                canonical,role="camera:lens","camera"
            if atom.canonical!=canonical or atom.object_role!=role:
                return None
            axis_path="gaze"
        elif atom.axis in ("wardrobe.color","wardrobe.garment"):
            actor=next((r for r in side_roster if r.entity==entity),None)
            if not actor or (atom.axis,atom.canonical,witness) not in actor.garment_witnesses():
                return None
            axis_path="clothing"
        elif atom.axis!="identity.gender" or not entity.start<=lo<hi<=entity.end:
            return None
        if atom.path is None:
            owner=source_id
            binding="unbound_source_entity"
        elif (atom.scope_owner in owners and roster_bindings.get(source_id)==atom.scope_owner
                and atom.path==f"subjects.{atom.scope_owner}.{axis_path}"):
            owner=atom.scope_owner
            binding="projection_unavailable"
        else:
            return None
    elif atom.path is None:
        return None
    elif atom.path=="light" and atom.axis in ("direct.receiver","indirect.receiver"):
        from .portrait_cues import scoped_source_receivers,source_receiver_values
        for relation in scoped_source_receivers(text):
            if relation["span"]!=(lo,hi):
                continue
            bound=source_receiver_values(relation,unique)
            a,b=relation["target_span"]
            if (bound==(atom.scope_owner,atom.axis,atom.canonical,atom.object_role)
                    and witness.state==("negated" if relation["negative"] else "affirmed")
                    and atom.target and (atom.target.start,atom.target.end)==(lo+a,lo+b)):
                source_relation=relation
                break
        if source_relation is None:
            return None
        owner=atom.scope_owner
        binding="projection_unavailable"
    elif (unique and atom.path==f"subjects.{unique}.hand_gesture"
          and atom.axis in ("contact.support","hold","contact.pinch","contact.touch")):
        from .semantic_domains import hand_endpoint_atoms
        target=atom.target
        if target is None or not any(
                atom.scope_owner==f"{unique}.{side}_hand" and atom.axis==axis and atom.canonical==canonical
                and atom.object_role==role and (target.start,target.end)==(lo+a,lo+b)
                for side,axis,canonical,role,(a,b) in hand_endpoint_atoms(witness.text)):
            return None
        owner=atom.scope_owner
        binding="projection_unavailable"
    elif unique and atom.path.startswith(f"subjects.{unique}."):
        owner = unique
        binding = "projection_unavailable"
    elif atom.path == "negative" and atom.scope_owner == unique and unique and witness.state == "negated":
        owner = unique
        binding = "projection_unavailable"
    elif atom.path == "layout" and atom.axis == "figure.frame_height" and unique and atom.scope_owner == unique and witness.state == "affirmed":
        owner = unique
        binding = "layout_pending"
    elif atom.path == "depth" and atom.scope_owner == "background" and witness.state == "affirmed":
        owner = "background"
        binding = "projection_unavailable"
    else:
        return None
    if atom.modality == "corrected":
        if not unique or atom.path != f"subjects.{unique}.clothing" or atom.axis not in ("wardrobe.color","wardrobe.garment"):
            return None
        # Independently verify that the exact operand is truly superseded
        # by the same shared owner/domain transaction, not an arbitrary span
        # with a plausible old color.
        from .intent_planner import _clause_sources, _wardrobe_corrections
        from .semantic_domains import wardrobe_value_atoms
        sources=_clause_sources(text)
        corrections=_wardrobe_corrections(text,sources,owners)
        verified=False
        for part in sources:
            correction=corrections.get(part.offsets[0])
            if not correction or not correction.superseded or correction.replacement_text is None:
                continue
            if any(axis==atom.axis and canonical==atom.canonical
                   and (part.offsets[a+start],part.offsets[a+stop-1]+1)==(lo,hi)
                   for a,b in correction.superseded
                   for axis,canonical,start,stop in wardrobe_value_atoms(part.text[a:b])):
                verified=True
                break
        if not verified:
            return None
        binding="superseded"
    elif atom.modality == "conditional":
        from .author_facts import conditional_arms
        from .semantic_domains import conditional_actor_atoms
        condition,scope=atom.condition,atom.condition_scope
        if (not unique or not atom.path or not atom.path.startswith(f"subjects.{unique}.")
                or condition is None or scope is None or atom.branch not in ("then","else")
                or not 0<=scope.start<=condition.start<condition.end<=lo<hi<=scope.end<=len(text)
                or text[scope.start:scope.end]!=scope.text or text[condition.start:condition.end]!=condition.text
                or not all(i in outside for i in range(scope.start,scope.end))):
            return None
        arms=conditional_arms(scope.text)
        if (not arms or not arms[atom.branch]
                or tuple(scope.start+i for i in arms.span("condition"))!=(condition.start,condition.end)):
            return None
        offset=scope.start+arms.start(atom.branch)
        if not any(axis==atom.axis and canonical==atom.canonical and (offset+a,offset+b)==(lo,hi)
                   for axis,canonical,a,b in conditional_actor_atoms(arms[atom.branch])):
            return None
        binding="condition_pending"
    elif atom.modality == "uncertain":
        from .author_facts import alternative_arms
        from .semantic_domains import conditional_actor_atoms
        scope,connector=atom.choice_scope,atom.choice_connector
        if (not unique or not atom.path or not atom.path.startswith(f"subjects.{unique}.")
                or scope is None or connector is None or atom.branch not in ("left","right")
                or not 0<=scope.start<=lo<hi<=scope.end<=len(text)
                or not scope.start<=connector.start<connector.end<=scope.end
                or text[scope.start:scope.end]!=scope.text or text[connector.start:connector.end]!=connector.text
                or not all(i in outside for i in range(scope.start,scope.end))):
            return None
        arms=alternative_arms(scope.text)
        if (not arms or tuple(scope.start+i for i in arms.span("connector"))!=(connector.start,connector.end)):
            return None
        offset=scope.start+arms.start(atom.branch)
        if not any(axis==atom.axis and canonical==atom.canonical and (offset+a,offset+b)==(lo,hi)
                   for axis,canonical,a,b in conditional_actor_atoms(arms[atom.branch])):
            return None
        binding="choice_pending"
    elif atom.modality != "asserted":
        return None
    row = {"owner":owner,"axis":atom.axis,"raw":witness.text,"span":[lo,hi],
           "canonical":atom.canonical,"polarity":"affirmed" if witness.state=="affirmed" else "negative","modality":atom.modality,
           "source":"intent:parser","lock":False,"relation":None,"path":atom.path,
           "binding":binding}
    if atom.modality=="conditional":
        row["relation"]={"condition_span":[condition.start,condition.end],"condition_raw":condition.text,
                         "branch":atom.branch,"scope_span":[scope.start,scope.end]}
    if atom.modality=="uncertain":
        row["relation"]={"kind":"alternative","branch":atom.branch,
                         "scope_span":[scope.start,scope.end],
                         "connector_span":[connector.start,connector.end],"connector_raw":connector.text}
    if entity is not None:
        row["entity"] = {"span":[entity.start,entity.end],"raw":entity.text}
    if atom.target is not None:
        target = atom.target
        if not (lo <= target.start < target.end <= hi and text[target.start:target.end] == target.text
                and target.state == "affirmed" and atom.object_role):
            return None
        row["relation"] = {"object_role":atom.object_role,"object_span":[target.start,target.end],
                           "object_raw":target.text}
        if atom.target_entity is not None:
            target_entity=atom.target_entity
            row["relation"]["target_entity"]={"raw":target_entity.text,"span":[target_entity.start,target_entity.end]}
    if source_relation is not None and "context_span" in source_relation:
        a,b=source_relation["context_span"]
        row["relation"]["source_context"]={"span":[a,b],"raw":text[a:b]}
    return row


def project(text,parsed,candidate,receipt,owners):
    """Return partial typed facts, never a claim to full semantic coverage."""
    result={"schema_version":VERSION,"scope":"partial_author_facts_not_image_verification",
            "supported_axes":list(AXES),"complete":False,"facts":[],"unprojected_facts":[]}
    fields=(candidate or {}).get("fields",{})
    receipt=receipt or {}
    outside={i for i,_ in _unquoted_characters(text)}
    unique=owners[0] if len(owners)==1 and owners[0]!="character." else None
    seen=set()
    source_parts=None
    for evidence in parsed.get("evidence",[]):
        path=evidence.get("path")
        field=fields.get(path,{})
        expected=parsed.get("fields",{}).get(path,{})
        if (not path or field.get("value")!=expected.get("value") or field.get("value") is None
                or field.get("status") not in ("specified","inherited","variable")
                or not str(field.get("source","")).startswith("intent:")):
            continue
        if path.startswith("subjects.") or path in ("negative","motion"):
            if not unique or (path not in ("negative","motion") and not path.startswith(f"subjects.{unique}.")):
                continue
            owner=unique
        elif path in ("aspect_ratio","framing","camera.angle","camera.lens_mm","camera.equivalent_focal_mm","camera.distance","camera.orientation","camera.focus_distance_m","scene","light"):
            owner="frame"
        else:
            continue
        for witness in evidence.get("_source_spans",[]):
            if (not isinstance(witness,AuthorSpan) or not (0<=witness.start<witness.end<=len(text))
                    or text[witness.start:witness.end]!=witness.text
                    or not all(i in outside for i in range(witness.start,witness.end))
                    or clause_modality(witness.text)
                    or not _covered(receipt,witness.start,witness.end,path)):
                continue
            if path.endswith((".gaze", ".hand_gesture")):
                from .gaze_semantics import BOUND_ACTOR_PRONOUN
                if BOUND_ACTOR_PRONOUN.match(witness.text):
                    from .intent_planner import _clause_sources, source_pronoun_gaze, source_pronoun_hand
                    if source_parts is None:
                        source_parts = _clause_sources(text)
                    current=next((p for p in source_parts if p.offsets[0]==witness.start and p.text==witness.text),None)
                    binder=source_pronoun_gaze if path.endswith(".gaze") else source_pronoun_hand
                    if current is None or not binder(text,source_parts,current,owners):
                        continue
            for axis,canonical,s,e,polarity in _exact_atoms(path,witness.text,field["value"]):
                if witness.state!=("affirmed" if polarity=="affirmed" else "negated"):
                    continue
                lo,hi=witness.start+s,witness.start+e
                key=(owner,axis,lo,hi,polarity)
                if (axis=="light.source" and isinstance(canonical,dict)
                        and canonical.get("kind")=="key"):
                    key += (canonical.get("receiver"),)
                if key in seen:
                    continue
                seen.add(key)
                result["facts"].append({"owner":owner,"axis":axis,"raw":text[lo:hi],"span":[lo,hi],
                    "canonical":canonical,"polarity":polarity,"modality":"asserted","source":field["source"],
                    "lock":bool(field.get("locked",False)),"relation":None,"path":path})
    # One source atom, one output row: an admitted projection or an
    # unprojected assertion. Do not erase authored facts when a scene is
    # blocked, and do not promote a source-local entity to a scene ID.
    source_atoms=parsed.get("_author_atoms", [])
    pair_graph=None
    if any(isinstance(a,AuthorAtom) and a.entity is not None and a.axis=="gaze.target" for a in source_atoms):
        from .actor_roster import explicit_pair_gaze_graph
        pair_graph=explicit_pair_gaze_graph(text)
    side_roster=()
    side_gaze=None
    if any(isinstance(a,AuthorAtom) and a.entity is not None and a.axis in ("wardrobe.color","wardrobe.garment") for a in source_atoms):
        from .actor_roster import explicit_side_roster, mutual_side_gaze
        side_roster=explicit_side_roster(text)
        side_gaze=mutual_side_gaze(text,side_roster)
    for atom in source_atoms:
        row = _source_atom_row(atom,text,outside,unique,owners,parsed.get("_roster_bindings",{}),pair_graph,side_roster,side_gaze)
        if row is None:
            continue
        key=(row["owner"],row["axis"],*row["span"],row["polarity"])
        if (row["axis"]=="light.source" and isinstance(row["canonical"],dict)
                and row["canonical"].get("kind")=="key"):
            key += (row["canonical"].get("receiver"),)
        if row["axis"] in ("direct.receiver","indirect.receiver") and row.get("relation"):
            key += tuple(row["relation"]["object_span"])
        if key in seen:
            continue
        seen.add(key)
        path = row["path"]
        field = fields.get(path,{})
        expected = parsed.get("fields",{}).get(path,{})
        if (row["modality"] == "asserted" and path is not None and path != "layout" and field.get("value") == expected.get("value")
                and field.get("value") is not None
                and field.get("status") in ("specified","inherited","variable")
                and str(field.get("source","")).startswith("intent:")
                and _covered(receipt,*row["span"],path) and candidate_value_matches(row,field)):
            row.update(source=field["source"],lock=bool(field.get("locked",False)),binding="scene_bound")
            result["facts"].append(row)
        else:
            result["unprojected_facts"].append(row)
    from .temporal_capture import has_temporal_syntax
    if unique and has_temporal_syntax(text):
        from .intent_planner import _clause_sources
        from .temporal_capture import matching_frames
        frames=[]
        for frame in matching_frames(text,_clause_sources(text),owners,fields):
            current=frame.current
            if not current or not _covered(receipt,*current.span,f"subjects.{unique}.{current.axis}"):
                continue
            frames.append({"owner":unique,"selector_span":list(frame.selector),
                           "selector_raw":text[slice(*frame.selector)],"stages":[{"raw":stage.raw,"span":list(stage.span),"axis":stage.axis,
                                      "state":"current" if stage==current else "non_current"}
                                     for stage in frame.stages]})
        if frames:
            result["temporal_frames"]=frames
    for group in ("facts","unprojected_facts"):
        result[group].sort(key=lambda row:(row["span"],row["axis"],row["owner"]))
    return result


def supports_fact(owner,axis,canonical,polarity,modality):
    """Declare v1's measurable typed subset without consulting source text."""
    if modality!="asserted" or polarity not in ("affirmed","negative"):
        return False
    if axis == "object":
        from .semantic_domains import _ENV_OBJECT_KINDS
        from .wardrobe_precision_vocabulary import _COLOR_WORDS
        kinds = set(_ENV_OBJECT_KINDS.values())
        colors = set(_COLOR_WORDS) | {"dark_green"}
        return (owner=="background" and polarity=="affirmed" and isinstance(canonical,str)
                and canonical in kinds | {f"{color}_{kind}" for color in colors for kind in kinds})
    if axis in ("wardrobe.color","wardrobe.garment"):
        from .semantic_domains import _GARMENT_KINDS
        from .wardrobe_precision_vocabulary import _COLOR_WORDS
        known = set(_COLOR_WORDS) | {"dark_green"} if axis=="wardrobe.color" else set(_GARMENT_KINDS.values())
        return (isinstance(owner,str) and bool(re.fullmatch(r"[a-z][a-z0-9_-]*",owner))
                and owner != "frame" and (polarity=="affirmed" or axis=="wardrobe.color" and polarity=="negative")
                and isinstance(canonical,str) and canonical in known)
    if axis in ("identity.gender","gaze.target"):
        if (not isinstance(owner,str) or not re.fullmatch(r"[a-z][a-z0-9_-]*",owner)
                or owner=="frame" or polarity!="affirmed" or not isinstance(canonical,str)):
            return False
        if axis=="identity.gender":
            return canonical in ("female","male")
        return canonical in ("depicted_man","depicted_woman","camera:lens") or bool(
            re.fullmatch(r"subject:[a-z][a-z0-9_-]*",canonical) and canonical!=f"subject:{owner}")
    if axis in ("action","hair_motion","garment_motion","body_balance"):
        known = ("walk","walk_forward","fast_walk","walk_along_wall","turn_page") if axis=="action" else ("left","right","forward","backward","left_leg","right_leg") if axis=="body_balance" else ("left","right","forward","backward")
        return (isinstance(owner,str) and bool(re.fullmatch(r"[a-z][a-z0-9_-]*",owner))
                and owner!="frame" and polarity=="affirmed" and isinstance(canonical,str) and canonical in known)
    if axis in ("expression","gaze","pose","head_pose","clothing","hand_gesture","body_support"):
        if not isinstance(owner,str) or not re.fullmatch(r"[a-z][a-z0-9_-]*",owner) or owner=="frame":
            return False
        if axis=="body_support":
            return polarity=="affirmed" and (valid_foot_support_atom(canonical) or canonical in ("left_leg_bent","right_leg_bent","left_leg_relaxed_bent","right_leg_relaxed_bent"))
        if axis=="expression":
            return canonical=="smile" or canonical=="smile_releasing" and polarity=="affirmed"
        if axis=="gaze":
            from .gaze_semantics import GAZE_LOCATION_TARGETS, canonical_gaze_target, known_gaze_target
            known = {_ATOMS.get(target,target) for word in GAZE_LOCATION_TARGETS
                     for target in (canonical_gaze_target(word),)}
            return isinstance(canonical,str) and (canonical in known or known_gaze_target(canonical))
        if axis=="head_pose":
            return polarity=="affirmed" and canonical=="front_to_camera"
        if axis=="clothing":
            return polarity=="affirmed" and isinstance(canonical,str) and bool(garment_atoms(canonical))
        if axis=="hand_gesture":
            return (polarity=="affirmed" and isinstance(canonical,dict)
                    and set(canonical)<= {"hand","object","contact"}
                    and canonical.get("hand") in ("left","right","both")
                    and ((canonical.get("contact") == "adjust" and canonical.get("object") in ("发丝", "头发"))
                         or (canonical.get("contact") in (None,"hold","support","pinch","touch")
                             and (canonical.get("object") in BODY_KNEE_TARGETS or canonical.get("object")=="page_corner" or physical_object(canonical.get("object")) is not None))))
        return polarity=="affirmed" and canonical in ("seated","standing","crouching","kneeling","lying","leaning")
    if owner!="frame" or polarity!="affirmed":
        return False
    if axis in ("light.direction","light.source","light.receiver","shadow"):
        return valid_light_relation_atom(axis,canonical)
    if axis=="scene":
        return isinstance(canonical,str) and location_atom(canonical) is not None
    if axis=="aspect_ratio":
        return _ratio(canonical) is not None
    if axis=="framing":
        return canonical in ("full","half","three_quarter","head","head_shoulders")
    if axis=="camera.height":
        return (canonical in tuple(_HEIGHT.values()) or isinstance(canonical,dict)
                and set(canonical) in ({"height_m"}, {"height_m","approximate"})
                and type(canonical.get("height_m")) in (int,float) and canonical["height_m"] > 0 and isfinite(canonical["height_m"])
                and canonical.get("approximate",True) is True)
    if axis=="camera.pitch":
        return canonical in ("level","up","down") or (
            isinstance(canonical,dict) and set(canonical)=={"direction","degrees"}
            and canonical["direction"] in ("up","down") and type(canonical["degrees"]) in (int,float))
    if axis in ("camera.lens_mm","camera.equivalent_focal_mm"):
        return type(canonical) in (int,float)
    from .camera_intent import camera_control_supported
    return camera_control_supported(axis,canonical)


def candidate_value_matches(fact,field):
    """Independent candidate check: the path's present value must support
    the atom. This is not permission to recover a lost source witness.
    """
    axis=fact["axis"]
    value=field.get("value")
    canonical=fact["canonical"]
    if axis in ("direct.receiver","indirect.receiver"):
        from .portrait_cues import scoped_source_receivers,source_receiver_values
        relation=fact.get("relation")
        if not isinstance(relation,dict) or fact.get("path")!="light":
            return False
        actor=canonical.split(".")[0] if isinstance(canonical,str) and "." in canonical else None
        for row in scoped_source_receivers(value,joined_field=True):
            if row["raw"]!=fact["raw"] or source_receiver_values(row,actor)!=(fact["owner"],axis,canonical,relation.get("object_role")):
                continue
            if fact.get("polarity")!=("negative" if row["negative"] else "affirmed"):
                continue
            a,b=row["target_span"]
            if relation.get("object_raw")!=row["raw"][a:b] or relation.get("object_span")!=[fact["span"][0]+a,fact["span"][0]+b]:
                continue
            context=relation.get("source_context")
            if context:
                if "context_span" not in row or value[slice(*row["context_span"])]!=context.get("raw"):
                    continue
            elif "context_span" in row:
                continue
            return True
        return False
    if axis in ("contact.support","hold","contact.pinch","contact.touch"):
        from .semantic_domains import hand_endpoint_atoms
        relation=fact.get("relation")
        if not isinstance(relation,dict) or fact.get("polarity")!="affirmed":
            return False
        raw=fact["raw"]
        path=fact.get("path","")
        if not path.startswith("subjects.") or not path.endswith(".hand_gesture"):
            return False
        owner=path.split(".")[1]
        return any(part==raw and f"{owner}.{side}_hand"==fact.get("owner")
                   and axis==kind and canonical==target and role==relation.get("object_role")
                   and relation.get("object_raw")==raw[a:b] and relation.get("object_span")==[fact["span"][0]+a,fact["span"][0]+b]
                   for part,_,_ in pieces(value) for side,kind,target,role,(a,b) in hand_endpoint_atoms(part))
    if axis == "object":
        from .semantic_domains import background_anchor
        return (fact["owner"]=="background" and fact["polarity"]=="affirmed"
                and any(part==fact["raw"] and background_anchor(part)==canonical
                        for part,_,_ in pieces(value)))
    if axis == "wardrobe.color" and fact["polarity"]=="negative":
        from .semantic_domains import wardrobe_color_exclusion
        return any(part==fact["raw"] and wardrobe_color_exclusion(part)==canonical
                   for part,_,_ in pieces(value))
    if axis in ("wardrobe.color","wardrobe.garment"):
        from .semantic_domains import wardrobe_value_atoms
        return any(kind==axis and v==canonical and part[a:b]==fact["raw"]
                   for part,_,_ in pieces(value)
                   for kind,v,a,b in wardrobe_value_atoms(part))
    if axis == "identity.gender":
        from .intent_planner import _gender_evidence
        gender = _gender_evidence(value) if isinstance(value,str) else None
        raw=fact["raw"]
        return bool(gender and gender[1]==canonical and
                    (raw in value or (raw,canonical) in (("她","female"),("他","male"))))
    if axis == "gaze.target":
        relation=fact.get("relation")
        if isinstance(relation,dict) and relation.get("object_role") in ("live_subject","camera"):
            from .actor_roster import gaze_predicate
            from .intent_planner import _gender_evidence
            raw=fact.get("raw")
            parsed=gaze_predicate(raw) if isinstance(raw,str) else None
            if not parsed:
                from .actor_roster import bound_mutual_gaze_matches
                return bound_mutual_gaze_matches(fact,value)
            if (not parsed or not isinstance(value,dict) or value.get("target")!=canonical
                    or value.get("description")!=raw or fact.get("polarity")!="affirmed"):
                return False
            kind,(a,b)=parsed
            if (relation.get("object_raw")!=raw[a:b] or relation.get("object_span")!=[fact["span"][0]+a,fact["span"][0]+b]):
                return False
            if relation["object_role"]=="camera":
                return kind=="camera" and canonical=="camera:lens" and "target_entity" not in relation
            target=relation.get("target_entity")
            owner_entity=fact.get("entity")
            if (not isinstance(target,dict) or not isinstance(owner_entity,dict) or not isinstance(target.get("raw"),str)
                    or not isinstance(owner_entity.get("raw"),str) or target.get("span")==owner_entity.get("span")):
                return False
            def exact_mention(row):
                span=row.get("span")
                return (isinstance(span,list) and len(span)==2 and all(type(i) is int for i in span)
                        and 0<=span[0]<span[1] and span[1]-span[0]==len(row["raw"]))
            if not exact_mention(target) or not exact_mention(owner_entity) or owner_entity["span"][1]!=fact["span"][0]:
                return False
            target_gender=_gender_evidence(target["raw"])
            owner_gender=_gender_evidence(owner_entity["raw"])
            return bool(target_gender and owner_gender and target_gender[1]==kind!=owner_gender[1]
                        and isinstance(canonical,str) and re.fullmatch(r"subject:[a-z][a-z0-9_-]*",canonical)
                        and canonical!=f"subject:{fact.get('owner')}")
        from .intent_planner import _depicted_target_value, _entity_scope, _represented_gaze
        raw = fact["raw"]
        relation = fact.get("relation")
        if not isinstance(value,str) or raw not in value or not isinstance(relation,dict):
            return False
        binding = _represented_gaze(raw,_entity_scope(raw))
        if not binding or relation.get("object_role") != "depicted":
            return False
        start,end = binding[1]
        return (relation.get("object_raw") == raw[start:end]
                and relation.get("object_span") == [fact["span"][0]+start,fact["span"][0]+end]
                and _depicted_target_value(raw[start:end]) == canonical)
    if axis in ("hair_motion","garment_motion"):
        return fact["polarity"]=="affirmed" and any(
            a==axis and v==canonical and part[s:e]==fact["raw"]
            for part,_,_ in pieces(value) for a,v,s,e in _motion_atoms(part))
    if axis=="aspect_ratio":
        return _ratio(value)==canonical
    if axis=="framing":
        a=frame_axes(value)
        return bool(a and not a.body_conflict and a.body==canonical)
    if axis in ("camera.height","camera.pitch"):
        a=camera_axes(value)
        from .shot_semantics import metric_height_fact
        return bool(a and not a.conflict and (canonical==((metric_height_fact(a) or _HEIGHT.get(a.height))
                                                        if axis=="camera.height" else _pitch(a))
                 or axis=="camera.height" and canonical=="high" and a.height=="高于头顶"))
    if axis in ("camera.lens_mm","camera.equivalent_focal_mm"):
        return type(value) in (int,float) and value==canonical
    return any(a==axis and v==canonical and p==fact["polarity"]
               for a,v,_,_,p in _exact_atoms(fact["path"],fact["raw"],value))


def project_layout_facts(graph, receipt, scene):
    """Admit a previously parsed numeric fact only against the delivered layout.

    Its source is the authored goal, not an invented intent-owned layout
    field. No geometry is inferred from a face box, a default or a prompt.
    """
    pending = [row for row in graph.get("unprojected_facts",[]) if row.get("axis")=="figure.frame_height"]
    if not pending:
        return []
    from .goal_claims import figure_height_claims
    from .figure_scale import full_figure
    from .global_layout_controls import layout_for_global_prompt
    from .intent_planner import _owners
    text = receipt.get("text")
    if not isinstance(text,str) or scene.get("goal") != text:
        return []
    owners = _owners(scene)
    if len(owners) != 1 or owners[0] == "character.":
        return []
    layout = scene.get("fields",{}).get("layout",{})
    if layout.get("status") not in ("specified","inherited","variable"):
        return []
    anchors = [a for a in layout_for_global_prompt(scene).get("anchors",[])
               if a.get("subject") == owners[0] and full_figure(a)
               and a.get("role") not in ("面部","人物头肩","头肩","人物上半身","人物大腿以上")]
    if len(anchors) != 1:
        return []
    height = anchors[0]["box"][3]
    claims = { (c.start,c.end):c for c in figure_height_claims(scene) if c.height is not None }
    # Source must remain in the exact goal, with no unresolved receipt rows.
    # Layout validation has already run in create; verify the literal target
    # independently here rather than granting credit from successful status.
    rows=[]
    for row in pending:
        if (row.get("path")!="layout"
                or row.get("owner")!=owners[0] or row.get("binding")!="layout_pending"
                or row.get("source")!="intent:parser" or row.get("polarity")!="affirmed"
                or row.get("modality")!="asserted"):
            continue
        span=row.get("span")
        if not isinstance(span,list) or len(span)!=2 or any(type(i) is not int for i in span):
            continue
        claim=claims.get(tuple(span))
        if (claim is None or claim.text!=row.get("raw") or claim.height!=row.get("canonical")
                or not .01 <= claim.height <= .98 or abs(height-claim.height)>.0050001):
            continue
        lo,hi=span
        position=lo
        for part in receipt.get("spans",[]):
            a,b=part["span"]
            if b<=position:
                continue
            if a>position or part["state"] not in ("retained_prose","structured") or not part.get("retained_in_goal"):
                break
            position=min(hi,b)
            if position==hi:
                break
        if position==hi:
            rows.append({**row,"binding":"layout_verified","layout_source":layout.get("source"),
                         "actual_frame_height":height})
    return rows
