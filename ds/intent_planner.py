"""Conservative offline intent planning: preview first, select explicitly, apply once.

This is a bounded Chinese phrase/label parser, not a general language model or an
image generator. Unrecognized text remains in the goal and in unresolved items.
Catalog search supplies choices; its relevance score never grants write access.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from .appearance_controls import appearance_lock_owner
from .assets import apply_assets
from .compiler import validate_scene
from .draft import build_draft
from .intent_search import discover_choices

MAX_TEXT = 12000
MAX_CLAUSES = 80
_ACTIVE = {'specified', 'inherited', 'variable'}
_REQUEST_KEYS = {'text', 'goal', 'profile', 'subjects', 'fields', 'production', 'refs', 'coherence', 'selections'}
_PERSON = r'(?:成年女性|成年女子|成年女生|成年男子|成年男性|成年男人|成年女人|成年人|女性|女子|女生|女孩|男子|男性|男人|女人|男孩|人物)'
_EMBEDDED = re.compile(r'(?:屏幕|照片|画作|海报|画像|壁画|插画|倒影)(?:上|中|里|内)?(?:的|有)?(?:一|两|三|[123])?(?:个|位)?(?:' + _PERSON + r'|人)')
_SIGNAL_NEGATION = re.compile(r'(?:也)?(?:不要|禁止|不)(?:回头|回眸|回望|转头|屏息|屏住呼吸|行走|步行|迈步)')
_NEGATED = re.compile(r'^(?:也|而|但|且|并)?(?:不要|不许|不能|不在|不|无|避免|排除|禁止|别|勿)')
_LABELS = {
    '场景':'scene', '环境':'scene', '构图':'composition', '景别':'framing', '画幅':'aspect_ratio',
    '宽高比':'aspect_ratio', '光线':'light', '光影':'light', '配色':'palette', '材质':'material',
    '纹理':'texture', '画风':'style', '风格':'style', '审美':'aesthetics', '机位':'camera.angle',
    '服装':'clothing', '发型':'hair', '外貌':'appearance', '姿势':'pose', '动作':'action',
    '神情':'expression', '表情':'expression', '眼神':'gaze_expression', '生理':'physiology',
}
_SUBJECT_LABELS = {'clothing','hair','appearance','pose','action','expression','gaze_expression','physiology'}


class PlanError(ValueError):
    def __init__(self, code: str, message: str, *, details: Any = None):
        self.code, self.details = code, details
        super().__init__(message)


def _json_copy(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError, RecursionError) as exc:
        raise PlanError('plan_invalid_json', '只接受有限 JSON 数据。') from exc


def _record(value: Any) -> dict:
    return {'status':'specified', 'value':deepcopy(value), 'source':'intent:literal'}


def _owners(scene: dict) -> list[str]:
    fields = scene.get('fields', {})
    ids = sorted({k.split('.')[1] for k in fields if k.startswith('subjects.') and k.count('.') == 2})
    return ids or (['character'] if any(k.startswith('character.') for k in fields) else [])


def _subject_path(owner: str, axis: str) -> str:
    return f'character.{axis}' if owner == 'character' else f'subjects.{owner}.{axis}'


def _normalize_request(request: Any) -> dict:
    if isinstance(request, str):
        request = {'text':request}
    if type(request) is not dict or set(request) - _REQUEST_KEYS:
        raise PlanError('plan_invalid_request', '请求使用 text（有限短语识别）或 goal/profile/subjects/fields（精确简报）。')
    request = _json_copy(request)
    text = request.get('text', request.get('goal'))
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT:
        raise PlanError('plan_invalid_request', f'text/goal 须为 1–{MAX_TEXT} 字的非空文本。')
    if 'text' in request and 'goal' in request:
        raise PlanError('plan_invalid_request', 'text 与 goal 选一个；goal 简报不会再按自然词猜字段。')
    if len(re.split(r'[，,；;。!?！？\n]',text))>MAX_CLAUSES:
        raise PlanError('plan_budget', f'一次最多 {MAX_CLAUSES} 个短句；未截断或悄悄丢弃输入。')
    if 'selections' in request and (type(request['selections']) is not list or len(request['selections'])>64):
        raise PlanError('plan_invalid_request', 'selections 须为不超过64项的显式素材选择。')
    return request


def _clauses(text: str) -> list[str]:
    # Quoted material is an in-scene string, not an instruction or a count.
    text = re.sub(r'“[^”]*”|「[^」]*」|\"[^\"]*\"|《[^》]*》', '〈画内文字〉',text)
    return [p.strip() for p in re.split(r'[，,；;。!?！？\n]',text) if p.strip()]


def _count(clauses: list[str]) -> int | None:
    counts = set()
    for clause in clauses:
        if _EMBEDDED.search(clause):
            continue
        if re.search(r'^(?:不要人物|无人|不出现人物|没有人物|空镜)', clause):
            counts.add(0); continue
        if _NEGATED.match(clause):
            continue
        if re.search(r'双人|两(?:个|位)(?:成年)?(?:女性|女生|女子|男子|男性|人)',clause):
            counts.add(2)
        elif re.search(r'三(?:个|位)(?:成年)?(?:女性|女生|女子|男子|男性|人)',clause):
            counts.add(3)
        elif re.search(_PERSON,clause):
            counts.add(1)
    # Explicit plural wins over generic "人物" in another clause, but not an
    # explicit no-person requirement. Ambiguous mixtures need clarification.
    if 0 in counts and len(counts)>1:
        return -1
    return max(counts) if counts else None


def _parse_text(text: str, owners: list[str]) -> dict:
    fields, evidence, conflicts, unresolved, positive, negative = {}, [], [], [], [], []
    clauses = _clauses(text)
    def put(path, value, phrase):
        row = _record(value)
        if path in fields and fields[path]['value'] != value:
            conflicts.append({'code':'request_conflict','path':path,'message':'同一请求给出不同值，请选定一个。',
                              'values':[fields[path]['value'],value]})
            return
        fields[path] = row
        evidence.append({'path':path,'phrase':phrase,'kind':'literal','owner':owners[0] if path.startswith(('subjects.','character.')) else 'frame'})
    def person(axis, value, phrase):
        if len(owners)==1:
            put(_subject_path(owners[0],axis),value,phrase)
            return True
        return False
    for clause in clauses:
        if _NEGATED.match(clause):
            negative.append(clause); continue
        if _EMBEDDED.search(clause):
            unresolved.append({'text':clause,'reason':'画内照片/屏幕/画作的人物不是实体主体；以 scene/product 明确描述。'})
            continue
        inline_negatives = _SIGNAL_NEGATION.findall(clause)
        negative.extend(inline_negatives)
        clause = _SIGNAL_NEGATION.sub('',clause).strip()
        if not clause: continue
        positive.append(clause)
        known = False
        if (label := re.fullmatch(r'([^:：]+)[:：]\s*(.+)',clause)) and label[1] in _LABELS:
            path,value = _LABELS[label[1]],label[2].strip()
            if path in _SUBJECT_LABELS:
                known = person(path,value,clause)
            else:
                put(path,value,clause); known=True
            if known: continue
        if m := re.search(r'(?:画幅|宽高比|输出比例)\s*(\d+(?:\.\d+)?\s*[:：/]\s*\d+(?:\.\d+)?)',clause):
            put('aspect_ratio', re.sub(r'\s','',m[1]).replace('：',':').replace('/',':'),clause); known=True
        elif re.fullmatch(r'\d+:\d+',clause):
            put('aspect_ratio',clause,clause); known=True
        if m := re.fullmatch(r'(?:(?:使用|采用)?)(\d+(?:\.\d+)?)\s*(?:mm|毫米)(?:定焦)?镜头',clause,re.I):
            put('camera.lens_mm',float(m[1]),clause); known=True
        if re.fullmatch(r'(?:机位)?(?:平视|俯拍|仰拍|顶视|低机位|轻微俯拍|轻微仰拍)',clause):
            put('camera.angle',clause,clause); known=True
        if re.fullmatch(r'(?:单人|双人|人物|拍摄)?(?:全身|半身|近景|远景|面部特写|全景)',clause):
            put('framing',clause,clause); known=True
        if re.fullmatch(r'(?:真实摄影|自然摄影|水彩插画|平面插画|3D渲染|油画)',clause):
            put('style',clause,clause); known=True
        if len(owners)==1:
            if m := re.search(_PERSON,clause):
                # Identity only; never put transient action/physiology in it.
                person('appearance',m[0],m[0]); known=True
            if m := re.search(r'(?:穿着|身穿|穿)([^，,；;。]+)',clause):
                person('clothing',m[1],m[0]); known=True
            if m := re.search(r'(?:坐在|站在|倚靠|蹲在)(.+?)(?=回头|回眸|回望|转头|$)',clause):
                person('pose',m[0],m[0]); known=True
            if any(t in clause for t in ('回眸','回头','回望','转头')):
                person('head_pose','回头；具体转向未指定',clause); known=True
            if re.fullmatch(r'(?:人物)?(?:看镜头|看向镜头|对视镜头|看相机)',clause):
                person('gaze',{'target':'camera:lens'},clause); known=True
            if re.fullmatch(r'(?:人物)?(?:屏息|屏住呼吸|呼吸平缓)',clause):
                person('physiology',clause,clause); known=True
        if not known:
            unresolved.append({'text':clause,'reason':'未转换成字段；请使用带标签短句或精确 fields 简报。'})
    if negative:
        put('negative','；'.join(negative),'；'.join(negative))
    return {'fields':fields,'evidence':evidence,'conflicts':conflicts,'unresolved':unresolved,'positive':positive}


def _protected(scene: dict, path: str) -> str | None:
    fields = scene['fields']; old=fields.get(path,{})
    if old.get('locked') or appearance_lock_owner(scene,path): return 'locked_field'
    if path in scene.get('coherence',{}).get('fixed',{}): return 'fixed_field'
    if old.get('status')=='not_applicable': return 'not_applicable'
    if old.get('status') in _ACTIVE: return 'authored_field'
    # A broad field and a structured subfield must not evade each other's owner.
    for other,row in fields.items():
        if (other.startswith(path+'.') or path.startswith(other+'.')) and (
            row.get('locked') or row.get('status') in _ACTIVE | {'not_applicable'}):
            return 'overlapping_field'
    return None


def _preview(base: dict | None, result: dict) -> list[dict]:
    before=(base or {}).get('fields',{})
    return [{'path':k, 'before':deepcopy(before.get(k)), 'after':deepcopy(v)}
            for k,v in result['fields'].items() if before.get(k)!=v]


def _candidate(identity: str, scene: dict, base: dict | None, evidence: list, conflicts: list) -> dict:
    validation=validate_scene(scene,strict=True)
    return {'id':identity, 'scene':deepcopy(scene), 'patch':_preview(base,scene),
            'evidence':deepcopy(evidence), 'ready':validation['ok'] and not conflicts,
            'next':[{'path':i['path'],'code':i['code'],'message':i['message']}
                    for i in validation['issues'] if i['severity']=='error'],
            'validation':validation, 'assumptions':[], 'applied':False}


def _choices(positive: list[str], scene: dict, count: int) -> list[dict]:
    """Catalog options stay outside scene candidates and carry their preconditions."""
    result,seen=[],set()
    wording='；'.join(positive)
    seated=bool(re.search(r'坐|蹲|躺|倚',wording))
    stepping=bool(re.search(r'行走|步行|迈步|停步|走在|步幅',wording))
    for clause in positive:
        for row in discover_choices(clause,limit=6)['results']:
            identity,kind=row['id'],row['catalog_kind']
            if (kind,identity) in seen: continue
            seen.add((kind,identity))
            if identity=='action-step-stop-turn' and (seated or not stepping): continue
            target=row.get('target','')
            if target.startswith('subjects.') and count!=1: continue
            item={'id':identity,'kind':kind,'target':target,'reason':row.get('match',{}).get('reason','目录匹配'),
                  'applied':False,'eligible':False,'next_command':row.get('next_command',[])}
            if kind=='template':
                item['requires']=['显式选择模板和参数','声明已有物件、主体及支撑关系','运行 ds template preview']
                item['reason']+='；仅供检索，不从文本创建物件、推断支撑或应用模板默认值。'
            else:
                item['requires']=['阅读完整取值及作用字段','显式填入 selections 或使用原命令','通过字段与语境冲突校验']
            result.append(item)
    return result


def plan_intent(request: Any, *, scene: dict | None = None) -> dict:
    """Return a reproducible read-only plan; authored values are never replaced."""
    request=_normalize_request(request)
    base=_json_copy(scene) if scene is not None else None
    if base is not None and not validate_scene(base,strict=False)['ok']:
        raise PlanError('plan_invalid_scene','原场景格式错误；先运行 ds validate 修正。')
    text=request.get('text',request.get('goal'))
    natural='text' in request
    clauses=_clauses(text) if natural else []
    inferred=_count(clauses) if natural else None
    ids=request.get('subjects')
    if ids is not None and (not isinstance(ids,list) or any(not isinstance(i,str) or not re.fullmatch(r'[a-z][a-z0-9_-]*',i) for i in ids) or len(set(ids))!=len(ids)):
        raise PlanError('plan_invalid_subjects','subjects 使用不重复的小写稳定 ID 数组。')
    if ids is None and isinstance(request.get('fields'),dict):
        declared = _owners({'fields':request['fields']})
        if declared: ids = declared
    original_owners=_owners(base) if base is not None else None
    if original_owners is not None:
        owners=original_owners
    else:
        owners=ids if ids is not None else [chr(97+i) for i in range(max(inferred or 0,0))]
    conflicts=[]; fatal=False
    if inferred == -1 or (inferred is not None and inferred!=len(owners)) or (
            original_owners is not None and ids is not None and ids!=original_owners):
        conflicts.append({'code':'subject_count_conflict','path':'subjects','message':'明确人数或主体与现有场景/声明冲突；不自动增删人物。'})
        fatal=True
    profile=request.get('profile') or (base['profile'] if base is not None else (
        'portrait' if owners else 'product' if re.search(r'(?:拍|拍摄)一(?:部|个)手机|产品|商品',text) else 'scene'))
    if base is not None and profile!=base['profile']:
        conflicts.append({'code':'profile_conflict','path':'profile','message':'不自动切换已有场景类型。'}); fatal=True
    parsed=_parse_text(text,owners) if natural else {'fields':{},'evidence':[],'conflicts':[],'unresolved':[],'positive':[]}
    conflicts.extend(parsed['conflicts']); fatal |= bool(parsed['conflicts'])
    authored=request.get('fields',{})
    if type(authored) is not dict:
        raise PlanError('plan_invalid_fields','fields 是点路径到 {status,value} 记录的对象。')
    requested=deepcopy(parsed['fields'])
    for path,value in authored.items():
        if type(value) is not dict:
            raise PlanError('plan_invalid_fields', f'{path} 须为 {{status,value}} 记录。')
        if path in requested and value.get('value') != requested[path]['value']:
            conflicts.append({'code':'request_conflict','path':path,'message':'文本与精确字段矛盾，请修正请求。'}); fatal=True
        requested[path]=value
    if base is None:
        brief={'goal':text,'profile':profile,'subjects':owners,'fields':requested}
        for key in ('production','refs','coherence'):
            if key in request: brief[key]=deepcopy(request[key])
        try:
            built=build_draft(brief); candidate=built['scene']
        except ValueError as exc:
            conflicts.append({'code':getattr(exc,'code','invalid_scene'),'path':getattr(exc,'path','fields'),
                              'message':str(exc),'details':getattr(exc,'details',None)})
            candidate=None; fatal=True
    else:
        candidate=deepcopy(base)
        for key in ('production','refs','coherence'):
            if key in request and request[key]!=base.get(key):
                conflicts.append({'code':'protected_structure','path':key,'message':'计划不改写已有场景的结构；使用对应命令单独预览。'}); fatal=True
        for path,row in requested.items():
            old=candidate['fields'].get(path,{})
            if old.get('value')==row.get('value') and old.get('status')==row.get('status'): continue
            protected=_protected(base,path)
            if protected:
                conflicts.append({'code':protected,'path':path,'message':'保留原值；本计划不执行覆盖。','requested':row})
                continue
            candidate['fields'][path]=deepcopy(row)
        if not validate_scene(candidate,strict=False)['ok']:
            conflicts.append({'code':'invalid_scene','path':'fields','message':'候选违反场景契约。','details':validate_scene(candidate,strict=False)})
            fatal=True
    candidates=[]
    if candidate is not None and not fatal:
        candidates.append(_candidate('literal',candidate,base,parsed['evidence'],conflicts))
    selections=request.get('selections',[])
    if selections and candidates:
        # Apply only explicitly chosen catalog entries to a copy. Even assets
        # that normally replace values cannot replace authored source decisions.
        try:
            seated = any(re.search(r'坐|蹲|躺|倚',str(row.get('value','')))
                         for path,row in candidate['fields'].items() if path.endswith('.pose'))
            if seated and any(isinstance(s,dict) and s.get('id')=='action-step-stop-turn' for s in selections):
                raise PlanError('plan_asset_context','步幅将停素材不适用于已明确坐、蹲、躺或倚靠的姿势。')
            selected=apply_assets(candidate,selections)
            for path in selected['fields']:
                if base is not None and base['fields'].get(path)!=selected['fields'][path] and _protected(base,path):
                    raise PlanError('plan_asset_conflict',f'素材不得覆盖原场景字段 {path}。')
                if path in authored and authored[path]!=selected['fields'][path]:
                    raise PlanError('plan_asset_conflict',f'素材不得覆盖精确简报字段 {path}。')
                # Literal intent is not an implicit replacement permission.
                if path in parsed['fields'] and parsed['fields'][path]!=selected['fields'][path]:
                    old=parsed['fields'][path]['value']; new=selected['fields'][path]['value']
                    equivalent=(isinstance(old,dict) and isinstance(new,dict) and old.get('target')==new.get('target')=='camera:lens')
                    if old!=new and not equivalent:
                        raise PlanError('plan_asset_conflict',f'素材与文本字段 {path} 不同；先只保留一个明确选择。')
            candidates.append(_candidate('selected',selected,base,parsed['evidence'],conflicts))
        except ValueError as exc:
            conflicts.append({'code':getattr(exc,'code','plan_asset_conflict'),'path':getattr(exc,'path','selections'),'message':str(exc)})
    questions=[]
    if natural and inferred is None and base is None and ids is None:
        questions.append({'path':'subjects','message':'未明确实体人物；当前未创建人物。请显式给出 subjects 或无人物场景。'})
    questions.extend({'path':'request','message':item['reason'],'text':item['text']} for item in parsed['unresolved'])
    for c in candidates:
        c['ready'] = c['ready'] and not questions and not conflicts
    return {'plan_version':1,'scope':'single_frame_prompt_only','request':request,'source_scene':base,
            'applied':False,'constraints':{'subject_count':len(owners),'profile':profile,'preserve_authored':True,
                                        'templates_auto_apply':False,'max_clauses':MAX_CLAUSES},
            'candidates':candidates,'conflicts':conflicts,'questions':questions,
            'choices':_choices(parsed['positive'],candidate,len(owners)) if candidate is not None else [],
            'limits':['有限短语/标签解析，不是任意自然语言理解。','unknown 不自动补成审美默认值。',
                      '只编译单幅提示词，不生成图片、不承诺成图命中。'],
            'next_commands':['ds apply-plan PLAN --candidate literal --out scene.json',
                             'ds validate scene.json --strict --json','ds compile scene.json']}


def apply_plan(plan: Any, candidate_id: str, *, scene: dict | None = None) -> dict:
    """Replan from the request/current source; reject stale or edited previews."""
    if type(plan) is not dict or plan.get('plan_version')!=1 or not isinstance(candidate_id,str) or not candidate_id:
        raise PlanError('plan_invalid_selection','先生成计划，再明确指定 candidate ID。')
    if plan.get('source_scene') is not None and scene is None:
        raise PlanError('plan_source_required','已有场景计划必须提供当前 --scene，以检查过期状态。')
    if scene!=plan.get('source_scene'):
        raise PlanError('plan_stale','当前场景与预览来源不同；重新运行 ds plan。')
    rebuilt=plan_intent(plan.get('request'),scene=scene)
    if rebuilt!=plan:
        raise PlanError('plan_changed','计划被改动或本地目录已更新；重新预览后再应用。')
    if rebuilt['conflicts']:
        raise PlanError('plan_conflicts','先处理 conflicts；不会用未修改的旧场景冒充新请求结果。',details=rebuilt['conflicts'])
    chosen=next((c for c in rebuilt['candidates'] if c['id']==candidate_id),None)
    if chosen is None:
        raise PlanError('plan_unknown_candidate','没有这个可用候选；请核对 candidates 和 conflicts。')
    return deepcopy(chosen['scene'])


def write_new_json(path: str, value: dict) -> None:
    """Atomically publish a new output, never truncate or overwrite an old file."""
    target=Path(path)
    if not target.parent.is_dir():
        raise PlanError('plan_output_directory','输出目录不存在。')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,delete=False) as handle:
            temp=Path(handle.name)
            json.dump(value,handle,ensure_ascii=False,allow_nan=False,indent=2)
            handle.write('\n'); handle.flush(); os.fsync(handle.fileno())
        os.link(temp,target)
    except FileExistsError as exc:
        raise PlanError('plan_output_exists','输出已存在；请用新文件名，避免覆盖已有工作。') from exc
    finally:
        if temp is not None: temp.unlink(missing_ok=True)
