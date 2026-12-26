"""Reviewed static physiological controls: one family per physical channel.

A cue is a visible image instruction, not proof of an actual health state,
emotion, cause, or motion speed. Region/strength edits stay author's choice.
"""
from __future__ import annotations

import re
import json
import hashlib
from copy import deepcopy
from functools import lru_cache

from .physiology import _CHANNELS, physiology_channel_visible

PHYSIOLOGY_RETIREMENTS={
    'phys-redness-wake-eye-corners':('phys-redness-inner-corner','同一内眼角眼白的极轻短浅红细络，线条数量微差不再另作状态'),
    'phys-pupil-dim-relaxed':('phys-pupil-wide','宽圆瞳与完整虹膜环是同一实际可见形态；光线不是瞳孔字段'),
    'phys-pupil-backlight-shade':('phys-pupil-wide','弱光/背光不证明另一种瞳孔形态，幅度由 strength 和实际 cue 表达'),
    'phys-tremor-cold-knuckles':('phys-tremor-fingertip-edge','相邻少数指尖的微微软边与单指微微软边共享区域可选参数'),
    'phys-tremor-release-fingertip':('phys-tremor-fingertip-edge','同一区域极短静帧边缘软化，不以静帧推断冷颤、运动或消退相位'),
}

# Specific visible aliases only. Context (stress, fatigue, weather, light)
# is neither a requested physiological cue nor evidence of its presence.
# Tuple = channel, execution distinction, positive concrete query aliases.
_CONTROL={
 'flush-cold-nose':('flushing','鼻尖暖红、向鼻翼外缘渐浅',('鼻尖泛红','鼻尖淡红','鼻翼淡红','鼻尖暖红')),
 'flush-heat-cheeks':('flushing','双颊外缘柔边暖红',('双颊暖红','双颊泛红','颧区外侧泛红','双颊外侧暖红')),
 'flush-effort-neck':('flushing','颈侧暖红向耳下及锁骨渐淡',('颈侧泛红','颈侧暖红','耳下暖红')),
 'flush-cheek-ear-spread':('flushing','单侧颊红延至同侧耳根',('颊侧潮红延至耳根','脸颊泛红延到耳根','颊红延至耳根')),
 'flush-ear-tip':('flushing','耳廓上沿薄红，向内退淡',('耳廓上沿淡红','耳尖泛红','耳廓顶端薄红')),
 'sweat-run-temples':('sweat','太阳穴短湿迹及散点',('太阳穴汗珠','太阳穴短汗线','鬓角汗珠')),
 'sweat-heat-hairline':('sweat','发际线上细小汗点',('发际线汗点','发际线小汗珠','发际线细汗')),
 'sweat-palm-film':('sweat','掌根薄湿亮而非水滴',('掌根薄汗膜','手掌薄汗','掌根湿亮')),
 'sweat-clavicle-damp-hair':('sweat','露出锁骨颈侧细汗与既有发梢相贴',('锁骨细汗','颈侧细汗贴发','发丝贴住颈侧汗点')),
 'sweat-upper-lip':('sweat','人中下缘零散汗点',('人中汗点','上唇上方汗点','唇上汗珠')),
 'breath-run-upper-chest':('breathing','上胸轮廓轻扩、衣料绷出短弧',('上胸略扩','上胸轮廓向外撑','吸气上胸轻扩')),
 'breath-relief-exhale':('breathing','胸廓趋平及衣料松回',('呼气上胸趋平','呼气衣料松回','胸骨衣料松回')),
 'breath-quiet-inhale':('breathing','鼻翼下沿略展',('鼻翼轻轻张开','鼻翼微张吸气','鼻翼下沿轻展')),
 'breath-held-throat':('breathing','胸骨上凹与上胸轻扩未回落',('屏息','胸骨上凹保留','停住换气')),
 'breath-even-rest':('breathing','鼻翼静息、胸肩低幅轮廓',('呼吸平缓','呼吸平稳','呼吸均匀','呼吸舒缓','平缓呼吸','平缓换气','呼吸低幅')),
 'swallow-throat-crest':('swallow','颈前柔边小凸与短浅影',('颈前吞咽凸起','吞咽时颈前短凸','颈前短凸')),
 'swallow-throat-release':('swallow','颈前下段浅弧褶影',('颈前吞咽回落褶','吞咽回落浅褶','颈前浅弧褶')),
 'swallow-after-sip':('swallow','颌下到颈前收束窄短阴影',('颌下到颈前小收束','咽下液体时颌下小收束','颌下颈前收束')),
 'swallow-tight-jaw':('swallow','颌下内侧短收束线，不要求颈前',('颌下内侧短收束线','吞咽起始颌侧张力','颌侧短收束线')),
 'redness-inner-corner':('eye_redness','内眼角极少短浅红细络',('内眼角红血丝','内眼角淡红细络','内眼角淡红细纹','内眼角眼白淡红')),
 'redness-fatigue-lower-conjunctiva':('eye_redness','近下睑眼白边沿散开的低幅红络',('眼白下缘红血丝','下睑眼白淡红细络','眼白下缘浅红纹')),
 'redness-wind-outer-edge':('eye_redness','外眼角眼白边沿局部淡红细络',('外眼角红血丝','外眼角浅红细纹','外眼角眼白泛红')),
 'tear-wind-waterline':('tear_film','外侧下睑断续窄湿亮，不湿脸颊',('下睑水线湿亮','下睑水线泪光','外侧下睑断续湿亮')),
 'tear-relief-inner-pool':('tear_film','内眼角低点小片贴边水光',('内眼角小片泪光','内眼角积泪','内眼角聚亮泪膜')),
 'tear-single-track':('tear_film','从睑缘至颊上段透明泪痕',('面颊一条泪痕','泪水滑落','面颊泪痕')),
 'tear-well-not-fall':('tear_film','睑缘水面短弧、暂未越缘',('睑缘积泪未落','眼眶含泪未落','下睑边缘短弧水线')),
 'pupil-wide':('pupil','双眼偏宽圆瞳，完整虹膜仍可辨',('双瞳略宽','瞳孔偏宽','双瞳偏宽','双瞳较大','瞳孔较大','瞳孔偏大')),
 'pupil-bright-small':('pupil','双瞳较小、虹膜可辨面积更大',('小圆瞳','瞳孔偏小','双瞳较小')),
 'pupil-mid-balanced':('pupil','双瞳大小接近，中等圆形',('双瞳中等','中等圆瞳','双瞳大小接近')),
 'tremor-cold-lower-lip':('tremor','下唇局部极小边缘起伏',('下唇微颤','下唇轻颤','下唇中央轻颤')),
 'tremor-fingertip-edge':('tremor','一指或相邻少数指尖极短微软边',('指尖微颤','指尖轻颤','指尖微软边')),
 'tremor-adrenaline-finger':('tremor','既有指腹接触处微弱不均压痕',('指腹接触边缘微颤','指腹接触处微颤','接触点指腹细微压痕')),
 'goosebumps-cold-upper-arm':('goosebumps','露出上臂外侧疏密不一的小浅凸',('上臂鸡皮疙瘩','上臂外侧毛囊浅凸','上臂立毛')),
 'goosebumps-wind-neck':('goosebumps','颈侧近发际小毛囊凸起',('颈侧鸡皮疙瘩','颈侧细小毛囊','颈侧立毛')),
 'goosebumps-wet-forearm':('goosebumps','露出前臂外缘不规则浅凸',('前臂鸡皮疙瘩','前臂小粒毛囊','前臂立毛')),
 'goosebumps-upper-back':('goosebumps','露出肩背交界窄区毛囊起伏',('肩背毛囊起伏','肩背鸡皮疙瘩','肩背立毛')),
 'pallor-lip-line':('pallor','唇缘短段色彩稍淡',('唇缘泛白','唇缘局部色淡','唇缘局部浅淡')),
 'pallor-cool-knuckles':('pallor','可见手背指节凸处低饱淡面',('指节泛白','指节凸处泛淡','手背指节浅淡')),
 'pallor-nose-blanch':('pallor','单侧鼻翼根部小片浅淡',('鼻翼根部泛白','鼻翼根部浅淡','鼻翼根部小片浅淡')),
 'pallor-jaw-fade':('pallor','下颌前缘靠颏窄区色稍褪',('下颌边缘泛淡','下颌边缘泛白','颏侧局部浅淡')),
 'under-eye-wake-puff':('under_eye','下睑贴边浅软隆起',('下睑浅软隆起','下眼睑贴边浅浮','眼下浅软隆起')),
 'under-eye-fatigue-hollow':('under_eye','眼下内侧短灰褐凹影',('眼下内侧灰褐凹影','眼下灰褐阴影','眼下内侧短凹影')),
 'under-eye-sleep-fold':('under_eye','单侧眼下斜短浅压痕',('眼下斜浅压痕','眼下短压痕','一侧眼下浅压痕')),
 'under-eye-dry-fine-line':('under_eye','下睑外侧极细短折线',('眼下极细浅折线','下睑外侧细折线','下睑细纹')),
}
PHYSIOLOGY_DISPOSITIONS={
    'phys-'+key:{'family':row[0],'distinction':row[1],
                'disposition':'canonical_merged' if key in ('redness-inner-corner','pupil-wide','tremor-fingertip-edge') else
                    'retained_distinct_region_or_visible_shape'}
    for key,row in _CONTROL.items()
}
_ALIASES={alias:'phys-'+key for key,(_,_,phrases) in _CONTROL.items() for alias in phrases}
_GENERIC={
 '皮肤泛红':'flushing','汗珠':'sweat','汗痕':'sweat','出汗':'sweat','流汗':'sweat',
 '呼吸可见形态':'breathing','吞咽形态':'swallow','红血丝':'eye_redness','眼白泛红':'eye_redness',
 '泪光':'tear_film','泪膜':'tear_film','泪痕':'tear_film','眼泪':'tear_film',
 '瞳孔':'pupil','局部颤动':'tremor','局部颤抖':'tremor','鸡皮疙瘩':'goosebumps',
 '皮肤立毛':'goosebumps','皮肤泛白':'pallor','眼下状态':'under_eye','眼下细纹':'under_eye'
}


def _object(value):return value if isinstance(value,dict) else {}


def _digest(record):
    return hashlib.sha256(json.dumps([record['target'],record['value']],ensure_ascii=False,
                          sort_keys=True,separators=(',',':')).encode()).hexdigest()


def physiology_choice_metadata(record):
    identity=record.get('id')
    if identity not in PHYSIOLOGY_DISPOSITIONS:return None
    from .semantic_vocabulary import _REVIEWED_ASSET_DIGESTS
    if _digest(record)!=_REVIEWED_ASSET_DIGESTS.get(identity):return None
    metadata=PHYSIOLOGY_DISPOSITIONS[identity]
    channel=metadata['family'];row=record['value']['channels'][channel]
    return {**metadata,'family_label':_CHANNELS[channel],'region':row['region'],'strength':row['strength'],
            'visible_parts_any':deepcopy(row['parts']),'opt_in_only':True,
            'editable_parameters':['region','strength','cue','parts'],
            'parameter_guard':'strength 是单帧可辨程度，不是速度；修改区域须同步相容部位与 cue，不能解绑原载体。',
            'evidence_scope':'authored_static_cue_not_image_equivalence_or_symptom',
            'binding_note':'需要已有可见手指与物体接触关系' if identity=='phys-tremor-adrenaline-finger' else
                          '声明实际可见部位；不由天气、光线、情绪推定表现'}


def physiology_families_view(rows):
    """Browse by actual independently writable channel, not inferred causes."""
    grouped={}
    for row in rows:
        detail=row.get('physiology_review')
        if not isinstance(detail,dict):continue
        key=detail['family']
        group=grouped.setdefault(key,{'family':key,'label':detail['family_label'],
                                     'opt_in_only':True,'variants':[]})
        group['variants'].append({'id':row['id'],'name':row['name'],
            **{k:deepcopy(detail[k]) for k in ('region','strength','distinction','visible_parts_any','binding_note')}})
    return [grouped[key] for key in _CHANNELS if key in grouped]


def _affirmed_terms(query, terms):
    from .author_facts import scoped_matches,scoped_clauses
    if not isinstance(query,str) or not query.strip():return ()
    # Unowned background depictions, similes, and questions aren't body cues.
    out=[]
    clauses=scoped_clauses(query)
    for term in sorted(terms,key=lambda x:(-len(x),x)):
        for hit in scoped_matches(query,re.escape(term),physical_owner=True,clauses=clauses):
            if hit.state!='affirmed':continue
            prefix=next((text[:max(0,hit.start-start)] for start,text,_ in clauses if start<=hit.start<start+len(text)),'')
            if re.search(r'背景|照片|海报|屏幕|插画|倒影|画中|图案|画面文字|文字写着',prefix):continue
            out.append(term);break
    return tuple(out)


def physiology_requested_ids(query):
    """Return only concretely named visual variants; generic channel words
    invite browsing, not an arbitrary location or intensity suggestion."""
    return tuple(dict.fromkeys(_ALIASES[term] for term in _affirmed_terms(query,_ALIASES)))


def physiology_requested_channels(query):
    ids=physiology_requested_ids(query)
    return frozenset({PHYSIOLOGY_DISPOSITIONS[identity]['family'] for identity in ids} |
                     {_GENERIC[term] for term in _affirmed_terms(query,_GENERIC)})


def physiology_search_allowed(record,query):
    identity=record.get('id','')
    if record.get('kind')=='preset' and physiology_row_is_option(record):
        return query.strip() in (identity,record.get('name'))  # explicit combo selection never inferred
    if identity not in PHYSIOLOGY_DISPOSITIONS:return True
    if query.strip() in (identity,record.get('name')):return True
    requested=physiology_requested_ids(query)
    if requested:return identity in requested
    return PHYSIOLOGY_DISPOSITIONS[identity]['family'] in physiology_requested_channels(query)


@lru_cache(maxsize=1)
def _catalog_cues():
    """Exact reviewed cue-to-carrier mapping without inferred prose semantics."""
    from .assets import load_asset_catalog
    from .semantic_vocabulary import _REVIEWED_ASSET_DIGESTS
    cues={}
    for record in load_asset_catalog()['assets']:
        identity=record['id']
        if identity not in PHYSIOLOGY_DISPOSITIONS or _digest(record)!=_REVIEWED_ASSET_DIGESTS.get(identity):continue
        channel=PHYSIOLOGY_DISPOSITIONS[identity]['family']
        row=record['value']['channels'][channel]
        cues[(channel,row['cue'])]=(identity,row['parts'])
    return cues


def physiology_parameter_carrier_problem(channel,row):
    """An unchanged exact catalog cue still requires its original carriers;
    a region/strength edit must not remove or substitute body evidence.
    """
    from .frame_visibility import _covers
    cue=row.get('cue')
    if not isinstance(cue,str):return None
    witness=_catalog_cues().get((channel,cue))
    if witness is None:return None
    groups=row.get('parts')
    if not isinstance(groups,list) or not groups:return '已登记的可见线索仍需其入画部位。'
    required=witness[1]
    # Every combination of the new alternative groups must imply each old
    # necessary group. Narrowing either-eye -> left-eye is safe.
    if not all(any(all(any(_covers([part],old) for old in oldgroup) for part in group)
                   for group in groups) for oldgroup in required):
        return '保持原线索的必要部位；可缩小可选侧，不能换成无关身体区域。'
    return None


def physiology_contact_conflict(scene,actor,channel,row):
    if channel!='tremor':return False
    cue=row.get('cue')
    if not isinstance(cue,str):return False
    witness=_catalog_cues().get((channel,cue))
    if witness is None or witness[0]!='phys-tremor-adrenaline-finger':return False
    from .body_contacts import explicit_empty_hand_path
    blocking=_object(_object(scene.get('production')).get('blocking'))
    spec=_object(_object(blocking.get('actors')).get(actor))
    # Unknown contact stays a manual conditional choice. Explicitly empty
    # hands/contacts are a contradiction and cannot produce the cue.
    return explicit_empty_hand_path(spec,f'production.blocking.actors.{actor}') is not None


def _visible_evidence(scene,actor):
    """Only actual declared parts or exact face-close-up mandate.
    Whole body/near shot alone is not proof that microdetails are readable.
    """
    from .frame_visibility import _scopes,_lists,_token,_owners
    fields=_object(scene.get('fields'));entry=_object(fields.get('framing'))
    raw=entry.get('value') if entry.get('status') in ('specified','inherited','variable') else None
    framing=_object(raw)
    scope=_object(_scopes(scene).get(actor))
    if scope.get('mode')=='offscreen':return set()
    parts=set(scope.get('parts',[])) if scope.get('mode')=='partial' else set()
    for token in _lists(framing,'visible'):
        decoded=_token(token,_owners(scene))
        if decoded and decoded[0]==actor and decoded[1]:parts.add(decoded[1])
    # Literal face-close-up label (not headshot, which may show the back).
    controls=_object(framing.get('controls'))
    exact={'面部特写','脸部特写','face_close_up'}
    candidates=[raw] if isinstance(raw,str) else [group.get(key) for group in (framing,controls)
                                                  for key in ('shot','shot_size','shot_scale','scale','景别')]
    camera=_object(fields.get('camera.angle'))
    angle=camera.get('value') if camera.get('status') in ('specified','inherited','variable') else None
    rear=isinstance(angle,str) and angle.strip() in ('从主体背后观察，正面五官不入画。','背面机位','背面视点','背面取景')
    if rear:parts.difference_update({'head','face','eyes','left_eye','right_eye','mouth','nose','brows'})
    elif any(isinstance(v,str) and v.strip() in exact for v in candidates):parts.add('face')
    return parts


def physiology_auto_candidate(scene,actor,record,clause):
    """Read-only plan suggestion: exact requested effect + declared carrier.
    Never add a family because its name resembles the mood or weather.
    """
    identity=record.get('id')
    name=record.get('name')
    explicit_name=isinstance(name,str) and bool(_affirmed_terms(clause,(name,)))
    if identity not in physiology_requested_ids(clause) and not explicit_name:return False
    detail=physiology_choice_metadata(record)
    if not detail:return False
    row=record['value']['channels'][detail['family']]
    from .frame_visibility import _covers,explicit_body_part_exclusions,motion_part_visible
    proven=_visible_evidence(scene,actor)
    if not proven:return False
    hidden=explicit_body_part_exclusions(scene,actor)
    if not all(any(_covers(proven,part) and motion_part_visible(scene,actor,part,explicit_excluded=hidden)
                   for part in group) for group in row['parts']):return False
    if not physiology_channel_visible(scene,actor,detail['family'],row):return False
    if identity=='phys-tremor-adrenaline-finger':
        from .body_contacts import contact_hand_targets
        blocking=_object(_object(scene.get('production')).get('blocking'))
        subject=_object(_object(blocking.get('actors')).get(actor))
        objects=_object(blocking.get('objects'))
        contacts=contact_hand_targets(subject)
        from .frame_visibility import _lists
        frame=_object(_object(_object(scene.get('fields')).get('framing')).get('value'))
        visible=set(x for x in _lists(frame,'visible') if isinstance(x,str))
        excluded=set(x for x in _lists(frame,'excluded') if isinstance(x,str))
        if not any(isinstance(target,str) and target.startswith('object:') and target[7:] in objects
                   and bool({target,target[7:]}&visible) and not ({target,target[7:]}&excluded)
                   and _covers(proven,side+'_hand') and motion_part_visible(scene,actor,side+'_hand',explicit_excluded=hidden)
                   for side,target in contacts.items() if side in ('left','right')):return False
    # Reuse the actual mutation gate on a copy: user locks/exclusions and
    # an existing explicit prose field take precedence over any suggestion.
    from .assets import apply_asset,AssetError
    try:apply_asset(scene,identity,subject=actor)
    except AssetError:return False
    return True


def physiology_row_is_option(record):
    identity=record.get('id','')
    return identity in PHYSIOLOGY_DISPOSITIONS or (record.get('kind')=='preset' and any(
        isinstance(choice,dict) and choice.get('id') in PHYSIOLOGY_DISPOSITIONS
        for choice in record.get('selections',[])))
