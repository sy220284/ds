"""Independent ratio constructions in physical frame units, not image measurements.

Definitions and reference provenance are documented in docs/ratio-skeleton.md.
"""
from math import sqrt

NAMES = {
    'rabatment': '矩形折入法', 'golden_grid': '黄金分割线', 'fifths': '五分法',
    'dynamic_symmetry': '动态对称骨架', 'harmonious_triangle': '和谐三角',
    'root_three': '根号三矩形', 'root_four': '根号四矩形', 'root_five': '根号五矩形',
}
PARAMS = {
    'rabatment': {'edge'}, 'golden_grid': {'axis'}, 'fifths': {'axis'},
    'dynamic_symmetry': {'reciprocals', 'center_axes'},
    'harmonious_triangle': {'diagonal'},
    **{k: {'orientation', 'subdivide'} for k in ('root_three', 'root_four', 'root_five')},
}
DEFAULTS = {
    'rabatment': {'edge': 'both'}, 'golden_grid': {'axis': 'both'}, 'fifths': {'axis': 'both'},
    'dynamic_symmetry': {'reciprocals': True, 'center_axes': False},
    'harmonious_triangle': {'diagonal': 'down'},
    **{k: {'orientation': 'landscape', 'subdivide': True} for k in ('root_three', 'root_four', 'root_five')},
}
ROOTS = {'root_three': 3, 'root_four': 4, 'root_five': 5}


def validate_parameters(row):
    """Return field/message pairs; common id, kind, box and ratio handled by caller."""
    errors = []
    enums = {'edge': ('start', 'end', 'both'), 'axis': ('x', 'y', 'both'),
             'orientation': ('landscape', 'portrait')}
    for key, choices in enums.items():
        if key in row and row[key] not in choices:
            errors.append((key, f'{key} 选 '+ '、'.join(choices)+'。'))
    for key in ('reciprocals', 'center_axes', 'subdivide'):
        if key in row and type(row[key]) is not bool:
            errors.append((key, f'{key} 须为布尔值。'))
    return errors


def _rect(x, y, w, h):
    return [[x, y], [x+w, y], [x+w, y+h], [x, y+h], [x, y]]


GRID_FOCUS_TOLERANCE=.025


def grid_ratios(kind):
    """The exact normalized construction shared by rendering and admission."""
    return ((3-sqrt(5))/2, (sqrt(5)-1)/2) if kind == "golden_grid" else (.2,.4,.6,.8)


def build(row, w, h):
    """Build paths in local physical coordinates; do not normalize prematurely."""
    kind = row['kind']
    if kind in ('golden_grid', 'fifths'):
        ratios = grid_ratios(kind)
        axis = row.get('axis', 'both')
        return ([[[r*w, 0], [r*w, h]] for r in ratios] if axis in ('x','both') else []) + (
                [[[0, r*h], [w, r*h]] for r in ratios] if axis in ('y','both') else [])
    if kind == 'rabatment':
        side = min(w,h)
        starts = [(0,0)]
        end = (w-side,h-side)
        edge = row.get('edge','both')
        if edge == 'end': starts = [end]
        elif edge == 'both' and w != h: starts.append(end)
        return [_rect(x,y,side,side) for x,y in starts]
    if kind == 'dynamic_symmetry':
        paths = [[[0,0],[w,h]], [[0,h],[w,0]]]
        if row.get('reciprocals',True):
            # Orthogonal projections onto each diagonal, in true aspect metric.
            for (a,b),corners in zip(paths[:], ([[w,0],[0,h]], [[0,0],[w,h]])):
                dx,dy = b[0]-a[0],b[1]-a[1]
                for p in corners:
                    t = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)
                    paths.append([p,[a[0]+t*dx,a[1]+t*dy]])
        if row.get('center_axes',False):
            paths += [[[w/2,0],[w/2,h]], [[0,h/2],[w,h/2]]]
        return paths
    if kind == 'harmonious_triangle':
        # Edge-golden variant: off-diagonal corners join opposite LONG edges
        # at golden splits, unlike golden_triangle's feet on the diagonal.
        short = (3-sqrt(5))/2
        if w >= h:
            paths = [[[0,0],[w,h]], [[w,0],[(1-short)*w,h]], [[0,h],[short*w,0]]]
        else:
            paths = [[[0,0],[w,h]], [[w,0],[0,short*h]], [[0,h],[w,(1-short)*h]]]
        if row.get('diagonal','down') == 'up':
            paths = [[[x,h-y] for x,y in p] for p in paths]
        return paths
    n = ROOTS[kind]
    ratio = sqrt(n) if row.get('orientation','landscape') == 'landscape' else 1/sqrt(n)
    rw = min(w,h*ratio); rh = rw/ratio
    x,y = (w-rw)/2,(h-rh)/2
    paths = [_rect(x,y,rw,rh)]
    if row.get('subdivide',True):
        if rw > rh:
            paths += [[[x+rw*i/n,y],[x+rw*i/n,y+rh]] for i in range(1,n)]
        else:
            paths += [[[x,y+rh*i/n],[x+rw,y+rh*i/n]] for i in range(1,n)]
    return paths



def focus_targets(row,w,h):
    """Normalized focal witnesses from the same actual construction paths.

    A None coordinate means that axis is unconstrained. This represents
    declared alignment only, never an instruction to change the layout.
    """
    kind=row["kind"]
    if kind=="dynamic_symmetry":
        paths=build({"kind":kind,"reciprocals":True},w,h)
        start=2 if row["diagonal"]=="down" else 4
        return [(p[-1][0]/w,p[-1][1]/h) for p in paths[start:start+2]]
    if kind=="rabatment":
        paths=build(row,w,h)
        # Only internal edges are fold boundaries, not the outside frame.
        if w>=h:
            positions={x/w for path in paths for x,_ in path if 1e-9<x<w-1e-9}
            return [(x,None) for x in sorted(positions)]
        positions={y/h for path in paths for _,y in path if 1e-9<y<h-1e-9}
        return [(None,y) for y in sorted(positions)]
    raise ValueError("No unique focal target contract for this construction")


def clause(row):
    kind = row['kind']
    if kind == 'rabatment':
        edge = {'start':'左侧或上侧','end':'右侧或下侧','both':'长边两端'}[row.get('edge','both')]
        return f'，将短边长度折到长边，由{edge}放入真实等边正方形；用内侧方界区分主体区与留白，正方形画幅时两方界重合'
    if kind in ('golden_grid','fifths'):
        axis = {'x':'宽度方向','y':'高度方向','both':'宽高两个方向'}[row.get('axis','both')]
        fractions = '约 38.2% 与 61.8%' if kind == 'golden_grid' else '20%、40%、60%、80%'
        return f'，在{axis}的{fractions}设分割线，选择一处作为主焦落点，其他交点只作次级参照'
    if kind == 'dynamic_symmetry':
        text = '，以两条对角线确定大动势'
        if row.get('reciprocals',True): text += '，从其余角分别向每条对角线落垂足，生成互补斜线'
        if row.get('center_axes',False): text += '，加水平与竖直中轴校对重心'
        return text+'；组织斜向关系而非强制左右镜像，不把引导线画进成品'
    if kind == 'harmonious_triangle':
        direction = '左上至右下' if row.get('diagonal','down')=='down' else '左下至右上'
        return f'，主线由{direction}，另两角连接对侧长边的黄金分点，形成分区；辅助线端点位于边界，不是主对角线上的垂足'
    n = ROOTS[kind]
    orientation = '横向' if row.get('orientation','landscape')=='landscape' else '纵向'
    suffix = f'，沿长边分成 {n} 个互为旋转同类比例的子矩形' if row.get('subdivide',True) else '，只使用外框，不增加内部切分'
    return f'，在指定区域内居中放入{orientation}长短边比 √{n} 的矩形'+suffix+'；分区用于同一完整画面的组织，不作分屏或拼图'
