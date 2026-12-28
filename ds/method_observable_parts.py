"""Exact reviewed motion/face recipe endpoints, not shot-size inference.

Only recipes whose instruction specifies a part as a visible carrier are
listed here. Each tuple is a required group (at least one member visible);
separate groups all have to survive the current explicit frame scope.
"""
from .core.domain_errors import OperationError

_HAND=('left_hand','right_hand')
_FEET=(('left_foot',),('right_foot',))
_EYE=('left_eye','right_eye')
_MOUTH=('mouth',)
_BROWS=('brows',)
_TORSO=('torso',)

# A complete gesture may require two visible hands rather than any hand.
_BOTH_HANDS=(('left_hand',),('right_hand',))
# Registry templates use left/right parameters for the active hand.
_ACTIVE_HAND={
    'atl-21-499e2fa97608':'reach_hand',
    'atl-21-b09f3bacc6cd':'working_hand',
    'atl-21-f205d971f51b':'handle_hand',
    'atl-21-73345405b770':'shaft_hand',
    'atl-21-9a557ffcabd1':'shade_hand',
    'atl-26-090582cfb2a0':'hand',
}
_LOCAL={
    'atl-21-03525b87cb96':(*_FEET,_HAND),
    'atl-21-160fed5e154c':(*_FEET,_HAND),
    'atl-21-28ac067d2757':_BOTH_HANDS,
    'atl-21-499e2fa97608':(_TORSO,),
    'atl-21-65080a47f582':_FEET,
    'atl-21-73345405b770':(_HAND,),
    'atl-21-7c38139f1f50':_FEET,
    'atl-21-7d6f14ef8165':_BOTH_HANDS,
    'atl-21-9a557ffcabd1':(_BROWS,),
    'atl-21-ad5e11d6c7f6':_FEET,
    'atl-21-b09f3bacc6cd':(('hair',),),
    'atl-21-bd2c6729f388':_BOTH_HANDS,
    'atl-21-be590d06ab53':_FEET,
    'atl-21-d529dbcd2202':_FEET,
    'atl-21-ed273f18e9e6':(*_FEET,*_BOTH_HANDS),
    'atl-21-efafee3c58cf':(*_FEET,_HAND),
    'atl-21-f205d971f51b':(('left_foot','right_foot'),),
    'atl-21-fd835ac9e3ac':_FEET,
    'atl-22-2fed15a244cf':(('face',),),
    'atl-22-3c818033bd0d':(_BROWS,('face',)),
    'atl-22-a595f1e49314':(('face',),),
    'atl-22-ae8753d2fa52':(('nose',),),
    'atl-22-f2a7a5e5e5c3':(_BROWS,),
    'atl-22-8d7868c625d3':(_BROWS,),
    'atl-22-b020be24a019':(_BROWS,),
    'atl-22-93940007fb5e':(_BROWS,),
    'atl-26-090582cfb2a0':(_HAND,),
    'atl-26-793b08ea492d':(_HAND,),
    'atl-26-e50531418113':(_HAND,),
}
for _mid in ('atl-22-4c3aa88c57a1','atl-22-6b0575d7e1d3','atl-22-7d426d13f623',
             'atl-22-db2dfb383f33','atl-22-ec84764dcea0','atl-22-f19818213657'):
    _LOCAL[_mid]=(_MOUTH,)
_GAZE=frozenset(('atl-22-06af02aa0b17','atl-22-0f5621eff52b','atl-22-2a98fc6a4c07',
                'atl-22-881298fef213','atl-22-b49eaf0b9d32','atl-22-c2a4f3682cdf',
                'atl-22-cfdfb51d6cf8','atl-22-d6089c1c02fe','atl-22-e1c493bd8462'))
for _mid in _GAZE:
    _LOCAL[_mid]=(_EYE,)

_GROUP={
    'atl-21-58979dc4894d':(_HAND,),
    'atl-21-8de79184800f':_FEET,
    'atl-21-b7afd2c1027a':_FEET,
    'atl-21-be6c9914cad6':(_HAND,),
    'atl-21-dbad5d0b5d73':(_HAND,),
    'atl-21-fdc84044a883':(*_FEET,('left_arm','right_arm','left_hand','right_hand')),
    'atl-26-090582cfb2a0':(_HAND,),
}


def _closed(scene, actor):
    from .actor_applicability import actor_owners
    from .face_guards import _actor_facts
    fields=scene['fields']
    prefix=actor_owners(fields)[actor]
    blocking=scene.get('production',{}).get('blocking',{}).get('actors',{}).get(actor,{})
    path=f'production.blocking.actors.{actor}.gaze'
    return bool(_actor_facts(fields,prefix,blocking.get('gaze'),path)['closed_eyes'])


def check_observable_method_parts(scene:dict, result:dict, actors:list[str], subject:str|None)->None:
    """Reject incompatible explicit scope, not a missing proof of appearance."""
    from .frame_visibility import explicit_body_part_exclusions, motion_part_visible, reference_part_visible
    identity=result['id']
    values=result.get('parameters',{})
    if identity=='atl-04-7d2bebc94d76' and values.get('figure_relation')=='面部避开斜线边缘':
        from .portrait_cues import face_receiver_state
        from .shot_language import shadow_diagonal_carrier
        carrier=shadow_diagonal_carrier(scene["fields"],goal=scene.get("goal"))
        if carrier is None or carrier!=values.get("diagonal_element"):
            raise OperationError("method_shadow_carrier_required","需明确当前受光面及真实阴影斜边，不按模板创造载体。",
                                 method_id=identity,path="fields.light")
        from .actor_applicability import scene_actor_ids
        roster=scene_actor_ids(scene)
        if len(roster)!=1 or not all(face_receiver_state(scene,a)=="visible" for a in roster):
            raise OperationError("method_required_part_hidden","需绑定唯一可见脸部，以确认阴影边界与人物关系。",
                                 method_id=identity,path="fields.framing.value")
    for actor in actors:
        groups=[]
        if actor==subject:
            groups.extend(_LOCAL.get(identity,()))
            key=_ACTIVE_HAND.get(identity)
            if key is not None:
                hand=values.get(key)
                if hand in ('左手','右手'):
                    groups.append(('left_hand' if hand=='左手' else 'right_hand',))
                elif hand in ('双手','两手'):
                    groups.extend(_BOTH_HANDS)
            if identity=='atl-26-793b08ea492d':
                limb=values.get('limb')
                if limb=='双手托底':groups.extend(_BOTH_HANDS)
                elif limb in ('左手托底','右手托底'):
                    groups.append(('left_hand' if limb.startswith('左') else 'right_hand',))
            if identity in _GAZE and _closed(scene,actor):
                raise OperationError('method_required_eyes_closed','该视线手法需要可见的睁开眼位，与当前明确闭眼状态不相容。',
                                     method_id=identity,subject=actor,path='fields.framing.value')
        groups.extend(_GROUP.get(identity,()))
        if not groups:continue
        excluded=explicit_body_part_exclusions(scene,actor)
        for group in groups:
            if group==('face',):
                visible='face' not in excluded and reference_part_visible(scene,actor,'face')
            else:
                visible=any(motion_part_visible(scene,actor,part,explicit_excluded=excluded) for part in group)
            if not visible:
                raise OperationError('method_required_part_hidden','该手法明写必须可见的身体部位，但当前取景已排除；请换用相容手法或修改景别。',
                                     method_id=identity,subject=actor,required_any=list(group),path='fields.framing.value')
