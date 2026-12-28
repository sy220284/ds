"""Opt-in outfit suggestions for a declared actor, never a wardrobe default.

Only bounded, named authored cues are used. Recommendations are alternative
explicit wardrobe plans, dry-run by the existing item planner and independently
checked for delivery. No identity, outfit asset, scene prop, or action is added
to the source scene.
"""
from __future__ import annotations

from copy import deepcopy
import re

from .wardrobe_items import WardrobeError, preview_wardrobe, _digest
from .wardrobe_controls import WARDROBE_AXES
from .visual_locks import direct_lock_owner, reference_binding_rows
from .core.literal_text import _unquoted_characters
from .look_contract import _declared_subjects

_ACTIVE = {'specified', 'inherited', 'variable'}
# Finite affirmative vocabulary, not a semantic classifier or weather report.
_CUES = {
    'location': {'indoor': ('室内','屋内','房间内','书房内'),
                 'outdoor': ('室外','户外','露天','天台','楼顶','屋顶','室外草地')},
    'weather': {'rain': ('降雨','下雨','雨天','小雨','中雨','大雨','阵雨','细雨','雨夜'),
                'sun': ('晴天','晴朗','晴空','阳光明媚'),
                'snow': ('雪天','降雪','下雪'),
                'cloudy': ('阴天','多云','阴云')},
    'season': {'spring': ('春季','春天'), 'summer': ('夏季','夏天','盛夏'),
               'autumn': ('秋季','秋天'), 'winter': ('冬季','冬天','寒冬')},
    'temperature': {'hot': ('炎热','酷暑','闷热'), 'cold': ('寒冷','严寒','低温'),
                    'temperate': ('温和气温','气温适中')},
    'activity': {'reading': ('阅读','读书','看书'), 'walking': ('步行','走路','行走'),
                 'standing': ('站立','站姿'), 'seated': ('坐姿','坐着','坐在'),
                 'active': ('跑步','奔跑','正在运动'), 'work': ('办公','正在工作')},
    'dress_code': {'formal': ('正式场合','商务肖像','正式着装','正装要求','正式肖像','正式宴会'),
                   'casual': ('日常便装','休闲着装','休闲穿搭')},
    'time_of_day': {'morning': ('清晨','早晨','黎明'), 'day': ('正午','中午','上午','午后','白天','下午'),
                    'dusk': ('傍晚','黄昏','暮色'), 'night': ('夜晚','夜间','深夜')},
    'wind': {'windy': ('大风','有风','强风','刮风','阵风'), 'still': ('无风','风静')},
}
# Finite source scope/polarity rules. A denied cue is a constraint, never
# evidence for its opposite. Questions, alternatives, and external imagery
# are not authored positive or negative scene facts. Keep punctuation until
# the question decision has been made, then use clause boundaries.
_UNCERTAIN_SCOPE = ('不要','避免','禁止','不适合','无需','不需要','如果','可能','或许','或者',
                    '曾经','参考','假设','候选','备选','窗外','远处','背景','倒影','屏幕','海报','照片','画像','画中')
_QUESTIONS = ('吗','么','是否','是不是','要不要','还是')
_NEGATIVE_CONTEXT = ('不在','不是','并非','并不','没有','没','不穿','未下雨','无雨','而非','非正式')
_NEGATIVE_PREFIX = re.compile(r'(?:并非|并不是|不是|非|并没有|没有|没|并不|不|未曾|未|无|而非)(?:\s*(?:在|处于|是|会|再|有|正在|进行))*\s*$')
_DOUBLE_NEGATIVE = re.compile(r'(?:并非|不是|并不是|并不|没有|非)\s*(?:不|未|无|没有|没|非)')
# A few unambiguous denied forms have no registered positive counterpart.
# Recognize only clause-tail aliases; never turn bare 雨/冷/热 into
# positive cues or read 无雨衣 as a weather exclusion.
_EXCLUSION_TAILS = {
    'weather': {'无雨':'rain'},
    'temperature': {'不冷':'cold','不热':'hot'},
}


def _obj(value):
    return value if isinstance(value, dict) else {}


def _value(fields, path):
    entry = _obj(fields.get(path))
    return entry.get('value') if entry.get('status') in _ACTIVE else None


def _text(value):
    if isinstance(value, str):
        return value
    return _obj(value).get('description')


def _literal_cues(value, vocabulary, *, axis):
    value = _text(value)
    if not isinstance(value, str) or len(value) > 16000:
        return []
    view = ['\uffff'] * len(value)
    for i, char in _unquoted_characters(value):
        view[i] = char
    # Longest exact registered phrase first; a shorter substring cannot
    # accidentally bypass the polarity of the longer authored cue.
    words={word:key for key, choices in vocabulary.items() for word in choices}
    pattern=re.compile('|'.join(re.escape(word) for word in sorted(words,key=len,reverse=True)))
    result=[]
    for sentence in re.finditer(r'([^。；;！？!?\n]+)([。；;！？!?\n]?)', ''.join(view)):
        text, terminal=sentence.groups()
        if terminal in ('？','?') or any(marker in text for marker in _QUESTIONS):
            continue
        for clause in re.split(r'[，,]', text):
            if any(marker in clause for marker in _UNCERTAIN_SCOPE) or _DOUBLE_NEGATIVE.search(clause):
                continue
            matches=list(pattern.finditer(clause))
            negative=[(match,prefix) for match in matches
                      if (prefix:=_NEGATIVE_PREFIX.search(clause[:match.start()]))]
            # Without punctuation separating the negative from another cue,
            # treat the latter's scope as unresolved rather than affirming it.
            aliases=[(key,alias,'authored_exclusion_cue') for alias,key in _EXCLUSION_TAILS.get(axis,{}).items()
                     if clause.rstrip().endswith(alias)]
            if negative or aliases:
                candidates=[(words[m.group()],prefix.group()+m.group(),'authored_exclusion_cue') for m,prefix in negative]+aliases
            elif any(marker in clause for marker in _NEGATIVE_CONTEXT):
                continue
            else:
                candidates=[(words[m.group()],m.group(),'authored_literal_cue') for m in matches]
            for candidate in candidates:
                if candidate not in result:
                    result.append(candidate)
    return result


def _reason(code, path, message, **details):
    return {'code':code, 'path':path, 'message':message, **details}


def wardrobe_context_schema():
    return {axis: list(values) for axis, values in _CUES.items()}


def _selected_context(request):
    if request is None:
        return {}
    if type(request) is not dict or request.keys()-_CUES.keys():
        raise WardrobeError('wardrobe_invalid_context','上下文仅接受登记的可选字段。','context',
                            allowed=wardrobe_context_schema())
    normalized={}
    for axis, value in request.items():
        vocabulary=_CUES[axis]
        choice=next((key for key, words in vocabulary.items() if value==key or value in words),None) if isinstance(value,str) else None
        if choice is None:
            raise WardrobeError('wardrobe_invalid_context','请选择明确离散上下文值；未知时省略，不猜测。','context.'+axis,
                                allowed=list(vocabulary))
        normalized[axis]=choice
    return normalized


def _subject_paths(scene, subject, axis):
    paths=[f'subjects.{subject}.{axis}']
    if subject=='main':
        paths.append(f'character.{axis}')
    return paths


def _context(scene, subject, selected):
    fields=scene['fields']; goal=scene.get('goal'); env=_obj(_obj(_obj(scene.get('production')).get('look')).get('environment'))
    common=[('fields.scene.value',_value(fields,'scene')),('goal',goal)]
    weather=[('fields.weather.value',_value(fields,'weather')),('production.look.environment.weather',env.get('weather'))]
    actor=[('fields.'+path+'.value',_value(fields,path)) for axis in ('action','pose') for path in _subject_paths(scene,subject,axis)]
    if len(_declared_subjects(scene))==1:actor.append(('goal',goal))
    sources={
        'location':common, 'weather':weather+common, 'season':common+weather,
        'temperature':weather+common, 'activity':actor,
        'dress_code':[('fields.style.value',_value(fields,'style'))]+common,
        'time_of_day':[('fields.time_of_day.value',_value(fields,'time_of_day')),('production.look.environment.time',env.get('time'))],
        'wind':weather+common,
    }
    facts={}; reasons=[]; contradictions=[]
    for axis, vocabulary in _CUES.items():
        rows=[{'value':key,'source':path,'cue':cue,'kind':kind}
              for path,value in sources[axis] for key,cue,kind in _literal_cues(value,vocabulary,axis=axis)]
        if axis=='wind':
            state=_obj(env.get('wind')).get('state')
            if state in ('present','still'):
                rows.append({'value':'windy' if state=='present' else 'still','source':'production.look.environment.wind.state','cue':state,'kind':'typed_authored'})
        excluded={row['value'] for row in rows if row['kind']=='authored_exclusion_cue'}
        known={row['value'] for row in rows if row['kind']!='authored_exclusion_cue'}
        conflicting=known&excluded
        if conflicting:
            reasons.append(_reason('WARDROBE_CONTEXT_REVIEW','context.'+axis,'同一事实同时被明确声明与否定，需核对原场景。',authored_values=sorted(known),excluded_values=sorted(excluded)))
        known-=excluded
        # A seated/standing pose can coexist with a concrete reading or work
        # activity. Never let a posture erase the actual named activity.
        if axis=='activity' and len(known-{'standing','seated'})==1:
            known=known-{'standing','seated'}
        if axis in selected:
            value=selected[axis]
            if value in excluded:
                contradictions.append(_reason('WARDROBE_CONTEXT_CONFLICT','context.'+axis,'显式新选择与原场景明确排除的事实冲突，不覆盖作者限制。',
                                              selected=value,excluded_values=sorted(excluded)))
            elif known and (known-{value}) and not (axis=='activity' and known<={'standing','seated'} and value in ('reading','work')):
                contradictions.append(_reason('WARDROBE_CONTEXT_CONFLICT','context.'+axis,'显式新选择与原场景明确线索不符，不覆盖作者事实。',
                                              selected=value,authored_values=sorted(known)))
            rows.append({'value':value,'source':'context.'+axis,'cue':value,'kind':'author_selected'})
            facts[axis]={'value':value if value not in excluded and (not known-{value} or value in known or (axis=='activity' and known<={'standing','seated'})) else None,
                         'status':'selected','evidence':rows}
        elif len(known)==1 and not conflicting:
            facts[axis]={'value':next(iter(known)),'status':'recognized','evidence':rows}
        else:
            facts[axis]={'value':None,'status':'ambiguous' if known or conflicting else 'unknown','evidence':rows}
            if len(known)>1 and axis!='time_of_day':
                reasons.append(_reason('WARDROBE_CONTEXT_REVIEW','context.'+axis,'同一上下文有不同明确线索，需复核后选择。',
                                       authored_values=sorted(known)))
        if excluded:
            facts[axis]['excluded_values']=sorted(excluded)
    return facts,reasons,contradictions


def _existing_guard(scene,subject):
    fields=scene['fields']
    # Explicit locks and coherence fixed paths take priority over options.
    clothing=_subject_paths(scene,subject,'clothing')
    for path in clothing:
        owner=direct_lock_owner(scene,path)
        if owner or _obj(fields.get(path)).get('status')=='not_applicable':
            return 'disabled',_reason('WARDROBE_LOCKED',owner or path,'服装已锁定或不适用，不推荐替换。')
        if _value(fields,path) is not None:
            return 'preserved',_reason('WARDROBE_EXISTING_CLOTHING',path,'已有明确服装，保持原值；不自动改穿搭。')
    wardrobe=_obj(_obj(_obj(_obj(scene.get('production')).get('look')).get('subjects')).get(subject))
    if wardrobe.get('garments'):
        return 'preserved',_reason('WARDROBE_EXISTING_ITEMS',f'production.look.subjects.{subject}.garments','已有逐件服装，不擅自增加内外层或改款。')
    # A supplied narrower visual fact is a constraint, not permission to infer
    # its missing garments. Ornament is independent because no accessories are proposed.
    for axis in WARDROBE_AXES:
        if axis=='ornament':continue
        for path in _subject_paths(scene,subject,axis):
            owner=direct_lock_owner(scene,path)
            if owner or _obj(fields.get(path)).get('status')=='not_applicable':
                return 'disabled',_reason('WARDROBE_LOCKED',owner or path,'已有受保护服装属性，不通过逐件建议绕开。')
            if _value(fields,path) is not None:
                return 'conditional',_reason('WARDROBE_EXISTING_AXIS',path,'已有独立服装事实；先明确如何与逐件计划对应，不推断其组合。')
    bindings=list(reference_binding_rows(scene))
    for index, ref in enumerate(scene.get('refs',[])):
        bound_actors={actor for rid,actor,_,_ in bindings if rid==ref['id']}
        if bound_actors and subject not in bound_actors:
            continue  # The explicit owner, never an inference about a reference image.
        clothing_ref=ref.get('role')=='clothing'
        unexplained_edit=ref.get('role')=='edit_base' and not bound_actors
        if (clothing_ref or unexplained_edit) and ref.get('subject') in (None,subject):
            return 'conditional',_reason('WARDROBE_REFERENCE_REVIEW',f'refs[{index}]','已有服装参考；未检查参考图，不另设造型。',reference_id=ref['id'])
    for rid,actor,ref,binding in bindings:
        if actor==subject and 'clothing' in binding.get('parts',[]):
            return 'conditional',_reason('WARDROBE_REFERENCE_REVIEW','production.reference_bindings','已有明确服装参考绑定；不猜图中服装。',reference_id=rid)
    # Reuse the existing finite intent parser for explicitly given clothing
    # in single-person goals; never apply its inferred/default identity.
    from .intent_planner import _parse_text, _owners, MAX_TEXT, _GARMENT_TERM
    goal=scene.get('goal','')
    if isinstance(goal,str) and len(goal)<=MAX_TEXT:
        parsed=_parse_text(goal,_owners(scene))
        explicit=[row for path,row in parsed['fields'].items() if path in clothing and row.get('value') not in ('自由搭配','待定','未指定','服装待定')]
        negative=parsed['fields'].get('negative',{}).get('value')
        if explicit or any(c.get('path') in clothing for c in parsed['conflicts']) or (isinstance(negative,str) and re.search(_GARMENT_TERM,negative)):
            return 'conditional',_reason('WARDROBE_GOAL_REVIEW','goal','目标已有明确服装选择或限制；先同步到原服装字段，不另猜穿搭。')
        if len(_owners(scene))>1:
            possible=_parse_text(goal,[subject])['fields'].get(f'subjects.{subject}.clothing')
            if possible and possible.get('value') not in ('自由搭配','待定','未指定','服装待定'):
                return 'conditional',_reason('WARDROBE_GOAL_REVIEW','goal','多人目标已有衣装线索，归属尚未明确；不把同一服装自动指派给所选人物。')
    elif len(goal)>MAX_TEXT:
        return 'conditional',_reason('WARDROBE_GOAL_REVIEW','goal','目标超出有限语义检查范围；需先确认没有既有服装约束。')
    return None,None


def _thermal_context(facts):
    """Shared explicit temperature, season fallback and author exclusions."""
    temperature=facts["temperature"]["value"]
    season=facts["season"]["value"]
    excluded=facts["temperature"].get("excluded_values",[])
    if temperature in ("cold","hot"):
        return temperature,"temperature"
    if temperature is None:
        if season=="winter" and "cold" not in excluded:
            return "cold","season"
        if season=="summer" and "hot" not in excluded:
            return "hot","season"
    return None,None


def automatic_wardrobe_cue(scene, subject, context):
    """Read-time visual design for an omitted outfit, not an item plan.

    Reuse the opt-in recommendation's authored-context/ownership boundary.
    Choose surface behavior, visible cut and color role, not particular
    garments, accessories, wearer attributes or unproved weather. The
    model-facing proposal does not become a stored clothing fact.
    """
    if not context:
        return None
    fields=scene["fields"]
    production=_obj(scene.get("production"))
    if (scene.get("refs") or any(production.get(k) for k in ("look","cast","reference_edits","blocking","timeline"))
            or any(path in fields for axis in ("clothing",*WARDROBE_AXES)
                   for path in _subject_paths(scene,subject,axis)
                   if axis!="ornament" or fields.get(path,{}).get("source")!="default:atlas-quality-v1"
                   or direct_lock_owner(scene,path))):
        return None
    # Explicit negatives, protected style/palette/depth controls and prior
    # appearance directions are not permissions to design a new outfit.
    # Deliberate unknown/N/A rows are author controls too.
    if "negative" in fields or direct_lock_owner(scene,"scene"):
        return None
    for path in ("style","palette","grading","depth","aesthetics","background","texture","material"):
        row=fields.get(path,{})
        internal_direction=(path in ("style","aesthetics") and row.get("source")=="direction:natural-snapshot"
                            and not row.get("locked"))
        if ((path in fields and row.get("source") not in ("default:atlas-quality-v1","direction:natural-snapshot"))
                or direct_lock_owner(scene,path) and not internal_direction):
            return None
    from .composition_policy import palette_author_facts
    if any(palette_author_facts(scene).values()) or _existing_guard(scene,subject)[0]:
        return None
    # Multiple known main locations may imply different wardrobe contexts;
    # don't arbitrarily select an indoor/outdoor interpretation.
    if len({part["kind"] for part in context.get("components",[])
            if part.get("role")=="main_location"})>1:
        return None
    facts, uncertain, contradictions = _context(scene,subject,{})
    if uncertain or contradictions:
        return None
    values={key:row["value"] for key,row in facts.items()}
    if values["dress_code"]:
        return None
    kind=context["kind"]
    thermal, thermal_axis = _thermal_context(facts)
    used=()
    if values["location"]=="outdoor" and values["weather"] in ("rain","snow"):
        used=("location","weather")
        surface=("低光泽细织面外层，细密织纹在受光区可辨，衣缘收束并留出活动余量"
                 if values["weather"]=="rain" else
                 "有结构的细密织面外层，衣片与衣缘保有清楚厚薄层次")
        color="以低到中饱和度的连贯中深色为主，服装与环境亮区保持明度差"
    elif values["location"]=="outdoor" and thermal:
        used=("location",thermal_axis)
        if thermal=="cold":
            surface="有厚薄层次的细密绒面织物，衣缘与领肩结构清楚"
            color="以中深主色配合明度略浅的可见领肩衣料，人物轮廓不融入环境亮区"
        else:
            surface="轻薄不透明织面，衣料自然垂落，保留细密织纹而不显厚重"
            color="以中明度自然色面承接开敞环境光，与背景交界保持清楚明度差"
        if values["activity"]=="active":
            used+=("activity",)
            surface+="，肩肘保留活动余量，衣面随动作形成自然细褶"
    elif values["activity"]=="active":
        used=("activity",)
        surface="有弹性的织物，肩肘留出活动余量，衣面沿动作形成自然张力与细褶"
        color="以连续的中饱和色块勾勒体态，不让零碎纹样干扰动作方向"
    elif values["activity"]=="reading":
        used=("activity",)
        surface="柔软细织面，衣袖边缘利落，避免遮挡阅读动作"
        color="以低饱和中性色为主，织纹与周围细节保持不同尺度"
    elif kind in ("garden","flower_garden","greenhouse","bamboo"):
        surface="柔软哑光织物，保留可辨的自然褶纹"
        color="以中明度低饱和的连贯衣料色面与邻近植被形成明度差，避免细碎纹样和枝叶竞争"
    elif kind in ("coast","lake"):
        surface="自然垂坠的低光泽织面，保留受光侧的连续褶纹"
        color="以中深色作连续衣面主色，适中饱和度，在水面亮区前保持清楚轮廓"
    elif kind=="snow":
        surface="有结构的哑光织面，织纹和衣缘在受光区可辨"
        color="以中深中性色组成完整服装轮廓，与雪面连续亮色分离"
    elif kind in ("record_shop","library","cafe"):
        surface="柔软细针织，细密线圈与自然褶纹相连"
        carrier="陈列" if kind=="record_shop" else "室内已有结构"
        color=f"以低饱和中性色为主，避免衣面纹样与{carrier}的细节竞争"
    elif kind in ("street","architecture","gate","bridge","facade","museum"):
        surface="肩袖结构清楚的低光泽细织面，衣片平整而留有自然折痕"
        carrier="既有通行空间" if kind=="street" else "既有建筑结构"
        color=f"以中低饱和连续色块组织衣面，让人物轮廓与{carrier}的结构分离"
    else:
        return None
    rows=[row for axis in used for row in facts[axis]["evidence"]
          if row["kind"]!="authored_exclusion_cue" and row["value"]==values[axis]]
    # The callers render this as a single scene/material/color relationship,
    # never as a new explicit item or full-frame color plan.
    return {"cue":f"衣装采用{surface}；{color}。",
            "observation":"核对可见衣料纹理、轮廓和背景色块的主次关系，已声明的衣装与动作是否保持。",
            "evidence":rows}


def _item(identity, region, cut, material, *, options=(), construction=None, kind='garment'):
    values={'cut':cut}
    if construction:values['construction']=construction
    return {'id':'rec-'+identity,'kind':kind,'region':region,'options':[material,*options],'values':values}


def _top(cut,material,collar=None):
    return _item('top','上身内层',cut,material,construction={'collar':collar} if collar else None)


def _outer(cut,material,options=()):
    return _item('outer','上身外层',cut,material,options=options,construction={'closure':'完整前襟，开合和衣缘结构清楚'})


def _trousers(cut,material):
    return _item('trousers','下身',cut,material)


def _shoes(cut,material,options=()):
    return _item('shoes','双脚',cut,material,kind='footwear',options=(*options,'shoe-detail-sole-rubber'))


def _choices(facts):
    """A small coordinated recipe table assembled from registered material/fit options."""
    v={k:f['value'] for k,f in facts.items()}
    formal=v['dress_code']=='formal'; outdoor=v['location']=='outdoor'
    thermal,_ = _thermal_context(facts)
    cold=thermal=='cold'; warm=thermal=='hot'
    shirt='pw-material-cotton-poplin'; linen='pw-material-linen-slub'
    smooth='pw-material-lyocell-twill'; wool='pw-material-worsted-herringbone'
    shell='pw-material-laminated-shell'; knit='pw-material-rib-knit-recovery'
    shoe_plain=_shoes('简洁闭口平底鞋','pw-material-fine-grain-leather')
    rows=[]
    def add(identity,title,why,items):
        items=deepcopy(items)
        if not any(item['region']=='上身外层' for item in items):
            for item in items:
                if item['region']=='上身内层':item['region']='上身'
        rows.append((identity,title,why,items))
    if outdoor and v['weather'] in ('rain','snow'):
        family='rain' if v['weather']=='rain' else 'snow'
        inner=(_top('端正长袖内搭衬衣',shirt) if formal else _top('完整不透明长袖内搭',knit if cold else shirt))
        layer='pw-material-laminated-shell' if family=='snow' else 'pw-material-ripstop-matte'
        pants=_trousers('挺顺直筒长裤' if formal else '活动余量明确的直筒长裤',wool if cold or formal else smooth)
        shoes=_shoes('闭口短靴或低帮包覆鞋','pw-material-coated-imitation-leather',('shoe-ankle-boot',))
        add(family+'-shell','复合壳外套与完整内搭','已有湿天气与室外；外层、内搭、裤装分工，衣缘不遮手部。仅表达材质观感，不承诺防水或防滑等级。',
            [_outer('有完整前襟的'+('带轻薄夹层的' if cold or family=='snow' else '轻量')+'外套',shell,('collar-stand',)),inner,pants,shoes])
        add(family+'-layer','分层闭合外套与直筒裤','另一个可调层次，贴身层不透明，外套轮廓收束，不增加雨伞等道具。',
            [_outer('整洁前开合'+('保留夹层和窄接缝的外套' if cold or family=='snow' else '细织面外套'),layer,('collar-stand',)),
             _top('自然直身长袖内层',shirt if warm or formal else ('pw-material-spacer-knit' if cold or family=='snow' else knit)),pants,shoes])
    elif formal:
        family='formal'
        cloth=linen if warm and outdoor else wool
        add('formal-tailored','整洁有结构的外套组合','明确正式视觉方向：清楚领口、连续衣片和一致裤线；不按年龄或性别分配款式。',
            [_outer('简洁有结构的西式外套，薄不透明里料仅随外片衣缘可见' if not warm else '简洁轻薄有结构的西式外套，不加厚填充',cloth),_top('整洁有领衬衣',shirt),_trousers('稳挺直筒长裤',cloth),shoe_plain])
        add('formal-shirt','克制的衬衣与精纺长裤','另一种正式程度克制的方案，以平整衣面和清晰轮廓保持端正。',
            [_top('有领长袖衬衣，袖口整洁',shirt,'简洁翻领'),_trousers('压线直筒长裤',cloth),shoe_plain])
    elif outdoor and cold:
        family='cold'
        for identity,title,material in [('cold-quilt','可见绗缝外层','pw-material-quilted-loft'),('cold-wool','有支撑的呢料外层','pw-material-brushed-wool')]:
            add(identity,title,'明确冷/冬季的户外环境；外层、内搭与完整裤鞋配合，未知实际体感不声称保暖等级。',
                [_outer('有完整前襟的保暖层次外套',material),_top('包覆式针织上衣',knit),_trousers('完整直筒长裤',wool),shoe_plain])
    elif outdoor and v['wind']=='windy':
        family='wind'
        add('wind-ripstop','闭合细织面外层','已有明确户外风况；收束衣缘和完整内层，保留视觉结构，不猜测风速或布料飞扬。',
            [_outer('简洁闭合式轻外套','pw-material-ripstop-matte',('collar-stand',)),
             _top('不透明整洁长袖内搭',shirt),_trousers('自然直筒长裤',smooth),shoe_plain])
        add('wind-canvas','稳挺外层与长裤','另一个较稳定的外形；不增加飘动饰物、围巾或新的动作。',
            [_outer('肩袖清晰、前襟完整的短外套','fabric-canvas'),
             _top('轻量舒展内搭',knit),_trousers('直身完整长裤',smooth),shoe_plain])
    elif outdoor and v['weather']=='sun' and v['activity']!='active':
        family='sun'
        add('sun-cotton','清爽棉布长袖组合','室外晴天；有覆盖的轻便廓形，透气织面观感，不依照晴天擅定实际温度。',
            [_top('不透明棉质长袖衬衣，袖口利落',shirt,'自然翻领'),_trousers('活动余量明确的直筒长裤',linen if warm else smooth),shoe_plain])
        add('sun-seersucker','轻松起伏织面组合','另一种舒展轮廓和低光泽织面，避开无依据的厚重或过度露肤。',
            [_top('宽松但袖型明确的上衣','fabric-seersucker'),_trousers('完整直身长裤',smooth),
             _shoes('闭口轻便系带鞋','fabric-canvas',('shoe-canvas-sneaker',))])
    elif v['activity']=='active':
        family='movement'
        add('movement-knit','可活动针织与轻便鞋','明确正在运动；留出肩肘膝活动量，使用非贴身剪裁，不增加运动器材。',
            [_top('不透明直身针织上衣，肩肘有活动余量',knit),_trousers('有膝部活动余量的长裤',smooth),
             _shoes('闭口低帮运动鞋','fabric-shoe-mesh',('shoe-sport',))])
        add('movement-woven','细织面运动组合','另一种低光泽的织面层次，保留袖口与下摆控制；不推断运动项目或制服。',
            [_top('有活动余量的长袖细织面上衣','pw-material-ripstop-matte'),_trousers('自然直身活动裤','pw-material-polyester-filament'),
             _shoes('闭口系带运动鞋','pw-material-fine-grain-leather',('shoe-sport',))])
    elif v['activity']=='reading':
        family='reading'
        add('reading-shirt','干净衬衣与柔垂长裤','已有阅读活动；袖口整洁，领肩和手部关系清楚，不另加书或桌椅。',
            [_top('有领长袖衬衣，袖口不拖手',shirt),_trousers('自然垂顺的直筒长裤',smooth),shoe_plain])
        add('reading-knit','针织上衣与简洁裤装','另一种放松但不遮手的阅读观感，选择已有细针织材质；不把冬季等同室内低温。',
            [_top('清楚肩线的柔软针织上衣',knit),_trousers('整洁舒展直筒长裤',smooth),shoe_plain])
        if cold:
            rows[1][3][0]['region']='上身内层'
            rows[1][3].insert(0,_outer('可调开合的薄开衫',knit))
    else:
        family='neutral'
        add('neutral-shirt','中性棉布基本层','不假定职业、性别、身份或温度；保持完整、可活动的日常服装。',
            [_top('自然直身长袖上衣',shirt),_trousers('完整直筒长裤',smooth),shoe_plain])
        add('neutral-knit','柔软针织基本层','低调不同织面，不增加配饰或情节。',
            [_top('肩袖结构清楚的针织上衣',knit),_trousers('整洁长裤',smooth),shoe_plain])
    return family,rows


def _preview(scene,subject,items):
    """Reuse the canonical planner and its exact visible-item projection once more
    if an authored crop omits any proposed items. Never mutate the input."""
    wardrobe=_obj(_obj(_obj(_obj(scene.get('production')).get('look')).get('subjects')).get(subject))
    used={item['id'] for item in wardrobe.get('accessories',[])}
    items=deepcopy(items)
    for item in items:
        identity=item['id']; suffix=2
        while item['id'] in used:
            item['id']=f'{identity}-{suffix}';suffix+=1
        used.add(item['id'])
    plan={'subject':subject,'items':items}
    preview=preview_wardrobe(scene,plan)
    root=f'production.look.subjects.{subject}.garments.'
    hidden={r['path'][len(root):] for r in preview['omitted_from_prompt'] if r['path'].startswith(root)}
    if hidden:
        plan['items']=[item for item in plan['items'] if item['id'] not in hidden]
        if not any(item['kind']=='garment' for item in plan['items']):
            return None,None,sorted(hidden)
        preview=preview_wardrobe(scene,plan)
    return plan,preview,sorted(hidden)


def recommend_wardrobe(scene, *, subject=None, context=None):
    chosen=_selected_context(context)
    from .validation.scene_validation import validate_scene
    checked=validate_scene(scene,strict=False)
    base={'schema_version':1,'scope':'authored_specification_only','actual_image':'not_inspected','applied':False,
          'subject':subject,'context':{},'selected_context':chosen,'context_schema':wardrobe_context_schema(),
          'candidates':[],'reasons':[]}
    def finish(status,reasons,**extra):
        return {**base,**extra,'status':status,'reasons':reasons}
    if not checked['ok']:
        return finish('disabled',[r for r in checked['issues'] if r['severity']=='error'])
    base['source_sha256']=_digest(scene)
    actors=_declared_subjects(scene);base['subjects']=sorted(actors)
    if not actors:
        return finish('disabled',[_reason('WARDROBE_NO_SUBJECT','fields','无人场景不推荐衣装，不新增主体。')])
    if subject is None:
        if len(actors)!=1:
            return finish('conditional',[_reason('WARDROBE_SUBJECT_REQUIRED','subject','多人请明确选择一个已经声明的主体。')])
        subject=next(iter(actors))
    if type(subject) is not str or subject not in actors:
        return finish('disabled',[_reason('WARDROBE_SUBJECT_UNKNOWN','subject','只允许已声明主体 ID。')])
    base['subject']=subject
    if (existing:=_existing_guard(scene,subject))[0]:
        status,reason=existing
        return finish(status,[reason])
    facts,uncertain,contradictions=_context(scene,subject,chosen)
    base['context']=facts
    if contradictions:
        return finish('disabled',contradictions)
    family,recipes=_choices(facts)
    base['family']=family
    assumptions=[]
    if facts['location']['value'] is None:
        uncertain.append(_reason('WARDROBE_CONTEXT_REQUIRED','context.location','室内/室外未明确；先查看中性候选，补充实际地点后再确认。'))
    if facts['location']['value']=='outdoor' and facts['weather']['value'] is None:
        uncertain.append(_reason('WARDROBE_CONTEXT_REQUIRED','context.weather','户外天气未明确；不假定晴、雨或雪。'))
    for axis, note in (
        ('season','季节未明确，采用可调基本层，不默认炎热或寒冷。'),
        ('temperature','未声明实际温度；层次仅视觉规格，不承诺保暖、防水等性能。'),
        ('activity','具体活动未明确；服装仅为中性活动余量，不新设动作。'),
        ('dress_code','未指定礼仪着装要求；不推断制服、职业或角色。'),
        ('time_of_day','时段未明确；不由昼夜推算气温。'),
    ):
        if facts[axis]['value'] is None:assumptions.append(note)
    if facts['time_of_day']['value'] is not None:
        assumptions.append('已记录声明时段；不由时段推定温度、礼仪或职业。')
    if facts['activity']['value']=='active' and facts['dress_code']['value']=='formal':
        uncertain.append(_reason('WARDROBE_CONTEXT_REVIEW','context.activity','运动与正式着装方向同时明确；请先确认实际活动及造型优先级。'))
    assumptions.append('不从整体色板猜衣服部位颜色，不改变原色板、身份、活动、场景或参考图。')
    candidates=[]; failures=[]
    from .compiler import compile_scene
    from .frame_coordination import require_coordination, coordination_status
    for identity,title,why,items in recipes:
        try:
            plan,preview,hidden=_preview(scene,subject,items)
        except WardrobeError as exc:
            failures.append(_reason(exc.code,exc.path,str(exc),details=exc.details))
            continue
        if plan is None:
            failures.append(_reason('WARDROBE_OUTSIDE_FRAME_SCOPE','fields.framing','当前画内没有可见服装项目，不生成画外衣装。'))
            continue
        if preview['needs_confirmation'] or preview['conflicts']:
            failures.append(_reason('WARDROBE_EXISTING_ITEMS','production.look','项目候选会触及已有作者内容，未返回替换建议。'))
            continue
        delivery=compile_scene(preview['scene'],delivery=True)
        # Match the actual delivery entry point. Structural success alone can
        # leave a harmony/priority review which --require-coordination blocks.
        admitted=require_coordination(delivery)
        status=delivery['coordination_status']
        coordination_ready=admitted['ok'] and status=='ready'
        issues=[row for row in admitted['issues'] if row['severity']=='error'
                or (status=='needs_review' and coordination_status([row])=='needs_review')]
        ready=not uncertain and delivery['ok'] and coordination_ready
        candidate={'id':identity,'title':title,'status':'ready' if ready else 'conditional',
                   'reason':why,'assumptions':deepcopy(assumptions),'plan':plan,
                   'preview':{k:preview[k] for k in ('confirmation','changes','warnings','omitted_from_prompt')},
                   'excluded_by_framing':hidden,
                   'validation':{'strict_delivery':delivery['ok'],'coordination':coordination_ready,'coordination_status':status,'issues':issues},
                   'next_command':['ds','wardrobe','preview','SCENE','--plan','PLAN.json','--json'],
                   'apply_command':['ds','wardrobe','apply','SCENE','--plan','PLAN.json','--confirm','PREVIEW.json','--json'] if ready else None}
        candidates.append(candidate)
    if not candidates:
        return finish('disabled',failures or uncertain)
    ready=any(row['status']=='ready' for row in candidates)
    if not ready and any(not row['validation']['strict_delivery'] or not row['validation']['coordination'] for row in candidates):
        issues=sorted({issue['path'] for row in candidates for issue in row['validation']['issues']})
        uncertain.append(_reason('WARDROBE_DELIVERY_REVIEW','fields','逐件计划可预览，但原场景仍未达到严格交付或协调条件。',remaining_paths=issues))
    return finish('ready' if ready else 'conditional',
                  [*uncertain,*failures],candidates=candidates,
                  note='候选均为独立选择，不自动应用。只确认作者规格，不是实图、着装法规或实际防护性能评测。')
