"""Explicit frame-local visibility, separate from the retained identity/cast record.

``visible`` is a requirement, never an exclusive list. Only a whole-subject
exclusion or subject_visibility opts into projection. Prose is never parsed.
"""
from __future__ import annotations

from copy import deepcopy
from .body_contacts import contact_hand_targets
from .static_appearance import STATIC_APPEARANCE_VISIBLE_PARTS
import re

_ACTIVE = ('specified', 'inherited', 'variable')
_ACTOR = r'[a-z0-9][a-z0-9_-]{0,47}'
_FIELD = re.compile(rf'(subjects\.({_ACTOR})|character)\.([a-z_]+)\Z')
_TOKEN = re.compile(rf'(?:subject:({_ACTOR})|subjects\.({_ACTOR})|character)(?:\.([a-z_]+))?\Z')
_PARTS = {
    'face':'面部', 'eyes':'双眼', 'left_eye':'左眼', 'right_eye':'右眼',
    'brows':'眉部', 'nose':'鼻部', 'mouth':'唇部', 'hair':'头发',
    'neck':'颈部', 'shoulders':'肩部', 'torso':'躯干',
    'arms':'双臂', 'left_arm':'左臂', 'right_arm':'右臂',
    'hands':'双手', 'left_hand':'左手', 'right_hand':'右手',
    'feet':'双脚', 'left_foot':'左脚', 'right_foot':'右脚',
    'cuffs':'袖口', 'left_cuff':'左袖口', 'right_cuff':'右袖口',
    'clothing':'服装', 'accessories':'配饰',
}
_GROUPS = {
    'face': {'eyes','left_eye','right_eye','brows','nose','mouth'},
    'eyes': {'left_eye','right_eye'}, 'hands': {'left_hand','right_hand'},
    'arms': {'left_arm','right_arm'}, 'feet': {'left_foot','right_foot'},
    'cuffs': {'left_cuff','right_cuff'},
    'clothing': {'cuffs','left_cuff','right_cuff'},
}
_AXES = {
    'face': {'face_shape','eye_shape','brow_shape','nose_shape','lip_shape',
             'iris_color','gaze','expression','smile','gaze_expression','eyelids',
             'brow_expression','cheek_expression','mouth_expression','jaw_expression'},
    'eyes': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'left_eye': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'right_eye': {'eye_shape','iris_color','eyelids','gaze','gaze_expression'},
    'brows': {'brow_shape','brow_expression'}, 'nose': {'nose_shape'},
    'mouth': {'lip_shape','mouth_expression','smile'},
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


def _token(raw):
    match = _TOKEN.fullmatch(raw) if isinstance(raw,str) else None
    return ((match[1] or match[2] or 'main'),match[3]) if match else None


def project_part_labels(value, scene):
    """Translate only declared, typed framing-list body parts, never free prose."""
    if not isinstance(value, dict):
        return value
    owners = {subject[0] for path in _obj(scene.get('fields')) if (subject := _subject(path))}
    from .person_labels import actor_display_names

    names = actor_display_names(scene, fallback="人物")

    def label(raw):
        owner = _token(raw)
        # Asset vocabulary uses a.left_hand; contacts use body:a:left_hand.
        # Only translate a declared owner and a known part inside typed lists.
        if owner is None and isinstance(raw, str):
            match = re.fullmatch(rf"({_ACTOR})\.([a-z_]+)|body:({_ACTOR}):([a-z_]+)", raw)
            if match:
                owner = (match[1] or match[3], match[2] or match[4])
        if not owner or owner[0] not in owners or owner[1] not in _PARTS:
            return raw
        actor, part = owner
        name = names.get(actor, '人物 ' + actor)
        return name + '的' + _PARTS[part]

    projected = deepcopy(value)
    for container in (projected, _obj(projected.get('controls'))):
        for key in ('visible', 'excluded'):
            if isinstance(container.get(key), list):
                container[key] = [label(raw) for raw in container[key]]
    return projected


def _expand(parts):
    out=set(parts)
    for part in parts:
        out.update(_GROUPS.get(part,()))
    return out


def _covers(parts, required):
    """A group requirement may be met by every declared child, not only its label."""
    expanded = _expand(parts)
    if required in expanded:
        return True
    # Only bilateral groups are exhausted by their two named children.
    # Cuffs do not imply an entire outfit; listed face features do not imply
    # the rest of the face merely because no finer schema keys exist for it.
    if required in {'eyes', 'hands', 'arms', 'feet', 'cuffs'}:
        return _GROUPS[required] <= expanded
    return False


def _overlaps(parts, excluded):
    """Excluding a group also excludes any of its explicitly visible children."""
    return bool(_expand(parts) & _expand([excluded]))


def _lists(framing, key):
    return [*(framing.get(key,[]) if isinstance(framing.get(key),list) else []),
            *(_obj(framing.get('controls')).get(key,[]) if isinstance(_obj(framing.get('controls')).get(key),list) else [])]


def _scopes(scene):
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    scopes=deepcopy(_obj(framing.get('subject_visibility')))
    for token in _lists(framing,'excluded'):
        owner=_token(token)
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
            owner=_token(token)
            if owner and owner[0] not in owners:
                error('fields.framing.value.'+key,'人物可见性标识指向了未声明人物。')
    if issues:
        return issues
    scopes=_scopes(scene)
    for token in _lists(framing,'excluded'):
        owner=_token(token)
        if not owner:continue
        actor,part=owner
        declared=raw.get(actor,{})
        if part is None and declared.get('mode') in {'full','partial'}:
            error(path+'.'+actor,'人物不能同时声明入画与整人出画。')
        if part and declared.get('mode')=='partial' and _overlaps(declared['parts'], part):
            error(path+'.'+actor,'同一部位不能同时列为唯一可见范围与出画。')
    for token in _lists(framing,'visible'):
        owner=_token(token)
        if not owner:continue
        actor,part=owner; spec=scopes.get(actor,{})
        if spec.get('mode')=='offscreen':
            error('fields.framing.value.visible','整人出画与其自身或局部必入画冲突。')
        elif part and spec.get('mode')=='partial' and part in _PARTS and not _covers(spec['parts'], part):
            error('fields.framing.value.visible','必入画部位超出已声明的唯一可见范围。')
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
                           if (owner := _token(token)) and owner[1] is None}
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
           for token in _lists(framing, 'excluded') if (owner := _token(token))):
        return False
    return spec.get('mode') != 'partial' or _covers(spec.get('parts', []), part)


def project_frame(scene, *, compact_single_subject=False):
    """Return a model-facing copy plus an explicit omission trace; never mutate input.

    A compact-only display option elides an unambiguous single subject ID in
    generated visibility labels. It never changes scope, authored prose or trace.
    """
    scopes=_scopes(scene)
    raw_framing = _obj(_value(_obj(scene.get('fields')), 'framing'))
    nested_lists = any(key in _obj(raw_framing.get('controls')) for key in ('visible', 'excluded'))
    if not scopes and not nested_lists:
        return scene, None
    projected=deepcopy(scene); fields=projected['fields']; omissions=[]
    if nested_lists:
        framing = fields['framing']['value']
        nested = _obj(framing.get('controls'))
        for key in ('visible','excluded'):
            if key in nested:
                framing[key] = list(dict.fromkeys([*framing.get(key, []), *nested.pop(key)]))
        if not nested:
            framing.pop('controls', None)
        if not scopes:
            return projected, {'version':1,'subject_scopes':{},'omitted':[],
                               'source_scene_preserved':True,'global_prose':'preserved_without_inference'}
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
        if not owner or owner[0] not in restricted:continue
        spec=restricted[owner[0]]
        if spec['mode']=='offscreen' or owner[1] not in _allowed(spec):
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
    labels=[]
    owners = {owner[0] for path in scene['fields'] if (owner := _subject(path))}
    single = next(iter(owners)) if compact_single_subject and len(owners) == 1 else None
    cast_labels = _obj(_obj(scene.get('production')).get('cast'))
    for actor,spec in scopes.items():
        if actor == single:
            label = _obj(cast_labels.get(actor)).get('label')
            name = ' '.join(label.split()) if isinstance(label, str) and label.strip() else '人物'
        else:
            name = f'人物 {actor} '
        if spec['mode']=='partial':labels.append(f"{name}本镜仅显示{'、'.join(_PARTS[p] for p in spec['parts'])}，其余部位在画外")
        elif spec['mode']=='offscreen':labels.append(f'{name}本镜在画外，不入画')
        else:labels.append(f'{name}本镜入画')
    if labels:
        # Keep original descriptive text exactly, with a separate explicit scope clause.
        original_description = framing.get('description')
        if original_description is not None and not isinstance(original_description, str):
            framing['description'] = [original_description, *labels]
        else:
            framing['description'] = '；'.join([*([original_description] if original_description else []), *labels])
    p=_obj(projected.get('production'))
    cast=_obj(p.get('cast'))
    for actor,spec in restricted.items():
        if actor not in cast:continue
        if spec['mode']=='offscreen':discard(cast,actor,'production.cast.'+actor);continue
        record=cast[actor]; parts=_expand(spec['parts'])
        for key in ('body','marks','face','hair'):
            if key=='hair' and 'hair' in parts:continue
            if key=='face' and 'face' in parts:continue
            if key=='face' and isinstance(record.get(key),dict):
                kept={k:v for k,v in record[key].items() if k in parts}
                omit(f'production.cast.{actor}.face',record[key])
                if kept:record[key]=kept
                else:record.pop(key)
            else:discard(record,key,f'production.cast.{actor}.{key}')
    blocking=_obj(p.get('blocking')); actors=_obj(blocking.get('actors'))
    for actor,spec in restricted.items():
        if actor not in actors:continue
        old=actors[actor]
        if spec['mode']=='offscreen':discard(actors,actor,'production.blocking.actors.'+actor);continue
        parts=_expand(spec['parts']); kept={}
        hands={side:value for side,value in _obj(old.get('hands')).items() if side+'_hand' in parts}
        if hands:kept['hands']=hands
        # New contacts are frame-local too. Keep only visible endpoints;
        # never reintroduce a cropped knee/hip via a hand relation.
        aliases={'left_forearm':'left_arm','right_forearm':'right_arm',
                 'left_elbow':'left_arm','right_elbow':'right_arm',
                 'left_shoulder':'shoulders','right_shoulder':'shoulders',
                 'hips':'torso','back':'torso','head':'face'}
        def contact_part_visible(owner, part):
            scope=scopes.get(owner, {})
            if scope.get('mode')=='offscreen':return False
            if scope.get('mode')!='partial':return True
            visible_parts=_expand(scope.get('parts',[]))
            return part in visible_parts or aliases.get(part) in visible_parts
        contacts=[]
        for contact in old.get('contacts',[]):
            if not contact_part_visible(actor,contact['part']):continue
            target=contact['target']
            if target.startswith('body:'):
                _,owner,part=target.split(':')
                if not contact_part_visible(owner,part):continue
            contacts.append(contact)
        if contacts:kept['contacts']=contacts
        gaze_keys=set()
        if parts & {'eyes','left_eye','right_eye'}:gaze_keys|={'target','eye_direction','lids'}
        if 'mouth' in parts:gaze_keys.add('mouth')
        if 'face' in parts:gaze_keys.add('head_direction')
        gaze={key:value for key,value in _obj(old.get('gaze')).items() if key in gaze_keys}
        if gaze:kept['gaze']=gaze
        if old!=kept:omit('production.blocking.actors.'+actor,old)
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
    if _obj(blocking.get('frame_action')).get('subject') in restricted:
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


def field_frame_visible(scene, path):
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
    if scope.get('mode')=='partial' and axis not in _allowed(scope):
        return False
    if axis in scope.get('include_fields',[]):
        return True
    framing=_obj(_value(_obj(scene.get('fields')),'framing'))
    excluded=[part for raw in _lists(framing,'excluded') if (owner:=_token(raw)) and owner[0]==actor and (part:=owner[1])]
    parts={part for part,axes in _AXES.items() if axis in axes}
    leaves={p for p in parts if not (_GROUPS.get(p,set()) & parts)}
    return not leaves or not leaves <= _expand(excluded)
