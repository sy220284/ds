"""Lossless method layers for one authored frame, not an image geometry solver.

Known method semantics and authored anchor coordinates are checked exactly.
Unstructured prose remains human review, never a claim about generated pixels.
"""
from __future__ import annotations

from copy import deepcopy
from collections import Counter
import math
import json
import re
from typing import Any

from .methods import MethodError, method_schema, render_method
from .actor_applicability import check_method_actors
from .spatial_perception import PROJECTIONS, projection_views_conflict, resolved_projection_views
from .eastern_composition import SINGLE_PROJECTIONS, is_multiview_method, legacy_multiview_methods

_ROLES = {'skeleton':'主骨架', 'path':'观看动线', 'space':'空间层次',
          'weight':'视觉重量', 'frame':'局部框景', 'look':'光色表现'}
_TARGETS = {
    'skeleton': {'composition'},
    'path': {'composition','visual_priority','secondary_read'},
    'space': {'depth','depth_organization','occlusion','focus','composition'},
    'weight': {'composition','density_balance','visual_priority','secondary_read'},
    'frame': {'framing','occlusion','composition','edge_treatment'},
    'look': {'light','palette','material','texture','style','aesthetics','mood','grading','post','material_tone_reference','ambient_color_reference'},
}
_ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\Z')
_ACTIVE = ('specified', 'inherited', 'variable')
_BASE = 'fields.composition.value.plan'
_SYMMETRY = 'atl-04-82cdb3b49e65'
_THIRDS = 'atl-04-cf9e3946d821'
_OFFAXIS = 'pattern-off-axis'
_DEEP = 'ds-spatial-deep-space'
_FLAT = 'ds-spatial-flat-space'


class CompositionPlanError(ValueError):
    def __init__(self, code: str, message: str, path: str = _BASE, **details: Any):
        self.code, self.path, self.details = code, path, details
        super().__init__(message)


def _bad(code, message, path=_BASE, **details):
    raise CompositionPlanError(code, message, path, **details)


def _value(scene, path):
    item = scene.get('fields', {}).get(path, {})
    return item.get('value') if isinstance(item, dict) and item.get('status') in _ACTIVE else None


def _anchors(scene):
    layout = _value(scene, 'layout')
    rows = layout.get('anchors', []) if isinstance(layout, dict) else []
    if not isinstance(rows, list): return {}
    valid = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'),str) or not _ID.fullmatch(row['id']): continue
        box = row.get('box')
        if (not isinstance(box,list) or len(box)!=4 or not all(_finite(v) for v in box)
                or min(box)<0 or box[2]<=0 or box[3]<=0 or box[0]+box[2]>1+1e-9 or box[1]+box[3]>1+1e-9
                or not isinstance(row.get('label'),str)): continue
        valid[row['id']] = row
    return valid


def _require_visible(identity, excluded, path):
    if identity in excluded:
        _bad('PLAN_ANCHOR_EXCLUDED', f'锚点「{identity}」已声明出画，请调整构图引用或取景范围。', path,
             anchor=identity)


def _anchor(token, anchors, path, excluded):
    if not isinstance(token,str) or not token.startswith('anchor:') or token[7:] not in anchors:
        _bad('PLAN_BINDING', '引用须为已声明的 anchor:<id>；先查看 fields.layout.value.anchors。', path)
    _require_visible(token[7:], excluded, path)
    return token[7:]


def _finite(x):
    return (type(x) is int and x.bit_length()<=4096) or (type(x) is float and math.isfinite(x))


def _plan_schema():
    return {'version': 1,
        'intent': {
            'statement': '一句具体的整体画面目标，1–240字；描述希望观者感到和读到什么，不堆风格词',
            'primary': '第一阅读点 anchor:<id>；必须引用已有锚点',
            'supporting': '可选后续阅读点 anchor:<id> 数组；按观看顺序排列，不重复 primary',
        },
        'layers': [{
        'id': '唯一图层ID', 'role': list(_ROLES), 'method': 'ds method list 中的ID',
        'params': '该手法 schema 的参数；默认值会在 preview 中完整显示',
        'scope': 'frame 或 anchor:<id>；局部坐标仅是该区域的意图，不声称解算投影',
        'bindings': '参数名 -> anchor:<id> 或非空锚点数组；subject 为三分线的几何主体绑定',
        'placements': [{'anchor': '已有锚点ID', 'center': '[归一化x, 归一化y]，可选显式坐标约束'}],
    }]}


def composition_plan_schema():
    return {'roles': deepcopy(_ROLES), 'targets': {k:sorted(v) for k,v in _TARGETS.items()},
            'scope':'single_frame', 'actual_image':'not_inspected', 'request': _plan_schema(),
            'storage': _BASE, 'operations':['schema','preview','apply'],
            'selection':'六类职责不是必填项；一个主骨架配少量真正有帮助的辅助手法，避免重复表达。',
            'intent':'可选 intent 用一句整体目标和现有锚点阅读顺序统摄六类层；apply 同步 layout.attention，冲突时拒绝。',
            'summary':'preview --summary 只省略重复场景，保留全部图层、检查项、警告和移动授权。',
            'preservation':'保留原 composition.description、其他字段、已有图层；同ID不同内容报错，不静默替换。',
            'visibility':'阅读顺序、作用域、绑定和坐标约束不能引用已声明出画的锚点。',
            'geometry':'只检查明确参数、投影模型、作用域与已有归一化框；三分/中轴可约束已绑定锚点中心，其余图层为文字意图。具有结构化焦面/成像控制的手法必须使用 method apply，不得将其降为图层文字。',
            'move':'preview 列出 required_moves；apply 须为每个移动锚点显式 --move ID，仍遵守锁定和既有布局关系。',
            'review':'已绑定承载物检查声明的层次与顺序；自由文字、配色和光线不自动求解，实际成图另验收。'}


def _parse_intent(raw, anchors, excluded):
    if raw is None:
        return None
    path = _BASE + '.intent'
    if type(raw) is not dict or raw.keys() - {'statement', 'primary', 'supporting'}:
        _bad('PLAN_INTENT', 'intent 只接受 statement/primary/supporting。', path)
    statement, primary, supporting = raw.get('statement'), raw.get('primary'), raw.get('supporting', [])
    if not isinstance(statement, str) or not 1 <= len(statement.strip()) <= 240 or any(ord(c) < 32 for c in statement):
        _bad('PLAN_INTENT', 'statement 须为 1–240 字的具体整体目标，不能含控制字符。', path + '.statement')
    _anchor(primary, anchors, path + '.primary', excluded)
    if type(supporting) is not list or len(supporting) > 11:
        _bad('PLAN_INTENT', 'supporting 须为至多 11 个有序后续阅读点。', path + '.supporting')
    for index, token in enumerate(supporting):
        _anchor(token, anchors, f'{path}.supporting.{index}', excluded)
    order = [primary, *supporting]
    if len(set(order)) != len(order):
        _bad('PLAN_INTENT', '阅读顺序不能重复同一锚点。', path + '.supporting')
    return {'statement': statement.strip(), 'primary': primary, 'supporting': deepcopy(supporting)}


def _key_direction(scene):
    light = _value(scene, 'light')
    lights = light.get('lights') if isinstance(light, dict) else None
    if not isinstance(lights, list):
        return None
    keys = [row for row in lights if isinstance(row, dict) and row.get('role') == 'key']
    if len(keys) != 1:
        return None
    az, el = keys[0].get('azimuth_deg'), keys[0].get('elevation_deg')
    if not _finite(az) or not _finite(el) or el <= 0:
        return None
    if el == 90:
        return '从主体近上方照来'
    if 0 < abs(az) < 180:
        return '从画面右上照来' if az > 0 else '从画面左上照来'
    return None


def _parse(scene, request, *, with_intent=False):
    if (type(request) is not dict or request.keys()-{'version','intent','layers'}
            or ('version' in request and (type(request['version']) is not int or request['version'] != 1))
            or type(request.get('layers')) is not list or not 1 <= len(request['layers']) <= 32):
        _bad('PLAN_STRUCTURE', '使用 {"version":1,"layers":[...]}；单帧计划须有1–32层。请运行 composition-plan schema。')
    from .frame_visibility import excluded_anchor_ids

    anchors = _anchors(scene)
    excluded = excluded_anchor_ids(scene)
    ids, parsed = set(), []
    for n, raw in enumerate(request['layers']):
        path = f'{_BASE}.layers.{n}'
        if type(raw) is not dict or raw.keys()-{'id','role','method','params','scope','bindings','placements'}:
            _bad('PLAN_STRUCTURE', '图层只接受 id/role/method/params/scope/bindings/placements。', path)
        identity, role, scope = raw.get('id'), raw.get('role'), raw.get('scope','frame')
        if not isinstance(identity,str) or not _ID.fullmatch(identity) or identity in ids:
            _bad('PLAN_LAYER_ID', '每层须有不重复的小写ID。', path+'.id')
        ids.add(identity)
        if not isinstance(role,str) or role not in _ROLES:
            _bad('PLAN_ROLE', 'role 须从 schema 的六种职责中选择。', path+'.role')
        if scope != 'frame':
            _anchor(scope, anchors, path+'.scope', excluded)
        method = method_schema(raw.get('method'))
        if method['target'] not in _TARGETS[role]:
            _bad('PLAN_ROLE_TARGET', '该手法不属于所选构图职责；人物身份和动作应在独立字段中编辑。', path+'.role')
        if method.get('writes'):
            _bad('PLAN_SIDE_WRITES', '此手法还写入其他字段；请用 method apply 显式处理，分层构图不丢弃附带写入。', path+'.method')
        supplied = deepcopy(raw.get('params', {}))
        bindings = deepcopy(raw.get('bindings', {}))
        if type(supplied) is not dict or type(bindings) is not dict:
            _bad('PLAN_STRUCTURE', 'params 和 bindings 须为对象。', path)
        for name, binding in bindings.items():
            binding_path = path+'.bindings.'+str(name)
            tokens = binding if type(binding) is list else [binding]
            if not tokens or len(tokens)>32:
                _bad('PLAN_BINDING', '绑定列表须有1–32个锚点。', binding_path)
            # Visibility is an invariant of every anchor reference, including
            # an otherwise invalid parameter binding. Check it before semantics.
            selected = [_anchor(token, anchors, binding_path, excluded) for token in tokens]
            geometric = (method['id'] == _THIRDS and name == 'subject') or (
                method['id'] == _SYMMETRY and name in {'subject', 'anchor'})
            if name not in method['params'] and not geometric:
                _bad('PLAN_BINDING', '绑定名须为此手法的文字参数名或 subject。', binding_path)
            if len(set(selected)) != len(selected):
                _bad('PLAN_BINDING', '同一绑定列表不能重复同一锚点。', path+'.bindings.'+name)
            if geometric:
                if len(selected) != 1:
                    _bad('PLAN_BINDING', '几何主体须唯一；多个目标使用不同图层。', path+'.bindings.subject')
                bindings[name] = tokens[0]
            else:
                if method['params'][name]['type'] != 'string':
                    _bad('PLAN_BINDING', '只有文字参数可用锚点标签绑定。', path+'.bindings.'+name)
                label = '、'.join(anchors[a]['label'] for a in selected)
                if name in supplied and supplied[name] != label:
                    _bad('PLAN_BINDING_CONFLICT', '参数文字与绑定标签不同；保留一个明确来源。', path+'.params.'+name)
                supplied[name] = label
        if method['id'] == _SYMMETRY and ({'anchor', 'subject'} & bindings.keys()):
            # One carrier owns both the centre coordinate and the instruction.
            # The two public aliases must never resolve to different objects.
            token = bindings.get('subject') or bindings['anchor']
            if 'anchor' in bindings and bindings['anchor'] != token:
                _bad('PLAN_BINDING_CONFLICT', '中轴 subject 与 anchor 必须指向同一锚点。', path+'.bindings')
            label = anchors[token[7:]]['label']
            # Older serialized subject-only layers included the generic method
            # default, even though it never identified a second authored object.
            legacy_default = ('subject' in bindings and 'anchor' not in bindings
                              and supplied.get('anchor') == method['params']['anchor']['default'])
            if 'anchor' in supplied and supplied['anchor'] != label and not legacy_default:
                _bad('PLAN_BINDING_CONFLICT', '中轴文字与几何绑定须为同一锚点。', path+'.params.anchor')
            supplied['anchor'] = label
            bindings.pop('subject', None)
            bindings['anchor'] = token
        if method['id'] == 'atl-08-c4b660dbe054':
            direction = _key_direction(scene)
            if direction and supplied.setdefault('key_side', direction) != direction:
                _bad('PLAN_KEY_DIRECTION', '接触阴影方向与已声明的主光不符。', path+'.params.key_side')
        if method['id'] == 'ds-spatial-layered-foreground':
            supplied.setdefault('carriers', '可用的前景边缘')
        rendered = render_method(method['id'], supplied)
        if rendered.get('camera_look'):
            _bad('PLAN_TYPED_CONTROLS', '此手法声明独立相机观感；请用 method apply 在 grading 中保留参数与地域绑定，不能降为构图图层文字。', path+'.method')
        if rendered.get('scene_controls'):
            _bad('PLAN_TYPED_CONTROLS', '此手法声明结构化焦面或成像控制；请用 method apply，在其所属字段中显式保留控制，不能降为构图图层文字。', path+'.method')
        # The geometric third-line layer with an explicit non-actor anchor
        # is a narrow, already supported specialization. Its rendered effect
        # contains no gaze/eye claim; direct unbound portrait recipes still
        # require a declared actor.
        bound_thirds = method['id'] == _THIRDS and 'subject' in bindings
        bound_anchor = None
        if bound_thirds:
            token = bindings['subject']
            name = token[0] if isinstance(token, list) else token
            bound_anchor = anchors[name[7:]]
        geometry_only = bound_anchor is not None and not bound_anchor.get('subject')
        if not geometry_only:
            try:
                check_method_actors(scene, rendered)
            except MethodError as exc:
                _bad(exc.code, str(exc), path+'.method', method_id=method['id'])
        if bound_anchor is not None:
            label = bound_anchor['label']
            params = rendered['parameters']
            rendered['instruction'] = f'把「{label}」中心放在{params["subject_line"]}，以{params["minor_clue"]}辅助阅读。'
            rendered['checks'] = [f'「{label}」中心与{params["subject_line"]}对齐，辅助线索不抢主体。']
            if not geometry_only:
                rendered['instruction'] += f'仅在人物明确侧向注视时，沿已定视线预留约{params["gaze_room_pct"]}%画宽。'
                rendered['checks'].append('保留原定视线。')
        placements = raw.get('placements', [])
        if type(placements) is not list or len(placements)>32:
            _bad('PLAN_POSITION', 'placements 须为至多32条坐标约束。', path+'.placements')
        for i, row in enumerate(placements):
            at = path+f'.placements.{i}'
            if type(row) is not dict or row.keys() != {'anchor','center'} or not isinstance(row.get('anchor'),str) or row.get('anchor') not in anchors:
                _bad('PLAN_POSITION', '使用 {"anchor":"已有ID","center":[x,y]}。', at)
            _require_visible(row['anchor'], excluded, at + '.anchor')
            center = row['center']
            if type(center) is not list or len(center)!=2 or not all(_finite(x) and 0<=x<=1 for x in center):
                _bad('PLAN_POSITION', 'center 是两项0–1有限数值，不能填布尔值。', at+'.center')
        normalized = {'id':identity, 'method':method['id'], 'role':role, 'params':rendered['parameters'],
                      'scope':scope, 'bindings':deepcopy(bindings)}
        if placements:
            normalized['placements'] = deepcopy(placements)
        parsed.append((normalized, rendered))
    intent = _parse_intent(request.get('intent'), anchors, excluded)
    return (parsed, intent) if with_intent else parsed


def _overlap(left, right, anchors):
    if left == 'frame' or right == 'frame' or left == right:
        return True
    a,b = anchors[left[7:]]['box'], anchors[right[7:]]['box']
    return all(min(a[i]+a[i+2], b[i]+b[i+2])-max(a[i],b[i]) > 1e-9 for i in (0,1))


def _alignment(item):
    # Return axis, alignment and explicit carrier set. No whole-frame
    # contradiction follows solely from centring one object and offsetting another.
    if item['method'] == _SYMMETRY:
        axis = item['params'].get('axis')
        return (0 if axis == '垂直中轴' else 1 if axis == '水平中轴' else None,
                'center', _bound_refs(item, 'anchor', 'subject'))
    if item['method'] == _THIRDS:
        return 0, 'off_axis', _bound_refs(item, 'subject')
    if item['method'] == _OFFAXIS and abs(item['params']['offset']) > 1e-9:
        return 0, 'off_axis', _bound_refs(item, 'elements')
    return None


def _bound_refs(item, *names):
    return {token for name in names for raw in [item['bindings'].get(name)]
            for token in (raw if isinstance(raw, list) else [raw]) if token is not None}


def _alignment_conflict(a, b):
    if not a or not b or a[1] == b[1]:
        return False
    if a[0] is not None and b[0] is not None and a[0] != b[0]:
        return False
    return not (a[2] and b[2] and a[2].isdisjoint(b[2]))


def _projection_view_conflict(a, b, entity_bindings):
    if not projection_views_conflict(a['method'], a['params'], b['method'], b['params']):
        return False
    ar, br = _bound_refs(a, 'carrier'), _bound_refs(b, 'carrier')
    if ar and br:
        # Different anchors can identify parts of the very same object. Keep
        # explicit reflections distinct; never merge entities by label guessing.
        def entities(refs):
            return refs | {entity_bindings[token[7:]] for token in refs if token[7:] in entity_bindings}
        return not entities(ar).isdisjoint(entities(br))
    ac, bc = a['params'].get('carrier'), b['params'].get('carrier')
    return isinstance(ac,str) and isinstance(bc,str) and ac.strip() == bc.strip()


def composition_evidence(scene):
    """Resolve one canonical plan and its skeleton from the same parsed layers."""
    value = _value(scene, 'composition')
    if not isinstance(value, dict) or 'plan' not in value:
        return {}, {}
    try:
        parsed, intent = _parse(scene, value['plan'], with_intent=True)
    except (CompositionPlanError, MethodError):
        # audit-series accepts partial scenes. Unresolved plans cannot prove equality.
        return None, None
    layers = []
    skeleton = {}
    seen = set()
    for row, _ in parsed:
        identity = _layer_signature(row)
        if identity in seen:
            continue
        seen.add(identity)
        normalized = _effective_layer(row)
        layers.append({'role': row['role'], **normalized})
        if row['role'] != 'skeleton' or skeleton is None:
            continue
        scope = row['scope']
        if scope in skeleton:
            skeleton = None
            continue
        axis_key = {_SYMMETRY: 'axis', _THIRDS: 'subject_line'}.get(row['method'])
        skeleton[scope] = {**{k:v for k,v in normalized.items() if k!='scope'}, 'axis': row['params'].get(axis_key)}
    return {'layers': layers, 'intent': intent}, skeleton


def skeleton_evidence(scene):
    """Resolve defaults and ignore tracking IDs in skeleton comparisons."""
    return composition_evidence(scene)[1]


def _position_claims(item, anchors):
    claims = [(row['anchor'],i,x) for row in item.get('placements',[]) for i,x in enumerate(row['center'])]
    token = item['bindings'].get('subject') or (item['bindings'].get('anchor') if item['method']==_SYMMETRY else None)
    if type(token) is list:
        token = token[0] if len(token)==1 else None
    if token and item['method'] in {_THIRDS,_SYMMETRY}:
        anchor = token[7:]
        axis = 0 if item['method']==_THIRDS or item['params']['axis']=='垂直中轴' else 1
        fraction = ((1/3 if item['params']['subject_line']=='左侧纵向三分线' else 2/3)
                    if item['method']==_THIRDS else .5)
        frame = [0,0,1,1] if item['scope']=='frame' else anchors[item['scope'][7:]]['box']
        claims.append((anchor,axis,frame[axis]+fraction*frame[axis+2]))
    return claims


def _effective_layer(row):
    """Same visual identity for rendering, review and series evidence.

    Ordered carrier arrays for counted depth methods are declarations, not
    syntactic aliases of a single grouped region.
    """
    bindings = {key: raw[0] if isinstance(raw,list) and len(raw)==1 and not (
        key=="carriers" and row["method"] in {"ds-spatial-layered-foreground",_DEEP}) else raw
        for key,raw in row["bindings"].items()}
    return {"method":row["method"], "scope":row["scope"], "params":row["params"],
            "bindings":bindings, "placements":sorted(row.get("placements",[]),key=lambda item:item["anchor"])}


def _layer_signature(row):
    # Role names organize output; repeating the same effective method does not add facts.
    return json.dumps(_effective_layer(row),sort_keys=True,ensure_ascii=False)


def _binding_review(scene, parsed):
    """Check only declared layer roles/order, never infer depth from image coordinates."""
    anchors=_anchors(scene)
    rank={'foreground':0,'midground':1,'background':2}
    issues=[]
    seen={}
    for row,_ in parsed:
        signature=_layer_signature(row)
        if signature in seen:
            issues.append({'severity':'warning','code':'PLAN_REDUNDANT_LAYER','path':_BASE,
                           'message':'相同作用域、参数与绑定的手法已存在；保留计划记录，编译只输出一次。',
                           'layers':[seen[signature],row['id']]})
        else:seen[signature]=row['id']
        if row['method'] not in {'ds-spatial-layered-foreground',_DEEP}:continue
        tokens=row['bindings'].get('carriers')
        if tokens is None:
            issues.append({'severity':'warning', 'code':'PLAN_CARRIERS_UNCONFIRMED',
                           'path':_BASE+'.layers.'+row['id']+'.bindings.carriers', 'layer':row['id'],
                           'message':'未绑定承载物，不能验证层数或近远顺序，请在成图中复核。'})
            continue
        grouped=not isinstance(tokens,list)
        tokens=tokens if isinstance(tokens,list) else [tokens]
        selected=[token[7:] for token in tokens]
        path=_BASE+'.layers.'+row['id']+'.bindings.carriers'
        def issue(code,message,**details):
            issues.append({'severity':'error','code':code,'path':path,'message':message,'layer':row['id'],**details})
        expected=(['foreground']*row['params']['layers'] if row['method']=='ds-spatial-layered-foreground'
                  else ['foreground','midground','background'])
        if grouped:
            actual=anchors[selected[0]].get('layer')
            if row['method']=='ds-spatial-layered-foreground' and actual in rank and actual!='foreground':
                issue('PLAN_DEPTH_BINDING','前景组合的锚点已被声明为中后景；请选择合适的承载区域。',
                      anchor=selected[0],expected='foreground',actual=actual)
            issues.append({'severity':'warning','code':'PLAN_CARRIER_GROUP_REVIEW','path':path,
                           'message':'单个锚点可能表示一组承载物；内部层数与近远顺序须另行复核，不自动拆出新锚点。',
                           'layer':row['id']})
            continue
        if len(selected)!=len(expected):
            issue('PLAN_CARRIER_COUNT','绑定承载物数量与手法层数不同；修改层数或绑定，不自动补造物件。',
                  expected=len(expected),actual=len(selected))
        for index,anchor in enumerate(selected):
            actual=anchors[anchor].get('layer')
            if actual not in rank:
                issues.append({'severity':'warning','code':'PLAN_DEPTH_UNSPECIFIED','path':path,
                               'message':'承载物尚未声明空间层，不能确认前景/前中远安排；请补层次或人工复核。',
                               'anchor':anchor,'layer':row['id']})
            elif index<len(expected) and actual!=expected[index]:
                issue('PLAN_DEPTH_BINDING','手法要求的空间层与已有锚点声明不同；选择合适承载物，不把中后景改称前景。',
                      anchor=anchor,expected=expected[index],actual=actual)
        for a,b in zip(selected,selected[1:]):
            ra,rb=rank.get(anchors[a].get('layer')),rank.get(anchors[b].get('layer'))
            if ra is not None and rb is not None and ra>rb:
                issue('PLAN_DEPTH_ORDER','承载物须由近到远排列；当前绑定与已声明空间层次相反。',anchors=[a,b])
    return issues


def _check(scene, parsed):
    anchors, positions = _anchors(scene), {}
    from .global_layout_controls import _bindings
    layout = _value(scene, 'layout')
    controls = layout.get('controls', {}) if isinstance(layout, dict) else {}
    entity_bindings = _bindings(anchors, controls if isinstance(controls, dict) else {})
    conflicts=[]
    def report(code, message, path=_BASE, **details):
        conflicts.append({'severity':'error','code':code,'path':path,'message':message,**details})
    grading = _value(scene, 'grading')
    match = re.match(r'^[高中低][长中短]调(?=$|[：:，。； ])', grading) if isinstance(grading, str) else None
    tone = match[0] if match else None
    for item,_ in parsed:
        if item['method'] == 'ds-aesthetic-tonal-scale' and item['scope'] == 'frame':
            scale = item['params']['scale']
            if tone and tone != scale:
                report('PLAN_TONAL_CONFLICT', '同一画幅不能同时使用两种全局影调。', layer=item['id'],
                       expected=tone, actual=scale)
            tone = scale
        for anchor,axis,value in _position_claims(item,anchors):
            key=(anchor,axis)
            if key in positions and abs(positions[key][0]-value)>1e-9:
                report('PLAN_POSITION_CONFLICT', '两层要求同一锚点处于不同位置；请改作用域或选一个坐标。',
                     layers=[positions[key][1],item['id']], anchor=anchor, axis=axis)
            positions[key]=(value,item['id'])
    # Legacy method apply preserves selected IDs in source. Only intrinsic semantics
    # are inferred from those IDs; off-axis parameters are not reconstructible.
    checked = list(parsed)
    intrinsic = {_SYMMETRY,_THIRDS,_DEEP,_FLAT}
    for path, entry in scene.get('fields',{}).items():
        if not isinstance(entry,dict) or entry.get('status') not in _ACTIVE: continue
        source=entry.get('source','')
        if not isinstance(source,str): continue
        for token in source.split(' + '):
            method=token.removeprefix('method:')
            if token.startswith('method:') and method in intrinsic:
                checked.append(({'id':'existing:'+path, 'method':method, 'params':{},
                                 'scope':'frame', 'role':'legacy', 'bindings':{}}, {}))
    focus=_value(scene,'focus')
    focus=focus.get('controls',{}) if isinstance(focus,dict) else {}
    projection=focus.get('projection',{}) if isinstance(focus,dict) else {}
    model=projection.get('model') if isinstance(projection,dict) else None
    if not isinstance(model,str): model=None
    # Direct method selection persists its concrete viewpoint/axis parameters.
    # Source strings on old scenes do not establish a recoverable view.
    try:
        views = resolved_projection_views(projection)
    except MethodError:
        views = []  # The focus control validator owns malformed view records.
    for index,view in enumerate(views):
        checked.append(({'id':f'existing:focus.views.{index}','method':view['id'],
                         'params':view['parameters'],'scope':'frame','role':'existing','bindings':{}}, {}))
    # Legacy text must still bear the method's unquoted declaration. Plan rows
    # instead have explicit method/parameter evidence and need no text heuristic.
    for identity in sorted(legacy_multiview_methods(scene.get('fields', {}))):
        checked.append(({'id':'existing:composition', 'method':identity,
                         'params':{'projection_mode':'多视点连续空间'}, 'scope':'frame',
                         'role':'legacy', 'bindings':{}}, {}))
    for index,(a,_) in enumerate(checked):
        for b,_ in checked[index+1:]:
            if not _overlap(a['scope'],b['scope'],anchors):
                continue
            aa,bb=_alignment(a),_alignment(b)
            # For two explicitly placed geometric subjects, the actual global
            # numeric claims above decide compatibility, including nested scope.
            # Labels alone cannot distinguish a local centre on a global third.
            exact_pair = ({a['method'], b['method']} == {_SYMMETRY,_THIRDS}
                          and aa and bb and aa[2] and bb[2])
            if _alignment_conflict(aa, bb) and not exact_pair:
                report('PLAN_ALIGNMENT_CONFLICT','重叠作用域不能同时以中轴对称与偏轴为位置规则。', layers=[a['id'],b['id']])
            pa,pb=PROJECTIONS.get(a['method']),PROJECTIONS.get(b['method'])
            if pa and pb and pa!=pb:
                report('PLAN_PROJECTION_CONFLICT','同一区域的正交与斜投影互斥。', layers=[a['id'],b['id']])
            if _projection_view_conflict(a, b, entity_bindings):
                report('PLAN_PROJECTION_CONFLICT','同一区域同一承载物的确定投影视点互斥。', layers=[a['id'],b['id']])
            if (pa and is_multiview_method(b['method'], b['params'])) or (pb and is_multiview_method(a['method'], a['params'])):
                report('EASTERN_PROJECTION_CONFLICT','同一区域不能同时声明多视点和固定单一投影。', layers=[a['id'],b['id']])
            if {a['method'],b['method']}=={_DEEP,_FLAT} or ((_DEEP in {a['method'],b['method']}) and (pa or pb)):
                report('PLAN_DEPTH_CONFLICT','同一区域的等尺度/平面压缩与透视尺度递减冲突。', layers=[a['id'],b['id']])
            if a['role']==b['role']=='skeleton' and a['scope']==b['scope']:
                report('PLAN_PRIMARY_CONFLICT','同一作用域只设一个主骨架；辅助手法应明确为动线、重量或框景职责。', layers=[a['id'],b['id']])
    for item,_ in parsed:
        selected=PROJECTIONS.get(item['method'])
        if model in SINGLE_PROJECTIONS and is_multiview_method(item['method'], item['params']):
            report('EASTERN_PROJECTION_CONFLICT','已选单画面多视点构图，同时明确了单一光学投影。', layer=item['id'])
        if item['method']==_DEEP and model in {'orthographic','oblique'}:
            report('PLAN_DEPTH_CONFLICT','已有等尺度投影与深空间配方的近大远小冲突。',layer=item['id'])
        if selected and model and model!=selected:
            report('PLAN_PROJECTION_CONFLICT','计划投影与已有 focus.controls.projection 不同；请先明确更改已有投影。', layer=item['id'])
        if selected and item['scope']=='frame':
            for path in ('style','aesthetics','post'):
                value=_value(scene,path)
                if isinstance(value,dict) and value.get('scope')=='whole_frame' and value.get('render_medium')=='photography':
                    report('PLAN_MEDIUM_CONFLICT','全幅严格正交/斜投影不等于普通相机实拍；改为局部图示或明确渲染媒介。', layer=item['id'])
    conflicts.extend(i for i in _binding_review(scene,parsed) if i['severity']=='error')
    if conflicts:
        first=conflicts[0]
        _bad(first['code'],first['message'],first['path'],
             **{k:v for k,v in first.items() if k not in {'severity','code','path','message'}},
             conflicts=conflicts)
    return positions


def _frozen(scene,path):
    entry=scene.get('fields',{}).get(path,{})
    return entry.get('locked') or path in scene.get('coherence',{}).get('fixed',{})


def _assert_writable(scene,path):
    if _frozen(scene,path):
        _bad('PLAN_LOCKED','字段被锁定；--move 也不会解除锁定。', 'fields.'+path)
    if scene.get('fields',{}).get(path,{}).get('status')=='not_applicable':
        _bad('PLAN_NOT_APPLICABLE','字段已指定不适用；请先明确修订适用性。','fields.'+path)


def _scene_check(scene, code):
    from .validation.scene_validation import validate_scene
    result=validate_scene(scene)
    errors=[i for i in result['issues'] if i['severity']=='error']
    if errors:
        _bad(code, errors[0]['message'], errors[0]['path'], issues=errors)


def _intent_order(intent):
    return [intent['primary'][7:], *(token[7:] for token in intent.get('supporting', []))]


def _apply_intent(source, candidate, intent, changes):
    if intent is None:
        return
    layout = _value(source, 'layout')
    if not isinstance(layout, dict):
        _bad('PLAN_LAYOUT_REQUIRED', '整体阅读顺序需要已有 layout.anchors；先声明实际人物与物件。', 'fields.layout')
    desired = _intent_order(intent)
    existing = layout.get('attention')
    if existing is not None and existing != desired:
        _bad('PLAN_ATTENTION_CONFLICT', 'intent 阅读顺序与已有 layout.attention 不同；请保留一个明确来源。',
             'fields.layout.value.attention', before=deepcopy(existing), after=desired)
    if existing == desired:
        return
    _assert_writable(source, 'layout')
    entry = candidate['fields'].get('layout', {})
    value = deepcopy(_value(candidate, 'layout'))
    value['attention'] = desired
    candidate['fields']['layout'] = {**entry, 'status': 'variable' if entry.get('status') == 'variable' else 'specified',
                                    'value': value}
    changes.append({'path': 'layout.attention', 'before': deepcopy(existing), 'after': deepcopy(desired)})


def _check_intent(scene, intent):
    if intent is None:
        return
    layout = _value(scene, 'layout')
    actual = layout.get('attention') if isinstance(layout, dict) else None
    desired = _intent_order(intent)
    priority = _value(scene, 'visual_priority')
    if isinstance(priority, str):
        matches = [key for key, row in _anchors(scene).items()
                   if priority.strip() in (row['label'], 'anchor:' + key)]
        if len(matches) == 1 and matches[0] != desired[0]:
            _bad('PLAN_PRIORITY_CONFLICT', '第一视觉重心与阅读起点不一致。', 'fields.visual_priority',
                 expected=desired[0], actual=matches[0])
    if actual != desired:
        _bad('PLAN_ATTENTION_MISMATCH', '已有 layout.attention 与整体意图的阅读顺序不同；重新预览，不手工复制两份结论。',
             'fields.layout.value.attention', expected=desired, actual=deepcopy(actual))


def _coordination(scene, parsed, intent):
    anchors = _anchors(scene)
    layout = _value(scene, 'layout')
    raw_order = layout.get("attention", []) if isinstance(layout, dict) else []
    order = _intent_order(intent) if intent else (
        [key for key in raw_order if isinstance(key, str) and key in anchors] if isinstance(raw_order, list) else [])
    effective = {}
    for row, _ in parsed:
        effective.setdefault(_layer_signature(row), row)
    counts = Counter(row['role'] for row in effective.values())
    warnings = []
    def warn(code, message, **details):
        warnings.append({'code': code, 'message': message, **details})
    if len(order) > 1 and not counts['path']:
        warn('HARMONY_PATH_REVIEW', '有多个阅读点但没有观看动线层；确认既有轮廓、朝向或明暗能承接先后，不必为补字段而加手法。')
    if len({anchors[a].get('layer') for a in anchors if anchors[a].get('layer')}) > 1 and not counts['space']:
        warn('HARMONY_SPACE_REVIEW', '锚点已有多个空间层但没有空间组织层；复核遮叠、尺度和清晰度是否共同说明距离。')
    if not counts['weight'] and isinstance(layout, dict) and isinstance((layout_reserved := layout.get('reserved')), list) and layout_reserved:
        warn('HARMONY_WEIGHT_REVIEW', '画面声明了留白/保留区但没有视觉重量层；确认主体重量与空域形成有意反差。', reserved=len(layout_reserved))
    if len(effective) > 8:
        warn('HARMONY_OVER_ORCHESTRATION', '当前超过 8 个手法层；优先删去不能改变阅读顺序、空间或情绪的重复层。', layers=len(effective))
    weights = {}
    for row in effective.values():
        params = row['params']
        if 'empty_share_pct' not in params:
            continue
        # Multiple percentages of the very same declared scope/surface are
        # competing whole-region directions, not an invitation to average.
        key = json.dumps([row['scope'], row['bindings'], params.get('empty_surface'),
                          params.get('anchor_position')], sort_keys=True, ensure_ascii=False)
        weights.setdefault(key, set()).add(params['empty_share_pct'])
    if any(len(values) > 1 for values in weights.values()):
        warn('HARMONY_WEIGHT_CONFLICT', '同一留白区域存在多个不同占比；选定一个意图，不平均、不堆叠。')
    scoped_counts = Counter((row['role'],row['scope']) for row in effective.values())
    for (role,scope), count in sorted(scoped_counts.items()):
        if role in ('path','space','weight','frame','look') and count > 3:
            warn('HARMONY_ROLE_DENSITY', f'{_ROLES[role]}在同一范围已有 {count} 层；检查是否重复同一效果。', role=role, scope=scope)
    cues = {path: deepcopy(_value(scene, path)) for path in ('mood', 'grading', 'aesthetics', 'light', 'palette', 'focus')
            if _value(scene, path) is not None}
    if ('mood' in cues or 'grading' in cues) and not counts['look']:
        warn('HARMONY_LOOK_REVIEW', '情绪或影调已指定，但分层计划没有光色表现层；已有 light/palette 仍可承担，需人工核对它们是否支持整体目标。')
    return {
        'statement': intent['statement'] if intent else None,
        'primary': anchors[order[0]]['label'] if order else None,
        'reading_order': [anchors[a]['label'] for a in order],
        'layer_support': [{'id': row['id'], 'role': row['role'], 'duty': _ROLES[row['role']]} for row, _ in parsed],
        'global_cues': cues,
        'warnings': warnings,
        'review': ['缩小或眯眼看全图：第一阅读点是否先出现，后续点是否按声明顺序被读到。',
                   '检查骨架、动线、空间、配重和框景是否指向同一事件，而非各自制造竞争中心。',
                   '灰度检查明度大形，再检查色相、光向、影调和情绪是否相互支持。',
                   '以上是基于声明结构的创作复核，不是对真实图片的自动评分。'],
    }


def has_reading_order(scene):
    value = _value(scene, 'composition')
    plan = value.get('plan') if isinstance(value, dict) else None
    return isinstance(plan, dict) and bool(plan.get('intent'))


def composition_checks(scene):
    """Yield the same effective layers as the prompt, with their review criteria."""
    value = _value(scene, 'composition')
    if not isinstance(value, dict) or 'plan' not in value:
        return
    seen = set()
    for index, (row, rendered) in enumerate(_parse(scene, value['plan'])):
        key = _layer_signature(row)
        if key not in seen:
            seen.add(key)
            yield index, row, rendered['checks']


def _format_intent(scene, intent):
    if intent is None:
        return None
    anchors = _anchors(scene)
    order = ' → '.join(anchors[a]['label'] for a in _intent_order(intent))
    statement = intent["statement"].rstrip("。")
    return (f'整体画面意图：{statement}。阅读顺序：{order}。'
            '协同约束：局部细节和次要对比不得抢过第一阅读点。')


def plan_composition(scene, request, *, move=(), apply=False):
    """Preview is pure; apply returns precisely that candidate after explicit moves."""
    _scene_check(scene,'PLAN_INPUT_INVALID')
    incoming, intent = _parse(scene, request, with_intent=True)
    original=_value(scene,'composition')
    previous=original.get('plan') if isinstance(original,dict) else None
    existing, previous_intent=_parse(scene, previous, with_intent=True) if previous is not None else ([], None)
    if intent is not None and previous_intent is not None and intent != previous_intent:
        _bad('PLAN_INTENT_CONFLICT', '已有整体意图与新请求不同；先显式修订原计划，不静默替换。', _BASE + '.intent')
    effective_intent = intent or previous_intent
    by_id={row['id']:(row,rendered) for row,rendered in existing}
    for row,rendered in incoming:
        if row['id'] in by_id:
            if row != by_id[row['id']][0]:
                _bad('PLAN_LAYER_CONFLICT','已有同ID图层内容不同；先显式修订原计划，不静默替换。',layer=row['id'])
        else:
            _assert_writable(scene,rendered['target'])
            existing.append((row,rendered));by_id[row['id']]=(row,rendered)
    if len(existing)>32:
        _bad('PLAN_STRUCTURE','合并后超过32层；请减少层数。')
    positions=_check(scene,existing)
    value=deepcopy(original) if isinstance(original,dict) else ({'description':original} if original is not None else {})
    value['plan']={'version':1,'layers':[row for row,_ in existing]}
    if effective_intent is not None:
        value['plan']['intent'] = deepcopy(effective_intent)
    candidate=deepcopy(scene)
    entry=candidate['fields'].get('composition',{})
    changes=[]
    if value!=original:
        _assert_writable(scene,'composition')
        candidate['fields']['composition']={**entry,'status':'variable' if entry.get('status')=='variable' else 'specified','value':value}
        changes.append({'path':'composition','before':deepcopy(entry),'after':deepcopy(candidate['fields']['composition'])})
    _apply_intent(scene, candidate, effective_intent, changes)
    required=[]
    anchors=_anchors(candidate)
    for (anchor,axis),(number,owner) in positions.items():
        box=anchors[anchor]['box']
        if abs(box[axis]+box[axis+2]/2-number)<=1e-9:
            continue
        _assert_writable(scene,'layout')
        if anchor not in required: required.append(anchor)
        before=deepcopy(box)
        box[axis]=number-box[axis+2]/2
        if box[axis]<-1e-9 or box[axis]+box[axis+2]>1+1e-9:
            _bad('PLAN_POSITION_BOUNDS','要求的位置会让原框越界；不会缩放人物来掩盖冲突。',anchor=anchor,layer=owner)
        changes.append({'path':f'layout.anchors.{anchor}.box','before':before,'after':deepcopy(box),'layer':owner})
    if type(move) not in (list,tuple) or any(type(a) is not str for a in move) or len(set(move))!=len(move):
        _bad('PLAN_MOVE','--move 逐项指定唯一的已有锚点ID。')
    if set(move)-set(required):
        _bad('PLAN_MOVE','--move 包含不需要移动或不存在的锚点。',unused=sorted(set(move)-set(required)))
    _scene_check(candidate,'PLAN_RESULT_INVALID')
    missing=sorted(set(required)-set(move))
    if apply and missing:
        _bad('PLAN_MOVE_REQUIRED','先预览，再为确认移动的每个锚点使用 --move ID。',required_moves=missing)
    if apply: return candidate
    return {'scene':candidate,'changes':changes,'required_moves':sorted(required),'can_apply':not missing,
            'layers':[{'id':row['id'],'role':row['role'],'scope':row['scope'],'method':row['method'],
                       'parameters':rendered['parameters'],'instruction':rendered['instruction'],
                       'checks':rendered['checks'],'coordinate_effect': bool(_position_claims(row,_anchors(scene)))}
                      for row,rendered in existing],
            'review':['保留原构图文字；需核对其与新增图层是否语义一致。','除明确中心坐标/投影/区域冲突外，其他手法是创作意图，不是已验证几何。',
                      '成图后复核实际主体占比、遮挡、负形、光色与手法检查清单。'],
            'warnings':[i for i in _binding_review(candidate,existing) if i['severity']=='warning'],
            'coordination': _coordination(candidate, existing, effective_intent),
            'scope':'single_frame','actual_image':'not_inspected'}


def _check_bound_recipe_slots(scene, parsed):
    """Validate bound composition geometry in the *final* planned geometry.

    Layered composition must not bypass the same slot witness used by method
    apply and recommendation. Evaluate after any explicitly planned moves,
    preserve the original parameters/labels, and never infer an absent
    binding or change the layer. In a local layer, edge direction is relative
    to that declared region rather than the whole frame.
    """
    from .adaptive_bindings import slot_evidence, project_bound_method, RATIO_METHODS
    from .core.domain_errors import OperationError
    anchors=_anchors(scene)
    conflicts=[]
    for item,rendered in parsed:
        identity=item["method"]
        if identity not in ("atl-04-05aa77ec19ba", *RATIO_METHODS):
            continue
        ratio=identity in RATIO_METHODS
        base=_BASE+".layers."+item["id"]
        params=deepcopy(rendered["parameters"] if ratio else item["params"])
        malformed=False
        keys=("primary","secondary") if ratio else ("line_feature","destination")
        for key in keys:
            token=item["bindings"].get(key)
            if isinstance(token,list) and len(token)==1:
                token=token[0]
            if isinstance(token,str):
                params[key]=token
            elif ratio or isinstance(params[key],str) and params[key].startswith(
                    ("anchor:","subject:","object:","reflection:")):
                conflicts.append({"severity":"error","code":"PLAN_BINDING",
                    "path":base+".bindings."+key,"message":"场景引用须写入对应 bindings，不能把机器标识作为画面文字。"})
                malformed=True
        if malformed:
            continue
        scope_box=None if item["scope"]=="frame" else anchors[item["scope"][7:]]["box"]
        blockers,reviews=slot_evidence(scene,item["method"],params,frame_box=scope_box)
        if ratio:
            blockers.extend(reviews)
        if item["scope"]=="frame" and item["role"]=="skeleton":
            # An auxiliary local/path layer may serve a secondary region;
            # the primary whole-frame line must respect the same first reader
            # that the director and the explicit plan intent already chose.
            blockers.extend(r for r in reviews if r["code"]=="ATLAS_PRIORITY_TARGET_REVIEW")
        conflicts.extend({**r,"severity":"error","path":base+"."+r["path"]} for r in blockers)
        if not blockers:
            try:
                # Check exact reference→readable label uniqueness only; the
                # planned output continues using its original bound labels.
                project_bound_method(scene,{**rendered,"parameters":params})
            except OperationError as exc:
                error=exc.data["error"]
                conflicts.append({**error,"severity":"error",
                                  "path":base+"."+error.get("path","params")})
    if conflicts:
        first=conflicts[0]
        _bad(first["code"],first["message"],first["path"],conflicts=conflicts)


def _validated_stored_plan(scene, plan):
    """Re-use the plan parser and authored constraints, without compiling."""
    parsed, intent = _parse(scene, plan, with_intent=True)
    claims = _check(scene, parsed)
    _check_intent(scene, intent)
    _check_bound_recipe_slots(scene,parsed)
    anchors = _anchors(scene)
    for (anchor, axis), (number, _) in claims.items():
        box = anchors[anchor]['box']
        if abs(box[axis]+box[axis+2]/2-number)>1e-9:
            _bad('PLAN_POSITION_MISMATCH','已有锚点不符合计划的明确位置；重新预览并授权移动。',anchor=anchor)
    return parsed, intent


def validated_plan_projection_model(fields):
    """Return a validated, full-frame projection declared by a plan.

    Local layers do not define the frame's optical model. A plan that cannot
    be validated is not a basis for waiving optics requirements or estimating
    a special model; the normal scene validator diagnoses that plan.
    """
    if not isinstance(fields, dict) or not all(isinstance(path, str) for path in fields):
        return None
    scene = {'fields': fields}
    value = _value(scene, 'composition')
    plan = value.get('plan') if isinstance(value, dict) else None
    layers = plan.get('layers') if isinstance(plan, dict) else None
    if not isinstance(layers, list) or not any(
        isinstance(row, dict) and row.get('scope', 'frame') == 'frame'
        and isinstance(row.get('method'), str) and row['method'] in PROJECTIONS
        for row in layers
    ):
        return None
    try:
        parsed, _ = _validated_stored_plan(scene, plan)
    except (CompositionPlanError, MethodError):
        return None
    models = {PROJECTIONS[row['method']] for row, _ in parsed
              if row['scope'] == 'frame' and row['method'] in PROJECTIONS}
    return next(iter(models)) if len(models) == 1 else None


def validate_composition_plan(scene):
    """Called by every validation/compilation path, including hand-authored specs."""
    value=_value(scene,'composition')
    if not isinstance(value,dict) or 'plan' not in value: return []
    try:
        parsed, intent = _validated_stored_plan(scene, value['plan'])
    except (CompositionPlanError,MethodError) as exc:
        conflicts=getattr(exc,'details',{}).get('conflicts')
        return conflicts or [{'severity':'error','code':exc.code,'path':getattr(exc,'path',_BASE),'message':str(exc)}]
    diagnostics = _coordination(scene, parsed, intent)["warnings"]
    return [*_binding_review(scene,parsed),
            *({"severity":"warning", "path":_BASE, **row} for row in diagnostics)]


def format_composition_plan(scene, value, format_other, *, compact=False, omissions=None):
    """Render fresh instructions, never dump opaque method/binding IDs into prompts."""
    remainder={k:v for k,v in value.items() if k!='plan'}
    parts=[format_other(remainder)] if remainder else []
    anchors=_anchors(scene)
    parsed, intent=_parse(scene, value['plan'], with_intent=True)
    overall = _format_intent(scene, intent)
    if overall:
        if compact:
            labels = ' → '.join(anchors[a]['label'] for a in _intent_order(intent))
            parts.append(f"{intent['statement'].rstrip('。')}。阅读顺序：{labels}。次要区域的视觉对比弱于第一落点。")
        else:
            parts.append(overall)
    canonical={}
    for row,_ in parsed:canonical.setdefault(_layer_signature(row),row['id'])
    # A fixed role order gives one clear reading hierarchy without deleting user order within roles.
    for role,label in _ROLES.items():
        for index,(row,rendered) in enumerate(parsed):
            if row['role']!=role or canonical[_layer_signature(row)]!=row['id']: continue
            scope='全幅' if row['scope']=='frame' else '仅在「'+anchors[row['scope'][7:]]['label']+'」区域'
            if compact:
                from .method_prompt_projection import compact_scaffold_instruction
                instruction, metadata = compact_scaffold_instruction(rendered)
                if metadata and omissions is not None:
                    path = f'fields.composition.value.plan.layers.{index}'
                    authored_params = value['plan']['layers'][index].get('params', {})
                    if 'seed' in authored_params:
                        trace_value = metadata['value']
                        path += '.params.seed'
                    else:
                        trace_value = {**metadata, 'source':'method_default'}
                    omissions.append({'path':path, 'reason':'registered_scaffold_metadata', 'value':trace_value})
                parts.append(instruction if scope == '全幅' else f"{scope}：{instruction}")
            else:
                parts.append(f'{label}（{scope}）：{rendered["instruction"]}')
    return '；'.join(parts)


def summarize_composition_preview(result):
    """Small review surface; the full pure preview remains available for exact diff clients."""
    keys = ('required_moves','can_apply','layers','warnings','review','scope','actual_image','coordination')
    return {key:deepcopy(result[key]) for key in keys if key in result} | {
        'changed_paths':list(dict.fromkeys(change['path'] for change in result['changes'])),
        'detail_hint':'省略 --summary 可查看完整场景及 before/after 差异；apply 仍须明确授权 required_moves。',
    }
