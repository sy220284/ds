"""Explicit proximity and similarity contracts over authored anchors, never pixels."""
from math import hypot
from .layout_geometry import _num, _ratio, ID

BASE='fields.layout.value.controls.grouping'
DIMENSIONS={'color':'色彩','shape':'形状','material':'材质','texture':'纹理','scale':'尺度','orientation':'朝向'}

def schema():
    return {'items':'{id,kind,members:[anchor IDs],contrast?:[anchor IDs],...parameters}',
        'kinds':{'proximity':{'max_gap':'0 < number <= 4; connected edge-gap graph',
                              'min_external_gap':'required with contrast, greater than max_gap, <=4'},
                 'similarity':{'dimension':list(DIMENSIONS),'traits':'anchor ID -> explicitly declared trait; all members same, contrasts different'}},
        'max_items':16,'distance_unit':'normalized physical frame short edge, aspect-corrected',
        'evidence':'authored boxes or explicit traits, not image analysis'}

def _error(path,message):return {'severity':'error','code':'LAYOUT_CONTROL_GROUPING','path':path,'message':message}
def _valid_id(v):return type(v) is str and ID.fullmatch(v) is not None

def references(controls,anchors):
    rows=controls.get('grouping',[])
    if type(rows) is not list:return set()
    return {name for row in rows if type(row) is dict for key in ('members','contrast')
        if type(row.get(key,[])) is list for name in row.get(key,[]) if _valid_id(name) and name in anchors}

def _box(anchor):
    if type(anchor) is not dict:return None
    b=anchor.get('box')
    if type(b) is not list or len(b)!=4 or not all(_num(v) for v in b):return None
    if min(b)<0 or min(b[2:])<1e-6 or b[0]+b[2]>1+1e-9 or b[1]+b[3]>1+1e-9:return None
    return b[0],b[1],b[0]+b[2],b[1]+b[3]

def _gap(a,b,ratio):
    return hypot(max(0,a[0]-b[2],b[0]-a[2])*ratio,max(0,a[1]-b[3],b[1]-a[3]))/min(1,ratio)

def _proximity(row,anchors,ratio):
    names=row['members'];boxes={n:_box(anchors[n]) for n in names+row.get('contrast',[])}
    edges=[{'a':a,'b':b,'gap':_gap(boxes[a],boxes[b],ratio)} for i,a in enumerate(names) for b in names[i+1:]]
    linked={names[0]}
    for _ in names:
        for e in edges:
            if e['gap']<=row['max_gap']+1e-9 and (e['a'] in linked or e['b'] in linked):linked.update((e['a'],e['b']))
    external=[_gap(boxes[a],boxes[b],ratio) for a in names for b in row.get('contrast',[])]
    return {'id':row['id'],'kind':'proximity','connected':len(linked)==len(names),
        'edges':edges,'external_min_gap':min(external) if external else None,'evidence':'authored_boxes_only'}

def validate(controls,fields,anchors):
    if 'grouping' not in controls:return []
    rows=controls['grouping'];errors=[];seen=set()
    if type(rows) is not list or not 1<=len(rows)<=16:return [_error(BASE,'分组控制须为 1–16 条数组。')]
    for index,row in enumerate(rows):
        path=f'{BASE}.{index}';start=len(errors)
        if type(row) is not dict:errors.append(_error(path,'分组须为对象。'));continue
        name=row.get('id');kind=row.get('kind')
        if not _valid_id(name):errors.append(_error(path+'.id','使用小写稳定 ID。'))
        elif name in seen:errors.append(_error(path+'.id','分组 ID 不可重复。'))
        else:seen.add(name)
        if kind not in ('proximity','similarity'):errors.append(_error(path+'.kind','kind 选 proximity 或 similarity。'));continue
        extra={'max_gap','min_external_gap'} if kind=='proximity' else {'dimension','traits'}
        for key in row.keys()-({'id','kind','members','contrast'}|extra):errors.append(_error(path+'.'+str(key),'此分组不接受该参数。'))
        for key,minimum in (('members',2),('contrast',0)):
            values=row.get(key,[])
            if type(values) is not list or not minimum<=len(values)<=32 or any(not _valid_id(n) or n not in anchors for n in values):
                errors.append(_error(path+'.'+key,'使用已有锚点 ID 数组，成员至少两个，最多 32 个。'));continue
            if len(values)!=len(set(values)):errors.append(_error(path+'.'+key,'同一列表不能重复锚点。'))
        if len(errors)>start:continue
        names=row['members'];outside=row.get('contrast',[])
        if set(names)&set(outside):errors.append(_error(path+'.contrast','组内与对照锚点不可重叠。'))
        if kind=='proximity':
            ratio=_ratio(fields)
            if ratio is None:errors.append(_error('fields.aspect_ratio','接近性计算须有明确宽高比。'))
            for n in names+outside:
                if _box(anchors[n]) is None:errors.append(_error(path+'.members','接近性使用有效画内锚点框。'))
            keys={'max_gap'}|({'min_external_gap'} if outside or 'min_external_gap' in row else set())
            for key in keys:
                if not _num(row.get(key)) or not 0<row[key]<=4:errors.append(_error(path+'.'+key,'间距须为大于 0 且不超过 4 的有限数。'))
            if len(errors)>start:continue
            if outside and row['min_external_gap']<=row['max_gap']:
                errors.append(_error(path+'.min_external_gap','组外最小距离须大于组内连接阈值。'));continue
            report=_proximity(row,anchors,ratio)
            if not report['connected']:errors.append(_error(path+'.max_gap','组内框在指定最大间距下未形成连通群。'))
            if outside and report['external_min_gap']+1e-9<row['min_external_gap']:
                errors.append(_error(path+'.min_external_gap','对照框与组内的最近间距不足。'))
        else:
            if type(row.get('dimension')) is not str or row['dimension'] not in DIMENSIONS:errors.append(_error(path+'.dimension','选择色彩、形状、材质、纹理、尺度或朝向。'))
            traits=row.get('traits')
            if type(traits) is not dict or set(traits)!=set(names+outside) or any(type(v) is not str or not v.strip() or len(v)>200 for v in traits.values()):
                errors.append(_error(path+'.traits','为每个成员和对照锚点明确给出该维度特征，不添加其他键。'));continue
            values={traits[n].strip() for n in names}
            if len(values)!=1:errors.append(_error(path+'.traits','相似性组的所选特征须一致。'))
            elif any(traits[n].strip() in values for n in outside):errors.append(_error(path+'.traits','对照项的特征须与组内不同。'))
    return errors

def report(controls,fields,anchors):
    if 'grouping' not in controls or validate(controls,fields,anchors):return []
    return [_proximity(row,anchors,_ratio(fields)) if row['kind']=='proximity' else
        {'id':row['id'],'kind':'similarity','dimension':row['dimension'],
         'shared_trait':row['traits'][row['members'][0]].strip(),'evidence':'declared_traits_only'} for row in controls['grouping']]

def format_clauses(controls,fields,anchors):
    if validate(controls,fields,anchors):return []
    result=[]
    def label(n):return anchors[n].get('label') or n
    for row in controls.get('grouping',[]):
        members='、'.join(label(n) for n in row['members']);outside='、'.join(label(n) for n in row.get('contrast',[]))
        if row['kind']=='proximity':
            text=f"将{members}按接近性组成连通视觉群，相邻框间距不超过画面短边的 {row['max_gap']*100:g}%"
            if outside:text+=f"；与对照项{outside}至少相隔画面短边的 {row['min_external_gap']*100:g}%"
        else:
            text=f"以{DIMENSIONS[row['dimension']]}的共同特征「{row['traits'][row['members'][0]].strip()}」将{members}组成相似群"
            if outside:text+='；对照项使用不同特征：'+'、'.join(f"{label(n)}为「{row['traits'][n].strip()}」" for n in row['contrast'])
        result.append(text)
    return result
