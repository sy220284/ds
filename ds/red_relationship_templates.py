"""Opt-in projected alignment, partition and functional-hand composition recipes.

Private reference images are not runtime inputs.  Recipes bind only the caller's
already-declared subjects, props and support surfaces.  They author 2D layout;
checks for the resulting image remain explicit human/renderer acceptance work.
"""
from __future__ import annotations

from .body_contacts import contact_hand_targets

import re
from .workflow import WorkflowError
from .composition_guards import _hands

_SIDE = {'left':'左', 'right':'右'}
_ACTIVE = {'specified', 'inherited', 'variable'}
_ACTOR = re.compile(r'subjects\.([a-z0-9][a-z0-9_-]{0,47})\.[^.]+\Z')


def _binding(kind, label):
    return {'type':kind, 'label':label, 'required':True}


def _number(label, default, minimum, maximum):
    return {'type':'number','label':label,'default':default,'min':minimum,'max':maximum,'unit':'normalized_frame'}


def _choice(label, default, choices):
    return {'type':'enum','label':label,'default':default,'choices':choices}


def _recipe(title, prefix, parameters, checks):
    return {'title':title,'prefix':prefix,'actor_count':1,'framing_policy':'partial',
            'parameters':{'actor':_binding('subject_id','当前场景中已声明的唯一人物'),
                          'side':_choice('人物位于画面哪侧','left',_SIDE),**parameters},
            'checks':checks}


RECIPES = {
    'palm-far-object-alignment': _recipe('掌缘与远物底缘借位','tpl-palm-',{
        'target':_binding('object_id','已声明的远处实景物件'),
        'hand':_choice('面向远物摊开的手','left',_SIDE),
        'alignment_y':_number('掌缘与远物底缘的共用画面高度',.60,.48,.68),
        'target_height':_number('远物在画面中的高度',.15,.08,.22),
    },[
        '掌面上缘与远物底缘在屏幕中对齐；远物仍在后景，不是掌中微缩道具。',
        '掌缘和远物底部均可辨，真实距离通过环境与遮挡层次保留；没有身体触及远物。',
        '人物与远物都来自当前场景，换场景时只绑定新对象，不携带旧人物、穿搭或风格。',
    ]),
    'window-plane-separation': _recipe('透窗两侧近缘对位','tpl-pane-',{
        'pane':_binding('object_id','已声明的可见透明窗面'),
        'target':_binding('object_id','窗另一侧已声明的物件或动物可见部位'),
        'clearance':_number('两侧轮廓各自离窗面的画面留量',.012,.005,.04),
        'alignment_y':_number('两侧近缘的共用视平高度',.44,.30,.62),
    },[
        '人物近缘、可见窗面、另一侧对象依次分层；两侧轮廓没有越过玻璃或互相穿透。',
        '目标可以是已声明的动物部位或普通物件；没有新增动物、镜中替身或第二个人。',
        '同高对位是构图关系，玻璃两侧没有被画成实际贴碰；光色仍遵循原场景设置。',
    ]),
    'two-hand-prop-support': _recipe('双手分工持物与躯干支撑','tpl-hold-',{
        'prop':_binding('object_id','已声明的完整道具'),
        'grip_part':_binding('object_id','已声明的提握部位，例如同一道具的提梁或上缘'),
        'bearing_part':_binding('object_id','已声明的承托部位，例如同一道具底面'),
        'support':_binding('object_id','已声明的承重地面或坐面，kind=support'),
        'grip_hand':_choice('提握手，另一手承托','left',_SIDE),
        'stance':_choice('支撑姿态','standing',{'standing':'站立落脚','seated':'坐姿承重'}),
    },[
        '一手确实握住选定提握部位，另一手托住承托部位；两手不串到其他物件。',
        '两部位明确属于同一道具；手指弯曲、接触阴影与物体受力合理，道具没有悬空穿手。',
        '躯干重心落在已声明支撑面上，肩肘有舒展空间；不改既有表情、注视目标或穿搭。',
    ]),
    'supported-reach-to-prop': _recipe('有支撑的伸手与接触阶段','tpl-reach-',{
        'target':_binding('object_id','已声明的目标或明确部件，例如果实、叶片或把手'),
        'support':_binding('object_id','已声明的承重地面或坐面，kind=support'),
        'hand':_choice('执行伸手动作的手','left',_SIDE),
        'stage':_choice('动作阶段','reach',{'reach':'尚未触及','contact':'刚触及'}),
        'reach_gap':_number('尚未触及时的画面间距',.035,.015,.07),
    },[
        '尚未触及与刚触及在指端间距上有可见区别，不能把伸手途中画成持稳或已采下。',
        '躯干和落脚面有支撑，肩肘到手部形成连贯动作；手不同时接触另一道具。',
        '目标来自当前场景，既有视线保留；若要眼手同向，另行显式指定注视目标。',
    ]),
}


for _identity, _parts in {
    'palm-far-object-alignment': ['{hand}_hand', 'torso'],
    'window-plane-separation': ['face'],
    'two-hand-prop-support': ['left_hand', 'right_hand', 'torso'],
    'supported-reach-to-prop': ['{hand}_hand', 'torso', 'feet'],
}.items():
    RECIPES[_identity]['required_parts'] = _parts


def _fail(message, path):
    raise WorkflowError('template_relationship_conflict',message,path)


def _context(scene, identity, p):
    fields=scene.get('fields',{})
    subjects={m[1] for key in fields if (m:=_ACTOR.fullmatch(key))}
    if any(k.startswith('character.') for k in fields):subjects.add('main')
    if subjects != {p['actor']}:
        _fail('模板只使用当前明确的单个人物。','params.actor')
    blocking=scene.get('production',{}).get('blocking',{})
    objects=blocking.get('objects',{})
    selected=[]
    for key,spec in RECIPES[identity]['parameters'].items():
        if spec['type']=='object_id':
            if p[key] not in objects:_fail('物件或部位尚未声明，请先填写当前对象。','params.'+key)
            selected.append(p[key])
    if len(selected)!=len(set(selected)):
        _fail('不同功能位置须绑定不同的已声明物件或部位。','params')
    return fields,objects,blocking.get('actors',{}).get(p['actor'],{})


def _visible(scene, fields, actor, hands=(), head=False, feet=False, torso=False):
    from .scene_templates import _require_visible_parts
    needed = [side+'_hand' for side in hands]
    if head:needed.append('face')
    if feet:needed.append('feet')
    if torso:needed.append('torso')
    _require_visible_parts(scene, actor, needed)
    entry=fields.get('framing',{})
    value=entry.get('value') if entry.get('status') in _ACTIVE else None
    if isinstance(value,str):value={'shot':value}
    if not isinstance(value,dict):return
    excluded=value.get('excluded',[])
    owners={f'subjects.{actor}'} | ({'character'} if actor=='main' else set())
    blocked={side for token in excluded for owner,side in _hands(token) if owner in owners or owner=='*'}
    if set(hands)&blocked:_fail('模板需要的手已指定出画，请先调整取景。','framing.excluded')
    parts=({'head','face','头部','脸部'} if head else set()) | ({'feet','left_foot','right_foot','脚','双脚'} if feet else set())
    tokens=parts | {f'{owner}.{part}' for owner in owners for part in parts}
    if tokens.intersection(excluded):_fail('模板需要的部位已指定出画，请先调整取景。','framing.excluded')
    if feet:
        from .scene_templates import _FULL_FIGURE_INCOMPATIBLE
        for key in ('shot','scale','shot_size','shot_scale','distance_class','size','景别'):
            raw=value.get(key)
            if isinstance(raw,str) and re.sub(r'[-_\s]+',' ',raw.strip().lower()) in (_FULL_FIGURE_INCOMPATIBLE | {'half body'}):
                _fail('有支撑的站姿模板需要完整承重轮廓，请先调整景别。','framing.'+key)
    # A tiny face-only shot cannot carry hands, a real support surface or a window pair.
    for key in ('shot','scale','shot_size','shot_scale','distance_class','size','景别'):
        raw=value.get(key)
        if isinstance(raw,str) and re.sub(r'[-_\s]+',' ',raw.strip().lower()) in {
            '极特写','大特写','超近景','脸部特写','面部特写','头像','headshot','extreme close up'}:
            _fail('当前紧裁切无法容纳模板要求的关系，请先改景别。','framing.'+key)


def _support(objects, actor, p):
    if objects[p['support']]['kind']!='support':_fail('人物支撑面须声明为 support。','params.support')
    if actor.get('airborne') or actor.get('phase')=='airborne':
        _fail('当前人物已指定腾空，与有支撑姿态冲突。','production.blocking.actors')
    old=actor.get('support',{}).get('target')
    if old and old!='object:'+p['support']:
        _fail('当前支撑对象与模板选择不同，请先统一。','params.support')


def _action_stage_guard(scene, fields, actor, p):
    stages = [actor.get('action_stage')]
    prefix = 'character' if p['actor']=='main' and any(k.startswith('character.') for k in fields) else 'subjects.'+p['actor']
    for leaf in ('pose','action'):
        entry = fields.get(prefix+'.'+leaf,{})
        value = entry.get('value') if entry.get('status') in _ACTIVE else None
        if isinstance(value,dict):stages.append(value.get('action_stage'))
    frame = scene.get('production',{}).get('blocking',{}).get('frame_action')
    if isinstance(frame,dict) and frame.get('subject')==p['actor']:stages.append(frame)
    if any(isinstance(stage,dict) and stage for stage in stages):
        _fail('当前已有明确 action_stage；请先协调该动作阶段，再应用手部关系模板。',prefix+'.action')


def _check_palm(scene,p):
    fields,objects,actor=_context(scene,'palm-far-object-alignment',p)
    _action_stage_guard(scene,fields,actor,p)
    _visible(scene,fields,p['actor'],(p['hand'],),torso=True)
    if p['hand'] in contact_hand_targets(actor):
        _fail('借位的摊开手已有实际接触目标，不能同时虚托远物。','production.blocking.actors')


def _check_pane(scene,p):
    fields,objects,actor=_context(scene,'window-plane-separation',p)
    _visible(scene,fields,p['actor'],head=True)
    if 'object:'+p['target'] in contact_hand_targets(actor).values():
        _fail('人物已经声明接触窗另一侧对象，请先解除冲突。','production.blocking.actors')


def _check_hold(scene,p):
    fields,objects,actor=_context(scene,'two-hand-prop-support',p)
    _action_stage_guard(scene,fields,actor,p)
    _visible(scene,fields,p['actor'],('left','right'),feet=p['stance']=='standing',torso=True)
    _support(objects,actor,p)
    for key in ('grip_part','bearing_part'):
        if objects[p[key]].get('part_of') != 'object:'+p['prop']:
            _fail('部位须通过 part_of 明确归属于当前完整道具。','production.blocking.objects.'+p[key]+'.part_of')
    if actor.get('phase','hold') not in {'hold','rest'}:
        _fail('双手持稳模板与当前动作阶段不同，请先统一。','production.blocking.actors')
    for hand,target in contact_hand_targets(actor).items():
        expected=p['grip_part'] if hand==p['grip_hand'] else p['bearing_part']
        if target not in {'object:'+p['prop'],'object:'+expected}:
            _fail('该手已有其他接触目标，与指定提握或承托部位冲突。','production.blocking.actors')


def _check_reach(scene,p):
    fields,objects,actor=_context(scene,'supported-reach-to-prop',p)
    _action_stage_guard(scene,fields,actor,p)
    _visible(scene,fields,p['actor'],(p['hand'],),feet=True,torso=True)
    _support(objects,actor,p)
    if actor.get('phase',p['stage'])!=p['stage']:
        _fail('伸手或接触阶段与当前已声明阶段不同。','production.blocking.actors')
    target=contact_hand_targets(actor).get(p['hand'])
    if target and (p['stage']=='reach' or target!='object:'+p['target']):
        _fail('动作手已有接触目标，与本次动作阶段或目标冲突。','production.blocking.actors')


def _palm(p,names,aspect):
    from .scene_templates import _anchor,_relation,_values
    left=p['side']=='left'; x=.58 if left else .42
    y=p['alignment_y']; height=p['target_height']; width=height*.65/aspect
    body_width=min(.27,.17/aspect); body_center=.22 if left else .78
    anchors=[
        _anchor('tpl-palm-person','保持原身份的近处人物',[body_center-body_width/2,.31,body_width,.57],'人物轮廓','foreground',p['actor']),
        _anchor('tpl-palm-hand',_SIDE[p['hand']]+'掌朝上的可见掌缘',[x-.12,y,.24,.045],'屏幕对齐基准','foreground',p['actor']),
        _anchor('tpl-palm-target',names['target']+'的完整可见轮廓',[x-width/2,y-height,width,height],'远处实景主体','background'),
    ]
    return _values(
        f"近处人物的{_SIDE[p['hand']]}掌朝上，掌缘与远处「{names['target']}」底缘在屏幕坐标同高、居中对齐。"
        '这是借位，不是托住微缩物件：手在前景，实景目标在后景，二者保持真实空间距离。',
        '人物局部、摊开的掌缘与远物完整底部同框；保留远物周围环境，不强制改变原焦段或景深。',
        anchors,['tpl-palm-hand','tpl-palm-target','tpl-palm-person'],
        {'tpl-palm-person':'subject:'+p['actor'],'tpl-palm-hand':'subject:'+p['actor'],'tpl-palm-target':'object:'+p['target']},
        visible=[f"subjects.{p['actor']}.{p['hand']}_hand"],
        relations=[_relation('in_front_of','tpl-palm-hand','tpl-palm-target'),_relation('no_overlap','tpl-palm-hand','tpl-palm-target')])


def _pane(p,names,aspect):
    from .scene_templates import _anchor,_relation,_values
    left=p['side']=='left'; y=p['alignment_y']; gap=p['clearance']; edge=.0125
    width=min(.25,.17/aspect)
    lx=.5-edge-gap-width;rx=.5+edge+gap
    anchors=[
        _anchor('tpl-pane-face','人物朝向窗面的近侧面部轮廓',[lx if left else rx,y-.10,width,.20],'人物近缘','foreground',p['actor']),
        _anchor('tpl-pane-boundary',names['pane']+'的可见分隔面',[.5-edge,.16,edge*2,.66],'实体透明分隔','midground'),
        _anchor('tpl-pane-target',names['target']+'的朝窗近缘',[rx if left else lx,y-.10,width,.20],'另一侧已声明对象','background'),
    ]
    a,b=('tpl-pane-face','tpl-pane-target') if left else ('tpl-pane-target','tpl-pane-face')
    return _values(
        f"人物与「{names['target']}」分处「{names['pane']}」两侧，朝窗的近缘同高对位。"
        '透明分隔面可见，两侧轮廓各留间隙，均不越过玻璃；这是隔窗对位，不是实际触碰或亲吻。',
        '同时保留人物近侧面部、可见玻璃分隔和已声明的另一侧对象；不追加动物或第二个人。',
        anchors,['tpl-pane-face','tpl-pane-boundary','tpl-pane-target'],
        {'tpl-pane-face':'subject:'+p['actor'],'tpl-pane-boundary':'object:'+p['pane'],'tpl-pane-target':'object:'+p['target']},
        visible=[f"subjects.{p['actor']}.face"],
        relations=[_relation('no_overlap',a,'tpl-pane-boundary'),_relation('no_overlap',b,'tpl-pane-boundary'),
                   _relation('left_of',a,'tpl-pane-boundary'),_relation('left_of','tpl-pane-boundary',b),
                   _relation('in_front_of','tpl-pane-face','tpl-pane-boundary'),_relation('in_front_of','tpl-pane-boundary','tpl-pane-target')])


def _hold(p,names,aspect):
    from .scene_templates import _anchor,_relation,_values
    seated=p['stance']=='seated'; sy=.77 if seated else .91
    cx=.58; grip=p['grip_hand']; bearing='right' if grip=='left' else 'left'
    anchors=[
        _anchor('tpl-hold-torso','有支撑的躯干及承重轮廓',[.18,.15,.40,sy-.15],'躯干重心','midground',p['actor']),
        _anchor('tpl-hold-prop',names['prop'],[cx-.13,.39,.26,.24],'完整道具','foreground'),
        _anchor('tpl-hold-grip-part',names['grip_part'],[cx-.055,.37,.11,.025],'明确提握部位','foreground'),
        _anchor('tpl-hold-bearing-part',names['bearing_part'],[cx-.09,.63,.18,.025],'明确承托部位','foreground'),
        _anchor('tpl-hold-grip-hand',_SIDE[grip]+'手提握',[cx-.055,.325,.11,.045],'提握手','foreground',p['actor']),
        _anchor('tpl-hold-bearing-hand',_SIDE[bearing]+'手承托',[cx-.09,.655,.18,.045],'承托手','foreground',p['actor']),
        _anchor('tpl-hold-ground',names['support'],[.12,sy,.54,.055],'人物承重面','midground'),
    ]
    # Side only changes screen placement, never swaps anatomical left/right hands.
    if p['side']=='right':
        for row in anchors:row['box'][0]=round(1-row['box'][0]-row['box'][2],6)
    bind={key:'object:'+p[param] for key,param in [('tpl-hold-prop','prop'),('tpl-hold-grip-part','grip_part'),('tpl-hold-bearing-part','bearing_part'),('tpl-hold-ground','support')]}
    bind.update({key:'subject:'+p['actor'] for key in ('tpl-hold-torso','tpl-hold-grip-hand','tpl-hold-bearing-hand')})
    return _values(
        f"「{names['prop']}」由双手分工持稳：{_SIDE[grip]}手提握其已声明部位「{names['grip_part']}」，"
        f"{_SIDE[bearing]}手承托其已声明部位「{names['bearing_part']}」。"
        f"人物{'坐姿' if seated else '站姿'}重心落在「{names['support']}」上，肩肘到腕部连续，双手不承担互相矛盾的任务。",
        '完整道具、两处功能不同的手部接触、躯干和支撑面同框；原有表情与注视方向保持。',
        anchors,['tpl-hold-grip-hand','tpl-hold-bearing-hand','tpl-hold-prop','tpl-hold-torso'],bind,
        visible=[f"subjects.{p['actor']}.left_hand",f"subjects.{p['actor']}.right_hand"],
        relations=[_relation('touch','tpl-hold-grip-hand','tpl-hold-grip-part'),_relation('touch','tpl-hold-bearing-part','tpl-hold-bearing-hand'),_relation('touch','tpl-hold-torso','tpl-hold-ground')])


def _reach(p,names,aspect):
    from .scene_templates import _anchor,_relation,_values
    left=p['side']=='left'; gap=p['reach_gap'] if p['stage']=='reach' else 0
    target_x=.66;hand_width=.12;hand_x=target_x-gap-hand_width
    anchors=[
        _anchor('tpl-reach-torso','保持支撑的躯干与下肢',[.18,.20,.30,.66],'稳定承重链','midground',p['actor']),
        _anchor('tpl-reach-hand',_SIDE[p['hand']]+'手的指端动作区',[hand_x,.44,hand_width,.06],'执行动作的手','foreground',p['actor']),
        _anchor('tpl-reach-target',names['target'],[target_x,.42,.12,.10],'已声明动作目标','foreground'),
        _anchor('tpl-reach-ground',names['support'],[.12,.86,.45,.06],'承重地面','midground'),
    ]
    if not left:
        for row in anchors:row['box'][0]=round(1-row['box'][0]-row['box'][2],6)
    stage='伸向目标但尚未触及，指端留出清楚间距' if p['stage']=='reach' else '指端刚触及目标，尚未提起或采下'
    return _values(
        f"人物以「{names['support']}」为支撑，{_SIDE[p['hand']]}手朝「{names['target']}」{stage}。"
        '躯干重心稳定，肩肘到腕部连贯；另一手不被自动改写，视线仍遵循已有设定。',
        '动作手、完整目标和人物承重轮廓同框，接触阶段由指端间距辨认。',
        anchors,['tpl-reach-hand','tpl-reach-target','tpl-reach-torso'],
        {'tpl-reach-hand':'subject:'+p['actor'],'tpl-reach-torso':'subject:'+p['actor'],'tpl-reach-target':'object:'+p['target'],'tpl-reach-ground':'object:'+p['support']},
        visible=[f"subjects.{p['actor']}.{p['hand']}_hand"],
        relations=[_relation('touch' if p['stage']=='contact' else 'no_overlap','tpl-reach-hand','tpl-reach-target'),_relation('touch','tpl-reach-torso','tpl-reach-ground')])


BUILD={'palm-far-object-alignment':_palm,'window-plane-separation':_pane,
       'two-hand-prop-support':_hold,'supported-reach-to-prop':_reach}
CHECK={'palm-far-object-alignment':_check_palm,'window-plane-separation':_check_pane,
       'two-hand-prop-support':_check_hold,'supported-reach-to-prop':_check_reach}
