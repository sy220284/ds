"""Read-only admission of canonical recommendations for one authored frame.

The legacy advisor's ready means a method can be applied, even to drafts.
Atlas-ready requires the *same* witnessed selection to replay and pass actual
strict delivery and coordination, without silently replacing author facts.
No new search, object, parameter, or claim about real images is created here.
"""
from __future__ import annotations

from copy import deepcopy

from .actor_applicability import resolve_method_path, scene_actor_ids, stored_actor_path
from .adaptive_context import context_summary, preview_changes
from .core.domain_errors import OperationError
from .frame_coordination import require_coordination, coordination_status
from .frame_visibility import subject_part_visible
from .method_application import compose_methods
from .methods import MethodError, _get, render_method

_ACTIVE = {'specified','inherited','variable'}
_EYE_THIRDS = 'atl-04-cf9e3946d821'
_EMPTY = 'atl-04-61232d8de576'
_SYMMETRY = 'atl-04-82cdb3b49e65'
_MACRO = 'atl-01-39129af7e1ef'
_DIAGONAL = 'atl-04-7d2bebc94d76'
_FRONT = 'atl-03-e12a8d997102'
_SIDE = 'atl-03-608b10a61e06'
_LOW = 'atl-03-0ed64c1f4d1f'
_HIGH = 'atl-03-2797b6b61a18'
_MIRROR = 'atl-03-67d11c1aeedb'
_CONTAINER = 'atl-03-8690c920810d'
_BACK = 'atl-11-2efd18f84e4f'
# Only named templates whose actual authored prose claims these body parts.
# Each tuple is a required group of alternatives evaluated by the canonical
# frame visibility predicate, never a reconstructed person.
_ANGLE_PARTS = {
    _FRONT:(('face',),('eyes',)),
    _SIDE:(('face',),('nose',),('mouth',)),
    _LOW:(('face',),('torso',)),
    _HIGH:(('face','hair'),('shoulders',),('torso',),('feet',)),
    _MIRROR:(('shoulders',),('torso',)),
    _CONTAINER:(('face',),),
    _BACK:(('shoulders',),('torso',)),
}
_MIRROR_LABELS = {'镜子','镜面','平面镜','墙镜','梳妆镜','穿衣镜','化妆镜'}
# These templates describe an explicitly existing geometric arrangement, not
# permission to invent it. Use the validated composition plan for proof.
_PLAN_REQUIRED = {_EMPTY,_SYMMETRY,'atl-04-25b87dc425d3','atl-04-3a64a5e9f41e'}

_OPTICAL_PATHS = {'camera.lens_mm','camera.equivalent_focal_mm','camera.aperture','camera.distance','camera.sensor',
                  'camera.focus_distance_m','camera.circle_of_confusion_mm'}
# IDs refer only to the shipped method registry. A role may affect ordering
# after compatibility has been established, never create missing evidence.
_ROLE_PREFERENCE = {
    'ordinary_portrait':(_EYE_THIRDS,'atl-04-05aa77ec19ba','atl-23-725c9f8d4f6d'),
    'full_figure':(_EYE_THIRDS,'atl-04-75612c4f7aa2','atl-23-725c9f8d4f6d'),
    'environment_full_figure':('atl-04-05aa77ec19ba','atl-04-f67358ac8452',_EYE_THIRDS),
    'environment_establishing':('atl-11-50e36abc7cc1','atl-04-05aa77ec19ba','atl-04-f67358ac8452'),
    'emotion_close':('atl-24-0ecf5009b206',_EYE_THIRDS),
    'detail_insert':('atl-24-0ecf5009b206','atl-11-8755773cb6bf'),
    'back_view':('atl-11-2efd18f84e4f','atl-04-05aa77ec19ba'),
    'action':('atl-04-7d2bebc94d76','atl-23-dbc28b3b5012','atl-04-05aa77ec19ba'),
    'interaction':('atl-11-2ddbce49d54a','atl-23-dbc28b3b5012','atl-04-75612c4f7aa2'),
    'product_scene':('atl-23-725c9f8d4f6d','atl-04-05aa77ec19ba','atl-24-0ecf5009b206'),
    'nonphoto':('atl-04-25b87dc425d3','atl-04-05aa77ec19ba','ds-spatial-figure-ground-reversal'),
}


def classify_for_recommend(scene):
    # Calls the one shared policy only on a well-shaped scene. No classification
    # of malformed input or fallback lexical inference.
    from .validation.scene_validation import validate_scene
    if not validate_scene(scene,strict=False)['ok']:
        return None
    from .composition_policy import classify_scene
    return classify_scene(scene)


def preferred_dimension(policy):
    role=(policy or {}).get('role')
    return 'focus' if role in {'emotion_close','detail_insert'} else 'composition'


def _preference_role(policy):
    # Profile-level classifier preserves scene/product identity even when
    # explicit whole-frame medium is nonphoto; use that same affirmed fact.
    if (policy or {}).get('facts',{}).get('nonphoto'):
        return 'nonphoto'
    return (policy or {}).get('role')


def role_preference(identity,policy):
    ids=_ROLE_PREFERENCE.get(_preference_role(policy),())
    return ids.index(identity) if identity in ids else len(ids)


def role_preference_report(identity,policy):
    role=_preference_role(policy)
    return {'role':role,'registered_role_match':identity in _ROLE_PREFERENCE.get(role,()),
            'note':'仅同一可交付层内用镜头职责调整顺序，不是审美分。'}


def _why(code,path,message,**details):
    return {'code':code,'path':path,'message':message,**details}


def static_method_blockers(scene, method, *, subject=None, atlas=True):
    """Cheap parameter-independent proofs used before the dry-run budget.

    Do not classify an enum default, author-owned value, missing slot or
    unsupported inferred light as impossible; the parameter advisor can
    search those cases. Never equate a passed prefilter with ready.
    """
    from .actor_applicability import actor_count_matches, method_requirements
    from .visual_method_witness import EMPTY_SHOT, visible_actors
    roster=scene_actor_ids(scene)
    requirements=method_requirements(method)
    minimum=requirements.get('base_min_actors',requirements['min_actors'])
    if not actor_count_matches(roster,{'min_actors':minimum,'max_actors':requirements.get('max_actors',64)}):
        return [_why('method_actor_count','fields','当前声明主体数量不满足该手法。',
                     min_actors=minimum,actual_actors=len(roster))]
    from .adaptive_parameters import recipe_write_blockers
    scoped=any('{subject}' in p for p in (method['target'],*method.get('writes',{})))
    # Explicit invalid subject requests still go to the canonical parameter
    # advisor for its precise diagnostic.
    if not scoped or subject in roster:
        if blockers:=recipe_write_blockers(scene,method,subject if scoped else None,
                                           sparse=method.get('parameter_policy')=='explicit'):
            return blockers
    if not atlas:
        return []
    mid=method['id']
    if mid==EMPTY_SHOT and visible_actors(scene):
        return [_why('ATLAS_EMPTY_SHOT_ACTOR_CONFLICT','fields.framing.value',
                     '空镜不容纳当前可见人物；选择含人物的环境远景，或明确修订本镜及作者目标。',
                     method_id=mid,subjects=sorted(visible_actors(scene)))]
    if mid==_EYE_THIRDS and not any(subject_part_visible(scene,a,p) for a in roster for p in ('eyes','left_eye','right_eye')):
        return [_why('ATLAS_VISIBLE_EYES_REQUIRED','fields.framing.value',
                     '此登记手法明确需要可见主体眼位。',method_id=mid)]
    return []



def _value(scene,path):
    row=scene['fields'].get(path,{})
    return row.get('value') if row.get('status') in _ACTIVE else None


def delivery_admission(scene):
    """Return the actual CLI delivery and coordination gate, without pixels."""
    from .compiler import compile_scene
    delivery=compile_scene(scene,delivery=True)
    admitted=require_coordination(delivery)
    status=delivery['coordination_status']
    checked=admitted['ok'] and status=='ready'
    issues=[i for i in admitted['issues'] if i['severity']=='error'
            or coordination_status([i])=='needs_review']
    return {'strict_delivery':delivery['ok'],'coordination':checked,'coordination_status':status,
            'issues':issues,'actual_image':'not_inspected'}


def current_plan_admission(scene, dimension):
    """Validate the unchanged source once when no refinement is selectable.

    Keeping a scene is not a new registered method, replay witness, or claim
    about pixels. The report can guide continuation without inventing a winner.
    """
    validation=delivery_admission(scene)
    ready=validation['strict_delivery'] and validation['coordination']
    result={
        'status':'deliverable' if ready else 'needs_review',
        'validation':validation,
        'next_command':['ds','compile' if ready else 'validate','scene.json','--delivery','--require-coordination'],
        'scope':'unchanged_source_scene',
        'note':('原规格已通过交付与协调检查；无需应用新手法，可直接编译。'
                if ready else '原规格尚未通过完整交付与协调检查；先检查原因，不把未选手法或原场景误当可投送结果。'),
    }
    active=scene['fields'].get(dimension)
    if isinstance(active,dict) and active.get('status') in _ACTIVE:
        result['active_field']={'path':dimension,**deepcopy(active)}
    return result


def _mirror_owners(scene,inventory,owners,params):
    """Use explicit same-subject reflection and mirror boxes, not optical inference.

    A direct back view can coexist with a separately declared reflected face.
    A bare reflection binding (e.g. water or window reflection) is not a mirror,
    and a generic reflection anchor is not proof of its facial crop.
    """
    layout=_value(scene,'layout')
    if not isinstance(layout,dict):return set()
    boxes={r['id']:r['box'] for r in layout.get('anchors',[])}
    mirrors={r['reference'] for r in inventory if r['kind']=='declared_object'
             and r['label'] in _MIRROR_LABELS}
    surfaces=[boxes[r['id']] for r in inventory if r['kind']=='layout_anchor'
              and r.get('binding') in mirrors]
    cut=params.get('reflected_cut')
    if not isinstance(cut,str):return set()
    labels={cut,cut.replace('倒影','镜中',1)}
    def contained(box,outer):
        x,y,w,h=box;ox,oy,ow,oh=outer
        return x>=ox-1e-9 and y>=oy-1e-9 and x+w<=ox+ow+1e-9 and y+h<=oy+oh+1e-9
    return {a for a in owners for r in inventory if r['kind']=='layout_anchor'
            and r.get('binding')=='reflection:subject:'+a
            and (r['label'] in labels or next((x.get('role') for x in layout['anchors'] if x['id']==r['id']),None) in labels)
            and any(contained(boxes[r['id']],surface) for surface in surfaces)}


def _angle_evidence(scene,actors,inventory,mid,params,policy):
    if mid not in _ANGLE_PARTS:return [],[]
    groups=list(_ANGLE_PARTS[mid])
    if mid==_LOW:
        limb=params.get('nearest_limb')
        if limb=='减小近端手臂的伸展':groups.append(('left_arm','right_arm','arms'))
        elif limb in {'保持鞋尖远离画面边缘','让前脚略后撤'}:groups.append(('left_foot','right_foot','feet'))
    owners={a for a in actors if all(any(subject_part_visible(scene,a,p) for p in g) for g in groups)}
    explicit_back=(policy or {}).get('role')=='back_view'
    if mid in {_FRONT,_SIDE,_LOW,_CONTAINER} and explicit_back:
        owners=set()
    if not owners:
        return [_why('ATLAS_VISIBLE_PARTS_REQUIRED','fields.framing.value',
                     '此登记手法明确描述当前镜头需要可见的身体部位；已有取景或背影不支持，不能补画。',method_id=mid,
                     required_parts=[list(g) for g in groups])],[]
    if mid==_MIRROR:
        owners=_mirror_owners(scene,inventory,owners,params)
        if not owners:
            return [],[_why('ATLAS_MIRROR_BINDING_REQUIRED','fields.layout.value.controls.bindings',
                            '先确认已声明可见镜面、同一人物的明确倒影范围及镜面内倒影锚点；不可为反打新增镜子或正脸。',method_id=mid)]
    if len(owners)>1:
        return [],[_why('ATLAS_VISIBLE_PART_OWNER_REQUIRED','fields.layout.value.attention',
                        '多个已声明人物都可承担这段未归属描述；先确定实际选中的人物，不自动套用同一机位动作。',method_id=mid,subjects=sorted(owners))]
    # The frontal-view template also contains one exact gaze claim.
    if mid==_FRONT and params.get('look')=='与镜头对视':
        from .relations import explicit_gaze_target, gaze_target_key, gaze_object_labels, CAMERA_GAZE_TARGET
        actor=next(iter(owners))
        path=stored_actor_path(scene['fields'],f'subjects.{actor}.gaze')
        target=explicit_gaze_target(scene['fields'],path)
        if target is not None and gaze_target_key(target,actors,gaze_object_labels(scene))!=('camera',CAMERA_GAZE_TARGET):
            return [],[_why('ATLAS_ANGLE_GAZE_REVIEW','fields.'+path,
                            '所选平视正面模板要求对视镜头，而已有明确视线目标不同；先选相容视线或由作者修订。',method_id=mid)]
    return [],[]


def _method_evidence(scene,selection,policy,*,preset=False):
    """Finite explicit method contracts, not inference of a new geometry."""
    from .adaptive_bindings import slot_evidence, actual_slot_blockers, _binding_inventory
    from .visual_method_witness import EMPTY_SHOT, visible_actors, eye_line_conflict, light_source_review
    from .method_optics import _CAPTURES, _FOCAL_PLANES
    from .scene_context import nonphotographic_medium, _PHOTO, _NONPHOTO
    actors=scene_actor_ids(scene)
    eyes={a for a in actors if any(subject_part_visible(scene,a,p) for p in ('eyes','left_eye','right_eye'))}
    medium=context_summary(scene)['whole_frame_medium']
    style=_value(scene,'style')
    # Explicit whole-frame photography beats a mention of an artwork inside
    # the scene. The role can suggest a review but not contradict known media.
    photo=medium==['photography'] or (not medium and isinstance(style,str)
                                      and _PHOTO.search(style) and not _NONPHOTO.search(style))
    nonphoto=not photo and (nonphotographic_medium(scene['fields']) or bool(medium and 'photography' not in medium))
    uncertain_medium=not photo and not nonphoto and _preference_role(policy)=='nonphoto'
    inventory=[o for o in _binding_inventory(scene) if not o['hidden']]
    composition=_value(scene,'composition')
    plan=composition.get('plan',{}) if isinstance(composition,dict) else {}
    blockers=[];reviews=[]
    for step in selection['selections']:
        mid=step['id']; method=_get(mid); params=step['params']
        paths={method['target'],*method.get('writes',{})}
        physical=mid==_MACRO or mid in _CAPTURES or mid in _FOCAL_PLANES or bool(paths&_OPTICAL_PATHS)
        if nonphoto and physical:
            blockers.append(_why('ATLAS_PHOTOGRAPHY_REQUIRED','fields.style','此手法要求物理摄影参数，当前明确非摄影媒介；只选择相容画面结构。',method_id=mid))
        elif uncertain_medium and physical:
            reviews.append(_why('ATLAS_MEDIUM_REVIEW','fields.style','发现未确认的非摄影线索，先明确全幅媒介才可推荐物理摄影手法。',method_id=mid))
        part_blockers,part_reviews=_angle_evidence(scene,actors,inventory,mid,params,policy)
        blockers.extend(part_blockers)
        reviews.extend(part_reviews)
        if mid==_EYE_THIRDS and not eyes:
            blockers.append(_why('ATLAS_VISIBLE_EYES_REQUIRED','fields.framing.value','此登记手法明写主体眼位，当前没有可见眼部；不能为构图补画人物或脸。',method_id=mid))
        elif mid==_EYE_THIRDS and len(eyes)>1 and not preset:
            reviews.append(_why('ATLAS_EYE_OWNER_REQUIRED','fields.layout.value.attention','多个可见人物，未归属的眼位不能作为唯一首读；请选择已有主体的绑定方案。',method_id=mid,subjects=sorted(eyes)))
        elif mid==_EYE_THIRDS and ((policy or {}).get('role') in {'back_view','detail_insert','environment_establishing'} or (policy or {}).get('facts',{}).get('eyes')):
            reviews.append(_why('ATLAS_VISIBLE_EYES_REQUIRED','fields.framing.value','当前镜头职责不能自动确认眼部首读；请明确可见眼位和目标后重选。',method_id=mid))
        if mid == EMPTY_SHOT and visible_actors(scene):
            blockers.append(_why('ATLAS_EMPTY_SHOT_ACTOR_CONFLICT','fields.framing.value',
                                 '空镜不容纳当前可见人物；选择含人物的环境远景，或明确修订本镜及作者目标。',
                                 method_id=mid,subjects=sorted(visible_actors(scene))))
        if mid == _EYE_THIRDS and (conflict := eye_line_conflict(scene,params.get('subject_line'))):
            reviews.append(_why('ATLAS_GEOMETRY_REFRAME_REQUIRED','params.subject_line',
                                '指定眼位线不在已声明面部框范围内；选择相容三分线，或先以 revise 明确联合调整布局。',
                                method_id=mid, **conflict))
        if not preset and (evidence := light_source_review(scene,mid,params,inventory)):
            reviews.append(_why('ATLAS_LIGHT_SOURCE_REVIEW','fields.light',
                                '尚未确认与现有场景及原主光相容的实际光源；不要按示例新增灯具，先明确光源。',
                                method_id=mid, **evidence))
        # A preset has passed canonical route-specific slot/structure checks.
        # Other methods need their own actual authored geometry evidence; do
        # not guess a sky, symmetry pair, or support from a template default.
        if not preset:
            known=any(layer.get('method')==mid and layer.get('params')==params
                      for layer in plan.get('layers',[]) if isinstance(layer,dict))
            if mid in _PLAN_REQUIRED and not known:
                reviews.append(_why('ATLAS_STRUCTURE_EVIDENCE_REQUIRED','fields.layout.value','该手法须有现有已绑定的轴/成对结构、空域或重复组；请用构图几何计划确认，不按示例默认制造形状或场景。',method_id=mid))
            if mid==_DIAGONAL and params.get('figure_relation') in ('沿斜向前进','身体朝同一斜向伸展') and not known:
                reviews.append(_why('ATLAS_ACTION_RELATION_REQUIRED','fields.composition','当前对角线模板要求主体沿斜向前进或伸展；请先明确原动作及斜边关系，不为构图制造运动。',method_id=mid))
            if mid==_DIAGONAL and params.get('figure_relation')=='面部避开斜线边缘':
                from .shot_language import shadow_diagonal_carrier
                from .portrait_cues import face_receiver_state
                carrier = shadow_diagonal_carrier(scene['fields'],goal=scene.get('goal'))
                if not carrier or carrier != params.get('diagonal_element'):
                    reviews.append(_why('ATLAS_STRUCTURE_EVIDENCE_REQUIRED','fields.light',
                                        '先明确实际受光面与阴影斜边，不把示例当成场景载体。',method_id=mid))
                if len(actors)!=1 or not all(face_receiver_state(scene,a)=='visible' for a in actors):
                    reviews.append(_why('ATLAS_VISIBLE_BINDING_REQUIRED','fields.framing.value',
                                        '阴影边缘与面部关系需绑定唯一可见脸部。',method_id=mid))
            slot_blockers, slot_reviews = slot_evidence(scene,mid,params,inventory)
            blockers.extend(slot_blockers)
            for reason in actual_slot_blockers(scene, mid, params):
                target = reviews if reason['code']=='ATLAS_VISIBLE_BINDING_REQUIRED' else blockers
                if reason not in target:
                    target.append(reason)
            reviews.extend(slot_reviews)
    return blockers,reviews


def _author_guard(before,after,selection,*,preset=False):
    """Preserve source records, allowing explicit append only via the canonical boundary."""
    preview=preview_changes(before,after)
    if preset:
        # The canonical bound route already checks the precise selected kit's
        # append/protected-field contract and author value preservation.
        return [],preview
    from .art_routes import _preserves_value
    from .composition_policy import SOURCE, owned_default_value
    from .default_lifecycle import replaceable_shot_composition
    from .visual_locks import field_lock_owner
    append_paths={resolve_method_path(before['fields'],_get(step['id'])['target'],step.get('subject'))
                  for step in selection['selections'] if step.get('append')}
    reasons=[];owned=[]
    for change in preview['changes']:
        path=change['path']; old=change.get('before'); new=change.get('after')
        if not isinstance(old,dict):continue
        if old.get('status') in {'unknown','not_applicable'}:
            code='ATLAS_NOT_APPLICABLE' if old['status']=='not_applicable' else 'ATLAS_AUTHOR_FIELD_REVIEW'
            reasons.append(_why(code,'fields.'+path,'保留作者明确的未知/不适用，不由手法猜填；请先确认字段。'))
            continue
        if old.get('status') not in _ACTIVE or old.get('value')==(new or {}).get('value'):
            continue
        if path in append_paths and _preserves_value(path,old.get('value'),(new or {}).get('value'),append_paths):
            continue
        if path=='light' and isinstance(new,dict):
            from .local_light_refinement import LOCAL_LIGHT_RECIPES, refine_local_light
            from .methods import render_method
            steps=[step for step in selection['selections'] if step['id'] in LOCAL_LIGHT_RECIPES]
            if len(steps)==1:
                step=steps[0]
                exact=refine_local_light(old,render_method(step['id'],step.get('params'),bundle=bool(step.get('bundle'))))
                if exact==(new.get('value'),new.get('source')):
                    continue
        if old.get('source')=='intent:literal' and isinstance(new,dict):
            # An exact registered pose refinement preserves the original
            # authored fact byte-for-byte; it is not a replacement of it.
            from .method_observable_parts import POSE_RECIPES, refine_literal_pose
            from .methods import render_method
            steps=[step for step in selection['selections'] if step['id'] in POSE_RECIPES
                   and resolve_method_path(before['fields'],_get(step['id'])['target'],step.get('subject'))==path]
            if len(steps)==1:
                step=steps[0]
                exact=refine_literal_pose(old,render_method(step['id'],step.get('params'),bundle=bool(step.get('bundle'))))
                if exact==(new.get('value'),new.get('source')):
                    continue
        if (old.get('source')==SOURCE and owned_default_value(path,old.get('value'))
                and not old.get('locked') and field_lock_owner(before,path) is None):
            owned.append({'path':path,'source':SOURCE,'reason':'exact_unlocked_atlas_default_re_evaluated'})
            continue
        if path == "composition" and replaceable_shot_composition(before):
            owned.append({"path": path, "source": old["source"], "reason": "exact_unlocked_shot_composition_refined"})
            continue
        reasons.append(_why('ATLAS_AUTHOR_FIELD_REVIEW','fields.'+path,'共同见证会替换现有作者内容，请明确修订或选择仅追加的相容手法。'))
    if owned:
        preview['replaced_owned_defaults']=owned
    return reasons,preview


def method_selection(identity,report,*,bundle=False):
    witness=report.get('recommended')
    if witness is None:return None
    from .semantic_parameters import recommendation_replay_parameters
    record={'id':identity,'params':recommendation_replay_parameters(identity,witness,bundle=bundle)}
    if report.get('subject') is not None:record['subject']=report['subject']
    if report.get('append'):record['append']=True
    if bundle:record['bundle']=True
    return {'selections':[record]}


def _annotate_parameter_evidence(scene,report):
    parameters=report.get('parameters',{})
    for reason in report.get('reasons',[]):
        path=reason.get('path','')
        if not path.startswith('params.'):
            continue
        key=path.removeprefix('params.')
        row=parameters.get(key)
        if row is None:continue
        code=reason.get('code')
        if code not in {'ATLAS_BINDING_ROLE_CONFLICT','ATLAS_BINDING_SELF_REFERENCE',
                        'ATLAS_VISIBLE_BINDING_REQUIRED','ATLAS_BINDING_ROLE_REQUIRED',
                        'ATLAS_BINDING_LABEL_REQUIRED','ATLAS_GEOMETRY_REFRAME_REQUIRED','ATLAS_PRIORITY_TARGET_REVIEW'}:continue
        row['reasons'] = list(row.get('reasons',[])) + [reason]
        row['status'] = 'disabled' if code in {'ATLAS_BINDING_ROLE_CONFLICT','ATLAS_BINDING_SELF_REFERENCE'} else 'conditional'
        if code in {'ATLAS_VISIBLE_BINDING_REQUIRED','ATLAS_BINDING_ROLE_REQUIRED','ATLAS_BINDING_LABEL_REQUIRED'}:row['binding_required']=True
    if report.get('status')=='conditional':
        from .adaptive_bindings import slot_spec
        from .visual_method_witness import scene_carrier_candidates
        identity=report.get('method_id') or report.get('id')
        for key,row in parameters.items():
            spec=slot_spec(identity,key)
            if spec and spec.role in ('line','opening'):
                hints=scene_carrier_candidates(scene,identity,spec.role)
                if hints:
                    row['scene_carrier_candidates']=hints


def admit_report(scene,report,policy,selection,*,preset=False,broad=False):
    """Enrich a report in place only within the opt-in call's private result."""
    canonical=report['status']
    info={'canonical_status':canonical,'status':canonical,'actual_image':'not_inspected',
          'classification':deepcopy(policy),'validation':None,
          'parameter_scope':'参数域仍是 canonical 局部适用性；只有完整共同见证通过门禁才可交付。',
          'scope':'authored_specification_only'}
    report['atlas']=info
    if canonical!='ready':
        if canonical=='conditional' and policy is not None:
            # A pending parameter bind cannot make an unconditionally
            # incompatible template applicable (e.g. no visible person eyes).
            # Do not replay or promote an incomplete witness.
            identity=report.get('method_id') or report.get('id')
            static_selection=selection or ({'selections':[{'id':identity,'params':report.get('selected',{})}]} if identity else None)
            if static_selection:
                blockers,_=_method_evidence(scene,static_selection,policy,preset=preset)
                # Triangle's stock strings are replaceable actor examples,
                # not an unconditional human prerequisite for nonhuman
                # geometry. Keep a pending *catalog default* conditional;
                # explicitly chosen human examples remain hard blockers.
                if not preset and identity == "atl-04-75612c4f7aa2":
                    pending_paths = {r.get("path") for r in _reasons(report)
                                     if r.get("code") == "CATALOG_BINDING_REQUIRED"}
                    sources = (report.get("recommended") or {}).get("sources", {})
                    replaceable = [r for r in blockers
                                   if r.get("code") in {"ATLAS_VISIBLE_ACTOR_REQUIRED", "ATLAS_VISIBLE_FACE_REQUIRED"}
                                   and r.get("path") in pending_paths
                                   and sources.get(r["path"].removeprefix("params.")) == "catalog_default"]
                    if replaceable:
                        report["reasons"] = [*_reasons(report), *[r for r in replaceable if r not in _reasons(report)]]
                        blockers = [r for r in blockers if r not in replaceable]
                if blockers:
                    info['status']=report['status']='disabled'
                    report['reasons']=[*_reasons(report),*blockers]
                    report['recommended']=None
                    report.pop('whole_scheme',None)
                    if 'next_command' in report:report['next_command']=None
        _annotate_parameter_evidence(scene,report)
        return report
    if not selection:
        # Defensive: a catalog-only ready/no witness is never authorization.
        report['status']='conditional'
        report['reasons']=[*_reasons(report),_why('ATLAS_NO_COMPLETE_WITNESS','selections','当前没有可完整重放的共同见证。')]
    else:
        blockers,reviews=_method_evidence(scene,selection,policy,preset=preset)
        if broad:
            from .visual_method_witness import broad_light_role_review
            for step in selection["selections"]:
                if role_review:=broad_light_role_review(scene,step["id"],policy):
                    reviews.append(_why("ATLAS_LIGHT_ROLE_REVIEW","fields.light",method_id=step["id"],**role_review))
        try:
            after=compose_methods(scene,selection,render_method)
        except (MethodError,OperationError) as exc:
            from .adaptive_recommendations import _scheme_error
            report['status']='conditional'
            report['reasons']=[*_reasons(report),*_scheme_error(exc)]
        else:
            authored,preview=_author_guard(scene,after,selection,preset=preset)
            validation=delivery_admission(after)
            info.update(validation=validation,preview=preview)
            reasons=[*blockers,*reviews,*authored,*validation['issues']]
            if (policy or {}).get('blocked'):
                reasons.extend(_why('ATLAS_POLICY_REVIEW','fields','存在当前镜头职责未解决的适用性约束。',details=b)
                               for b in policy['blocked'])
            if not any((r.get('before') or {}).get('value')!=(r.get('after') or {}).get('value') or
                       (r.get('before') or {}).get('status')!=(r.get('after') or {}).get('status') for r in preview['changes']):
                reasons.append(_why('ATLAS_NO_CHANGE','selections','当前选择不产生实际字段改变；无需推荐为有效新方案。'))
            if blockers or any(r['code']=='ATLAS_NOT_APPLICABLE' for r in authored):
                report['status']='disabled'
            elif reasons or not validation['coordination'] or not validation['strict_delivery']:
                report['status']='conditional'
            report['reasons']=[*_reasons(report),*reasons]
            if report['status']=='ready':
                info['selection']=deepcopy(selection)
    info['status']=report['status']
    if report['status']!='ready':
        report['recommended']=None
        report.pop('whole_scheme',None)
        if 'next_command' in report:report['next_command']=None
    _annotate_parameter_evidence(scene,report)
    return report


def _reasons(report):
    return report.get('reasons',[])


def atlas_method(scene,identity,report,*,bundle=False):
    return admit_report(scene,report,classify_for_recommend(scene),method_selection(identity,report,bundle=bundle))


def atlas_scheme(scene,report,*,preset=False):
    selection=(report.get('recommended') or {}).get('selection')
    return admit_report(scene,report,classify_for_recommend(scene),selection,preset=preset)
