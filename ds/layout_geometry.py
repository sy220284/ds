"""Authored single-frame construction guides; coordinates are plans, not image evidence."""
from __future__ import annotations
from copy import deepcopy
from math import cos, sin, pi, sqrt, isfinite
import re
from . import layout_ratio_geometry as ratio_geometry

BASE = 'fields.layout.value.controls.geometry'
NAMES = {'parallel_lines':'平行斜线簇', 'nested_arches':'嵌套拱形', 'golden_triangle':'黄金三角',
         'golden_spiral':'黄金螺旋', 'spiral_curve':'逐圈收束的旋线', 'open_curve_pair':'双弧阶面引导', 'finite_diagonal':'端点明确的单线引导', 'root_two':'根号二矩形分割', 'asymmetric_cross':'非对称交叉构图'}
PARAMS = {'parallel_lines':{'count','angle_deg','spacing'}, 'nested_arches':{'count','shrink'},
          'golden_triangle':{'diagonal'}, 'golden_spiral':{'turns','rotation_deg','clockwise'}, 'spiral_curve':{'turns','rotation_deg','clockwise'}, 'open_curve_pair':{'subject_side'}, 'finite_diagonal':{'diagonal'},
          'root_two':{'levels'}, 'asymmetric_cross':{'at','weights'}}
NAMES.update(ratio_geometry.NAMES)
PARAMS.update(ratio_geometry.PARAMS)
ID=re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\Z')

def schema() -> dict:
    return {'items':'{id,kind,box:[x,y,width,height],...kind parameters}', 'max_items':16,
        'coordinate_space':'normalized whole-frame xy; angles and distances use declared aspect_ratio',
        'kinds':{k:sorted(v) for k,v in PARAMS.items()},
        'defaults':{**ratio_geometry.DEFAULTS,'parallel_lines':{'count':3,'angle_deg':35,'spacing':.15},
        'nested_arches':{'count':3,'shrink':.72},'golden_triangle':{'diagonal':'down'}, 'finite_diagonal':{'diagonal':'down'},
        'golden_spiral':{'turns':2,'rotation_deg':0,'clockwise':True},
        'spiral_curve':{'turns':1.5,'rotation_deg':90,'clockwise':True},'open_curve_pair':{'subject_side':'right'},
        'root_two':{'levels':2},'asymmetric_cross':{'at':[.4,.4],'weights':[1,2,1,3]}},
        'scope':'single-frame construction intent, not generated pixels; reframe requires explicit redesign'}

def _num(v): return type(v) is int or (type(v) is float and isfinite(v))
def _seq(v,n): return type(v) is list and len(v)==n and all(_num(x) for x in v)
def _ratio(fields):
    r=fields.get('aspect_ratio',{})
    if type(r) is dict and r.get('status') in ('specified','inherited','variable'):
        v=r.get('value')
        if isinstance(v,str) and re.fullmatch(r'[1-9]\d{0,5}:[1-9]\d{0,5}',v):
            a,b=map(int,v.split(':'));return a/b
    return None

def _error(path,message):
    return {'severity':'error','code':'LAYOUT_CONTROL_GEOMETRY','path':path,'message':message}

def validate(controls:dict,fields:dict)->list[dict]:
    if 'geometry' not in controls:return []
    rows=controls['geometry']; errors=[]
    if type(rows) is not list or not 1<=len(rows)<=16:
        return [_error(BASE,'构图几何须为 1–16 条数组。')]
    if _ratio(fields) is None:errors.append(_error('fields.aspect_ratio','几何控制须有明确整数宽高比。'))
    seen=set()
    for i,row in enumerate(rows):
        path=f'{BASE}.{i}'
        if type(row) is not dict:errors.append(_error(path,'几何项须为对象。'));continue
        kind=row.get('kind'); name=row.get('id')
        if not isinstance(name,str) or not ID.fullmatch(name):errors.append(_error(path+'.id','使用小写稳定 ID。'))
        elif name in seen:errors.append(_error(path+'.id','几何 ID 不可重复。'))
        else:seen.add(name)
        if not isinstance(kind,str) or kind not in PARAMS:
            errors.append(_error(path+'.kind','未知单图几何类型。'));continue
        for key in row.keys()-({'id','kind','box'}|PARAMS[kind]):
            errors.append(_error(path+'.'+str(key),'此几何类型不接受该参数。'))
        if kind in ratio_geometry.PARAMS:
            errors.extend(_error(path+'.'+key,message) for key,message in ratio_geometry.validate_parameters(row))
        box=row.get('box')
        if not _seq(box,4) or min(box)<0 or min(box[2:])<1e-6 or box[0]+box[2]>1+1e-9 or box[1]+box[3]>1+1e-9:
            errors.append(_error(path+'.box','box 须是画内归一化矩形，宽高不小于 0.000001。'))
        for key,lo,hi,integer in [('count',2,12,True),('angle_deg',-180,180,False),
                ('spacing',.01,.4,False),('shrink',.15,.95,False),('turns',.25,4,False),
                ('rotation_deg',-360,360,False),('levels',1,5,True)]:
            if key in row and (not _num(row[key]) or not lo<=row[key]<=hi or (integer and type(row[key]) is not int)):
                errors.append(_error(path+'.'+key,f'{key} 须在 {lo}–{hi} 内'+('，且为整数。' if integer else '。')))
        if 'diagonal' in row and row['diagonal'] not in ('down','up'):errors.append(_error(path+'.diagonal','diagonal 选 down 或 up。'))
        if 'subject_side' in row and row['subject_side'] not in ('left','right'):errors.append(_error(path+'.subject_side','subject_side 选 left 或 right。'))
        if 'clockwise' in row and type(row['clockwise']) is not bool:errors.append(_error(path+'.clockwise','clockwise 须为布尔值。'))
        if 'at' in row and (not _seq(row['at'],2) or any(not .05<=v<=.95 for v in row['at'])):
            errors.append(_error(path+'.at','交点须在局部区域内侧 0.05–0.95。'))
        if 'weights' in row and (not _seq(row['weights'],4) or any(not 0<v<=100 for v in row['weights']) or len(set(row['weights']))==1):
            errors.append(_error(path+'.weights','四臂视觉权重须为 0–100 的正值，且不能全部相等。'))
    if not errors:
        # Clipped construction lines must still produce each requested member.
        for i,row in enumerate(rows):
            if row['kind']=='parallel_lines' and len(_build(row,_ratio(fields))['paths'])!=row.get('count',3):
                errors.append(_error(f'{BASE}.{i}.spacing','当前线数与间距使部分平行线落到构图区之外。'))
    return errors

def _clip_line(p,d,w,h):
    lo,hi=-float('inf'),float('inf')
    for c,v,lim in zip(p,d,(w,h)):
        if abs(v)<1e-12:
            if c<0 or c>lim:return None
        else:
            a,b=-c/v,(lim-c)/v
            lo=max(lo,min(a,b));hi=min(hi,max(a,b))
    if lo>=hi:return None
    return [[p[0]+lo*d[0],p[1]+lo*d[1]],[p[0]+hi*d[0],p[1]+hi*d[1]]]

def _build(row,aspect):
    x,y,bw,bh=row['box'];w,h=bw*aspect,bh
    kind=row['kind']; paths=[];extra={}
    if kind in ratio_geometry.PARAMS:
        paths=ratio_geometry.build(row,w,h)
    elif kind=='parallel_lines':
        angle=row.get('angle_deg',35)*pi/180;d=(cos(angle),sin(angle));n=(-d[1],d[0]);count=row.get('count',3)
        for i in range(count):
            offset=(i-(count-1)/2)*row.get('spacing',.15)*min(w,h)
            path=_clip_line((w/2+offset*n[0],h/2+offset*n[1]),d,w,h)
            if path:paths.append(path)
    elif kind=='nested_arches':
        # Arch is an ellipse top plus two upright feet; all share the base center.
        for i in range(row.get('count',3)):
            scale=row.get('shrink',.72)**i; aw,ah=w*scale,h*scale
            left=(w-aw)/2;top=h-ah;spring=top+ah*.5
            path=[[left,h],[left,spring]]
            path += [[w/2+(aw/2)*cos(pi+j*pi/24),spring+(ah/2)*sin(pi+j*pi/24)] for j in range(25)]
            path += [[left+aw,h]];paths.append(path)
    elif kind=='finite_diagonal':
        paths.append([[0,0],[w,h]] if row.get('diagonal','down')=='down' else [[0,h],[w,0]])
    elif kind=='golden_triangle':
        a,b=([0,0],[w,h]) if row.get('diagonal','down')=='down' else ([0,h],[w,0])
        paths.append([a,b]);d=(b[0]-a[0],b[1]-a[1]);norm=d[0]**2+d[1]**2
        for p in ([[w,0],[0,h]] if row.get('diagonal','down')=='down' else [[0,0],[w,h]]):
            t=((p[0]-a[0])*d[0]+(p[1]-a[1])*d[1])/norm
            paths.append([p,[a[0]+t*d[0],a[1]+t*d[1]]])
    elif kind=='open_curve_pair':
        # Two nonintersecting open visual guides, not concentric golden
        # spirals or calculated survey geometry. In local normalized units
        # the foreground rail finishes before the subject-side corridor;
        # the far rail lies above the standing figure's planned head zone.
        curves=(((0.0,1.0),(.05,.70),(.22,.41),(.45,.47)),
                ((.05,.16),(.32,.065),(.68,.18),(.99,.36)))
        mirrored=row.get('subject_side','right')=='left'
        for points in curves:
            path=[]
            for i in range(33):
                t=i/32; u=1-t; weights=(u**3,3*u*u*t,3*u*t*t,t**3)
                px=sum(a*p[0] for a,p in zip(weights,points)); py=sum(a*p[1] for a,p in zip(weights,points))
                path.append([(1-px if mirrored else px)*w,py*h])
            paths.append(path)
        extra['roles']=['inner_foreground_curve','outer_background_curve']
    elif kind=='spiral_curve':
        turns=row.get('turns',1.5); count=max(12,round(turns*48))
        sign=1 if row.get('clockwise',True) else -1
        rotation=row.get('rotation_deg',90)*pi/180
        # Elliptical frame for a linear spiral: retains a central opening.
        paths.append([[w/2+(w/2)*(1-.42*j/count)*cos(rotation+sign*j/count*2*pi*turns),
                       h/2+(h/2)*(1-.42*j/count)*sin(rotation+sign*j/count*2*pi*turns)]
                      for j in range(count+1)])
        extra['center']=[x+bw/2,y+bh/2]
    elif kind=='golden_spiral':
        # Exact logarithmic golden spiral: radial ratio phi^-1 each quarter turn.
        turns=row.get('turns',2)
        count=max(12,round(turns*48));sign=1 if row.get('clockwise',True) else -1
        rotation=row.get('rotation_deg',0)*pi/180;r0=min(w,h)/2;decay=(sqrt(5)-1)/2
        paths.append([[w/2+r0*decay**(4*turns*j/count)*cos(rotation+sign*2*pi*turns*j/count),
                       h/2+r0*decay**(4*turns*j/count)*sin(rotation+sign*2*pi*turns*j/count)] for j in range(count+1)])
        extra['center']=[x+bw/2,y+bh/2]
    elif kind=='root_two':
        rw=min(w,h*sqrt(2));rh=rw/sqrt(2);rect=[(w-rw)/2,(h-rh)/2,rw,rh]
        def split(rect,depth):
            rx,ry,rw,rh=rect
            if depth==0:return
            if rw>rh:
                paths.append([[rx+rw/2,ry],[rx+rw/2,ry+rh]])
                split([rx,ry,rw/2,rh],depth-1);split([rx+rw/2,ry,rw/2,rh],depth-1)
            else:
                paths.append([[rx,ry+rh/2],[rx+rw,ry+rh/2]])
                split([rx,ry,rw,rh/2],depth-1);split([rx,ry+rh/2,rw,rh/2],depth-1)
        rx,ry,rw,rh=rect;paths.append([[rx,ry],[rx+rw,ry],[rx+rw,ry+rh],[rx,ry+rh],[rx,ry]])
        split(rect,row.get('levels',2))
    else:
        cx,cy=row.get('at',[.4,.4]);cx*=w;cy*=h
        paths=[[[0,cy],[cx,cy]],[[cx,cy],[w,cy]],[[cx,0],[cx,cy]],[[cx,cy],[cx,h]]]
        extra['weights']=deepcopy(row.get('weights',[1,2,1,3]));extra['weight_order']=['left','right','up','down']
    return {'id':row['id'],'kind':kind,'label':NAMES[kind],
        'paths':[[[max(0,min(1,x+p[0]/aspect)),max(0,min(1,y+p[1]))] for p in path] for path in paths],
        'evidence':'authored_construction_only',**extra}

def guides(controls,fields):
    if 'geometry' not in controls or validate(controls,fields):return []
    return [_build(row,_ratio(fields)) for row in controls['geometry']]

def _region(box):
    """Coarse visible placement; exact geometry remains in the source/receipt."""
    x,y,w,h=box
    if w >= .999999 and h >= .999999:
        return '整个画面'
    if w >= .9 and h >= .9:
        return '近乎全幅的区域'
    horizontal = '偏左' if x+w/2 < .45 else '偏右' if x+w/2 > .55 else '居中'
    vertical = '靠上' if y+h/2 < .32 else '靠下' if y+h/2 > .68 else ''
    size = lambda n: '较小' if n < .3 else '中等' if n < .65 else '较大'
    return f'画面{horizontal}{vertical}的区域（横向{size(w)}，纵向{size(h)}）'


def _cross_intent(row, plan):
    x,y = row.get('at',[.4,.4])
    horizontal = '偏左' if x < .45 else '偏右' if x > .55 else '居中'
    vertical = '偏上' if y < .45 else '偏下' if y > .55 else ''
    tiers = {}
    for name, weight in zip(('左臂','右臂','上臂','下臂'),plan['weights']):
        tiers.setdefault(weight, []).append(name)
    order = '、'.join('与'.join(tiers[key]) + ('（并列）' if len(tiers[key]) > 1 else '')
                    for key in sorted(tiers, reverse=True))
    return f'，交点在该区域{horizontal}{vertical}，视觉强调由强到弱为{order}，不把注意力权重当成线宽'


def format_clauses(controls,fields, *, compact=False):
    records=guides(controls,fields);result=[]
    for row,plan in zip(controls.get('geometry',[]),records):
        x,y,w,h=row['box']
        prefix=(f"在{_region(row['box'])}安排{plan['label']}" if compact else
                f"在画面归一化区域 [{x:g},{y:g},{w:g},{h:g}] 安排{plan['label']}")
        kind=row['kind']
        if kind in ratio_geometry.PARAMS:prefix+=ratio_geometry.clause(row)
        elif kind=='parallel_lines':
            if compact:
                angle = row.get('angle_deg',35) % 180
                direction = ("近似横向" if angle < 10 or angle > 170 else "近似竖向" if 80 <= angle <= 100
                             else "从左上斜向右下" if angle < 90 else "从左下斜向右上")
                prefix+=f"，{row.get('count',3)} 条平行线{direction}等距展开，间距为该区域短边的 {row.get('spacing',.15)*100:g}%"
            else:
                prefix+=f"，{row.get('count',3)} 条线沿画面右向为零度的 {row.get('angle_deg',35):g}° 方向等距展开，间距为该区域短边的 {row.get('spacing',.15)*100:g}%"
        elif kind=='nested_arches':prefix+=f"，{row.get('count',3)} 重拱门共用底部中轴，向内尺度逐重乘 {row.get('shrink',.72):g}，顶部拱弧与两侧立柱连续"
        elif kind=='finite_diagonal':prefix+='，单线连接'+('该区域左上端与右下端' if row.get('diagonal','down')=='down' else '该区域左下端与右上端')
        elif kind=='golden_triangle':prefix+='，主对角线连接'+('左上与右下' if row.get('diagonal','down')=='down' else '左下与右上')+'，其余两角向主线落垂足，以三角分区组织主次'
        elif kind=='open_curve_pair':
            near, far = ('右','左') if row.get('subject_side','right')=='left' else ('左','右')
            prefix+=f"，内侧扶手由{near}下角伸入并向中部弯折，外侧扶手从上部延伸到{far}侧，双弧之间保留连续扇形阶面和{far}下人物落脚区，曲线不交叉、不遮脸"
        elif kind=='spiral_curve':prefix+=f"，以{row.get('turns',1.5):g}圈逐层收束，保留中心开口，起始方向 {row.get('rotation_deg',90):g}°，"+('顺时针' if row.get('clockwise',True) else '逆时针')
        elif kind=='golden_spiral':prefix+=f"，由外向内旋转 {row.get('turns',2):g} 圈，每四分之一圈半径缩至约 0.618 倍，"+('顺时针' if row.get('clockwise',True) else '逆时针')+f"，起始方向 {row.get('rotation_deg',0):g}°"
        elif kind=='root_two':prefix+=f"，区域内先居中放入实像宽高比 √2 的矩形，再沿长边对半分割 {row.get('levels',2)} 层，子矩形旋转后保持同类比例"
        elif compact:prefix+=_cross_intent(row, plan)
        else:prefix+=f"，交点位于该区域 {row.get('at',[.4,.4])}，左、右、上、下四臂视觉权重为 {plan['weights']}，权重表示注意力分配而非线宽或已测像素"
        result.append(prefix)
    if compact and result:
        result.append("用可见景物、光影或留白形成这些构图关系，不额外画构图辅助线")
    return result
