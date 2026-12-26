"""Reviewed composite performance families and conservative local projection.

Family membership describes a shared visible recipe relationship, not emotional
identity or pixel equality. Exact/named searches retain all specific choices.
Broad tag/text discovery can show one representative per family with the other
matched variants exposed rather than ranking many near options first.
"""
from copy import deepcopy
from functools import lru_cache

_FAMILIES={
    'neutral_rest':('自然静息与松弛',('gentle','relieved','resting-neutral','neutral-wait','deliberate-poker','tension-uncoils')),
    'smile_lift':('笑弧与颊部抬升',('delighted','satisfied','reserved-warmth','coax-smile-under','social-bright-joy','social-encouragement','social-ingratiating','beat-anticipation-answer','beat-smile-downcast')),
    'asymmetric_response':('单侧表情与不对称呼应',('playful','bitter-smile','shy-one-cheek','tsun-jaw-holds-smile','tsun-smile-escapes','hesitant-jaw-softens','social-teasing','social-playful-victory')),
    'mouth_restraint':('唇部收束与克制',('held-disapproval','suppressed-laugh','coax-protest','shy-holds-lips','hesitant-restraint-remains','social-shy-praise','social-tough-soft','social-polite-refusal','beat-sadness-resolve')),
    'parted_reaction':('唇缝微启与反应瞬间',('curious','pleasant-surprise','unspoken','hesitant-answers','social-caught-laughing','beat-surprise-question')),
    'brow_attention':('眉态与既定落点的注意力',('appreciative','assured','listening-neutral','evaluating-neutral','focused-neutral','reserved-doubt','suppressed-concern','tsun-proud-front','hesitant-gaze-returns','social-understanding')),
    'attention_release':('眼神松开或局部眼周克制',('thought-drifts','coax-playful-face','shy-attention-recedes','tsun-cool-soft-eyes','social-indifferent')),
    'contained_sadness':('克制低落与残余笑弧',('guarded-sadness','tearful-smile','beat-sadness-contained')),
    'smile_transition':('笑意尚未展开或正在回落',('laugh-fades','beat-anticipation-first','beat-smile-subsiding')),
    'lid_reaction':('眼睑开合与短时反应',('backlight-squint','shy-caught-off-guard','beat-surprise-understand')),
    'poised_tension':('静息眉位与咬肌张力的对比',('social-feigned-calm',)),
}
_GROUP_FOR={'emotion-'+identity:(family,label) for family,(label,ids) in _FAMILIES.items() for identity in ids}


def expression_family(record):
    pair=_GROUP_FOR.get(record.get('id'))
    if not pair or record.get('provenance',{}).get('source_id')!='curated-facial-dynamics-v1':
        return None
    family,label=pair
    return {'id':family,'label':label,'scope':'related_visible_composite_not_equivalent'}


def group_expression_choices(rows):
    """Only broad text matches; exact names, IDs or intent hits are preserved."""
    seen={};out=[]
    for raw in rows:
        row=deepcopy(raw)
        fam=row.get('expression_family')
        if (row.get('catalog_kind')!='asset' or not fam or
                row.get('match',{}).get('kind') not in ('text','value')):
            out.append(row);continue
        key=fam['id']
        if key not in seen:
            row['expression_family']={**fam,'matched_variants':[]}
            seen[key]=row;out.append(row)
        else:
            seen[key]['expression_family']['matched_variants'].append({
                'id':row['id'],'name':row['name'],
                'next_command':row['next_command'],
                'match':row['match'],
            })
    return out


@lru_cache(maxsize=1)
def _asset_index():
    from .assets import load_asset_catalog
    return {r['id']:r for r in load_asset_catalog()['assets'] if r['id'] in _GROUP_FOR}


def _registered_value(source,value):
    """Require both exact provenance and the actual registered content."""
    from .semantic_vocabulary import _asset_digest,_REVIEWED_ASSET_DIGESTS
    identity=source.removeprefix('asset:') if isinstance(source,str) and source.startswith('asset:') else ''
    row=_asset_index().get(identity)
    if not row or _asset_digest(row)!=_REVIEWED_ASSET_DIGESTS.get(identity):
        return None
    if row['value']==value:return identity
    defaults=row.get('binding_defaults',{})
    if not defaults or set(defaults)!=set(row.get('bindings',{})):return None
    from itertools import product
    from .assets import _BIND_ENUMS,_subst
    slots=list(defaults);domains=[_BIND_ENUMS[row['bindings'][k]] for k in slots]
    for choices in product(*(list(domain) for domain in domains)):
        env=dict(zip(slots,choices))
        env.update({k+'_label':domain[choice] for k,domain,choice in zip(slots,domains,choices)})
        if _subst(row['value'],env,identity)==value:return identity
    return None


# Reviewed independent clauses only. A clause connecting two components by
# contrast or cause remains intact. Phase clauses require the same phase,
# preserving the original timing if only a resting state has been selected.
_COVERED={
    'emotion-relieved':(('jaw_expression',{'state':'rest','phase':'releasing'},'下颌从绷紧回到松弛'),),
    'emotion-tension-uncoils':(('jaw_expression',{'state':'rest','phase':'releasing'},'咬紧的下颌退回休息位'),),
    'emotion-unspoken':(('jaw_expression',{'state':'drop','intensity':'subtle','phase':'held'},'下颌往下放松一点便停住'),),
    'emotion-resting-neutral':(('brow_expression',{'state':'rest'},'眉间不挤压'),),
    'emotion-deliberate-poker':(('brow_expression',{'state':'rest'},'双眉停在自然位置，没有追着情绪上抬'),),
    'emotion-shy-one-cheek':(('cheek_expression',{'state':'lift','side':'left','intensity':'subtle'},'人物自身左侧脸颊轻抬'),),
    'emotion-reserved-warmth':(('cheek_expression',{'state':'lift','side':'both','intensity':'subtle'},'两颊只轻抬一线'),),
    'emotion-hesitant-restraint-remains':(('brow_expression',{'state':'rest','phase':'releasing'},'内眉由收拢回到中性位置'),),
    'emotion-laugh-fades':(('cheek_expression',{'state':'rest','phase':'releasing'},'双颊先回落'),),
    'emotion-beat-sadness-resolve':(('jaw_expression',{'state':'rest','phase':'releasing'},'下颌不再紧咬'),),
}


def without_covered_local_facts(value,source,local_fields):
    """Model projection only; preserve raw SceneSpec and unreviewed prose."""
    if not isinstance(value,dict):return value
    identity=_registered_value(source,value)
    if identity not in _COVERED:return value
    import re
    text=value.get('description','')
    for axis,required,phrase in _COVERED[identity]:
        local=local_fields.get(axis)
        if not isinstance(local,dict) or any(local.get(k)!=v for k,v in required.items()):
            continue
        # The exact known independent clause and one separator, never an
        # arbitrary textual substring. Keep all original meaningful residue.
        text=re.sub(r'(^|[，；。])'+re.escape(phrase)+r'(?=[，；。]|$)',r'\1',text,count=1)
        text=re.sub(r'^[，；。]+','',text)
        text=re.sub(r'([，；。])[，；。]+',r'\1',text)
    if text==value.get('description',''):return value
    reduced=dict(value)
    if text.strip('，；。 '):reduced['description']=text
    else:reduced.pop('description',None)
    return reduced


def local_composite_conflicts(fields,prefix):
    """Hard contradictions only; compatible local additions are preserved.

    A relaxed cheek may still be slightly raised. Jaw relaxation describes
    tension, not necessarily aperture or position, so it is incompatible
    with explicit bracing but not automatically with a drop/tuck.
    """
    from .semantic_vocabulary import _reviewed_values,_key
    active=('specified','inherited','variable')
    def get(axis):
        row=fields.get(prefix+'.'+axis,{})
        return row.get('value') if isinstance(row,dict) and row.get('status') in active else None
    expression=get('expression')
    if not isinstance(expression,dict):return []
    locals_={axis:get(axis) for axis in ('brow_expression','cheek_expression','jaw_expression')
             if isinstance(get(axis),dict) and isinstance(get(axis).get("state"),str)}
    if not locals_:return []
    facts=set(_reviewed_values().get(('expression',_key(expression)),()))
    # Direct structured local facts, not inference from arbitrary emotion words.
    conflicts=[]
    for axis,local in locals_.items():
        state=local.get('state')
        claims={k for a,k in facts if a==axis}
        if not claims:continue
        bad=False
        if axis=='brow_expression':
            raised={'raise','inner_up','tail_up','left_tail_up','right_tail_up','even_raise','outer_peak_up'}
            bad=(state=='rest' and bool(claims&(raised|{'inner_in'}))) or (state in raised|{'inner_in'} and 'rest' in claims)
            side=local.get('side')
            if state=='tail_up' and side in ('left','right'):
                bad=bad or ('right_tail_up' if side=='left' else 'left_tail_up') in claims
        elif axis=='cheek_expression':
            bad=(state=='rest' and bool(claims&{'lift','left_lift','right_lift','puff'})) or (
                state=='puff' and bool(claims&{'lift','left_lift','right_lift'})) or (
                state=='lift' and 'puff' in claims)
            side=local.get('side')
            if state=='lift' and side in ('left','right'):
                bad=bad or ('right_lift' if side=='left' else 'left_lift') in claims
        else:
            bad=(state=='brace' and bool(claims&{'rest','drop'})) or (state in ('rest','drop') and 'brace' in claims)
        if bad:
            conflicts.append({'axis':axis,'local':state,'compound':sorted(claims)})
    return conflicts
