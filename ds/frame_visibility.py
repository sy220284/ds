"""Explicit frame-local visibility, separate from the retained identity/cast record.

``visible`` is a requirement, never an exclusive list. Only a whole-subject
exclusion or subject_visibility opts into projection. Prose is never parsed.
"""
from __future__ import annotations

from copy import deepcopy
from .body_contacts import contact_hand_targets, PARTS as _CONTACT_PARTS
from .static_appearance import STATIC_APPEARANCE_VISIBLE_PARTS
import re

_ACTIVE = ('specified', 'inherited', 'variable')
_ACTOR = r'[a-z0-9][a-z0-9_-]{0,47}'
_FIELD = re.compile(rf'(subjects\.({_ACTOR})|character)\.([a-z_]+)\Z')
_TOKEN = re.compile(rf'(?:subject:({_ACTOR})|subjects\.({_ACTOR})|character)(?:\.([a-z_]+))?\Z')
_PARTS = {
    'face':'面部', 'eyes':'双眼', 'left_eye':'左眼', 'right_eye':'右眼',
    'brows':'眉部', 'nose':'鼻部', 'mouth':'唇部', 'hair':'头发',
    'ears':'双耳', 'left_ear':'左耳', 'right_ear':'右耳',
    'neck':'颈部', 'shoulders':'肩部', 'torso':'躯干',
    'arms':'双臂', 'left_arm':'左臂', 'right_arm':'右臂',
    'hands':'双手', 'left_hand':'左手', 'right_hand':'右手',
    'feet':'双脚', 'left_foot':'左脚', 'right_foot':'右脚',
    'cuffs':'袖口', 'left_cuff':'左袖口', 'right_cuff':'右袖口',
    'clothing':'服装', 'accessories':'配饰',
}
# Historical exact leg aliases in visible/excluded lists; they do not
# add partial-visibility schema options. Canonical groups let the shared
# token, projection and body-endpoint checks resolve the same leaves.
_LEG_CROP_LABELS = {"legs": "双腿", "left_leg": "左腿", "right_leg": "右腿"}
_LEG_CROP_PARTS = {
    "legs": {"left_leg", "right_leg"},
    "left_leg": {"left_knee", "left_foot"},
    "right_leg": {"right_knee", "right_foot"},
}
_GROUPS = {
    **_LEG_CROP_PARTS,
    'head': {'face','hair','ears'},
    'ears': {'left_ear','right_ear'},
    'face': {'eyes','left_eye','right_eye','brows','nose','mouth'},
    'eyes': {'left_eye','right_eye'}, 'hands': {'left_hand','right_hand'},
    'arms': {'left_arm','right_arm'}, 'feet': {'left_foot','right_foot'},
    'cuffs': {'left_cuff','right_cuff'},
    'clothing': {'cuffs','left_cuff','right_cuff'},
    # Exact contact-endpoint aliases. Whole arm/shoulder/torso groups cover
    # their named regions, but a forearm alone does not imply the whole arm.
    'left_arm': {'left_forearm','left_elbow'},
    'right_arm': {'right_forearm','right_elbow'},
    'shoulders': {'left_shoulder','right_shoulder'},
    'torso': {'hips','back'},
}
_AXES = {
    'face': {'face_shape','eye_shape','brow_shape','nose_shape','lip_shape',
             'iris_color','gaze','expression','gaze_expression','eyelids',
             'brow_expression','cheek_expression','mouth_expression','jaw_expression'},
    'eyes': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'left_eye': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'right_eye': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'brows': {'brow_shape','brow_expression'}, 'nose': {'nose_shape'},
    'mouth': {'lip_shape','mouth_expression'},
    'hair': {'hair','hair_style','hair_color'},
    'hands': {'hand_gesture'}, 'feet': {'footwork'},
    'clothing': {'clothing','silhouette','clothing_detail','garment_material',
                 'garment_finish','garment_pairing','garment_palette','garment_pattern'},
    'accessories': {'ornament'},
}
for axis, visible_parts in STATIC_APPEARANCE_VISIBLE_PARTS.items():
    for part in visible_parts:
        _AXES.setdefault(part, set()).add(axis)

_SKIN = {'face','eyes','left_eye','right_eye','brows','nose','mouth','neck','shoulders',
         'torso','arms','left_arm','right_arm','hands','left_hand','right_hand','feet','left_foot','right_foot'}


def visibility_schema():
    return {
        'field':'framing',
        'whole_subject_exclusion':'excluded: ["subject:<id>"] (also character for the single-subject alias)',
        'required_not_exclusive':'visible lists only required content, never hides unlisted actors or parts',
        'subject_visibility': {'<declared_subject_id>': {
            'mode':'full | offscreen | partial',
            'parts':'partial only: nonempty unique list from parts',
            'include_fields':'partial only: optional subject attribute names to include verbatim in addition to relevant fine-grained axes',
        }},
        'parts':dict(_PARTS),
        'full':'Show authored subject details; does not mandate a full-body shot.',
        'scope':'Only this frame projection. Original fields, cast, references and locks remain unchanged.',
        'unscoped_prose':'Global prose is preserved verbatim; the author must update conflicting global descriptions.',
    }


def _obj(value):
    return value if isinstance(value, dict) else {}


def _value(fields, path):
    row = _obj(fields.get(path))
    return row.get('value') if row.get('status') in _ACTIVE else None


def _subject(path):
    match = _FIELD.fullmatch(path) if isinstance(path,str) else None
    return ((match[2] or 'main'),match[3]) if match else None


def _owners(scene):
    return {subject[0] for path in _obj(scene.get('fields')) if (subject := _subject(path))}


def _token(raw, owners=()):
    match = _TOKEN.fullmatch(raw) if isinstance(raw,str) else None
    if match:
        return (match[1] or match[2] or 'main'), match[3]
    # Short body labels are recognized only for declared owners and known
    # parts: never reinterpret arbitrary dotted object IDs or labels.
    if isinstance(raw,str):
        alias = re.fullmatch(rf"({_ACTOR})\.([a-z_]+)|body:({_ACTOR}):([a-z_]+)", raw)
        if alias:
            actor,part = alias[1] or alias[3], alias[2] or alias[4]
            if (actor in owners or alias[3]) and (part in _PARTS or part in _CONTACT_PARTS or part in _LEG_CROP_LABELS):
                return actor,part
    return None


def project_part_labels(value, scene, *, names=None):
    """Translate only declared, typed framing-list body parts, never free prose."""
    if not isinstance(value, dict):
        return value
    owners = {subject[0] for path in _obj(scene.get('fields')) if (subject := _subject(path))}
    from .person_labels import actor_display_names

    names = actor_display_names(scene, fallback="人物") if names is None else names

    def label(raw):
        owner = _token(raw, owners)
        if not owner or owner[0] not in owners or owner[1] not in (_PARTS.keys() | _CONTACT_PARTS.keys() | _LEG_CROP_LABELS.keys()):
            return raw
        actor, part = owner
        name = names.get(actor, '人物 ' + actor)
        return name + '的' + _PARTS.get(part,_CONTACT_PARTS.get(part,_LEG_CROP_LABELS.get(part,part)))

    projected = deepcopy(value)
    for container in (projected, _obj(projected.get('controls'))):
        for key in ('visible', 'excluded'):
            if isinstance(container.get(key), list):
                container[key] = [label(raw) for raw in container[key]]
    return projected


def _expand(parts):
    out=set(parts)
    pending=list(out)
    while pending:
        added=_GROUPS.get(pending.pop(),set())-out
        out.update(added)
        pending.extend(added)
    return out


def _covers(parts, required):
    """A group requirement may be met by every declared child, not only its label."""
    expanded = _expand(parts)
    if required in expanded:
        return True
    # Only bilateral groups are exhausted by their two named children.
    # Cuffs do not imply an entire outfit; listed face features do not imply
    # the rest of the face merely because no finer schema keys exist for it.
    if required in {'eyes', 'ears', 'hands', 'arms', 'feet', 'cuffs', 'legs'}:
        return _GROUPS[required] <= expanded
    return False


def _overlaps(parts, excluded):
    """Excluding a group also excludes any of its explicitly visible children."""
    return any(part == excluded or (part != "head" and bool(_expand([part]) & _expand([excluded])))
               for part in parts)


def _lists(framing, key):
    return [*(framing.get(key,[]) if isinstance(framing.get(key),list) else []),
            *(_obj(framing.get('controls')).get(key,[]) if isinstance(_obj(framing.get('controls')).get(key),list) else [])]


def _scopes(scene):
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    scopes=deepcopy(_obj(framing.get('subject_visibility')))
    owners = _owners(scene)
    for token in _lists(framing,'excluded'):
        owner=_token(token, owners)
        if owner and owner[1] is None:
            scopes[owner[0]]={'mode':'offscreen'}
    return scopes


def _hidden_anchor_ids(layout, hidden):
    bindings = _obj(_obj(layout.get('controls')).get('bindings'))
    targets = {f'subject:{actor}' for actor in hidden}
    anchors = layout.get('anchors')
    if not isinstance(anchors, list):
        return set()
    return {a['id'] for a in anchors if isinstance(a, dict) and isinstance(a.get('id'), str)
            and ((isinstance(a.get('subject'), str) and a['subject'] in hidden)
                 or (isinstance(bindings.get(a['id']), str) and bindings[a['id']] in targets))}


def excluded_anchor_ids(scene):
    """Use the same subject projection and exact entity bindings as the prompt."""
    from .global_layout_controls import _bindings, _structure, _token_anchors

    fields, layout, anchors, _, _, controls = _structure(scene)
    framing = _obj(_value(fields, 'framing'))
    hidden = {actor for actor, spec in _scopes(scene).items() if _obj(spec).get('mode') == 'offscreen'}
    excluded = _hidden_anchor_ids(layout, hidden)
    bindings = _bindings(anchors, controls)
    for token in _lists(framing, 'excluded'):
        excluded.update(_token_anchors(token, anchors, bindings))
    return excluded


def validate_frame_visibility(scene):
    from .core.scene_contract import _SUBJECT_ATTRS

    fields=_obj(scene.get('fields'))
    raw_framing = _value(fields, 'framing')
    if not isinstance(raw_framing, dict):
        return []
    framing = raw_framing
    owners={subject[0] for path in fields if (subject:=_subject(path))}
    raw=framing.get('subject_visibility',{})
    issues=[]
    def error(path,message):
        issues.append({'severity':'error','code':'FRAME_VISIBILITY_CONFLICT','path':path,'message':message})
    path='fields.framing.value.subject_visibility'
    if not isinstance(raw,dict):
        error(path,'按已声明人物 ID 填写逐镜可见性对象。');raw={}
    for actor,spec in raw.items():
        loc=f'{path}.{actor}'
        if actor not in owners:
            error(loc,'逐镜可见性只能指向已声明人物。')
        if not isinstance(spec,dict) or set(spec)-{'mode','parts','include_fields'} or not isinstance(spec.get('mode'),str) or spec['mode'] not in {'full','offscreen','partial'}:
            error(loc,'填写 full、offscreen 或 partial 模式；partial 可声明 parts 与 include_fields。');continue
        if spec['mode']=='partial':
            parts=spec.get('parts')
            if not isinstance(parts,list) or not parts or any(not isinstance(p,str) or p not in _PARTS for p in parts) or len(set(parts))!=len(parts):
                error(loc+'.parts','partial 需要非空、无重复的已知可见部位。')
            included=spec.get('include_fields',[])
            if not isinstance(included,list) or any(not isinstance(p,str) or p not in _SUBJECT_ATTRS for p in included) or len(set(included))!=len(included):
                error(loc+'.include_fields','只填写当前人物的属性名，不允许另一人物路径或全局字段。')
        elif set(spec)-{'mode'}:
            error(loc,'parts 与 include_fields 仅用于 partial 模式。')
    for key in ('visible','excluded'):
        nested=_obj(framing.get('controls'))
        if key in nested and (not isinstance(nested[key],list) or any(not isinstance(x,str) or not x.strip() for x in nested[key])):
            error('fields.framing.value.controls.'+key,'使用非空标识字符串组成的列表。')
        for token in _lists(framing,key):
            owner=_token(token, owners)
            if owner and owner[0] not in owners:
                error('fields.framing.value.'+key,'人物可见性标识指向了未声明人物。')
    if issues:
        return issues
    scopes=_scopes(scene)
    def declared_parts(key):
        return {decoded for token in _lists(framing,key)
                if (decoded := _token(token, owners)) and
                (decoded[1] in _PARTS or decoded[1] in _CONTACT_PARTS or decoded[1] in _LEG_CROP_LABELS)}
    visible_parts, excluded_parts = declared_parts('visible'),declared_parts('excluded')
    for actor,part in sorted(visible_parts):
        if any(owner == actor and _overlaps([part], other) for owner,other in excluded_parts):
            label=_PARTS.get(part,_CONTACT_PARTS.get(part,_LEG_CROP_LABELS.get(part,part)))
            error('fields.framing.value.visible',
                  f'人物 {actor} 的必入画部位 {label} 与出画部位重叠。')
    for token in _lists(framing,'excluded'):
        owner=_token(token, owners)
        if not owner:continue
        actor,part=owner
        declared=raw.get(actor,{})
        if part is None and declared.get('mode') in {'full','partial'}:
            error(path+'.'+actor,'人物不能同时声明入画与整人出画。')
        if part and declared.get('mode')=='partial' and _overlaps(declared['parts'], part):
            error(path+'.'+actor,'同一部位不能同时列为唯一可见范围与出画。')
    for token in _lists(framing,'visible'):
        owner=_token(token, owners)
        if not owner:continue
        actor,part=owner; spec=scopes.get(actor,{})
        if spec.get('mode')=='offscreen':
            error('fields.framing.value.visible','整人出画与其自身或局部必入画冲突。')
        elif part and spec.get('mode')=='partial' and (part in _PARTS or part in _CONTACT_PARTS or part in _LEG_CROP_LABELS) and not _covers(spec['parts'], part):
            error('fields.framing.value.visible','必入画部位超出已声明的唯一可见范围。')
    for actor,aliases,parts in required_ear_items(scene):
        if (aliases & {token for token in _lists(framing,'excluded') if isinstance(token,str)} or
                not any(ear_part_visible(scene,actor,part,explicit_item=True) for part in parts)):
            error('fields.framing.value.visible',
                  f'人物 {actor} 的必入画耳饰与明确出画范围冲突。')
    # Historical unextended layout anchors are normally projected away with
    # their hidden actor. An explicit stable visible anchor request is
    # different: dropping it would silently discard an authored requirement.
    layout = _obj(_value(fields, 'layout'))
    if 'controls' not in layout:
        hidden = {actor for actor, spec in scopes.items() if spec.get('mode') == 'offscreen'}
        hidden_anchors = _hidden_anchor_ids(layout, hidden)
        visible_anchors = {token.removeprefix('anchor:') for token in _lists(framing, 'visible')
                           if isinstance(token, str) and token.startswith('anchor:')}
        explicit_hidden = {owner[0] for token in _lists(framing, 'excluded')
                           if (owner := _token(token, owners)) and owner[1] is None}
        conflicts = sorted(visible_anchors & _hidden_anchor_ids(layout, explicit_hidden))
        if conflicts:
            # Legacy author include/exclude contradictions historically
            # surface through layout preflight with this exact diagnostic.
            # Keep that contract while blocking earlier at strict validation.
            labels = {a['id']: a['label'] for a in layout['anchors']
                      if isinstance(a, dict) and a.get('id') in conflicts and isinstance(a.get('label'), str)}
            names = '、'.join(labels.get(name, name) for name in conflicts)
            issues.append({'severity':'error','code':'LAYOUT_CONTROL_VISIBILITY_CONFLICT',
                           'path':'fields.framing.value.excluded',
                           'message':f'「{names}」同时被要求入画保留和出画。','anchor_ids':conflicts})
        if visible_anchors & (hidden_anchors-set(conflicts)):
            error('fields.framing.value.visible', '整人出画与其明确指定的布局锚点必入画冲突。')
    # New/nested spellings must not bypass the established typed layout contract.
    # Ordinary top-level excluded already went through that validator unchanged.
    canonical = deepcopy(scene)
    canonical_framing = canonical['fields']['framing']['value']
    for key in ('visible','excluded'):
        values = list(dict.fromkeys(_lists(framing,key)))
        if key == 'excluded':
            values += [f'subject:{actor}' for actor,spec in scopes.items()
                       if spec.get('mode') == 'offscreen' and f'subject:{actor}' not in values]
        if values:
            canonical_framing[key] = values
    if canonical_framing != framing:
        from .global_layout_controls import validate_global_layout
        issues.extend(validate_global_layout(canonical))
    return issues


def _allowed(spec):
    parts=set(spec.get('parts',[]))
    axes=set(spec.get('include_fields',[]))
    for part in parts:
        axes.update(_AXES.get(part,()))
    if parts & _SKIN:
        axes.update(('skin_tone','skin_finish'))
    return axes


def subject_part_visible(scene, actor, part):
    """False only for a part explicitly outside the authored frame."""
    spec = _scopes(scene).get(actor, {})
    if spec.get('mode') == 'offscreen':
        return False
    framing = _obj(_value(_obj(scene.get('fields')), 'framing'))
    if any(owner and owner[0] == actor and owner[1] and _overlaps([part], owner[1])
           for token in _lists(framing, 'excluded') if (owner := _token(token, _owners(scene)))):
        return False
    return spec.get('mode') != 'partial' or _covers(spec.get('parts', []), part)



# Narrow body-crop evidence for checks involving the complete figure or a
# particular motion endpoint. This is not general prose projection: it only
# interprets independently scoped exact part exclusions for a unique physical
# actor. The retained source scene, cast and authored unknowns are unchanged.
_BODY_CROP_LABELS = {
    "左手": {"left_hand"}, "右手": {"right_hand"}, "双手": {"hands"},
    "手": {"hands"}, "手部": {"hands"}, "双臂": {"arms"}, "手臂": {"arms"},
    "左臂": {"left_arm"}, "右臂": {"right_arm"},
    "脚": {"feet"}, "脚尖": {"feet"}, "鞋尖": {"feet"}, "脚部": {"feet"}, "足部": {"feet"}, "双脚": {"feet"}, "两脚": {"feet"},
    "左脚": {"left_foot"}, "右脚": {"right_foot"}, "左足": {"left_foot"}, "右足": {"right_foot"},
    "左膝": {"left_knee"}, "右膝": {"right_knee"}, "双膝": {"left_knee","right_knee"},
    "膝盖": {"left_knee","right_knee"}, "膝部": {"left_knee","right_knee"},
    "左腿": {"left_leg"}, "右腿": {"right_leg"}, "双腿": {"legs"}, "腿": {"legs"},
    "腿部": {"legs"}, "下肢": {"legs"},
    "躯干": {"torso"}, "背部": {"back"}, "臀部": {"hips"},
    "脸": {"face"}, "面部": {"face"}, "脸部": {"face"}, "面颊": {"face"},
    "脸颊": {"face"}, "腮部": {"face"}, "头": {"head"}, "头顶": {"head"}, "头部": {"head"},
    "双眼": {"eyes"}, "眼睛": {"eyes"}, "左眼": {"left_eye"}, "右眼": {"right_eye"},
    "双耳": {"ears"}, "耳部": {"ears"}, "左耳": {"left_ear"}, "右耳": {"right_ear"},
    "嘴": {"mouth"}, "嘴部": {"mouth"}, "嘴唇": {"mouth"}, "唇部": {"mouth"},
    "颈部": {"neck"}, "肩部": {"shoulders"},
}
_BODY_CROP_NAMES = "|".join(sorted(_BODY_CROP_LABELS, key=len, reverse=True))
_BODY_CROP_LIST = r"(?:" + _BODY_CROP_NAMES + r")(?:(?:、|和|与|及|以及)(?:" + _BODY_CROP_NAMES + r"))*"
_BODY_CROP_EXCLUSION = re.compile(
    r"(?:(?:不要|禁止|避免|排除|不许|不得|别|勿|无)(?:再|出现|拍到|拍摄|拍|显示|让)?\s*"
    r"(?P<a>"+_BODY_CROP_LIST+r")(?:入画|进入画面|出现(?:在画面(?:中|里))?|在画面(?:中|里)出现|可见)?|"
    r"(?P<b>"+_BODY_CROP_LIST+r")(?:完全|都|均)?(?:(?:不要|禁止|不得|不许|不)(?:入画|出现|显示|可见|拍到)|出画|在画外)|"
    r"(?:不拍到|不拍|不显示|不出现)(?P<c>"+_BODY_CROP_LIST+r"))"
)


def literal_body_part_exclusions(text, *, negative_field=False):
    """Exact body-crop clauses only; reusable within an authored motion field."""
    from .author_facts import scoped_clauses
    hidden = set()
    for _, clause, question in scoped_clauses(text):
        if question:
            continue
        clause = clause.strip()
        labelled = bool(re.match(r"^(?:排除项|排除|负面提示)[:：]", clause))
        clause = re.sub(r"^(?:排除项|排除|负面提示)[:：]\s*", "", clause)
        clause = re.sub(r"^(?:人物|主体)(?:的)?", "", clause)
        exclusion = _BODY_CROP_EXCLUSION.fullmatch(clause)
        token = (exclusion["a"] or exclusion["b"] or exclusion["c"]) if exclusion else None
        if token is None and (negative_field or labelled) and re.fullmatch(_BODY_CROP_LIST, clause):
            token = clause
        if token:
            for label in re.split(r"以及|、|和|与|及", token):
                hidden.update(_BODY_CROP_LABELS[label])
    return _expand(hidden)



_BODY_REQUIRED = re.compile(
    r"(?:(?:人物|主体)(?:的)?)?(?:(?:必须|务必|须|要)(?:看见|保留|拍到)(?:完整)?(?P<a>"+_BODY_CROP_LIST+r")|"
    r"(?P<b>"+_BODY_CROP_LIST+r")(?:必须|务必|须)(?:完整)?(?:入画|可见|出现)|"
    r"(?P<c>"+_BODY_CROP_LIST+r")(?:不能|不得|不许)(?:裁掉|裁去|裁切掉))"
)


def _extent_excludes(axes, part):
    lower={"feet","left_foot","right_foot","legs","left_leg","right_leg","left_knee","right_knee","hips"}
    return bool(axes and not axes.body_conflict and (
        axes.body in {"half","head","head_shoulders"} and part in lower
        or axes.body=="three_quarter" and part in {"feet","left_foot","right_foot"}
        or axes.body=="head" and part in {"torso","back"}))


def literal_extent_conflicts(fields, goal, *, words=None):
    """Compare only explicit, current-frame body extent and part witnesses."""
    from .fact_closure import _clauses
    from .shot_semantics import frame_axes, exact_frame_axes
    from .author_facts import field_text
    words=_clauses(goal) if words is None else words
    shots=[(w,axes) for w in words if (axes:=exact_frame_axes(w)) and axes.body]
    current=field_text(fields,"framing")
    if (axes:=frame_axes(_value(fields,"framing"))) and axes.body:
        shots.append((current or str(_value(fields,"framing")),axes))
    results=[]
    for word in words+_clauses(field_text(fields,"negative")):
        hidden=literal_body_part_exclusions(word)
        match=_BODY_REQUIRED.fullmatch(word)
        required=set()
        if match:
            for label in re.split(r"以及|、|和|与|及",match["a"] or match["b"] or match["c"]):
                required.update(_BODY_CROP_LABELS[label])
        for witness, axes in shots:
            if axes.body=="full" and hidden & {"head","torso","feet","left_foot","right_foot","legs","left_leg","right_leg"}:
                results.append((witness,word))
            elif any(_extent_excludes(axes,p) for p in required):
                results.append((witness,word))
    return results


def explicit_body_part_exclusions(scene, actor):
    """Return exact hidden-part evidence; absence is not a visibility proof.

    Typed exclusions use the established actor aliases and group hierarchy.
    An unowned literal applies only to the unique declared subject and may
    not be borrowed from a question, quotation, or unrelated visual cue.
    Whole-subject projection is handled separately by the visibility scope.
    """
    from .author_facts import field_text

    fields = _obj(scene.get("fields"))
    framing = _obj(_value(fields, "framing"))
    owners = _owners(scene)
    hidden = {part for token in _lists(framing, "excluded")
              if (decoded := _token(token, owners)) and decoded[0] == actor and (part := decoded[1])}
    if owners == {actor}:
        for text, negative_field in ((field_text(fields, "negative"), True),
                                     (scene.get("goal"), False),
                                     (field_text(fields, "framing"), False)):
            hidden.update(literal_body_part_exclusions(text, negative_field=negative_field))
    return _expand(hidden)


def explicit_partial_view(scene):
    """An authored current-frame extent, not an automatic crop permission."""
    from .shot_semantics import frame_axes, exact_frame_axes
    from .fact_closure import _clauses
    for word in _clauses(scene.get("goal")):
        axes=exact_frame_axes(word)
        if axes and not axes.body_conflict and axes.body in ("half","three_quarter","head","head_shoulders"):
            return True
    row=scene.get("fields",{}).get("framing",{})
    source=str(row.get("source",""))
    axes=frame_axes(row.get("value"))
    return bool(axes and not axes.body_conflict and axes.body in ("half","three_quarter","head","head_shoulders")
                and not source.startswith(("shot:","default:","create:","direction:")))


def recipe_part_visible(scene, actor, part, *, explicit_excluded=None):
    """A registered visual recipe must show its stated observable endpoints.

    Unlike an authored physical stance, which can continue outside the frame,
    a recipe explaining the visible placement of a foot cannot be fulfilled
    in a half-body shot.
    """
    from .shot_semantics import frame_axes
    axes = frame_axes(_value(scene.get("fields", {}), "framing"))
    if _extent_excludes(axes,part):
        return False
    return motion_part_visible(scene, actor, part, explicit_excluded=explicit_excluded)


def motion_part_visible(scene, actor, part, *, explicit_excluded=None):
    """Shared typed/explicit scope for a required observable motion endpoint."""
    from .shot_semantics import frame_axes
    axes = frame_axes(_value(scene.get("fields", {}), "framing"))
    if _extent_excludes(axes,part):
        return False
    hidden = explicit_body_part_exclusions(scene, actor) if explicit_excluded is None else explicit_excluded
    return (subject_part_visible(scene, actor, part)
            and not any(_overlaps([part], excluded) for excluded in hidden))


def ear_part_visible(scene, actor, part, *, explicit_item=False):
    """Exact left/right ear carrier; legacy face scope includes ear accessories."""
    if part not in {'left_ear','right_ear'}:
        raise ValueError('expected a specific ear')
    hidden=explicit_body_part_exclusions(scene,actor)
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    explicit_ear=any(owner and owner[0]==actor and owner[1] in {'left_ear','right_ear','ears'}
                     and _covers([owner[1]],part)
                     for token in _lists(framing,'visible') if (owner:=_token(token,_owners(scene))))
    # The legacy face restriction conservatively excluded ear accessories
    # unless the author independently required this exact ear anatomy.
    # An actual head/ear/accessories exclusion can never be overridden.
    if ('face' in hidden and not explicit_ear) or 'accessories' in hidden or _covers(hidden,part):
        return False
    scope=_scopes(scene).get(actor,{})
    if scope.get('mode')=='offscreen':
        return False
    return (explicit_item or scope.get('mode')!='partial' or _covers(scope.get('parts',[]),part)
            or bool({'face','accessories'} & set(scope.get('parts',[]))))


def required_ear_items(scene):
    """Yield only actual declared ear accessories named as must-show items."""
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    required={token for token in _lists(framing,'visible') if isinstance(token,str)}
    people=_obj(_obj(_obj(scene.get('production')).get('look')).get('subjects'))
    for actor,record in people.items():
        if actor not in _owners(scene):
            continue
        items=_obj(record).get('accessories',[])
        if not isinstance(items,list):
            continue
        for item in items:
            if not isinstance(item,dict) or item.get('state')=='absent' or not isinstance(item.get('id'),str):
                continue
            identity=item['id']
            aliases={f'item:{actor}:{identity}',f'production.look.subjects.{actor}.accessories.{identity}'}
            location=item.get('location')
            if not isinstance(location,str):
                continue
            parts={'left_ear':('left_ear',),'right_ear':('right_ear',),
                   'both_ears':('left_ear','right_ear')}.get(location)
            if parts and aliases & required:
                yield actor,aliases,parts


def reference_part_visible(scene, actor, part):
    """A reference match may check any visible child of a bound region.

    Broad reference groups use the same exact actor/part exclusions; hiding
    one eye does not exclude the visible other eye. Never infer unseen areas.
    """
    scope = _scopes(scene).get(actor, {})
    if scope.get('mode') == 'offscreen':
        return False
    candidates = {
        'eyes': ('left_eye', 'right_eye'),
        'hands': ('left_hand', 'right_hand'),
        'skin': tuple(sorted(_SKIN)),
        'face': ('brows', 'nose', 'mouth', 'left_eye', 'right_eye'),
        'clothing': ('clothing', 'left_cuff', 'right_cuff'),
    }.get(part, (part,))
    if part in {'body', 'marks'} and scope.get('mode') == 'partial':
        return False
    if part == 'face' and scope.get('mode') == 'partial' and not _covers(scope.get('parts', []), 'face'):
        return False
    return any(subject_part_visible(scene, actor, candidate) for candidate in candidates)

_CONTACT_ALIASES = {
    'left_forearm':'left_arm','right_forearm':'right_arm',
    'left_elbow':'left_arm','right_elbow':'right_arm',
    'left_shoulder':'shoulders','right_shoulder':'shoulders',
    'hips':'torso','back':'torso','head':'face',
}


def _contact_part_visible(scene, actor, part):
    """Use the same scoped exclusions for typed body-contact endpoints."""
    scope=_scopes(scene).get(actor,{})
    # A head contact can still be visible on the back of the head even if
    # facial features are excluded; don't equate the whole head to two eyes.
    if part=='head' and scope.get('mode')!='partial':
        return subject_part_visible(scene,actor,part)
    if part in _CONTACT_PARTS and part!='head':
        return subject_part_visible(scene,actor,part)
    return subject_part_visible(scene,actor,_CONTACT_ALIASES.get(part,part))


def _excluded_objects(scene):
    framing=_obj(_value(_obj(scene.get('fields')), 'framing'))
    # Exact object tokens, not name matching or inferred layout labels.
    return {token[7:] for token in _lists(framing,'excluded')
            if isinstance(token,str) and token.startswith('object:')}


def _contact_target_visible(scene, target, excluded_objects):
    if not isinstance(target,str):
        return True
    if target.startswith('object:'):
        return target[7:] not in excluded_objects
    if target.startswith('body:'):
        parts=target.split(':')
        return len(parts)!=3 or _contact_part_visible(scene,parts[1],parts[2])
    if target.startswith('subject:'):
        return _scopes(scene).get(target[8:],{}).get('mode')!='offscreen'
    return True



def support_visibility(scene, actor, owner):
    """Visible, hidden or uncertain support from exact contact endpoints.

    The legacy target/weight declaration alone conveys no contact part. Do
    not infer standing, sitting or hand support from an object label.
    """
    from .body_contacts import object_contact_matches
    from .action_stages import detached_stage_parts
    row = _obj(owner.get('support'))
    target = row.get('target')
    scope = _scopes(scene).get(actor, {})
    if scope.get('mode') == 'offscreen' or not _contact_target_visible(scene, target, _excluded_objects(scene)):
        return 'hidden'
    blocking = _obj(_obj(scene.get('production')).get('blocking'))
    objects = _obj(blocking.get('objects'))
    detached = detached_stage_parts(scene)
    contacts = [contact for contact in owner.get('contacts', [])
                if contact.get('mode') in ('bear', 'lean')
                and object_contact_matches(contact.get('target'), target, objects, detached=detached)]
    if contacts:
        visible = [_contact_part_visible(scene, actor, contact['part'])
                   and _contact_target_visible(scene, contact['target'], _excluded_objects(scene))
                   for contact in contacts]
        if not any(visible):
            return 'hidden'
        return 'visible' if all(visible) else 'uncertain'
    # In an unrestricted view the observer may look for the actual support.
    # When feet or whole-body scope explicitly crop support endpoints, no
    # reliable body contact can be inferred from the target and weight alone.
    if scope.get('mode') == 'partial' or not all(subject_part_visible(scene, actor, part)
                                               for part in ('left_foot', 'right_foot')):
        return 'uncertain'
    return 'visible'

def _stage_visible(scene, actor, raw):
    """Only project a whole authored stage when its visible endpoints survive.

    Hand-local stages may be retained in a hands-only crop. Stages that
    explicitly describe support/forearm/body geometry need those regions too.
    A one-hand crop never silently reassigns an unspecified active hand.
    """
    if not isinstance(raw,dict) or _scopes(scene).get(actor,{}).get('mode')=='offscreen':
        return False
    excluded=_excluded_objects(scene)
    if any(not _contact_target_visible(scene,raw.get(key),excluded) for key in ('target','part','destination')):
        return False
    # A timeline-only state tied to a fully hidden holder must not be
    # reintroduced through a stage's visible instruction.
    production=_obj(scene.get('production'))
    props=_obj(_obj(production.get('timeline')).get('props'))
    objects=_obj(_obj(production.get('blocking')).get('objects'))
    target=raw.get('target')
    if isinstance(target,str) and target.startswith('object:') and target[7:] not in objects:
        holder=_obj(props.get(target[7:])).get('holder')
        if _scopes(scene).get(holder,{}).get('mode')=='offscreen':
            return False
    from .action_stages import _PHASE_TEXT, _HANDS_REQUIRED, _PHASE_HANDS_REQUIRED
    action, phase=raw.get('action'),raw.get('phase')
    if not isinstance(action,str) or not isinstance(phase,str) or phase not in _PHASE_TEXT.get(action,{}):
        return False
    visible_hands=[side for side in ('left','right') if subject_part_visible(scene,actor,side+'_hand')]
    if not visible_hands:
        return False
    if len(visible_hands)<2:
        # Stage language for these two-handed families mentions both hands,
        # regardless of how many are in contact at the instant.
        if action in ('jar_open','prop_lift','hand_transfer'):
            return False
        needed=_PHASE_HANDS_REQUIRED.get((action,phase),_HANDS_REQUIRED.get(action))
        if needed!=1:
            return False
        from .body_contacts import object_contact_matches
        blocking=_obj(production.get('blocking'))
        spec=_obj(_obj(blocking.get('actors')).get(actor))
        hands=contact_hand_targets(spec)
        if not object_contact_matches(hands.get(visible_hands[0]),target,objects):
            return False
    scope=_scopes(scene).get(actor,{})
    if action=='prop_lift' and phase in ('clearance','held'):
        if not all(subject_part_visible(scene,actor,part) for part in ('left_arm','right_arm','torso')):
            return False
    if action=='luggage_lift':
        # All three luggage phrases specify the ground relation; clearance
        # also adds whole-body counterbalance. A hands-only crop cannot prove it.
        if scope.get('mode')=='partial' and not subject_part_visible(scene,actor,'feet'):
            return False
        if phase=='clearance' and not subject_part_visible(scene,actor,'torso'):
            return False
    return True


def _scope_description(scene, scopes, *, compact_single_subject=False):
    """Render only the generated visibility clause from original facts."""
    labels=[]
    owners = _owners(scene)
    single = next(iter(owners)) if compact_single_subject and len(owners) == 1 else None
    cast_labels = _obj(_obj(scene.get('production')).get('cast'))
    for actor,spec in scopes.items():
        if actor == single:
            label = _obj(cast_labels.get(actor)).get('label')
            name = ' '.join(label.split()) if isinstance(label, str) and label.strip() else '人物'
        else:
            name = f'人物 {actor} '
        if spec['mode']=='partial':
            # Explicit item permission is not a request for the rest of
            # the ear/face. State its precise exception in the model text.
            required_ears={part for owner,_,parts in required_ear_items(scene) if owner==actor
                           for part in parts if ear_part_visible(scene,actor,part,explicit_item=True)
                           and not _covers(spec['parts'],part)}
            detail='、'.join(_PARTS[p] for p in spec['parts'])
            if required_ears:
                detail+='及明确必入画的' + ('双耳' if len(required_ears)==2 else _PARTS[next(iter(required_ears))]) + '配饰局部'
            labels.append(f"{name}本镜仅显示{detail}，其余部位在画外")
        elif spec['mode']=='offscreen':labels.append(f'{name}本镜在画外，不入画')
        else:labels.append(f'{name}本镜入画')
    if labels:
        # Keep original descriptive text exactly, with a separate explicit scope clause.
        original_description = _obj(_value(_obj(scene.get('fields')), 'framing')).get('description')
        if original_description is not None and not isinstance(original_description, str):
            return [original_description, *labels]
        else:
            return '；'.join([*([original_description] if original_description else []), *labels])
    return None


def compact_frame_view(scene, projection):
    """Adapt one generated display label without projecting visibility again.

    Both views share the same omissions and visible facts. Only the generated
    framing description can differ; never replace text inside authored prose.
    """
    visible, trace = projection
    scopes = (trace or {}).get("subject_scopes", {})
    if not scopes or len(_owners(scene)) != 1:
        return visible, trace
    projected = deepcopy(visible)
    projected["fields"]["framing"]["value"]["description"] = _scope_description(
        scene, scopes, compact_single_subject=True)
    return projected, trace


def project_frame(scene, *, compact_single_subject=False):
    """Return a model-facing copy plus an explicit omission trace; never mutate input.

    A compact-only display option elides an unambiguous single subject ID in
    generated visibility labels. It never changes scope, authored prose or trace.
    """
    scopes=_scopes(scene)
    raw_framing = _obj(_value(_obj(scene.get('fields')), 'framing'))
    nested_lists = any(key in _obj(raw_framing.get('controls')) for key in ('visible', 'excluded'))
    from .physiology import physiology_channel_visible, physiology_value_problem
    from .local_facial_controls import LOCAL_STATES,local_control_visible
    hidden_phys=False
    hidden_asymmetry=False
    hidden_local=False
    for path,row in _obj(scene.get("fields")).items():
        if not isinstance(path,str) or not path.endswith((".physiology",".eyelids",*(f".{axis}" for axis in LOCAL_STATES))):continue
        owner=_subject(path)
        value=_obj(row).get("value")
        if (owner and owner[1] in LOCAL_STATES and _obj(row).get("status") in _ACTIVE and
                isinstance(value,dict) and "state" in value and not local_control_visible(scene,owner[0],owner[1])):
            hidden_local=True
        if (owner and owner[1]=="eyelids" and _obj(row).get("status") in _ACTIVE and isinstance(value,dict) and "asymmetry" in value
                and not all(motion_part_visible(scene,owner[0],part) for part in ("left_eye","right_eye"))):
            hidden_asymmetry=True
        if owner and owner[1]=="physiology" and _obj(row).get("status") in _ACTIVE and isinstance(value,dict) and not physiology_value_problem(value):
            if any(not physiology_channel_visible(scene,owner[0],channel,part) for channel,part in value["channels"].items()):
                hidden_phys=True
    def precision_only(projected, *, normalized=False):
        # Exact reviewed local garment/accessory carriers can also be
        # excluded by an unambiguous authored body-crop clause. Keep all
        # original prose unchanged and project only those verified values;
        # a generic accessory/identity description is not such a witness.
        from .wardrobe_precision_vocabulary import precision_field_visible
        dropped=[path for path,row in _obj(scene.get('fields')).items()
                 if (owner:=_subject(path)) and _obj(row).get('status') in _ACTIVE
                 and precision_field_visible(scene,owner[0],owner[1],row.get('value')) is False]
        if not dropped and not normalized:
            return scene,None
        if projected is scene:
            projected=deepcopy(scene)
        fields=projected['fields']
        omissions=[]
        for path in dropped:
            omissions.append({'path':'fields.'+path,'reason':'outside_declared_frame_scope','value':deepcopy(fields[path])})
            fields[path]={'status':'not_applicable','value':None}
        continuity=_value(fields,'continuity')
        if isinstance(continuity,dict):
            for key in ('locked_fields','varied_fields'):
                if isinstance(continuity.get(key),list):
                    original=continuity[key]
                    kept=[path for path in original if path not in dropped]
                    if kept!=original:
                        omissions.append({'path':'fields.continuity.value.'+key,'reason':'outside_declared_frame_scope','value':deepcopy(original)})
                        continuity[key]=kept
        return projected, {'version':1,'subject_scopes':{},'omitted':omissions,
                           'source_scene_preserved':True,'global_prose':'preserved_without_inference'}
    if not scopes and not nested_lists and not _lists(raw_framing, "excluded") and not hidden_phys and not hidden_asymmetry and not hidden_local:
        return precision_only(scene)
    projected=deepcopy(scene); fields=projected['fields']; omissions=[]
    if nested_lists:
        framing = fields['framing']['value']
        nested = _obj(framing.get('controls'))
        for key in ('visible','excluded'):
            if key in nested:
                framing[key] = list(dict.fromkeys([*framing.get(key, []), *nested.pop(key)]))
        if not nested:
            framing.pop('controls', None)
        if not scopes and not _lists(framing, "excluded") and not hidden_phys and not hidden_asymmetry and not hidden_local:
            return precision_only(projected, normalized=True)
    restricted={a:s for a,s in scopes.items() if s.get('mode')!='full'}
    hidden={a for a,s in restricted.items() if s['mode']=='offscreen'}
    def omit(path,value,reason='outside_declared_frame_scope'):
        omissions.append({'path':path,'reason':reason,'value':deepcopy(value)})
    def discard(mapping,key,path):
        if key in mapping:
            omit(path,mapping.pop(key))
    def deactivate(path):
        entry=fields[path]
        if entry.get('status') in _ACTIVE:
            omit('fields.'+path,entry)
            fields[path]={'status':'not_applicable','value':None}
    for path in list(fields):
        owner=_subject(path)
        if not owner:
            continue
        row=fields[path]
        from .action_stages import has_field_stage
        value=row.get('value')
        if (owner[1] in LOCAL_STATES and row.get("status") in _ACTIVE and isinstance(value,dict) and "state" in value
                and not local_control_visible(scene,owner[0],owner[1])):
            deactivate(path)
        elif (owner[1]=="eyelids" and row.get("status") in _ACTIVE and isinstance(value,dict) and "asymmetry" in value
                and not all(motion_part_visible(scene,owner[0],part) for part in ("left_eye","right_eye"))):
            if not _field_axis_visible(scene,path):deactivate(path)
            else:
                omit("fields."+path+".value.asymmetry",value["asymmetry"])
                fields[path]={**row,"value":{k:v for k,v in value.items() if k!="asymmetry"}}
        elif owner[1]=="physiology" and row.get("status") in _ACTIVE and isinstance(value,dict) and not physiology_value_problem(value):
            kept={}
            for channel,part in value["channels"].items():
                allowed = (physiology_channel_visible(scene,owner[0],channel,part)
                           and ("parts" in part or _field_axis_visible(scene,path))
                           and scopes.get(owner[0],{}).get("mode")!="offscreen")
                if allowed:kept[channel]=part
                else:omit("fields."+path+".value.channels."+channel,part)
            if kept:fields[path]={**row,"value":{"channels":kept}}
            else:deactivate(path)
        elif row.get('status') in _ACTIVE and has_field_stage(path,value):
            ordinary = _field_axis_visible(scene,path)
            stage = _stage_visible(scene,owner[0],value['action_stage'])
            if ordinary and stage:
                continue
            kept={key:item for key,item in value.items() if key!='action_stage'} if ordinary else {}
            if stage:
                kept['action_stage']=value['action_stage']
            if kept:
                for key in value.keys()-kept.keys():
                    omit('fields.'+path+'.value.'+key,value[key])
                fields[path]={**row,'value':kept}
            else:
                deactivate(path)
        elif not field_frame_visible(scene, path):
            deactivate(path)
    if restricted and 'interaction' in fields:
        # Never rewrite a cross-person relation as if it belonged to the surviving actor.
        relation=_value(fields,'interaction')
        participants=_obj(relation).get('participants')
        if not isinstance(participants,list) or set(participants)&restricted.keys():
            # Broad interaction prose may describe hidden bodies. Explicit gaze
            # targets remain meaningful when the *looking* actor's eyes survive,
            # even if the person being looked at is offscreen.
            visible_targets = {actor:target for actor,target in _obj(_obj(relation).get('gaze_targets')).items()
                               if actor not in restricted or
                               (restricted[actor]['mode'] == 'partial' and 'gaze' in _allowed(restricted[actor]))}
            record = fields['interaction']
            deactivate('interaction')
            if visible_targets:
                fields['interaction'] = {**record, 'value': {'gaze_targets': visible_targets}}
    continuity=_value(fields,'continuity')
    if isinstance(continuity,dict):
        for key in ('locked_fields','varied_fields'):
            if isinstance(continuity.get(key),list):
                old=continuity[key]
                new=[p for p in old if _value(fields,p) is not None]
                if old!=new:omit('fields.continuity.value.'+key,old);continuity[key]=new
    framing=fields['framing']['value']
    framing.pop('subject_visibility',None)
    nested=_obj(framing.get('controls'))
    for key in ('visible','excluded'):
        if key in nested:
            framing[key]=list(dict.fromkeys([*framing.get(key,[]),*nested.pop(key)]))
    if 'controls' in framing and not nested:framing.pop('controls')
    owners = _owners(scene)
    if scopes:
        framing['description'] = _scope_description(scene, scopes, compact_single_subject=compact_single_subject)
    p=_obj(projected.get('production'))
    cast=_obj(p.get('cast'))
    for actor,record in list(cast.items()):
        spec=scopes.get(actor,{})
        path=f'production.cast.{actor}'
        if spec.get('mode')=='offscreen':
            discard(cast,actor,path);continue
        partial=spec.get('mode')=='partial'
        parts=_expand(spec.get('parts',[]))
        excluded=_expand([decoded[1] for raw in _lists(raw_framing,'excluded')
                          if (decoded:=_token(raw,owners)) and decoded[0]==actor and decoded[1]])
        if partial:
            for key in ('body','marks'):
                discard(record,key,path+'.'+key)
        if (partial and 'hair' not in parts) or 'hair' in excluded:
            discard(record,'hair',path+'.hair')
        if 'face' in excluded:
            discard(record,'face',path+'.face')
        elif isinstance(record.get('face'),dict):
            face=record['face']
            for key in list(face):
                if key in excluded or (partial and 'face' not in parts and key not in parts):
                    discard(face,key,path+'.face.'+key)
            if not face:record.pop('face')
        elif partial and 'face' not in parts:
            discard(record,'face',path+'.face')
    blocking=_obj(p.get('blocking')); actors=_obj(blocking.get('actors'))
    excluded_objects=_excluded_objects(scene)
    for actor, old in list(actors.items()):
        spec=scopes.get(actor,{})
        if spec.get('mode')=='offscreen':
            discard(actors,actor,'production.blocking.actors.'+actor)
            continue
        partial=spec.get('mode')=='partial'
        kept={} if partial else deepcopy(old)
        hands={side:value for side,value in _obj(old.get('hands')).items()
               if _contact_part_visible(scene,actor,side+'_hand')
               and _contact_target_visible(scene,value,excluded_objects)}
        if hands or not partial and old.get('hands')=={}:
            kept['hands']=hands
        else:
            kept.pop('hands',None)
        contacts=[contact for contact in old.get('contacts',[])
                  if _contact_part_visible(scene,actor,contact['part'])
                  and _contact_target_visible(scene,contact['target'],excluded_objects)]
        if contacts or not partial and old.get('contacts')==[]:
            kept['contacts']=contacts
        else:
            kept.pop('contacts',None)
        # Preserve a visible hand-stage even if general whole-body phase is
        # outside a local crop; do not keep the stage across a hidden endpoint.
        if _stage_visible(scene,actor,old.get('action_stage')):
            kept['action_stage']=old['action_stage']
        else:
            kept.pop('action_stage',None)
        gaze_keys=set()
        if any(subject_part_visible(scene,actor,part) for part in ('left_eye','right_eye')):
            gaze_keys|={'target','eye_direction','lids'}
        if subject_part_visible(scene,actor,'mouth'):
            gaze_keys.add('mouth')
        # Explicit partial eyes only do not prove a visible head turn;
        # one excluded eye in a full crop does not erase the entire head.
        if (not partial and any(subject_part_visible(scene,actor,part) for part in ('eyes','brows','nose','mouth'))
                or partial and subject_part_visible(scene,actor,'face')):
            gaze_keys.add('head_direction')
        gaze={key:value for key,value in _obj(old.get('gaze')).items() if key in gaze_keys}
        if gaze:
            kept['gaze']=gaze
        else:
            kept.pop('gaze',None)
        if 'support' in old:
            visibility = support_visibility(scene, actor, old)
            if visibility == 'hidden' or partial and visibility == 'uncertain':
                kept.pop('support', None)
            else:
                kept['support'] = deepcopy(old['support'])
        if old!=kept:
            omit('production.blocking.actors.'+actor,old)
            if kept:actors[actor]=kept
            else:actors.pop(actor)
    # A shared relation is visible only when both participating hand contacts
    # survived this frame's projection. Keep each surviving person's own hand.
    if isinstance(blocking.get('shared_holds'), list):
        old_shared = blocking['shared_holds']
        kept_shared = [hold for hold in old_shared if all(
            contact_hand_targets(_obj(actors.get(grip['actor']))).get(grip['hand']) == grip['part']
            for grip in hold.get('grips', [])
        )]
        if kept_shared != old_shared:
            omit('production.blocking.shared_holds', old_shared)
            if kept_shared:blocking['shared_holds'] = kept_shared
            else:blocking.pop('shared_holds')
    frame_action=_obj(blocking.get('frame_action'))
    if frame_action and not _stage_visible(scene,frame_action.get('subject'),frame_action):
        discard(blocking,'frame_action','production.blocking.frame_action')
    from .wardrobe_facts import visible_wardrobe
    visible_look,_=visible_wardrobe(scene)
    look=_obj(p.get('look')); people=_obj(look.get('subjects'))
    for actor,spec in restricted.items():
        if actor not in people:continue
        old=people[actor]
        if spec['mode']=='offscreen':discard(people,actor,'production.look.subjects.'+actor);continue
        parts=_expand(spec['parts'])
        kept=deepcopy(_obj(visible_look.get('subjects')).get(actor,{}))
        if 'hair' not in parts:
            for key in ('hair_motion','hair_wind_response'):kept.pop(key,None)
        if old!=kept:omit('production.look.subjects.'+actor,old)
        if kept:people[actor]=kept
        else:people.pop(actor)
    if 'subjects' in look and not people:look.pop('subjects')
    if 'look' in p and not look:p.pop('look')
    timeline=_obj(p.get('timeline'))
    for actor in restricted:discard(_obj(timeline.get('actors')),actor,'production.timeline.actors.'+actor)
    props=_obj(timeline.get('props'))
    removed_props=set()
    for prop,row in list(props.items()):
        if prop in excluded_objects or _obj(row).get('holder') in hidden:
            removed_props.add(prop)
            discard(props,prop,'production.timeline.props.'+prop)
    if isinstance(timeline.get('transitions'),list):
        original=timeline['transitions']
        kept=[event for event in original if event.get('prop') not in removed_props
              and not ({event.get('from'),event.get('to')} & hidden)]
        if kept!=original:
            omit('production.timeline.transitions',original)
            timeline['transitions']=kept
    # Reference edit instructions are model-facing; bindings/refs themselves remain untouched.
    if isinstance(p.get('reference_edits'),list):
        kept=[]
        for row in p['reference_edits']:
            target=row.get('target','')
            owner=_subject(target.removeprefix('field:')) if target.startswith('field:') else None
            restricted_target=(target.startswith('subject:') and target.removeprefix('subject:') in restricted)
            if restricted_target or (owner and _value(fields,target.removeprefix('field:')) is None):omit('production.reference_edits',row)
            else:kept.append(row)
        p['reference_edits']=kept
    # Old unextended layouts must not reinsert excluded actors. Typed conflicts
    # in extended layouts are still rejected by their original validator.
    layout=_value(fields,'layout')
    if isinstance(layout,dict) and hidden:
        removed = _hidden_anchor_ids(layout, hidden)
        if removed:
            omit('fields.layout.value.anchors',[a for a in layout['anchors'] if a['id'] in removed])
            layout['anchors']=[a for a in layout['anchors'] if a['id'] not in removed]
            layout['attention']=[x for x in layout.get('attention',[]) if x not in removed]
            layout['relations']=[r for r in layout.get('relations',[]) if not any(r.get(k) in removed for k in ('a','b','anchor','target'))]
            if not layout['anchors']:deactivate('layout')
    return projected, {'version':1,'subject_scopes':deepcopy(scopes),'omitted':omissions,
                       'source_scene_preserved':True,'global_prose':'preserved_without_inference'}


def _field_axis_visible(scene, path):
    """False for explicitly hidden fine-grained subject fields only.

    Share the projection's axis mapping. A unilateral exclusion does not
    imply that a bilateral axis (e.g. iris color) is entirely invisible.
    """
    owner=_subject(path)
    if owner is None:
        return True
    actor,axis=owner
    scope=_scopes(scene).get(actor,{})
    if scope.get('mode')=='offscreen':
        return False
    from .wardrobe_precision_vocabulary import precision_field_visible
    value=_value(_obj(scene.get('fields')),path)
    precision=precision_field_visible(scene,actor,axis,value)
    if precision is not None:return precision
    if scope.get('mode')=='partial' and axis not in _allowed(scope):
        return False
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    excluded=[part for raw in _lists(framing,'excluded') if (owner:=_token(raw, _owners(scene))) and owner[0]==actor and (part:=owner[1])]
    parts={part for part,axes in _AXES.items() if axis in axes}
    leaves={p for p in parts if not (_GROUPS.get(p,set()) & parts)}
    return not leaves or not leaves <= _expand(excluded)


def field_frame_visible(scene, path):
    """Share visible stage projection with validation/recommendation callers."""
    ordinary = _field_axis_visible(scene,path)
    owner=_subject(path)
    if owner is None:
        return ordinary
    row=_obj(_obj(scene.get('fields')).get(path))
    value=row.get('value')
    if owner[1]=="physiology" and row.get("status") in _ACTIVE and isinstance(value,dict):
        from .physiology import physiology_channel_visible, physiology_value_problem
        if not physiology_value_problem(value) and _scopes(scene).get(owner[0],{}).get("mode")!="offscreen":
            return any(physiology_channel_visible(scene,owner[0],channel,part) and ("parts" in part or ordinary)
                       for channel,part in value["channels"].items())
    from .action_stages import has_field_stage
    if row.get('status') in _ACTIVE and has_field_stage(path,value):
        return _stage_visible(scene,owner[0],value['action_stage']) or (
            ordinary and any(key!='action_stage' for key in value))
    return ordinary
