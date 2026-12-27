"""Additive, sparse palette relationships; base colours and roles are authoritative.

Relationship selectors are not alternative colour palettes. Store their
canonical types once and render only permitted, visible relationships, while
preserving every existing hue, region, role and explicit area allocation.
"""
from __future__ import annotations
from copy import deepcopy
import re
from typing import Any
from .core.domain_errors import OperationError

DEFAULT_NATURAL_PALETTE = '物体本色为主，主色低到中饱和，少量局部色作强调'

KEY='palette_relations'
RELATIONS={
    'area_balance':'沿用已声明主辅点色及明确面积；若未分配面积，主色明显占据最大连续面、辅色次之、已有点色只占少量；不补造缺席色相',
    'luma_separation':'保留既定色相，在关键轮廓交界处以现有亮暗层次分离相近色面，不把相邻轮廓压成同亮度',
    'warm_cool_zones':'若既定色板已包含冷暖色，将其按已有区域分开，主要边界利用原有中性色过渡；不补充新的冷暖色或全幅滤色',
    'edge_buffer':'已有高纯度色面若相邻，利用现有低纯度窄带或留白保持接边清楚，不新造色块或整体降饱和',
}
_IDS = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\Z')
_ACTIVE=('specified','inherited','variable')


def palette_relation_schema() -> dict:
    return {'field':'palette.value.'+KEY,'scope':'existing_palette_only',
            'controls':{**{key:'true' for key in RELATIONS},'accent':{'prop_id':'已声明且入画的真实道具 ID'}},
            'merge':'同一色板可叠加不同关系，同类同值幂等；保留固有色、明确面积和区域，冲突需修订。',
            'model_projection':'专业画面语言，不泄露内部控制键'}


def relation_only(record: Any) -> bool:
    return (isinstance(record,dict) and record.get('target')=='palette'
            and isinstance(record.get('value'),dict) and set(record['value'])=={KEY}
            and not record.get('patches'))


def split_palette_relations(value: Any):
    if isinstance(value,dict) and KEY in value:
        return {key:item for key,item in value.items() if key!=KEY},value[KEY]
    return value,None


def _shape_problem(relations: Any):
    if type(relations) is not dict or not relations or set(relations)-set(RELATIONS)-{'accent'}:
        return '配色关系须使用已声明的非空控制对象。'
    for key,value in relations.items():
        if key=='accent':
            if (type(value) is not dict or set(value)!={'prop_id'} or type(value['prop_id']) is not str
                    or not _IDS.fullmatch(value['prop_id'])):
                return '点色关系须绑定已登记且入画的 prop_id。'
        elif value is not True:
            return '关系选择使用 true，未选择即不声明；移除请修订该关系。'
    return None


def merge_palette_relations(current: Any, chosen: dict) -> dict:
    """Merge only sparse relation values; never discard existing colors."""
    if isinstance(current,str) and current.strip():
        base={'description':current}
    elif isinstance(current,dict):
        base=deepcopy(current)
    else:
        raise OperationError('palette_relation_base_required','请先声明原色板，再选择配色关系，不凭空补充色相。',path='palette')
    relations=chosen.get(KEY)
    if reason:=_shape_problem(relations):
        raise OperationError('palette_relation_invalid',reason,path='palette')
    old=base.get(KEY,{})
    if KEY in base and _shape_problem(old):
        raise OperationError('palette_relation_invalid','先修订已有无效配色关系。',path='palette')
    for key,value in relations.items():
        if key in old and old[key]!=value:
            raise OperationError('palette_relation_conflict','该配色关系已有不同的明确区域或取值；请修订原关系，不叠加互相覆盖的描述。',path='palette')
    return {**base,KEY:{**old,**deepcopy(relations)}}


def _obj(value):
    return value if isinstance(value,dict) else {}


def _active(fields,path):
    row=fields.get(path,{})
    return row.get('value') if isinstance(row,dict) and row.get('status') in _ACTIVE else None


def _issue(code,message,suffix=''):
    return {'severity':'error','code':code,'path':'fields.palette.value.'+KEY+suffix,'message':message}


def _visible_prop(scene, identity):
    fields=_obj(scene.get('fields'))
    blocking=_obj(_obj(scene.get('production')).get('blocking'))
    objects=_obj(blocking.get('objects'))
    obj=objects.get(identity) if isinstance(objects,dict) else None
    if not isinstance(obj,dict) or obj.get('kind')!='prop' or not isinstance(obj.get('label'),str):
        return None
    from .frame_visibility import _lists,excluded_anchor_ids
    from .global_layout_controls import _structure,_bindings
    framing=_active(fields,'framing')
    framing=framing if isinstance(framing,dict) else {}
    visibility={token for token in _lists(framing,'visible') if isinstance(token,str)}
    excluded={token for token in _lists(framing,'excluded') if isinstance(token,str)}
    _,_,anchors,_,_,controls=_structure(scene)
    bindings=_bindings(anchors,controls)
    hidden=excluded_anchor_ids(scene)
    for aid,anchor in anchors.items():
        if aid not in hidden and anchor.get('keep',True) and bindings.get(aid) not in excluded:
            visibility.update((aid,'anchor:'+aid))
            if aid in bindings:visibility.add(bindings[aid])
    if identity not in visibility and 'object:'+identity not in visibility:return None
    if identity in excluded or 'object:'+identity in excluded:return None
    return obj['label']


def palette_relation_issues(scene: dict) -> list[dict]:
    fields=_obj(scene.get('fields'))
    value=_active(fields,'palette')
    base,relations=split_palette_relations(value)
    if not isinstance(value,dict) or KEY not in value:return []
    if reason:=_shape_problem(relations):
        return [_issue('PALETTE_RELATION_INVALID',reason)]
    if not base:
        return [_issue('PALETTE_RELATION_BASE_REQUIRED','关系控制不能代替原色板；请声明颜色与实际区域。')]
    from .coherence import _COLOR_FIELDS,_color_modes
    mono=any(any(mode=='mono' for mode,_ in _color_modes(fields[path],path))
             for path in _COLOR_FIELDS if _active(fields,path) is not None)
    chroma=set(relations)&{'warm_cool_zones','edge_buffer','accent'}
    if mono and chroma:
        return [_issue('PALETTE_RELATION_COLOR_CONFLICT','整幅黑白灰阶只适用明度等无色相关系；不能引入冷暖、纯色隔离或彩色点色。','.'+key)
                for key in sorted(chroma)]
    if 'accent' in relations:
        prop=relations['accent']['prop_id']
        label=_visible_prop(scene,prop)
        if not label:
            return [_issue('PALETTE_RELATION_PROP_NOT_VISIBLE','点色须绑定实际登记且明确留在画内的道具，不补造道具或色彩标记。','.accent')]
        # Existing explicit point-colour placements stay authoritative.
        # If a concrete typed apparel/face placement or named other object
        # is already chosen, do not silently move it to the new prop.
        if isinstance(base,dict):
            point=[cell for key,cell in base.items() if isinstance(key,str) and '点色' in key and isinstance(cell,dict)]
            description=base.get("description")
            named_point=bool(point) or isinstance(description,str) and bool(re.search(r"点色|点缀",description))
            if not named_point:
                return [_issue('PALETTE_RELATION_ACCENT_UNDECLARED','原色板尚未明确已有点色；先选择点色再绑定道具，不能借关系凭空新增色相。','.accent')]
            for cell in point:
                target=cell.get('落点')
                if not isinstance(target,str) or label in target:continue
                other=_obj(_obj(_obj(scene.get('production')).get('blocking')).get('objects'))
                named_other=any(isinstance(row,dict) and isinstance(row.get('label'),str)
                                and row['label']!=label and row['label'] in target for row in other.values())
                if named_other or re.search(r'袖口|衣领|衣襟|脸颊|眼睛|唇部|发饰',target):
                    return [_issue('PALETTE_RELATION_ACCENT_LOCATION_CONFLICT','已有点色明确落在另一部位或物件；先修订原色板落点，不自动移动。','.accent')]
    return []


def format_palette_relations(scene: dict, value: Any) -> list[str]:
    _,relations=split_palette_relations(value)
    if relations is None or _shape_problem(relations):return []
    parts=[text for key,text in RELATIONS.items() if key in relations]
    if 'accent' in relations:
        label=_visible_prop(scene,relations['accent']['prop_id'])
        if label:
            parts.append(f'原色板已声明的点色，只在已入画道具「{label}」的既有小边缘或色标施展；保留已有明确点色落点和其余对象的固有色，不添加标记或色相')
    return parts
