"""Deterministic single-frame design scaffolds. No pixel/beauty claims.

Coordinates are normalized independently along width and height. Angles below
are in that coordinate plane, not physical camera rays or aspect-correct angles.
"""
from math import cos, sin, pi, hypot
from random import Random

KINDS = frozenset('t v wave zigzag triangle diamond concentric quadrants radial off-axis dual-axis odd grid scatter checkerboard stair cascade branch alternating progressive random'.split())

_PROMPT_ENUM_LABELS = {
    'pattern-radial': ('direction', {'inward':'向心', 'outward':'离心'}),
    'pattern-triangle': ('apex', {'down':'向下', 'up':'向上', 'left':'向左', 'right':'向右'}),
    'pattern-quadrants': ('primary', {
        'top-left':'左上象限', 'top-right':'右上象限',
        'bottom-left':'左下象限', 'bottom-right':'右下象限',
    }),
}


def prompt_values(method_id, values):
    """Translate only registered enum parameters for prose, not scaffold inputs."""
    if method_id == "ratio-root-rectangle":
        # Outer-only is an explicit choice, not a conditional tutorial for
        # the opposite selection. Preserve exact number only for actual split.
        division=values["division"]
        if division=="沿长边分成同类子矩形":
            division=f"沿长边等分 {values['root_order']} 份，子矩形旋转后保持同类比例"
        return {**values,"division":division}
    row = _PROMPT_ENUM_LABELS.get(method_id)
    if row is None:
        return values
    key, labels = row
    return {**values, key: labels[values[key]]}


def scaffold(method_id, values):
    """Called after the public method schema has checked all scalar inputs."""
    from .methods import MethodError
    kind = method_id.removeprefix('pattern-')
    if not method_id.startswith('pattern-') or kind not in KINDS:
        return None
    v = values
    def fail(message, parameter):
        raise MethodError('PATTERN_CONSTRAINT_FAILED', message, parameter, method_id)
    estimated = {
        'grid': v.get('rows',0)*v.get('columns',0),
        'checkerboard': v.get('rows',0)*v.get('columns',0),
        'wave': v.get('cycles',0)*16+1,
        'zigzag': v.get('teeth',0)*2+1,
        'concentric': v.get('rings',0)*24,
        'stair': v.get('steps',0)*2+1,
        'branch': v.get('branches',0)+2,
        'radial': v.get('count',0)+1,
    }.get(kind,v.get('count',0))
    if estimated>4096:
        fail('构图采样超过4096节点计算预算；可用更稀疏的参考骨架，不代表画面不能有更多元素。','count')
    cx,cy,w,h = (v[k] for k in ('center_x','center_y','width','height'))
    left,top=cx-w/2,cy-h/2
    if min(left,top)<-1e-9 or left+w>1+1e-9 or top+h>1+1e-9:
        fail('分布区域超出画面；调整中心或宽高，不会静默裁切。','center_x')
    points=[];paths=[];regions=[]; point_cache={}
    def point(x,y,**extra):
        if not -1e-9 <= x <= 1+1e-9 or not -1e-9 <= y <= 1+1e-9:
            fail('节点超出声明的分布区域；减少偏移或倾斜。','tilt')
        px,py=round(left+x*w,8),round(top+y*h,8)
        key=(px,py,tuple(sorted(extra.items())))
        if key in point_cache:
            return point_cache[key]
        name=f'n{len(points)+1}'
        points.append(dict(id=name,x=px,y=py,**extra))
        point_cache[key]=name
        return name
    def path(coords,**extra):
        ids=[point(x,y,**extra) for x,y in coords]
        paths.append(ids)
        return ids
    if kind=='t':
        q=v['junction'];path([(0,0),(q,0),(1,0)]);path([(q,0),(q,1)])
    elif kind=='v':path([(0,0),(v['vertex'],1),(1,0)])
    elif kind=='wave':
        n=v['cycles']*16
        path([(i/n,.5+v['amplitude']*sin(i/n*v['cycles']*2*pi)) for i in range(n+1)])
    elif kind=='zigzag':
        n=v['teeth']*2
        path([(i/n,0 if i%2==0 else 1) for i in range(n+1)])
    elif kind=='triangle':
        coordinates={'down':[(.5,1),(0,0),(1,0)],'up':[(.5,0),(0,1),(1,1)],
                     'left':[(0,.5),(1,0),(1,1)],'right':[(1,.5),(0,0),(0,1)]}[v['apex']]
        ids=path(coordinates);paths[-1]=ids+[ids[0]]
    elif kind=='diamond':
        ids=path([(.5,0),(1,.5),(.5,1),(0,.5)]);paths[-1]=ids+[ids[0]]
    elif kind=='concentric':
        for j in range(v['rings']):
            r=(v['inner_ratio']+(1-v['inner_ratio'])*j/(v['rings']-1))/2
            ids=path([(.5+r*cos(i*pi/12),.5+r*sin(i*pi/12)) for i in range(24)])
            paths[-1]=ids+[ids[0]]
    elif kind=='quadrants':
        sx,sy=v['split_x'],v['split_y']
        for name,(x,y,rw,rh) in zip(('top-left','top-right','bottom-left','bottom-right'),
                                  ((0,0,sx,sy),(sx,0,1-sx,sy),(0,sy,sx,1-sy),(sx,sy,1-sx,1-sy))):
            point(x+rw/2,y+rh/2,role='primary' if name==v['primary'] else 'secondary')
            regions.append(dict(name=name,box=[round(left+x*w,8),round(top+y*h,8),round(rw*w,8),round(rh*h,8)]))
    elif kind=='radial':
        hub=point(.5,.5)
        for i in range(v['count']):
            a=v['phase_deg']*pi/180+i*2*pi/v['count']
            end=point(.5+.5*cos(a),.5+.5*sin(a))
            paths.append([hub,end] if v['direction']=='outward' else [end,hub])
    elif kind=='off-axis':
        if abs(v['offset'])<1e-9 and abs(v['tilt'])<1e-9:fail('偏轴需非零偏离或倾斜；完全重合的中心轴请用对称构图。','offset')
        path([(.5+v['offset']-v['tilt']/2,0),(.5+v['offset']+v['tilt']/2,1)])
    elif kind=='dual-axis':
        difference=abs((v['axis_a_deg']-v['axis_b_deg'])%180)
        if min(difference,180-difference)<1e-9:fail('双轴须有实际夹角，反向共线仍是单轴。','axis_b_deg')
        for key in ('axis_a_deg','axis_b_deg'):
            a=v[key]*pi/180
            path([(.5-.5*cos(a),.5-.5*sin(a)),(.5+.5*cos(a),.5+.5*sin(a))])
    elif kind in ('grid','checkerboard'):
        for r in range(v['rows']):
            for c in range(v['columns']):
                extra={'trait':'A' if (r+c)%2==0 else 'B'} if kind=='checkerboard' else {}
                point((c+.5)/v['columns'],(r+.5)/v['rows'],**extra)
    elif kind=='scatter':
        rng=Random(v['seed']);accepted=[]
        for _ in range(20000):
            x,y=rng.random(),rng.random()
            if all(hypot((x-a)*w,(y-b)*h)>=v['min_gap'] for a,b in accepted):
                accepted.append((x,y))
                if len(accepted)==v['count']:break
        if len(accepted)!=v['count']:
            fail('在此区域和种子下未找到满足数量与最小间隔的散点方案；减少数量/间距或扩大区域后重试。','min_gap')
        for x,y in accepted:point(x,y)
    elif kind=='stair':
        n=v['steps'];coords=[(0,1)]
        for i in range(n):coords.extend([((i+1)/n,1-i/n),((i+1)/n,1-(i+1)/n)])
        path(coords)
    elif kind=='branch':
        hub=point(.5,v['junction_level']);root=point(.5,1);paths.append([root,hub])
        for i in range(v['branches']):paths.append([hub,point(i/(v['branches']-1),0)])
    else:
        n=v['count'];rng=Random(v.get('seed',0));ids=[]
        if kind=='odd' and n%2==0:fail('奇数节点分组的 count 须为奇数（例如3、5、7）。','count')
        for i in range(n):
            t=i/(n-1);extra={};x=t;y=.5
            if kind=='odd':
                y=.5+.15*abs(2*t-1);extra={'role':'primary' if i==n//2 else 'secondary'}
            elif kind=='alternating':extra={'trait':'A' if i%2==0 else 'B'}
            elif kind in ('progressive','cascade'):
                extra={'scale':round(v['start_scale']+(v['end_scale']-v['start_scale'])*t,8)}
                if kind=='cascade':x=.2+.6*t;y=t**v['spacing_power']
            elif kind=='random':
                x=(i+.5+rng.uniform(-v['jitter'],v['jitter']))/n
                y=.5+rng.uniform(-.2,.2);extra={'scale':round(1+rng.uniform(-v['scale_jitter'],v['scale_jitter']),8)}
            ids.append(point(x,y,**extra))
        paths.append(ids)
    if any(not 0<=p['x']<=1 or not 0<=p['y']<=1 for p in points):
        fail('所选偏移/倾斜使节点越界；减少偏移或倾斜幅度。','tilt')
    return {'kind':kind,'coordinate_space':'x/frame_width,y/frame_height; y_down',
            'evidence':'designed_coordinates_only','actual_image':'not_inspected',
            'points':points,'paths':paths,'regions':regions,
            'element_count_is_not_person_count':True}


def prompt_scaffold(plan):
    """Keep coordinates and ordered paths usable without dumping JSON to the model."""
    points=plan['points']
    if len(points)<=32:
        text='归一化骨架节点：'+'、'.join(
            f"{i+1}=({p['x']:g},{p['y']:g})"+
            (f"[相对尺度{p['scale']:g}]" if 'scale' in p else '')+
            (f"[类别{p['trait']}]" if 'trait' in p else '') for i,p in enumerate(points))+'。'
    else:
        # Dense samples serve machine handoff; key samples avoid bloating prompts.
        indices=sorted({round(i*(len(points)-1)/7) for i in range(8)})
        text=f"归一化骨架共{len(points)}个采样节点，关键采样："+'、'.join(
            f"{i+1}=({points[i]['x']:g},{points[i]['y']:g})" for i in indices)+'；这些是稀疏参考点，按上述规则连接连续轮廓。'
    if plan['paths'] and len(points)<=32:
        text+='轮廓阅读顺序：'+'；'.join('→'.join(n[1:] for n in p) for p in plan['paths'])+'。'
    return text+'这些数字仅用于构图控制，不在画面绘出数字、连线、分区边框或文字。'
