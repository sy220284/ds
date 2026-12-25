"""Explicit item-scoped wardrobe planner; no outfit, identity or palette inference."""
from copy import deepcopy
import hashlib
import json
import re

KINDS = ('garment', 'footwear', 'hosiery', 'accessory')
LOCATIONS = {
    'left_ear':'左耳', 'right_ear':'右耳', 'both_ears':'双耳',
    'left_wrist':'左腕', 'right_wrist':'右腕', 'neck':'颈部', 'chest':'胸前',
    'waist':'腰部', 'hair_left':'头发左侧', 'hair_right':'头发右侧',
    'hair_front':'前额发际', 'hair_back':'后脑发束',
}
CONSTRUCTION = {
    'collar':'领型', 'sleeve':'袖型', 'waist':'腰线', 'hem':'下摆', 'skirt':'裙片',
    'closure':'开合结构', 'pocket':'口袋', 'shoe_type':'鞋型', 'toe':'鞋头',
    'sole':'鞋底', 'opening':'鞋口', 'fastening':'鞋扣鞋带', 'shaft':'靴筒', 'sock_length':'袜长',
}
GARMENT_TEXT = {'kind':'类别','finish':'表面工艺','fiber':'纤维','weave':'组织',
                'thickness':'厚度','body':'挺垂','fold_response':'褶皱响应'}
ACCESSORY_TEXT = {'label':'配饰','shape':'形状','size':'尺度','material':'基材','finish':'表面处理',
                  'attachment':'固定方式','contact':'接触关系'}
_IDENT = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\Z')

class WardrobeError(ValueError):
    def __init__(self, code, message, path='', **details):
        super().__init__(message)
        self.code, self.path, self.details = code, path, details


def _fail(message, path='', code='wardrobe_invalid', **details):
    raise WardrobeError(code, message, path, **details)


def wardrobe_options(query='', kind=None):
    """Reuse the existing catalog once; append only genuinely different definitions."""
    from .assets import load_asset_catalog, list_assets
    result = []
    for item in list_assets(load_asset_catalog()):
        axis = item.get('target','').rsplit('.', 1)[-1]
        prop = {'garment_material':'material', 'garment_finish':'finish'}.get(axis)
        if prop and isinstance(item['value'], (str, dict)):
            value = item['value']
            if isinstance(value, dict):
                value = '；'.join(f'{key}：{text}' for key,text in value.items())
            result.append({'id':item['id'], 'name':item['name'], 'kinds':['garment','footwear','hosiery'],
                           'values':{prop:value}, 'provenance':'existing_asset'})
    from .wardrobe_options import OPTIONS
    result.extend(deepcopy(OPTIONS))
    axis = next((key for key,label in CONSTRUCTION.items() if query in (key,label)), None)
    value_axis = {"面料":"material", "材质":"material", "工艺":"finish"}.get(query)
    return [x for x in result if (not kind or kind in x['kinds']) and
            (not query or (axis and axis in x['values'].get('construction',{}))
             or (value_axis and value_axis in x['values']) or query.casefold() in str(x).casefold())]


def wardrobe_schema():
    return {'kinds':list(KINDS), 'locations':dict(LOCATIONS), 'construction':dict(CONSTRUCTION),
        'request_keys':['subject','items','summary_policy'],
        'summary_policy':{'clothing':'preserve | items','ornament':'preserve | items'},
        'confirmation':'preview > reviewed.json；apply --confirm reviewed.json 只确认同一场景/计划的精确变化。',
        'item_keys':['id','kind','region','location','options','values'],
        'values':{'garment':['cut','material','pattern','colors','construction',*[key for key in GARMENT_TEXT if key!='kind']],
                  'accessory':['state','count','colors',*ACCESSORY_TEXT]},
        'palette':'colors 为局部部位 → production.look.palette 中已声明的色 ID，不另造色板。',
        'replacement':'--replace production.look.subjects.a.garments.coat.material；路径用 item ID 而非数组序号。锁定/不适用不解除。',
        'location_rule':'同一位置只对应一个配饰项目；成套配饰请在一个项目内写清，双耳占用左右耳。无耳饰只作用于双耳。',
        'example':{'subject':'a','items':[
            {'id':'coat','kind':'garment','region':'上身外层','options':['fabric-corduroy','collar-stand']},
            {'id':'shoes','kind':'footwear','region':'双脚','options':['shoe-mary-jane','fabric-canvas']},
            {'id':'watch','kind':'accessory','location':'left_wrist','options':['ornament-watch']}]}}


def _merge(target, patch, root, replace, changes, *, within=False, conflicts=None):
    for key, value in patch.items():
        path = f'{root}.{key}'
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge(target[key], value, path, replace, changes, within=within, conflicts=conflicts)
        elif key in target and target[key] != value:
            if within or (path not in replace and conflicts is None):
                _fail('同一项目属性已有不同值；请合并选择，或明确 --replace 此路径。', path,
                      code='wardrobe_conflict', before=target[key], after=value)
            if path not in replace and conflicts is not None:
                conflicts.append({'path':path,'before':deepcopy(target[key]),'after':deepcopy(value)})
            changes.append({'path':path,'before':deepcopy(target[key]),'after':deepcopy(value)})
            target[key] = deepcopy(value)
        elif key not in target:
            changes.append({'path':path,'before':None,'after':deepcopy(value)})
            target[key] = deepcopy(value)


def _protect(scene, subject, kind, patch):
    from .visual_locks import direct_lock_owner, wardrobe_property_axes

    axes = dict.fromkeys(axis for key in patch for axis in wardrobe_property_axes(kind, key))
    for axis in axes:
        for path in (f'subjects.{subject}.{axis}', f'character.{axis}' if subject=='main' else ''):
            entry = scene['fields'].get(path, {})
            owner = direct_lock_owner(scene, path)
            if owner or entry.get('status')=='not_applicable':
                _fail('对应造型字段已锁定或不适用；不通过子项目绕过。',owner or path,code='wardrobe_locked')


def plan_wardrobe(scene, request, replace=(), *, preview=False):
    from .validation.scene_validation import validate_scene
    from .look_contract import _declared_subjects
    if type(request) is not dict or set(request)-{'subject','items','summary_policy'}:
        _fail('计划格式为 {subject:"a",items:[{id:"coat",kind:"garment",region:"上身",options:["fabric-denim"]}]}。')
    checked = validate_scene(scene, strict=False)
    if not checked['ok']:
        _fail('输入场景无效，未应用任何项目。',code='wardrobe_invalid_scene',issues=checked['issues'])
    subject = request.get('subject')
    if type(subject) is not str or subject not in _declared_subjects(scene):
        _fail('subject 须绑定已声明主体，先用 draft 的 subjects 声明。','subject')
    items = request.get('items')
    if type(items) is not list or not 1 <= len(items) <= 32:
        _fail('items 需要 1–32 个显式项目。','items')
    if isinstance(replace, str) or not isinstance(replace,(list,tuple,set)) or any(type(x) is not str for x in replace):
        _fail('replace 须为明确路径列表。')
    policy=request.get('summary_policy',{})
    if type(policy) is not dict or set(policy)-{'clothing','ornament'} or any(value not in ('preserve','items') for value in policy.values()):
        _fail('summary_policy 仅支持 clothing/ornament: preserve 或 items。','summary_policy')
    result = deepcopy(scene)
    owner = result.setdefault('production',{}).setdefault('look',{}).setdefault('subjects',{}).setdefault(subject,{})
    catalog = {o['id']:o for o in wardrobe_options()}
    changes, seen, applicable_paths, conflicts = [], set(), set(), []
    for index, selection in enumerate(items):
        at = f'items.{index}'
        if type(selection) is not dict or set(selection)-{'id','kind','region','location','options','values'}:
            _fail('项目只支持 id、kind、region/location、options、values。',at)
        identity, kind = selection.get('id'), selection.get('kind')
        if type(identity) is not str or not _IDENT.fullmatch(identity) or kind not in KINDS:
            _fail('项目需要小写 id 和 kind：garment、footwear、hosiery 或 accessory。',at)
        if identity in seen:
            _fail('同批次项目 ID 不得重复；将同一项选值合并到一个项目。',at)
        seen.add(identity)
        bucket = 'accessories' if kind=='accessory' else 'garments'
        root = f'production.look.subjects.{subject}.{bucket}.{identity}'
        existing = next((x for x in owner.get(bucket,[]) if x['id']==identity), None)
        other = 'garments' if bucket=='accessories' else 'accessories'
        if any(x['id']==identity for x in owner.get(other,[])):
            _fail('同一主体的项目 ID 已用于另一类别。',root)
        if existing and existing.get('kind', 'garment') != kind and kind!='accessory':
            _fail('现有项目类别不同，请使用对应项目 ID。',root)
        patch = {}
        if kind=='accessory':
            if 'region' in selection: _fail('配饰使用 location，不使用 region。',at)
            if 'location' in selection: patch['location']=selection['location']
            location = patch.get('location', (existing or {}).get('location'))
            if type(location) is not str or location not in LOCATIONS: _fail('新配饰需明确 location；可用 wardrobe schema 查看位置。',root+'.location')
        else:
            if 'location' in selection: _fail('服装鞋袜使用 region，不使用 location。',at)
            patch['kind']=kind
            if 'region' in selection: patch['region']=selection['region']
            if not existing and not patch.get('region'): _fail('新服装鞋袜需给 region，例如 上身外层、双脚。',root+'.region')
        choices = selection.get('options',[])
        if type(choices) is not list or any(type(x) is not str for x in choices): _fail('options 须为选值 ID 数组。',at)
        if 'values' in selection and (type(selection['values']) is not dict or not selection['values']): _fail('values 须为非空属性对象。',at)
        relocating = existing is not None and any(key in selection for key in ('location','region'))
        if not choices and not selection.get('values') and not relocating:
            _fail('新项目至少选择一个 option 或填写 values；已有项目可只修改 location/region。',at)
        for option_id in choices:
            option = catalog.get(option_id)
            if option is None: _fail('未知选值；用 wardrobe list 检索。',at,option=option_id)
            if kind not in option['kinds'] or (kind=='accessory' and option.get('locations') and location not in option['locations']):
                _fail('选值与项目类别或佩戴位置不兼容。',at,option=option_id)
            _merge(patch,option['values'],root,(),[],within=True)
        explicit = selection.get('values',{})
        if any(k in explicit for k in ('id','kind','region','location')):
            _fail('id/kind/region/location 仅可在项目顶层声明。',at+'.values')
        _merge(patch,explicit,root,(),[],within=True)
        if kind=='accessory' and existing is None: patch.setdefault('state','present')
        _protect(scene,subject,kind,patch)
        target = existing if existing is not None else {'id':identity}
        start = len(changes)
        _merge(target,patch,root,set(replace),changes,conflicts=conflicts)
        if kind == 'accessory':
            _check_relocation(target, location, catalog, root)
        if existing is None: owner.setdefault(bucket,[]).append(target)
        applicable_paths.update(x['path'] for x in changes[start:])
    summary_resolution=[]
    from .wardrobe_facts import wardrobe_coverage
    covered=wardrobe_coverage(result)
    for axis,mode in policy.items():
        if mode!='items':continue
        field_path=f'subjects.{subject}.{axis}'
        if subject=='main' and field_path not in result['fields'] and f'character.{axis}' in result['fields']:
            field_path=f'character.{axis}'
        entry=result['fields'].get(field_path)
        if entry is None or entry.get('status')=='unknown':continue
        if entry.get('locked') or entry.get('status')=='not_applicable':
            _fail('逐件造型不能替换锁定或不适用的概述。',field_path,code='wardrobe_locked')
        if axis=='clothing' and field_path not in covered:
            _fail('没有可见衣装细节可替代 clothing 概述。',field_path,code='wardrobe_summary_uncovered')
        if axis=='ornament' and not owner.get('accessories'):
            _fail('没有配饰记录可替代 ornament 概述。',field_path,code='wardrobe_summary_uncovered')
        replacement={**deepcopy(entry),'status':'unknown','value':None}
        path='fields.'+field_path
        change={'path':path,'before':deepcopy(entry),'after':replacement}
        changes.append(change)
        if path not in replace:conflicts.append(deepcopy(change))
        applicable_paths.add(path)
        result['fields'][field_path]=replacement
        summary_resolution.append({'path':field_path,'before':deepcopy(entry),'source':f'production.look.subjects.{subject}','mode':'items'})
    if summary_resolution:
        from .scene_context import goal_literal_review, _contains_unquoted
        from .wardrobe_facts import visible_wardrobe
        if review:=goal_literal_review(scene,result):
            visible,_=visible_wardrobe(result)
            wearable=visible.get("subjects",{}).get(subject,{})
            # A summary can give way to exact visible item text for the same
            # owner, not to unrelated or hidden clothing or accessory text.
            def retained(path,fragment):
                axis=path.rsplit(".",1)[-1]
                bucket="garments" if axis=="clothing" else "accessories"
                keys=("cut","material","pattern","fiber","weave","finish") if axis=="clothing" else ("label","shape","material","finish","attachment")
                return any(_contains_unquoted(item.get(key),fragment)
                           for item in wearable.get(bucket,[])
                           if item.get("state")!="absent" and (axis!="clothing" or item.get("kind","garment")=="garment")
                           for key in keys)
            unresolved=[dict(row,previous_fragments=[f for f in row["previous_fragments"] if not retained(row["path"],f)])
                        for row in review["conflicts"]]
            unresolved=[row for row in unresolved if row["previous_fragments"]]
            if unresolved:
                _fail("逐件造型会移除 goal 的明确衣装或配饰描述；先用 ds revise 同时确认目标和造型，再重新预览。",
                      "goal",code="goal_context_review_required",related_path=unresolved[0]["path"],
                      conflicts=unresolved,next_action="revise_goal_or_field_explicitly")
    if unused := set(replace)-applicable_paths:
        _fail('替换路径未实际修改；检查项目 ID 与属性路径。',code='wardrobe_unused_replace',paths=sorted(unused))
    checked = validate_scene(result,strict=False)
    if not checked['ok']:
        _fail('组合存在无效或冲突的规格，未返回部分结果。',code='wardrobe_invalid_result',issues=checked['issues'])
    if conflicts and not preview:
        _fail('发现多处已有值变化；先 wardrobe preview 一次查看，再用 apply --confirm 审阅文件确认全部明确变化。',
              conflicts[0]['path'],code='wardrobe_conflict',conflicts=conflicts,
              replace_paths=[x['path'] for x in conflicts])
    overwrite_paths=sorted(x['path'] for x in changes if x['before'] is not None)
    warnings=[]
    for axis in ('clothing','ornament'):
        path=f'subjects.{subject}.{axis}'
        entry=scene['fields'].get(path,{})
        if policy.get(axis)!='items' and entry.get('status') in ('specified','inherited','variable') and entry.get('value'):
            warnings.append({'severity':'warning','code':'WARDROBE_SUMMARY_REVIEW','path':path,
                'message':'旧造型概述与逐件项目同时存在；核对是否为内外层关系或过时描述。未覆盖原文字。',
                'existing':deepcopy(entry['value'])})
    from .wardrobe_facts import visible_wardrobe
    _, omitted=visible_wardrobe(result)
    return {'ok':True,'needs_confirmation':bool(conflicts),'scene':result,'changes':changes,
        'conflicts':conflicts,'warnings':warnings,'summary_resolution':summary_resolution,'omitted_from_prompt':omitted,
        'confirmation':{'version':1,'scene_sha256':_digest(scene),'request_sha256':_digest(request),
                        'replace_paths':overwrite_paths},
        'review':['只确认 changes 列出的项目属性；锁定、不适用与其他主体保持不变。',
                  '逐件数据用于画内造型；画外项目保存在场景，不要求重复填写概述、材质或纹理。']}


def _digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()


def _check_relocation(existing, location, catalog, root):
    # Reuse only an exact catalog label match. Never guess an arbitrary accessory's kind.
    for option in catalog.values():
        label=option.get('values',{}).get('label')
        if label and label==existing.get('label') and option.get('locations') and location not in option['locations']:
            _fail('该配饰与新佩戴位置不兼容；位置修改不会把手表变成项链。',root+'.location',option=option['id'])


def preview_wardrobe(scene, request, replace=()):
    return plan_wardrobe(scene,request,replace,preview=True)


def confirm_wardrobe(scene, request, reviewed):
    if type(reviewed) is not dict or type(reviewed.get('confirmation')) is not dict:
        _fail('请传入本次 wardrobe preview 的完整 JSON。',code='wardrobe_confirmation_invalid')
    current=preview_wardrobe(scene,request)
    if reviewed['confirmation']!=current['confirmation'] or reviewed.get('changes')!=current['changes']:
        _fail('场景、计划或审阅范围已变化；重新 preview 后再确认。',code='wardrobe_confirmation_stale')
    return plan_wardrobe(scene,request,current['confirmation']['replace_paths'])
