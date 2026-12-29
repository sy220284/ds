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
    'atl-15-51dd05a9d11a':(_TORSO,),
    'atl-15-8f455264550e':(*_FEET,_TORSO),
    'atl-15-cb4cb8001760':(*_FEET,_TORSO),
    'atl-21-7d6f14ef8165':(('left_leg','right_leg'),*_BOTH_HANDS),
    'atl-21-03525b87cb96':(*_FEET,_HAND),
    'atl-21-160fed5e154c':(*_FEET,_HAND),
    'atl-21-28ac067d2757':_BOTH_HANDS,
    'atl-21-499e2fa97608':(_TORSO,),
    'atl-21-65080a47f582':_FEET,
    'atl-21-73345405b770':(_HAND,),
    'atl-21-7c38139f1f50':_FEET,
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


# These are the actual 11 registered static/phase pose mechanisms, not a
# classifier of arbitrary prompt words. The body state and support are
# independent from shot visibility and never inferred from the recipe itself.
_POSE_KIND={
    'atl-15-cb4cb8001760':'standing',
    'atl-21-03525b87cb96':'low',
    'atl-21-160fed5e154c':'standing',
    'atl-21-65080a47f582':'seated',
    'atl-21-7c38139f1f50':'standing',
    'atl-21-7d6f14ef8165':'seated',
    'atl-21-ad5e11d6c7f6':'seated',
    'atl-21-ed273f18e9e6':'standing',
    'atl-21-efafee3c58cf':'seated',
}
_POSE_PHASES={'atl-15-51dd05a9d11a','atl-15-8f455264550e'}
POSE_RECIPES=frozenset(_POSE_KIND)|_POSE_PHASES
_BODY_STATES={'standing','stride','backstep','low','seated','lying','jump','jump_prepare','landing',
              'running','airborne','squat','kneel','cycling','dribble','shoot'}
_POSE_SUPPORTS={
    'atl-21-160fed5e154c':(r'墙面|墙壁|墙',),
    'atl-21-65080a47f582':(r'椅背|靠背椅|高背椅|椅子靠背|靠背',),
    'atl-21-7c38139f1f50':(r'台阶|楼梯|旋梯|踏面',),
    'atl-21-ad5e11d6c7f6':(r'台阶|楼梯|旋梯|踏面',),
    'atl-21-ed273f18e9e6':(r'衣袋|口袋|裤袋|裤兜|衣兜',),
    'atl-21-efafee3c58cf':(r'椅子|座椅|木椅|长椅|椅面|椅边|椅背',),
}


def _pose_base(pose):
    """Separate existing actor prose from complete registered pose layers."""
    from .linked_method_contract import _matches
    sources=str(pose.get('source','')).split(' + ')
    ids=POSE_RECIPES & {tok.removeprefix('method:') for tok in sources if tok.startswith('method:')}
    text=pose.get('value')
    if not isinstance(text,str):
        return '',ids,False
    if not ids:
        return text,ids,True
    spans=[]
    for mid in sorted(ids):
        matches,ok=_matches(mid,text,parameters=True)
        if not ok or not matches:
            return '',ids,False
        spans.extend((start,end) for start,end,_ in matches)
    if not all(a[1]<=b[0] for a,b in zip(sorted(spans),sorted(spans)[1:])):
        return '',ids,False
    for start,end in sorted(spans,reverse=True):
        text=text[:start]+text[end:]
    return text.strip('；'),ids,True


def refine_literal_pose(existing,result):
    """Replace the generated recipe, not the author's initial pose fact."""
    if result['id'] not in POSE_RECIPES:
        return None
    sources=str(existing.get('source','')).split(' + ')
    if 'intent:literal' not in sources:
        return None
    text,ids,complete=_pose_base(existing)
    if not complete or not text:
        raise OperationError('method_pose_recipe_review_required','原文姿势与既有配方无法准确分离，请先明确修订原文。')
    retained=[tok for tok in sources if tok.removeprefix('method:') not in ids]
    return text+'；'+result['instruction'],' + '.join([*retained,'method:'+result['id']])


def _pose_source(scene,actor,identity):
    """Actor-owned facts independent of a persisted copy of this recipe."""
    from .actor_applicability import actor_owners
    from .author_facts import field_text, scoped_clauses
    from .semantic_domains import pose_atom
    from .portrait_motion import actor_facts
    owner=actor_owners(scene['fields'])[actor]
    fields={p:row for p,row in scene['fields'].items() if p.startswith(owner+'.')}
    pose=fields.get(owner+'.pose',{})
    text,ids,complete=_pose_base(pose)
    other_states={_POSE_KIND[mid] for mid in ids if mid!=identity and mid in _POSE_KIND}
    if ids:
        fields[owner+'.pose']={**pose,'value':text if complete else ''}
    phase_axes={'action','pose','footwork','body_balance','body_orientation','head_pose','hand_gesture'}
    authored=[field_text(fields,p) for p in fields if p.rsplit('.',1)[-1] in phase_axes
              and not str(fields[p].get('source','')).startswith(('default:','reference:','ref:'))]
    typed_states=set()
    for text in authored:
        for _,clause,uncertain in scoped_clauses(text):
            if not uncertain and (state:=pose_atom(clause)):
                typed_states.add('low' if state=='crouching' else state)
    return fields,owner,actor_facts(fields)|other_states|typed_states,authored


def _reserved_hand(scene,actor,fields,owner):
    """Evidence that a real prop or primary hand target consumes a hand."""
    from .held_geometry import _UMBRELLA
    from .author_facts import HELD_SMALL_RELATION, field_text, scoped_clauses
    from .semantic_domains import hand_atom
    from .body_contacts import contact_hand_targets
    for axis in ('action','hand_gesture'):
        path=owner+'.'+axis
        if str(fields.get(path,{}).get('source','')).startswith('default:'):
            continue
        for _,clause,uncertain in scoped_clauses(field_text(fields,path)):
            if uncertain:
                continue
            if _UMBRELLA.fullmatch(clause) or HELD_SMALL_RELATION.fullmatch(clause):
                return True
            if (atom:=hand_atom(clause)) and atom.get('contact')!='touch':
                return True
    blocking=scene.get('production',{}).get('blocking',{})
    actor_row=blocking.get('actors',{}).get(actor,{})
    return any(target.startswith('object:') and blocking.get('objects',{}).get(target[7:],{}).get('kind')=='prop'
               for target in contact_hand_targets(actor_row).values() if isinstance(target,str))


def _pose_envelope_conflict(scene,actor,kind):
    """The registered low/seated silhouette cannot reuse a standing auto box.

    A label here is a specification design envelope, not a pixel measurement.
    Manual unknown boxes do not prove a particular shape.
    """
    from .visual_method_witness import _anchors
    from .figure_scale import full_figure
    from .portrait_motion import LABELS
    row=scene['fields'].get('layout',{})
    anchors=[a for a in _anchors(scene) if a.get('subject')==actor and full_figure(a)]
    if not str(row.get('source','')).startswith('shot:') or not anchors:
        return False
    if kind in ('low','seated'):
        return any(a.get('label')!=LABELS[kind] for a in anchors)
    return any(a.get('label') in (LABELS['low'],LABELS['seated'],LABELS['lying']) for a in anchors)


def _pose_recipe_check(scene, result, actor):
    """One scene-side compatibility contract for direct apply and strict replay."""
    identity=result['id']
    if identity not in POSE_RECIPES:
        return
    from .author_facts import field_text, scoped_matches
    fields,owner,facts,authored=_pose_source(scene,actor,identity)
    params=result['parameters'];states=facts&_BODY_STATES
    # Squatting/knelt and seated silhouettes have finite synonyms; the
    # established body kind is a current state, not a guessed next action.
    if identity in _POSE_KIND:
        expected=_POSE_KIND[identity]
        compatible={"low":{"low","squat","kneel"},"standing":{"standing"},"seated":{"seated"}}[expected]
        if states-compatible:
            raise OperationError('method_pose_phase_conflict','当前主体已有不同的身体状态或动作相位；不能同时套用此静态姿势。',method_id=identity,subject=actor,path='fields.'+owner+'.action',scene_invariant=True)
        if identity in {'atl-21-7d6f14ef8165','atl-21-ed273f18e9e6'} and _reserved_hand(scene,actor,fields,owner):
            raise OperationError('method_pose_hand_conflict','此姿势已经给两手指定落点，与当前真实持物或主要手部接触冲突。',method_id=identity,subject=actor,path='fields.'+owner+'.action')
    physical=[field_text(scene['fields'],'scene'),*authored]
    # A gaze endpoint or another person's description is not a contact
    # support. Clothing-related choices use only this actor's actual clothing.
    for axis in ('clothing','garment_detail','hair'):
        physical.append(field_text(fields,owner+'.'+axis))
    def affirmed(pattern,texts=authored):
        return any(s.state=='affirmed' for t in texts for s in scoped_matches(t,pattern,physical_owner=True))
    if identity=='atl-15-cb4cb8001760' and affirmed(r'回头|回眸|回望|转头', [field_text(fields,owner+'.head_pose')]):
        raise OperationError('method_pose_phase_conflict','此站姿要求头颈回正，与当前明确的回头姿态冲突。',method_id=identity,subject=actor,path='fields.'+owner+'.head_pose',scene_invariant=True)
    if identity=='atl-15-51dd05a9d11a':
        phase=params.get('motion')
        evidence={"回身末段":r"回身|转身|躯干转向|转体", "前冲减速":r"前冲|减速|跑动减速", "收臂瞬间":r"收臂|收回手臂|收回(?:左手|右手|手臂)"}
        proven=('stride' in facts if phase=='跨步落地' else affirmed(evidence[phase]) if phase in evidence else False)
        if not proven:
            invariant='stride' not in facts and not any(affirmed(pattern) for pattern in evidence.values())
            raise OperationError('method_pose_phase_required','随动滞后需要独立的当前身体运动阶段；请明确 action，或使用 --append 保留原有姿势中的动作证据，不能用模板自证。',method_id=identity,subject=actor,path='fields.'+owner+'.action',scene_invariant=invariant)
    if identity=='atl-15-8f455264550e':
        phase=params.get('intent')
        evidence={'起步前':r'起步前|准备起步|尚未迈步','伸手接物前':r'准备接|将接未接|伸手接物前','转身之前':r'准备转身|转身之前|转身前','跳跃之前':r'准备起跳|起跳前|屈膝蓄力'}
        if not (phase=='跳跃之前' and 'jump_prepare' in facts or phase in evidence and affirmed(evidence[phase])):
            invariant='jump_prepare' not in facts and not any(affirmed(pattern) for pattern in evidence.values())
            raise OperationError('method_pose_phase_required','预备动作需要明确尚未完成的相位；请明确 action，或用 --append 保留原有动作证据，不替换为示例。',method_id=identity,subject=actor,path='fields.'+owner+'.action',scene_invariant=invariant)
        if states&{'stride','running','airborne','jump','landing','lying','seated'}:
            raise OperationError('method_pose_phase_conflict','正在完成另一动作，不能同时定格为预备阶段。',method_id=identity,subject=actor,path='fields.'+owner+'.action',scene_invariant=True)
    supports=list(_POSE_SUPPORTS.get(identity,()))
    if identity=='atl-15-51dd05a9d11a':
        element=params.get('element')
        if element=='发梢' and affirmed(r'光头|无发', [field_text(fields,owner+'.hair')]):
            raise OperationError('method_pose_carrier_conflict','已有明确无发状态，不能增加发梢随动。',method_id=identity,subject=actor,path='fields.'+owner+'.hair')
        if element=='松袖口':supports.append(r'袖口|长袖|短袖')
        elif element=='外衣下摆':supports.append(r'外衣|外套|大衣|夹克|风衣')
        elif element=='随身布带':supports.append(r'布带|系带')
    if identity=='atl-21-65080a47f582' and '扶手' in params.get('forearm',''):
        supports.append(r'扶手')
    if identity=='atl-21-03525b87cb96' and ('道具' in params.get('knees','') or '观察物' in params.get('rest_hand','')):
        supports.append(r'道具|观察物|物件')
    if supports:
        # Typed declared and retained anchors/objects are additional evidence,
        # never hidden entities or a recipe's own rendered pose text.
        from .adaptive_bindings import _binding_inventory
        physical.extend(r['label'] for r in _binding_inventory(scene) if not r['hidden'] and r['kind'] in ('layout_anchor','declared_object'))
    neg=field_text(scene['fields'],'negative')
    for pattern in supports:
        excluded=any(s.state in {'affirmed','negated'} for s in scoped_matches(neg,pattern,physical_owner=True)) or any(s.state=='negated' for s in scoped_matches(scene.get('goal',''),pattern,physical_owner=True))
        if excluded:
            raise OperationError('method_pose_support_excluded','当前作者明确排除了该姿势所需的接触载体。',method_id=identity,subject=actor,path='fields.negative',scene_invariant=pattern in _POSE_SUPPORTS.get(identity,()))
        if not affirmed(pattern,physical):
            raise OperationError('method_pose_support_required','此姿势需要已声明的真实支撑或接触载体；请先明确载体，不以模板增加墙、椅背或其他设施。',method_id=identity,subject=actor,path='fields.scene',scene_invariant=pattern in _POSE_SUPPORTS.get(identity,()))

    if identity in _POSE_KIND and _pose_envelope_conflict(scene,actor,_POSE_KIND[identity]):
        raise OperationError('method_pose_geometry_required','此姿势需要相应身体轮廓的取景规格；请先明确姿势并重新规划画面，而不是把站姿框拉伸为坐姿或低姿。',method_id=identity,subject=actor,path='fields.layout')


def check_observable_method_parts(scene:dict, result:dict, actors:list[str], subject:str|None)->None:
    """Reject incompatible explicit scope, not a missing proof of appearance."""
    from .frame_visibility import explicit_body_part_exclusions, recipe_part_visible, reference_part_visible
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
            if identity=='atl-15-51dd05a9d11a':
                element=values.get('element')
                if element=='发梢':groups.append(('hair',))
                elif element in ('松袖口','外衣下摆'):groups.append(('clothing',))
            if identity=='atl-21-7d6f14ef8165' and '脚踝' in values.get('free_hand',''):
                groups.append(('left_foot','right_foot'))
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
                visible=any(recipe_part_visible(scene,actor,part,explicit_excluded=excluded) for part in group)
            if not visible:
                raise OperationError('method_required_part_hidden','该手法明写必须可见的身体部位，但当前取景已排除；请换用相容手法或修改景别。',
                                     method_id=identity,subject=actor,required_any=list(group),path='fields.framing.value',
                                     scene_invariant=identity in POSE_RECIPES and group in _LOCAL.get(identity,()))
        if actor==subject:
            _pose_recipe_check(scene,result,actor)
