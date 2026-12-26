"""Canonical visible brow, cheek and jaw controls.

State denotes the current visible structure, phase the instant of its motion.
Phase alone is never evidence of a different still. Side is relative to the
actor, not a guessed screen coordinate. Intensities describe visible amplitude.
"""
from __future__ import annotations

LOCAL_STATES = {
    'brow_expression': {
        'rest':'眉峰处在自然静息位置，眉间不额外挤压',
        'inner_up':'内眉尖抬起，眉尾保持自然位置',
        'inner_in':'两侧内眉向眉心收拢',
        'outer_peak_up':'外眉峰上提',
        'tail_up':'眉尾上挑',
        'even_raise':'双眉整体上抬，眉间间距保持原样',
    },
    'cheek_expression': {
        'rest':'面颊软组织回到自然轮廓，不额外绷紧',
        'lift':'上颊向上抬起，眼下轮廓随之改变',
        'puff':'面颊软组织向外鼓起',
    },
    'jaw_expression': {
        'rest':'下颌停在自然休息位置，咬肌不鼓紧',
        'drop':'下颌沿自然开合方向下放，下巴不向前顶',
        'brace':'咬肌收紧，保持下颌原有边线',
        'tuck':'颏端向内收，不靠抬头或改动原有轮廓实现',
    },
}
LOCAL_SIDES={'both':'双侧','left':'人物自身左侧为主','right':'人物自身右侧为主',
             'single':'仅一侧，未限定左右'}
LOCAL_INTENSITIES={'subtle':'变化轻微、保留自然轮廓','clear':'轮廓变化明确但不夸张'}
LOCAL_PHASES={'settled':'已经回到静息位置','held':'保持当前形态','emerging':'动作刚起','releasing':'动作正在卸力回落'}
_SIDE_STATES={
    'brow_expression':{'inner_up':set(LOCAL_SIDES),'inner_in':{'both'},
                        'outer_peak_up':set(LOCAL_SIDES),'tail_up':set(LOCAL_SIDES),'even_raise':{'both'}},
    'cheek_expression':{'lift':set(LOCAL_SIDES),'puff':set(LOCAL_SIDES)},
    'jaw_expression':{'brace':set(LOCAL_SIDES)},
}
_KEYS={'state','side','intensity','phase','description'}


def local_value_problem(axis,value):
    if not isinstance(value,dict) or not value or set(value)-_KEYS:
        return '局部动态只接受 state、side、intensity、phase 和可见 description。'
    if 'description' in value and (not isinstance(value['description'],str) or not value['description'].strip()):
        return 'description 须为非空的可见描述。'
    if 'state' not in value:
        return None if set(value)=={'description'} else '侧向、强度或相位必须附于明确的可见 state。'
    state=value['state']
    if not isinstance(state,str) or state not in LOCAL_STATES[axis]:
        return 'state 须为 '+ '、'.join(LOCAL_STATES[axis])+'。'
    for key,choices in (('side',LOCAL_SIDES),('intensity',LOCAL_INTENSITIES),('phase',LOCAL_PHASES)):
        if key in value and (not isinstance(value[key],str) or value[key] not in choices):
            return f'{key} 须为 '+ '、'.join(choices)+'。'
    if 'side' in value and value['side'] not in _SIDE_STATES[axis].get(state,set()):
        return '当前状态不支持这个侧向；静息、颏端内收与整体发力不能任意指定单侧。'
    if state=='rest' and 'intensity' in value:
        return '静息状态不声明运动幅度。'
    phase=value.get('phase')
    if phase is not None and phase not in ({'settled','releasing'} if state=='rest' else {'held','emerging','releasing'}):
        return '相位须与当前可见状态相容。'
    return None


def local_prompt_parts(axis,value):
    data=dict(value);description=data.pop('description',None)
    state=data.pop('state',None);side=data.pop('side',None)
    intensity=data.pop('intensity',None);phase=data.pop('phase',None)
    pieces=[]
    if state:
        cue=LOCAL_STATES[axis][state]
        # A single bilateral primitive already contains "双眉/两侧" in its
        # description. Do not repeat a redundant bilateral label.
        if side and (side!='both' or not any(word in cue for word in ('双眉','两侧','双侧'))):
            cue=LOCAL_SIDES[side]+'：'+cue
        if intensity:
            cue+='，'+LOCAL_INTENSITIES[intensity]
        if phase=='releasing':
            cue+='，'+('从发力形态回到静息' if state=='rest' else '仍保留当前可见变化，正在释放张力')
        elif phase=='emerging':
            cue+='，动作刚起'
        pieces.append(cue)
    if description and description not in pieces:pieces.append(description)
    return pieces,data


def local_state_facts(axis,value):
    """Exact typed facts, including a known physical side only when stated."""
    if axis not in LOCAL_STATES or local_value_problem(axis,value):return
    state=value.get('state')
    if state is None:return
    yield (axis,state)
    side=value.get('side')
    if axis=='brow_expression' and state=='tail_up' and side in ('left','right'):
        yield (axis,side+'_tail_up')
    if axis=='cheek_expression' and state=='lift' and side in ('left','right'):
        yield (axis,side+'_lift')


def method_local_value(result:dict):
    """Map existing precise brow-only recipes to the same typed owner."""
    identity=result.get('id')
    known={'atl-22-8d7868c625d3','atl-22-b020be24a019','atl-22-93940007fb5e'}
    if identity not in known:return None
    from .methods import render_method
    from .core.domain_errors import OperationError
    replay=render_method(identity,result.get('parameters'))
    if any(replay.get(k)!=result.get(k) for k in ('target','parameters','instruction','writes')):
        raise OperationError('method_local_contract','局部眉态须来自完整登记方法实例。')
    params=result['parameters']
    if identity=='atl-22-8d7868c625d3':
        state='outer_peak_up' if params['movement']=='只提外眉峰' else 'tail_up'
        # "另一侧略收" is preserved separately in the exact method description;
        # this is not the stricter asset primitive "另一侧保持原位".
        side='left' if params['side']=='人物自身左眉' else 'right'
        return {'state':state,'side':side,'intensity':'subtle','phase':'held','description':result['instruction']}
    if identity=='atl-22-b020be24a019':
        return {'state':'even_raise','side':'both',
                'intensity':'subtle' if params['rise']=='两眉同时稍提' else 'clear',
                'phase':'emerging','description':result['instruction']}
    return {'state':'inner_up','side':'both',
            'intensity':'subtle' if params['rise']=='两侧眉内端微抬' else 'clear',
            'phase':'held','description':result['instruction']}


def local_control_visible(scene,actor,axis):
    """Exact coarse region proof only; never infer a hidden left/right cheek."""
    from .frame_visibility import motion_part_visible, explicit_body_part_exclusions, reference_part_visible
    excluded=explicit_body_part_exclusions(scene,actor)
    if axis=='brow_expression':
        return motion_part_visible(scene,actor,'brows',explicit_excluded=excluded)
    return 'face' not in excluded and reference_part_visible(scene,actor,'face')
