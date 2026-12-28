"""Reviewed precision wardrobe semantics and visibility.

A catalog's title is never a material or region witness. Interpret the exact
registered payload, keep carrier/region distinctions, and do not equate color
strategies with actual colors or pixel effects.
"""
import hashlib
import json
from functools import lru_cache

PRECISION_TERMS={
    'attire':{
        'A形外套':('A形外套','A形廓形','A字外套'), '箱形短上衣':('箱形短上衣','箱形上衣'),
        '茧形外层':('茧形外层','茧形廓形'), '长外衣':('长外衣','长外套'),
        '方领':('方领','方形领口','浅方领'), '斜襟':('斜襟','斜门襟'),
        '插肩缝':('插肩缝','插肩袖缝'), '抽褶袖口':('抽褶袖口','腕前抽褶'),
        '暗门襟':('暗门襟','藏扣门襟','隐藏扣件'), '钩编花边':('钩编花边','钩编窄花边'),
        '皮扣带':('皮扣带','皮革扣带'), '条纹':('条纹','服装条纹','衣服条纹'),
        '纵条纹':('纵条纹','竖条纹','纵向细条纹'), '菱形纹':('菱形纹','菱形图案'),
        '几何纹样':('几何纹样','几何图案'), '绳绣':('绳绣','绳线刺绣'),
        '珠缀':('珠缀','衣缘珠缀','珠饰缝边'), '眼镜':('眼镜','镜框'),
        '金属配饰':('金属配饰','金属饰品'),
    },
    'garment_material':{
        '雪纺':('雪纺','雪纺面料'), '薄纱':('薄纱','纱质罩层'),
        '织锦':('织锦','织锦面料'), '缎面':('缎面','缎面织物'),
        '丝绒':('丝绒','丝绒面料'), '羊绒':('羊绒','羊绒面料'),
        '粗花呢':('粗花呢','粗花呢面料'), '麻纱':('麻纱','麻纱织物'),
    },
    'garment_finish':{
        '磨毛':('磨毛','起绒磨毛','面料磨毛'), '轧光':('轧光','面料轧光'),
        '薄涂层':('薄涂层','面料涂层','薄膜涂层'), '压花':('压花','面料压花','浅压花'),
        '防染':('防染','防染边界','防染工艺'),
    },
}
# Whole wardrobe color exclusion is separate from background illumination,
# whole-frame palettes, or a single named garment's exact color.
_COLOR_WORDS={'blue':'蓝色','green':'绿色','red':'红色','brown':'棕色','white':'白色','black':'黑色',
              'grey':'灰色','purple':'紫色','orange':'橙色','gold':'金色','pink':'粉色','yellow':'黄色'}
PRECISION_TERMS['garment_color']={
    key+'_any':(f'服装含{word}',f'衣服含{word}',f'服装中出现{word}',f'衣物上有{word}')
    for key,word in _COLOR_WORDS.items()
}
PRECISION_TERMS['garment_color'].update({
    key+'_base':(f'{word}服装',f'{word}衣服',f'服装主色为{word}',f'{word}主衣身')
    for key,word in _COLOR_WORDS.items()
})
PRECISION_PARENTS={
    ('attire','A形外套'):('外套',), ('attire','箱形短上衣'):('上衣',), ('attire','长外衣'):('外套',),
    ('attire','纵条纹'):('条纹',), ('attire','菱形纹'):('几何纹样',), ('attire','绳绣'):('刺绣',),
    ('attire','眼镜'):('配饰',), ('attire','金属配饰'):('配饰',),
    ('garment_material','传统织锦'):('织锦',), ('garment_material','丝缎'):('缎面',),
    ('garment_material','棉缎'):('棉','缎面'),
    **{('garment_color',k+'_base'):(k+'_any',) for k in _COLOR_WORDS},
}
PRECISION_AXES={
    'silhouette':'attire','garment_pattern':'attire','garment_finish':'garment_finish',
    'garment_pairing':'garment_material','garment_palette':'garment_color',
}
PRECISION_LABELS={
    '服装轮廓':'attire','服装结构':'attire','服装纹样':'attire','服装图案':'attire',
    '服装配色':'garment_color','衣服配色':'garment_color','面料工艺':'garment_finish',
    '后整理':'garment_finish','材质搭配':'garment_material','服装材质搭配':'garment_material',
}

# The color witness refers to authored sRGB swatches and the registered region,
# not the image result. Accent-only colors do not entail a garment base color.
_SWATCH_COLOR={
    '雾松绿':'green','浅青瓷':'green','深松灰':'green',
    '雾海蓝':'blue','蜜杏褐':'brown','柔白':'white',
    '深湖靛':'blue','浅赭金':'gold','豆沙红':'red',
    '松墨绿':'green','灰草绿':'green','近黑绿':'green',
    '煤蓝':'blue','灰靛':'blue','旧铜棕':'brown',
    '月白':'white','低明度花青':'blue','朱砂红':'red',
    '暖米白':'white','墨棕':'brown','暖灰米':'grey','淡石灰':'grey','高纯湖蓝':'blue',
    '低饱和灰青绿':'green','灰紫':'purple','亮杏':'orange',
    '象牙白':'white','暖浅灰':'grey',
}
_SWATCH_COLOR.update({word:key for key,word in _COLOR_WORDS.items()})
_BASE_REGIONS={'主衣身','上身外层','下装主体','主面料','露出的内搭','外层一侧主色块','另一侧可见主色块'}


def palette_color_facts(value):
    """Explicit palette colors only; no hue inferred from unknown names/hex."""
    if not isinstance(value,dict):
        return ()
    rows=value.get('colors')
    if not isinstance(rows,list):
        return ()
    facts=set()
    for row in rows:
        if not isinstance(row,dict):
            continue
        colour=row.get('color')
        key=_SWATCH_COLOR.get(colour) if isinstance(colour,str) else None
        if not key:continue
        region=row.get('region')
        if not isinstance(region,str) or not region.strip():continue
        # An explicitly alternative accessory carrier is not a known fabric.
        if '配饰' in region or '配件' in region:continue
        facts.add(('garment_color',key+'_any'))
        if row.get('role')=='dominant' or region in _BASE_REGIONS:
            facts.add(('garment_color',key+'_base'))
    return tuple(sorted(facts))


def literal_palette_color(word):
    """Only called in an explicitly garment-palette scoped clause."""
    for key,label in _COLOR_WORDS.items():
        if word in (label,label.removesuffix('色')):return key+'_any'
    return None


def canonical_wardrobe_color(word):
    """Exact typed color name; preserve explicitly dark green rather than
    treating a shade as an unspecified base color. No color from prose."""
    if not isinstance(word,str) or not word:
        return None
    if word.removesuffix("色") in ("墨绿","深绿"):
        return "dark_green"
    base = qualified_garment_color(word)
    return base.removesuffix("_base") if base else None


def wardrobe_color_excluded(affirmative, excluded):
    # An explicitly excluded broad family includes its known dark shade,
    # not an unrelated named color. A precise shade is not a whole family.
    return affirmative == excluded or affirmative == "dark_green" and excluded == "green"


def qualified_garment_color(word):
    """An already bounded affirmative wearing predicate may entail base color."""
    aliases={'深蓝':'blue','浅蓝':'blue','藏青':'blue','米白':'white','酒红':'red'}
    raw=word.removesuffix('色')
    key=aliases.get(raw)
    if key:return key+'_base'
    for key,label in _COLOR_WORDS.items():
        if raw==label.removesuffix('色'):return key+'_base'
    return None


PRECISION_ASSET_FACTS={
    'wardrobe-palette-analogous':(), 'wardrobe-palette-cool-warm-dual':(),
    'wardrobe-palette-complement-red-accent':(), 'wardrobe-palette-tone-on-tone':(),
    'wardrobe-palette-quiet-low-key':(), 'wardrobe-palette-traditional-cool-warm':(),
    'wardrobe-palette-near-equal':(), 'wardrobe-palette-low-chroma-bright-accent':(),
    'wardrobe-palette-three-hues':(), 'wardrobe-palette-single-light':(),
    'pw-silhouette-a-coat':(('attire','A形外套'),),
    'pw-silhouette-boxy-short':(('attire','箱形短上衣'),),
    'pw-silhouette-cocoon':(('attire','茧形外层'),),
    'pw-silhouette-long-panel':(('attire','长外衣'),('attire','侧开衩')),
    'pw-detail-square-neck':(('attire','方领'),), 'pw-detail-diagonal-placket':(('attire','斜襟'),),
    'pw-detail-raglan-seam':(('attire','插肩缝'),), 'pw-detail-gathered-sleeve':(('attire','抽褶袖口'),),
    'pw-detail-flush-button':(('attire','暗门襟'),), 'pw-detail-crochet-join':(('attire','钩编花边'),),
    'pw-detail-leather-tab-buckle':(('attire','皮扣带'),('garment_material','皮革')),
    'pw-pattern-cuff-border':(('attire','刺绣'),), 'pw-pattern-offset-diamond':(('attire','菱形纹'),),
    'pw-pattern-vertical-pinstripe':(('attire','纵条纹'),), 'pw-pattern-sparse-bias-motif':(),
    'pw-pattern-raised-cord-local':(('attire','绳绣'),), 'pw-pattern-tiny-pearl-border':(('attire','珠缀'),),
    'pw-ornament-thin-brow-frame':(('attire','眼镜'),), 'pw-ornament-flat-silver-ear-clip':(('attire','耳夹'),),
    'pw-ornament-silver-pin':(('attire','胸针'),('attire','拉丝银色'),('attire','金属配饰')),
    'pw-finish-brushed-matte':(('garment_finish','磨毛'),), 'pw-finish-calendered-line':(('garment_finish','轧光'),),
    'pw-finish-thin-matte-coating':(('garment_finish','薄涂层'),), 'pw-finish-embossed-relief':(('garment_finish','压花'),),
    'pw-finish-resist-boundary':(('garment_finish','防染'),),
    'pw-pair-gloss-matte':(('garment_material','棉'),('garment_material','麻纱'),('garment_material','丝缎')),
    'pw-pair-soft-structured':(('garment_material','雪纺'),('garment_material','皮革')),
    'pw-pair-sheer-solid':(('garment_material','薄纱'),('garment_material','织锦')),
    'pw-pair-coarse-fine':(('garment_material','粗花呢'),('garment_material','缎面')),
    'pw-pair-air-heavy':(('garment_material','丝绒'),('garment_material','薄纱')),
    'pw-pair-cool-warm':(('garment_material','羊绒'),),
    'pw-pair-flat-raised':(('attire','刺绣'),),
}

# Conservative required visible part groups for local stock entries. A
# single excluded cuff must not erase the other cuff, and a general shot
# name is not exclusive evidence. Unbound local position remains conditional.
PART_GROUPS={
    'pw-silhouette-a-coat':(('torso','clothing'),),'pw-silhouette-boxy-short':(('torso','clothing'),),
    'pw-silhouette-cocoon':(('torso','clothing'),),'pw-silhouette-long-panel':(('torso','clothing'),('legs','clothing')),
    'pw-detail-square-neck':(('neck','torso','clothing'),),'pw-detail-diagonal-placket':(('torso','neck','clothing'),),
    'pw-detail-raglan-seam':(('shoulders','arms','clothing'),),
    'pw-detail-gathered-sleeve':(('left_cuff','right_cuff'),),'pw-detail-flush-button':(('torso','clothing'),),
    'pw-pattern-cuff-border':(('left_cuff','right_cuff'),),'pw-pattern-offset-diamond':(('torso','clothing'),),
    'pw-pattern-sparse-bias-motif':(('legs','clothing'),),'pw-ornament-thin-brow-frame':(('left_eye','right_eye','face'),),
    'pw-ornament-flat-silver-ear-clip':(('left_ear',),),'pw-ornament-silver-pin':(('torso','clothing'),),
}


def asset_digest(row):
    return hashlib.sha256(json.dumps([row['target'],row['value']],ensure_ascii=False,
                        sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _parts_visible(scene,actor,identity,axis):
    from .frame_visibility import motion_part_visible, explicit_body_part_exclusions, _scopes, _overlaps, ear_part_visible
    excluded=explicit_body_part_exclusions(scene,actor)
    if _scopes(scene).get(actor,{}).get('mode')=='offscreen':return False
    carrier='accessories' if axis=='ornament' else 'clothing'
    if carrier in excluded:return False
    scope=_scopes(scene).get(actor,{})
    groups=PART_GROUPS.get(identity,())
    for group in groups:
        anatomical=tuple(part for part in group if part!='clothing')
        # Whole clothing in a partial scope is a carrier permission, not a
        # proof that an explicitly hidden anatomical endpoint is visible.
        if anatomical and any(ear_part_visible(scene,actor,part) if part in {'left_ear','right_ear'}
                              else motion_part_visible(scene,actor,part,explicit_excluded=excluded)
                              for part in anatomical):
            continue
        if scope.get('mode')=='partial' and carrier in scope.get('parts',[]) and anatomical and any(
            part not in {'left_ear','right_ear'} and not any(_overlaps([part],hidden) for hidden in excluded) for part in anatomical
        ):
            continue
        return False
    return True


def garment_collar_carrier(scene):
    """Require an actual upper garment rather than a generic product/portrait.

    Only current product identity, actor clothing or a visible typed garment
    can establish this carrier. Never use the incoming stock framing prose,
    general goal, or an unrelated scene's garment-like object description.
    """
    from .actor_applicability import scene_actor_ids, stored_actor_path
    from .author_facts import field_text, scoped_matches, scoped_clauses
    from .frame_visibility import motion_part_visible
    from .wardrobe_facts import visible_wardrobe
    fields = scene['fields']
    def affirmative(text, pattern):
        return any(span.state=='affirmed' for span in scoped_matches(text,pattern,physical_owner=True))
    def collar_absent(text):
        return affirmative(text,r"(?:无|没有|未设|不设|不带)(?:衣)?领(?:口|子)?"
                           r"(?=$|[\s、]|和|与|及|" + garment_noun + r")")
    # A narrow full noun phrase, not a keyword within a description of
    # another product. Unknown modifiers need author clarification instead
    # of guessing whether the actual head noun is a physical upper garment.
    garment_noun = r"衬衫|衬衣|西装|上衣|外套|夹克|衣装|衣服|衣物|服装|连衣裙|风衣|大衣"
    collar = r"衣领|领口|翻领|立领|方领|圆领|领肩|尖领|V领"
    modifier = (
        r"虚构|无牌|无品牌|成年|成年款|成人款|男式|女式|男女款|中性|儿童款|"
        r"长袖|短袖|无袖|宽松|修身|合身|正式|日常|休闲|纯色|素色|印花|条纹|格纹|"
        r"浅色|深色|(?:浅|深|暖|冷|灰)?(?:白|黑|灰|棕|咖啡|蓝|青|红|绿|黄|粉|米白|藏青|蓝灰|灰蓝|紫)色|"
        r"白|黑|纯白|棉布|棉质|纯棉|亚麻|丝绸|真丝|牛仔|羊毛|针织|薄款|厚款|"
        + collar
    )
    head = (r"^\s*(?:(?:一|两|二|三|[1-9][0-9]*)件\s*)?(?:(?:" + modifier +
            r")(?:的)?\s*){0,12}(?P<kind>" + garment_noun + r")(?:\s*一件)?\s*$")
    def garment_head(clause):
        import re
        if not affirmative(clause,head):
            return None
        match=re.fullmatch(head,clause)
        return match.group("kind") if match else None
    def collared(text, *, product=False):
        if collar_absent(text):
            return False
        clauses=[clause for _,clause,question in scoped_clauses(text)
                 if not question and clause.strip()]
        if not clauses:
            return False
        # Product identity has a single centre. Clothing summary may list
        # several garments, each as its own bounded noun phrase.
        if product:
            candidates=clauses[:1]
        else:
            import re
            candidates=[piece.strip() for clause in clauses for piece in re.split(r"、|和|与|及",clause)]
        heads=[(clause,kind) for clause in candidates if (kind:=garment_head(clause))]
        if any(kind in ("衬衫","衬衣","西装") or affirmative(clause,collar)
               for clause,kind in heads):
            return True
        # A separate clear collar-description clause may qualify a bounded
        # garment noun, never a free-form mention or another object.
        detail = r"^\s*(?:已有|清楚的|明确的|可见的|保留|带有)?(?:"+collar+r")(?:与肩部接缝|和肩线|及肩线|设计|结构|清楚|完整|可见)?\s*$"
        return bool(heads and any(affirmative(clause,detail) for clause in clauses))
    product=field_text(fields,'product')
    if collared(product,product=True):
        return True
    look,_ = visible_wardrobe(scene)
    for actor in scene_actor_ids(scene):
        if not (motion_part_visible(scene,actor,'neck') and
                any(motion_part_visible(scene,actor,side) for side in ('left_shoulder','right_shoulder'))):
            continue
        if collared(field_text(fields,stored_actor_path(fields,f'subjects.{actor}.clothing'))):
            return True
        wardrobe=look.get('subjects',{}).get(actor,{})
        for item in wardrobe.get('garments',[]):
            if item.get('kind','garment')!='garment':
                continue
            value=item.get('construction',{}).get('collar','')
            cut=item.get('cut','')
            if collar_absent(value) or collar_absent(cut) or affirmative(value,r"未知|未定|不明|待确认|待定|未确认|未明确|不确定|待核对"):
                continue
            # A populated typed field is not proof of a collar when it
            # contains a denial or an unknown construction value.
            if affirmative(value,r"衣领|领口|领缘|领线|翻领|立领|方领|圆领|叠领|单肩领|心形领|花瓣领|尖领|V领") or collared(cut):
                return True
    return False


def precision_asset_visible(scene, actor, record):
    groups=PART_GROUPS.get(record.get('id'))
    if not groups or asset_digest(record)!=PRECISION_ASSET_DIGESTS.get(record['id']):
        return True
    return _parts_visible(scene,actor,record['id'],record['target'].rsplit('.',1)[-1])


@lru_cache(maxsize=1)
def _local_values():
    from .assets import load_asset_catalog
    rows={}
    for row in load_asset_catalog()['assets']:
        if row['id'] not in PART_GROUPS or asset_digest(row)!=PRECISION_ASSET_DIGESTS.get(row['id']):continue
        axis=row['target'].rsplit('.',1)[-1]
        rows[(axis,json.dumps(row['value'],ensure_ascii=False,sort_keys=True,separators=(',',':')))]=row['id']
    return rows


def precision_field_visible(scene,actor,axis,value):
    """Frame projection shares the same exact local-carrier witness."""
    if axis not in ('ornament','silhouette','clothing_detail','garment_pattern'):return None
    try:
        identity=_local_values().get((axis,json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))))
    except (TypeError,ValueError):return None
    return None if not identity else _parts_visible(scene,actor,identity,axis)


def _object(value):return value if isinstance(value,dict) else {}


def precision_carrier_issues(scene):
    """Reject two accessory writers on the same exact, known physical carrier.

    Preserve distinct other carriers; don't infer a side from a generic label.
    """
    from .actor_applicability import scene_actor_ids,stored_actor_path
    fields=_object(scene.get('fields'))
    subjects=_object(_object(_object(scene.get('production')).get('look')).get('subjects'))
    if not subjects:return []
    outcomes=[]
    known={'pw-ornament-flat-silver-ear-clip':('left_ear','both_ears'),
           'pw-ornament-silver-pin':('chest',)}
    for actor in scene_actor_ids(scene):
        path=stored_actor_path(fields,f'subjects.{actor}.ornament')
        row=_object(fields.get(path))
        if row.get('status') not in ('specified','inherited','variable'):continue
        try:identity=_local_values().get(('ornament',json.dumps(row.get('value'),ensure_ascii=False,sort_keys=True,separators=(',',':'))))
        except (TypeError,ValueError):continue
        occupied=known.get(identity,())
        if not occupied:continue
        items=_object(subjects.get(actor)).get('accessories')
        if not isinstance(items,list):continue
        for item in items:
            if not isinstance(item,dict) or item.get('location') not in occupied:continue
            outcomes.append({'severity':'error','code':'WARDROBE_CARRIER_CONFLICT','path':'fields.'+path,
                'related_path':f'production.look.subjects.{actor}.accessories.{item.get("id","?")}',
                'message':'同一已知配饰佩戴位置由概述素材和逐件造型重复声明；保留逐件项目，在其属性上组合形状、材质及表面工艺。'})
    return outcomes


@lru_cache(maxsize=1)
def _item_asset_values():
    """Reuse the documented rendering of registered material/finish options."""
    from .assets import load_asset_catalog
    from .semantic_vocabulary import _ASSET_FACTS, _REVIEWED_ASSET_DIGESTS
    records={}
    for row in load_asset_catalog()['assets']:
        axis=row['target'].rsplit('.',1)[-1]
        prop={'garment_material':'material','garment_finish':'finish'}.get(axis)
        if not prop or asset_digest(row)!=_REVIEWED_ASSET_DIGESTS.get(row['id']):continue
        value=row['value']
        if isinstance(value,dict):value='；'.join(f'{key}：{text}' for key,text in value.items())
        if isinstance(value,str):
            records.setdefault((prop,value),set()).update(_ASSET_FACTS.get(row['id'],()))
    return records


def look_asset_witnesses(scene):
    """Precise catalog and direct item properties share the same owner facts."""
    from .wardrobe_vocabulary import ATTIRE_TERMS,MATERIAL_TERMS
    look=_object(_object(scene.get('production')).get('look'))
    subjects=look.get('subjects',{})
    if not isinstance(subjects,dict) or not subjects:return
    terms={'garment_material':{**MATERIAL_TERMS,**PRECISION_TERMS['garment_material']},
           'garment_finish':PRECISION_TERMS['garment_finish'],
           'attire':{**ATTIRE_TERMS,**PRECISION_TERMS['attire']}}
    literals={axis:{label:key for key,labels in values.items() for label in labels}
              for axis,values in terms.items()}
    palette=_object(look.get('palette'))
    for actor,owner in subjects.items():
        if not isinstance(owner,dict) or not isinstance(owner.get('garments'),list):continue
        for item in owner['garments']:
            if not isinstance(item,dict):continue
            path=f'production.look.subjects.{actor}.garments.{item.get("id","?")}'
            for prop,axis in (('material','garment_material'),('finish','garment_finish'),
                              ('fiber','garment_material'),('weave','garment_material'),
                              ('cut','attire'),('pattern','attire')):
                value=item.get(prop)
                if not isinstance(value,str):continue
                facts=set(_item_asset_values().get((prop,value),())) if prop in ('material','finish') else set()
                if key:=literals[axis].get(value):facts.add((axis,key))
                for a,key in facts:yield actor,a,key,f'{path}.{prop}',value
            for leaf,value in _object(item.get('construction')).items():
                if isinstance(value,str) and (key:=literals['attire'].get(value)):
                    yield actor,'attire',key,f'{path}.construction.{leaf}',value
            for region,ref in _object(item.get('colors')).items():
                if not isinstance(ref,str):continue
                row=_object(palette.get(ref))
                colour=row.get('color')
                if not isinstance(colour,str):continue
                key=_SWATCH_COLOR.get(colour)
                if not key:continue
                yield actor,'garment_color',key+'_any',f'{path}.colors.{region}',colour
                if region in _BASE_REGIONS:
                    yield actor,'garment_color',key+'_base',f'{path}.colors.{region}',colour


# Filled from the reviewed concrete payloads (not names or optimistic defaults).
PRECISION_ASSET_DIGESTS = {
    "pw-detail-crochet-join": "39540f48a5d9e5d12601fa4429780c9e293ada0deeb77ab4907feca6e64465a9",
    "pw-detail-diagonal-placket": "eee74f815e9205799cf32574341eb34edaabe3ebe92b495f535c409788065c9d",
    "pw-detail-flush-button": "0c38d236347c042ba89dbf6f7bc62740d89580535f0e8469b4c0fb967637ccce",
    "pw-detail-gathered-sleeve": "a3d3fd92c19a15e0138e1d41c49213e142c479341c56ca8d38a320333daa3e99",
    "pw-detail-leather-tab-buckle": "685d5b69aafc585b106100ac97664431effb2bfb8ab869bc00f66fa6c13b9dd1",
    "pw-detail-raglan-seam": "1f315c9e7b1a415982116b8c69f8f1eb754ce26e516ebc68be165695d5401a70",
    "pw-detail-square-neck": "7b5a19cc260b4c52057e7be46e03d8b899bffddd5817578a175daa850abc73dd",
    "pw-finish-brushed-matte": "39fd3dfc62b09c91760b8fe7b7c21fedb3ba229516dfd5ce3c4914152cf1ab87",
    "pw-finish-calendered-line": "707ee30e6ea6a301929cd93366bd3593997a79218d4828ad5a6a0392e89adec3",
    "pw-finish-embossed-relief": "030ef1fb9dde5b0a6881071b3b69b268f1e37ea78f72df14e8dc512d666b0946",
    "pw-finish-resist-boundary": "bb45e0598f19a82891b3f9fedfc844ca31f8fbe16e978ca93e598d4829360af5",
    "pw-finish-thin-matte-coating": "0130d2b92fcb8b86542300f590d129fc9788077911a3c3e3345b773f3e48a1cc",
    "pw-ornament-flat-silver-ear-clip": "2ba69af9b54bf23d0530dbfc0ed2a74fa1131efab7b80e7db15c204d0a018189",
    "pw-ornament-silver-pin": "6580a036cded8fc0d9a12a819b12a763c42c8c98ee8496330280f7ddd5eba016",
    "pw-ornament-thin-brow-frame": "32e89062f60efe902d5eeefa9cf6a20b52f3b4523b63bb4135c9fcd1d9efbc01",
    "pw-pair-air-heavy": "034dcc25be15a52e74d076edc22e61f183fd44c08f5454a20d78ecdbcc9c8a09",
    "pw-pair-coarse-fine": "cb98de06ac90a0aa8034cc4541abae6b33bb90b63b835156e7913ccd11774cc8",
    "pw-pair-cool-warm": "c112bb1afa7988d1ff2c3ad34f43f46224a265a3efc73a1aa0990a83048c40d4",
    "pw-pair-flat-raised": "58b6b03a9a212572996ca9b763d54ef1f5f84c1810732417db1a00fa25abbc25",
    "pw-pair-gloss-matte": "7a033561c232200f0fc4ec8ac1d247036b0ab3180e0c8e27865516a004f56054",
    "pw-pair-sheer-solid": "111dcdeaf868df733f5ce60f0e59159bc4ac17b61e180c9dd9330ceac9d3cdf4",
    "pw-pair-soft-structured": "204da9833f64f5fdb3251dc93cc4ee624c7d90f2e4471d423b5afd70e39006fd",
    "pw-pattern-cuff-border": "e8fdfe2d3f7a2b81eabece8aedbcb228445d66c470825234412123df74aec10d",
    "pw-pattern-offset-diamond": "b19e823cd0e8d3310dfe53a8db353a435f1065b23a9da35bae883dc570913217",
    "pw-pattern-raised-cord-local": "f7a3eec4866c83323574a24fc25c8f6ce52e77828437762bc5c187462c8e773e",
    "pw-pattern-sparse-bias-motif": "d096b1fb70fee8a4f45a5899b808d8a9fcafaa5a34f16c2614bff12c6002cf2b",
    "pw-pattern-tiny-pearl-border": "fcd44e927b803d21c601b061c8698e453ff2594184257ab302e8ad4596978d7b",
    "pw-pattern-vertical-pinstripe": "a2e53decb661de72b619a713750a41b421ffbe6557582e0e69754e32070df23b",
    "pw-silhouette-a-coat": "4d1faeae45b422edfb0b063b10b939296fe1a6818831b8ba64257790d5b0bd30",
    "pw-silhouette-boxy-short": "d7b18500ee98cb71c4949c26bb048a04773d350a752d65dd0db4263734367cd1",
    "pw-silhouette-cocoon": "097d8aedd24a9958630528eeec1f2208e9d1b4f09b0002efe598f0b12ed8ae53",
    "pw-silhouette-long-panel": "951906a2a5c6ad90d84084012e58dcb1641fdbad47bca90264803c0710c48382",
    "wardrobe-palette-analogous": "6f8e46500fb410ec191a3fb7660a328743b54a7bc39ae00333c450763ee913c0",
    "wardrobe-palette-complement-red-accent": "364da890bf34be3d9f47f6c3db7f1ce219a3b74cadc4cbeedd3dc6fd70fceffe",
    "wardrobe-palette-cool-warm-dual": "ceca7a504e52c04d591673f69b385929780ed264f5af807ab60c07a81bff6c6e",
    "wardrobe-palette-low-chroma-bright-accent": "566ff00cdf0dab2b71127cf1ab382884656d9b453fdf25af4ba1901afc0092cd",
    "wardrobe-palette-near-equal": "42433a44e76169f385c456696c729cec039b33bc68e599b5113a3adc51b25a5a",
    "wardrobe-palette-quiet-low-key": "40a71f0d7a6100085fdc70e5f08297fecb265e8389db36497fd3969c2bf140b1",
    "wardrobe-palette-single-light": "b5de8645b8c5cdc4af66dffd6cffc98c20efbe70371b7b06fb0ea9fb8d1b3d38",
    "wardrobe-palette-three-hues": "cf01220979d7cddc7d55f1fbe7ca8ecc03df6e4661ee33ab83b5cddd91c1a6d4",
    "wardrobe-palette-tone-on-tone": "aeaea4a82442f0a3c6bf4690b7af670ffe490f4d9b03f38c3e574de4ec2f4efd",
    "wardrobe-palette-traditional-cool-warm": "76d2a6b641b0dd15e227901b2e21df291065d540949f09064691830cf72688b0"
}


def default_palette_projection(entry,fields):
    """Natural model text for exact, unlocked, registered palette defaults.

    The source field and ordinary trace retain RGB and exact area fractions.
    A manual edit or explicitly locked source keeps the precise projection.
    """
    if not isinstance(entry,dict) or entry.get('locked') is True:return None
    source=entry.get('source')
    if not isinstance(source,str) or not source.startswith('asset:wardrobe-palette-'):return None
    identity=source.removeprefix('asset:')
    value=entry.get('value')
    record={'target':'subjects.{subject}.garment_palette','value':value}
    if asset_digest(record)!=PRECISION_ASSET_DIGESTS.get(identity):return None
    rows=value.get('colors')
    if not isinstance(rows,list):return None
    grayscale=any(
        _object(fields.get(path)).get('status') in ('specified','inherited','variable')
        and (setting:=_object(_object(fields.get(path)).get('value'))).get('scope')=='whole_frame'
        and setting.get('color_mode') in ('black_and_white','grayscale')
        for path in ('palette','style')
    )
    roles={'dominant':'主色','secondary':'辅色','accent':'少量点色','neutral':'少量中性色'}
    parts=[]
    if sum(row.get('role')=='dominant' for row in rows)==2:
        dominants=[row['percent'] for row in rows if row.get('role')=='dominant']
        if abs(dominants[0]-dominants[1])<=10:
            parts.append('两种主色在可见衣料中大致等量')
    if grayscale:
        def luminance(row):
            value=row['hex']
            rgb=[int(value[i:i+2],16)/255.0 for i in (1,3,5)]
            linear=[x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4 for x in rgb]
            return sum(x*y for x,y in zip(linear,(0.2126,0.7152,0.0722)))
        luma=[luminance(row) for row in rows]
        low,high=min(luma),max(luma)
        for row,lum in zip(rows,luma):
            rel='近似明度' if high-low<0.05 else '相对浅调' if (lum-low)/(high-low)>=0.67 else '相对深调' if (lum-low)/(high-low)<=0.33 else '中间明度'
            parts.append(f"{row['region']}：{roles[row['role']]}{rel}")
        parts.append('仅按服装固有明度区分部位；成片保持整幅灰阶')
    else:
        for row in rows:
            parts.append(f"{row['region']}：{roles[row['role']]}{row['color']}")
    return '；'.join(parts)


# Audit dispositions distinguish actual visual controls from equivalent
# registration semantics; no claim is made about an image not generated.
PALETTE_FAMILIES={
    '同色层次':('wardrobe-palette-analogous','wardrobe-palette-tone-on-tone',
               'wardrobe-palette-near-equal','wardrobe-palette-single-light'),
    '互补双色':('wardrobe-palette-cool-warm-dual',),
    '互补点色':('wardrobe-palette-complement-red-accent','wardrobe-palette-quiet-low-key'),
    '中性色主导':('wardrobe-palette-traditional-cool-warm','wardrobe-palette-low-chroma-bright-accent'),
    '三色主次':('wardrobe-palette-three-hues',),
}
PRECISION_RETIREMENTS={
    'pw-ornament-leather-tab-buckle':('pw-detail-leather-tab-buckle','皮扣带是服装结构，不是独立佩戴物'),
    'pw-ornament-tiny-pearl-border':('pw-pattern-tiny-pearl-border','缝在衣缘的小珠缀是纹样装饰，不是独立配饰'),
    'wardrobe-palette-split-complement':('wardrobe-palette-complement-red-accent','实际靛蓝与浅赭互补，少量豆红邻近暖点，不宣称严格分裂互补'),
}
PRECISION_DISPOSITIONS={
    **{identity:('family_variant',family,'实际色值、主辅色面积或明度不同；只归并策略，不宣称像素等价')
       for family,identities in PALETTE_FAMILIES.items() for identity in identities},
    'pw-silhouette-a-coat':('retain','廓形','窄肩向外展开，区别直筒及茧形'),
    'pw-silhouette-boxy-short':('retain','廓形','短衣长与直向松量'),
    'pw-silhouette-cocoon':('retain','廓形','中段圆量、下缘重新内收'),
    'pw-silhouette-long-panel':('conditional','廓形','长摆与侧开衩，两段均需入画'),
    'pw-detail-square-neck':('conditional','领口','方形直边与内翻包边'),
    'pw-detail-diagonal-placket':('conditional','门襟','斜向扣合及布片叠层'),
    'pw-detail-raglan-seam':('conditional','袖线','斜插肩缝，不是横过肩部线'),
    'pw-detail-gathered-sleeve':('conditional','袖口','松量到腕前抽褶收束'),
    'pw-detail-flush-button':('conditional','门襟','藏扣及细压线'),
    'pw-detail-crochet-join':('conditional','衣缘','钩线孔与连接针脚需要已有衣缘'),
    'pw-detail-leather-tab-buckle':('retargeted','服装结构','双层皮扣带与带环；不要求独立配饰'),
    'pw-pattern-cuff-border':('conditional','衣缘刺绣','限定袖口，衔接逐件 pattern-border-embroidery 的通用领域'),
    'pw-pattern-offset-diamond':('conditional','几何纹样','仅胸前一枚菱形'),
    'pw-pattern-vertical-pinstripe':('retain','条纹','全主衣片纵条及拼缝连续'),
    'pw-pattern-sparse-bias-motif':('conditional','织纹','下摆稀疏斜列，不推定花型'),
    'pw-pattern-raised-cord-local':('conditional','衣缘刺绣','绳绣有凸线投影，区别平面细纹'),
    'pw-pattern-tiny-pearl-border':('retargeted','服装纹样','缝合珠点不是可脱卸佩戴物'),
    'pw-ornament-thin-brow-frame':('conditional','眼镜','镜框、镜片与双眼连续关系'),
    'pw-ornament-flat-silver-ear-clip':('carrier_union','耳夹','保留左耳限定和表面；与逐件耳夹同位时统一到一个项目'),
    'pw-ornament-silver-pin':('carrier_union','胸针','保留拉丝银金属与衣料接触；禁止逐件胸前重复写入'),
    'pw-finish-brushed-matte':('retain','工艺','磨毛产生短毛，不同于织物基材'),
    'pw-finish-calendered-line':('conditional','工艺','既有指定窄面轧光'),
    'pw-finish-thin-matte-coating':('retain','工艺','薄涂层厚度与折角反光，不推定防水性能'),
    'pw-finish-embossed-relief':('conditional','工艺','指定片区起伏，非另染色'),
    'pw-finish-resist-boundary':('conditional','工艺','依赖已有两色边界，不改配色'),
    'pw-pair-gloss-matte':('conditional','材质组合','漫反大面和窄亮饰边，明确两种面料'),
    'pw-pair-soft-structured':('conditional','材质组合','雪纺悬垂与片状皮料收束，强调刚柔，不证真皮'),
    'pw-pair-sheer-solid':('conditional','材质组合','透纱罩层与不透明织锦，不扩大到身体曝光'),
    'pw-pair-coarse-fine':('conditional','材质组合','粗纱主片与细缎翻边'),
    'pw-pair-air-heavy':('conditional','材质组合','上部轻纱/下部重垂丝绒，不添加风'),
    'pw-pair-cool-warm':('conditional','材质组合','羊绒与既有金属件的色光响应，不推出独立配饰'),
    'pw-pair-flat-raised':('conditional','材质组合','布面与立体线绣的侧光关系，非纯色纹样替代'),
}


def precision_choice_metadata(record):
    identity=record.get('id')
    if identity not in PRECISION_DISPOSITIONS or asset_digest(record)!=PRECISION_ASSET_DIGESTS.get(identity):
        return None
    mode,family,reason=PRECISION_DISPOSITIONS[identity]
    result={'disposition':mode,'family':family,'purpose':reason,
            'evidence_scope':'declared_payload_not_image_equivalence'}
    if identity in PART_GROUPS:
        result['visible_parts_any']=[list(group) for group in PART_GROUPS[identity]]
        result['visibility_policy']='已知出画时拒绝；未排除并不代表像素验收'
    if mode=='carrier_union':
        result['combination_policy']='同一佩戴位置只保留逐件项目，不叠加概述素材'
    return result
