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
import shlex
import tempfile
from typing import Any

from .appearance_controls import appearance_lock_owner
from .assets import apply_assets
from .scene_contract import _ALIAS_RE, _SUBJECT_RE, _SUBJECT_ID
from .literal_text import _unquoted_characters
from .scene_validation import validate_scene
from .draft import build_draft
from .intent_search import discover_choices

MAX_TEXT = 12000
MAX_CLAUSES = 80
_ACTIVE = {'specified', 'inherited', 'variable'}
_REQUEST_KEYS = {'text', 'goal', 'profile', 'detail_level', 'subjects', 'fields', 'production', 'refs', 'coherence', 'selections', 'goal_mode'}
_PERSON = r'(?:成年女性|成年女子|成年女生|成年男子|成年男性|成年男人|成年女人|成年人|女士|男士|女性|女子|女生|女孩|男生|男子|男性|男人|女人|男孩|老年女性|老年男性|老年人|老人|青年|少年|人物)'
_NUMBER = r'(?:[0-9]{1,3}|[一二三四五六七八九十百零两]+)'
_AGE_PHRASE = _NUMBER + '岁'
# Internal namespace sentinel cannot collide with a valid subject ID.
_ALIAS_OWNER = 'character.'
_HAIR_PHRASE = r'披肩散发|短发|寸头|光头|高马尾|低马尾|马尾|盘发|发髻|银发|白发|黑色长发|黑发|金色长发|金发|长发'
_IDENTITY_DETAIL = r'(?:' + _AGE_PHRASE + r'的?)?(?:' + _HAIR_PHRASE + r')?'
_IDENTITY = re.compile(r'(?:(?:一|1)(?:位|个|名))?' + _IDENTITY_DETAIL + _PERSON)
_PERSON_DESCRIPTION = _IDENTITY_DETAIL + r'(?:' + _PERSON + r'|人)'
_COUNT_NUMBER = r'(?<![0-9一二三四五六七八九十百千万零两])(?:[0-9]+|[一二三四五六七八九十百千万零两]+)'
_CLASSIFIER = r'(?:个|位|名)'
_EXACT_COUNT = re.compile(r'(?P<number>' + _COUNT_NUMBER + r')(?P<classifier>' + _CLASSIFIER + r')' + _PERSON_DESCRIPTION)
# These quantify a group without fixing an exact roster. Recognize the
# quantifier before an optional age/hair phrase, not just directly before 人.
_VAGUE_QUANTITY = (r'(?:(?:大约|约|大概|将近|近|至少|至多|最多|超过|不足)' + _COUNT_NUMBER + _CLASSIFIER
                  + r'|' + _COUNT_NUMBER + r'(?:多|余|来)' + _CLASSIFIER
                  + r'|' + _COUNT_NUMBER + r'\s*(?:到|至|[-–~～])\s*' + _COUNT_NUMBER + _CLASSIFIER
                  + r'|(?:几|数|多|若干)' + _CLASSIFIER
                  + r'|(?:' + _COUNT_NUMBER + r'|几|数|多|若干)?(?:群|组|队|批)'
                  + r'|很多|许多|众多|一些)')
_VAGUE_COUNT = re.compile(_VAGUE_QUANTITY + _PERSON_DESCRIPTION)
_EMBEDDED_CARRIER = r'(?:屏幕|照片|画作|海报|画像|壁画|插画|倒影)'
_EMBEDDED = re.compile(_EMBEDDED_CARRIER + r'(?:上|中|里|内)?(?:的|有)?(?:' + _VAGUE_QUANTITY
                       + r'|' + _COUNT_NUMBER + _CLASSIFIER + r'?)?' + _PERSON_DESCRIPTION)
_EMBEDDED_LOCATIVE = re.compile(_EMBEDDED_CARRIER + r'(?:上|中|里|内)(?:的|有)?')
_UMBRELLA_ACTION = r'(?:撑着|撑)(?:一把)?(?:半透明|透明|黑色|白色|红色|蓝色|绿色|黄色|油纸|折叠|长柄|遮阳)*(?:雨)?伞'
# 人物词以「和/与/跟/同」连接：疑似多主体，提示显式声明（不自动增人）。
_MULTI_PERSON = re.compile(_PERSON + r'[^，,；;。]{0,4}(?:和|与|跟|同)[^，,；;。]{0,6}' + _PERSON)
_ENVIRONMENT = re.compile(r'山谷|溪流|海边|海岸|书房|卧室|厨房|庭院|公园|街道|森林|楼梯|旋梯|阳台|桌面|木桌|工作室|便利店|商店门口|车站|站台|天台|楼顶|屋顶')
_SIGNAL_NEGATION = re.compile(r'(?:也)?(?:不要|禁止|没有|不|没|未)(?:回头|回眸|回望|转头|屏息|屏住呼吸|行走|步行|迈步|' + _UMBRELLA_ACTION + r')')
_COMPLEX_NEGATION = re.compile(r'不想|不愿|不打算|不需要|不用|无需|无须|不再|不要再|别再|没有不|不是不|并非不|不得不|不能不|不曾|未曾|没有再|还没|并未|尚未|未必|不一定')
_NEGATION_REMAINDER = re.compile(r'不|没|未|无需|无须|勿|别|禁止|避免|排除')
_NON_NEGATIVE_TERMS = re.compile(r'未来|不对称|不规则|不锈钢|不透明')
_NEGATED = re.compile(r'^(?:也|而|但|且|并)?(?:不要|不许|不能|不在|不|无(?:人物|人群|文字|水印|标志|多余|边框)|避免|排除|禁止|别|勿)')
_LABELS = {
    '场景':'scene', '环境':'scene', '构图':'composition', '景别':'framing', '画幅':'aspect_ratio',
    '宽高比':'aspect_ratio', '光线':'light', '光影':'light', '配色':'palette', '材质':'material',
    '纹理':'texture', '画风':'style', '风格':'style', '审美':'aesthetics', '机位':'camera.angle',
    '服装':'clothing', '发型':'hair', '外貌':'appearance', '主体':'appearance', '姿势':'pose', '动作':'action',
    '神情':'expression', '神态':'expression', '表情':'expression', '眼神':'gaze_expression', '视线':'gaze', '生理':'physiology',
    '焦距':'camera.lens_mm', '镜头':'camera.lens_mm', '商品':'product', '产品':'product', '时段':'time_of_day', '前后景':'depth',
}
_SUBJECT_LABELS = {'clothing','hair','appearance','pose','action','expression','gaze_expression','gaze','physiology'}
# 手持物件不是服装：伞/箱/包等进 clothing 会把道具画成穿在身上。
# 手持物件按末字锚定：只认“透明伞/手提箱/一盏铜灯”这类以物件字收尾的值，
# 不误伤“灯芯绒外套/书卷气长衫/箱型轮廓大衣”等以物件字开头的正常服装。
_EXACT_LOCATION = re.compile(r'(?:在|位于)(?:' + _ENVIRONMENT.pattern + r')(?:上|里|内|旁|边|附近)?')
_RATIO_CLAUSE = r'(?:画幅|宽高比|输出比例|横幅|竖幅)?\s*(\d+(?:\.\d+)?\s*[:：/]\s*\d+(?:\.\d+)?)'
_SHOT_CLAUSE = r'(?:单人|双人|人物|拍摄)?(?:全身|半身|中景|近景|远景|面部特写|大特写|全景)'
_LENS_CLAUSE = r'(?:(?:使用|采用)?)(\d+(?:\.\d+)?)\s*(?:mm|毫米)(?:定焦)?(?:镜头)?(平视|俯拍|仰拍|顶视|低机位|轻微俯拍|轻微仰拍)?'
_STYLE_CLAUSE = r'(?:写实|自然|真实|商业)?(?:纪实摄影|静物摄影|摄影|水彩画|水彩插画|平面插画|3D渲染|油画)'

_HELD_OBJECT = re.compile(r'^[^，,；;。]{0,6}(?:花束|提灯|伞|箱|包|袋|杯|书|镜|扇|杖|灯)$')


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
    ids = sorted({m[1] for key in fields if (m := _SUBJECT_RE.fullmatch(key))})
    return ids or ([_ALIAS_OWNER] if any(_ALIAS_RE.fullmatch(key) for key in fields) else [])


def _subject_path(owner: str, axis: str) -> str:
    return f'character.{axis}' if owner == _ALIAS_OWNER else f'subjects.{owner}.{axis}'


def _recognition_view(text: str) -> str:
    """Mask literal/parenthetical spans without altering their source offsets.

    The view is for recognising syntax only. Stored field values always come
    from the original text using the same offsets, never from this view.
    """
    masked = ['\uffff'] * len(text)
    for index, char in _unquoted_characters(text):
        masked[index] = char
    return ''.join(masked)


def _number_value(text: str) -> int | None:
    """Canonicalize the small, explicit number vocabulary (not age ranges)."""
    if text.isascii() and text.isdecimal():
        return int(text) if len(text) <= 3 else None
    digits = dict(zip('零一二三四五六七八九', range(10))) | {'两': 2}
    if text in digits:
        return digits[text]
    match = re.fullmatch(r'(?:(?P<h>[一二两三四五六七八九])百零?)?'
                         r'(?:(?P<t>[一二两三四五六七八九]?)十)?'
                         r'(?P<u>[一二三四五六七八九])?', text)
    if not match or not text or (match['h'] is None and match['t'] is None):
        return None
    # 一百二 is ambiguous shorthand; do not silently choose 102 or 120.
    if match['h'] and match['t'] is None and match['u'] and '零' not in text:
        return None
    return (100 * digits.get(match['h'], 0) +
            (10 * digits.get(match['t'], 1) if match['t'] is not None else 0) +
            digits.get(match['u'], 0))


def _normalize_request(request: Any) -> dict:
    if isinstance(request, str):
        request = {'text':request}
    if type(request) is not dict or set(request) - _REQUEST_KEYS:
        raise PlanError('plan_invalid_request', '请求使用 text（有限短语识别）或 goal/profile/subjects/fields（精确简报）。')
    request = _json_copy(request)
    text = request.get('text', request.get('goal'))
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT:
        raise PlanError('plan_invalid_request', f'text/goal 须为 1–{MAX_TEXT} 字的非空文本。')
    if 'profile' in request and (type(request['profile']) is not str or request['profile'] not in ('portrait','scene','product')):
        raise PlanError('plan_invalid_profile','profile 必须明确选择 portrait、scene 或 product；不填写则由现有规则确定。')
    if 'subjects' in request and type(request['subjects']) is not list:
        raise PlanError('plan_invalid_subjects','subjects 须为显式稳定主体 ID 数组；无人用 []，推断时省略此键。')
    if 'goal_mode' in request and request['goal_mode'] not in ('preserve','replace'):
        raise PlanError('plan_invalid_goal_mode','goal_mode 只接受 preserve 或 replace。')
    if 'text' in request and 'goal' in request:
        raise PlanError('plan_invalid_request', 'text 与 goal 选一个；goal 简报不会再按自然词猜字段。')
    if len(re.split(r'[，,；;。!?！？\n]', _recognition_view(text))) > MAX_CLAUSES:
        raise PlanError('plan_budget', f'一次最多 {MAX_CLAUSES} 个短句；未截断或悄悄丢弃输入。')
    if 'detail_level' in request and request['detail_level'] not in ('core','professional'):
        raise PlanError('plan_invalid_detail_level','detail_level 选择 core 或 professional。')
    if 'selections' in request and (type(request['selections']) is not list or len(request['selections'])>64):
        raise PlanError('plan_invalid_request', 'selections 须为不超过64项的显式素材选择。')
    return request


def _standalone_control_axis(text: str) -> str | None:
    """Unambiguous complete controls may end a labelled comma-list value.

    An adjective, garment region or arbitrary creative prose is never a marker.
    This rule operates on the protected view, never on words inside quotes.
    """
    text = text.strip()
    for axis, pattern in (
        ('aspect_ratio', _RATIO_CLAUSE), ('framing', _SHOT_CLAUSE),
        ('style', _STYLE_CLAUSE), ('camera.lens_mm', _LENS_CLAUSE),
        ('light', r'自然光|柔光|逆光|侧光|顶光|轮廓光|散射光|暖光'),
        ('camera.angle', r'平视|俯拍|仰拍|顶视|低机位|轻微俯拍|轻微仰拍'),
    ):
        if re.fullmatch(pattern,text,re.I):
            return axis
    # A proven locative starts a new semantic clause even when its remaining
    # words have no recognized action. They are *not* evidence for clothing.
    if _EXACT_LOCATION.match(text):
        return 'scene'
    return None


def _clauses(text: str) -> list[str]:
    # Labelled values own their comma lists, except the next label or an exact
    # distinct standalone control. Keep all other prose and source spelling.
    view = _recognition_view(text)
    labels = '|'.join(map(re.escape, _LABELS))
    label_prefix = r'(?:' + labels + r')\s*[:：]'
    boundary = re.compile(r'[；;。!?！？\n]|[，,]\s*(?=' + label_prefix + r')')
    result = []
    start = 0
    for match in [*boundary.finditer(view), None]:
        end = match.start() if match else len(text)
        chunk = text[start:end].strip()
        masked = view[start:end].strip()
        label = _label(masked)
        commas = list(re.finditer(r'[，,]', view[start:end]))
        if label:
            # A label owns an ordinary comma-list until a full next control.
            split = None
            for i, comma in enumerate(commas):
                following_end = start + commas[i+1].start() if i+1 < len(commas) else end
                axis = _standalone_control_axis(view[start+comma.end():following_end])
                if axis is not None and axis != label[0]:
                    split = i
                    break
            if split is None:
                if chunk:
                    result.append(chunk)
            else:
                prefix_end = start + commas[split].start()
                if chunk := text[start:prefix_end].strip():
                    result.append(chunk)
                pos = start + commas[split].end()
                for comma in [*commas[split+1:], None]:
                    limit = start + comma.start() if comma else end
                    if piece := text[pos:limit].strip():
                        result.append(piece)
                    pos = limit + 1
        else:
            pos = start
            for comma in [*commas, None]:
                limit = start + comma.start() if comma else end
                if piece := text[pos:limit].strip():
                    result.append(piece)
                pos = limit + 1
        if match:
            start = match.end()
    return result


def _label(clause: str) -> tuple[str, str] | None:
    match = re.fullmatch(r'([^:：]+)[:：]\s*(.*)', clause)
    key = match[1].strip() if match else ''
    return (_LABELS[key], match[2].strip()) if match and key in _LABELS else None


def _product_context(text: str) -> bool:
    text = _recognition_view(text)
    explicit = re.search(r'(?:产品|商品)[:：]|产品摄影|商品摄影|商业静物摄影', text)
    opening = re.match(r'\s*(?:(?:拍|拍摄))?一(?:只|个|台|部)[^，,。；;]{0,10}(?:杯|瓶|相机|手机|手表|台灯)', text)
    # An incidental cup in an otherwise landscape brief does not change the
    # subject profile. Only an explicit product label/style or opening counts.
    return bool(explicit or opening)


def _has_person_cue(view: str) -> bool:
    return bool(re.search(_PERSON, view) or _EXACT_COUNT.search(view) or _VAGUE_COUNT.search(view)
                or re.search(_COUNT_NUMBER + r'人', view))


def _embedded_person_view(clause: str) -> tuple[str, bool, bool, bool]:
    """Mask only proven represented-person spans, not a whole mixed sentence.

    A remaining locative with people after it is not a proven physical count.
    A locative ending the clause may govern the following clause instead.
    """
    view = list(clause)
    matches = list(_EMBEDDED.finditer(clause))
    for match in matches:
        view[match.start():match.end()] = ['\uffff'] * len(match[0])
    physical = ''.join(view)
    locatives = list(_EMBEDDED_LOCATIVE.finditer(physical))
    ambiguous = any(_has_person_cue(physical[match.end():]) for match in locatives)
    # A person joined to a represented person by a conjunction or proximity
    # phrase could still be part of that representation. Do not assume they
    # are a physical actor simply because the first span was proven.
    for match in matches:
        tail = physical[match.end():].lstrip()
        if re.match(r'和|与|跟|同|及|、|旁|身边|身后|前面|后面', tail) and _has_person_cue(tail):
            ambiguous = True
    dangling = any(not physical[match.end():].strip() for match in locatives)
    return physical, bool(matches), ambiguous, dangling


def _count(clauses: list[str]) -> tuple[int | None, bool]:
    """Return exact/bounded count evidence and whether a plural/scope is unresolved."""
    counts = set()
    generic_person = False
    uncertain_plural = False
    pending_locative = False
    for original in clauses:
        clause = _recognition_view(original)
        label = _label(clause)
        if label and label[0] != 'appearance':
            pending_locative = False
            continue
        clause, _, ambiguous, dangling = _embedded_person_view(clause)
        crosses_locative = pending_locative and _has_person_cue(clause)
        pending_locative = dangling
        if ambiguous or crosses_locative:
            uncertain_plural = True
            continue
        if re.search(r'^(?:不要人物|无人(?!机|车|船|驾驶)|不出现人物|没有人物|空镜)', clause):
            counts.add(0)
            continue
        if _NEGATED.match(clause):
            continue
        if _MULTI_PERSON.search(clause) or _VAGUE_COUNT.search(clause):
            uncertain_plural = True
            continue
        count_matches = list(_EXACT_COUNT.finditer(clause))
        if count_matches:
            for match in count_matches:
                value = _number_value(match['number'])
                if value is None or value < 1:
                    uncertain_plural = True
                elif value == 1:
                    generic_person = True
                else:
                    counts.add(value)
                    # 新识别的「名」可核对显式名单；不凭这一量词新增
                    # 多人默认角色。原有个/位、双人路径保持兼容。
                    if match['classifier'] == '名':
                        uncertain_plural = True
        elif re.search(r'双人', clause):
            counts.add(2)
        elif re.search(r'单人(?:肖像|人像|照)', clause):
            counts.add(1)
        elif re.search(_PERSON, clause) or re.search(r'人像摄影', clause):
            # A person classifier followed by an unparsed descriptor must not
            # silently fall through to the generic single-person inference.
            vague = re.search(_VAGUE_QUANTITY + r'[^，,；;。]{0,12}' + _PERSON, clause)
            unparsed = re.search(r'(?P<number>' + _COUNT_NUMBER + r')(?:位|名)[^，,；;。]{0,12}' + _PERSON, clause)
            if vague or (unparsed and _number_value(unparsed['number']) != 1):
                uncertain_plural = True
            else:
                generic_person = True
    # A generic person mention does not override explicit plural evidence.
    if len(counts) > 1 or (0 in counts and (generic_person or uncertain_plural)):
        return -1, uncertain_plural
    if counts:
        return next(iter(counts)), uncertain_plural
    if uncertain_plural:
        return None, True
    return (1 if generic_person else None), False


def _parse_text(text: str, owners: list[str]) -> dict:
    fields, evidence, conflicts, unresolved, positive, negative = {}, [], [], [], [], []
    clauses = _clauses(text)
    labelled = {_label(c)[0] for c in clauses if _label(c)}
    identity_fragments=[]
    clause, covered = '', set()
    def cover(phrase):
        # Coverage describes text actually copied/recognized, never a whole
        # clause merely because one signal within it happened to match.
        for found in re.finditer(re.escape(phrase), clause):
            covered.update(range(found.start(), found.end()))
    def put(path, value, phrase, *, append=False):
        row = _record(value)
        if path in fields and fields[path]['value'] != value:
            if append and isinstance(value,str) and isinstance(fields[path]['value'],str):
                if value not in fields[path]['value'].split('；'):
                    row['value']=fields[path]['value']+'；'+value
            else:
                conflicts.append({'code':'request_conflict','path':path,'message':'同一请求给出不同值，请选定一个。',
                                  'values':[fields[path]['value'],value]})
                return
        fields[path] = row
        cover(phrase)
        evidence.append({'path':path,'phrase':phrase,'kind':'literal','owner':owners[0].removesuffix('.') if path.startswith(('subjects.','character.')) else 'frame'})
    def person(axis, value, phrase, *, append=False):
        if len(owners)==1:
            put(_subject_path(owners[0],axis),value,phrase,append=append)
            return True
        return False
    def identify_physical_person(view):
        known = False
        match = _IDENTITY.search(view)
        if match:
            cover(match[0])
            if match[0] != '人物':
                identity = re.sub(_HAIR_PHRASE, '', match[0])
                if identity not in identity_fragments:
                    identity_fragments.append(identity)
                known = True
        age = re.search(_AGE_PHRASE, view)
        if age and (not match or age[0] not in match[0]):
            identity_fragments.append(age[0])
            cover(age[0])
            known = True
        if hair := re.search(_HAIR_PHRASE, view):
            if 'hair' not in labelled:
                person('hair', hair[0], hair[0])
            known = True
        return known

    pending_locative = False
    for original in clauses:
        clause=original
        covered=set()
        label=_label(clause)
        if label:
            pending_locative = False
            path,value=label
            if not value:
                unresolved.append({'path':path,'text':clause,'reason':'标签已明确，请填写对应的具体值。'})
                continue
            if path == 'camera.lens_mm':
                if not (lens:=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(?:mm|毫米)?(?:定焦)?(?:镜头)?',value,re.I)):
                    unresolved.append({'text':clause,'reason':'焦距填写数字毫米，例如 焦距：50mm。'}); continue
                value=float(lens[1])
            if path == 'aspect_ratio':
                value=re.sub(r'\s','',value).replace('：',':').replace('/',':')
            if path == 'framing':
                positive_shot=re.sub(r'(?:不要|禁止|避免|不是|非|不)(?:全身|半身|面部特写|大特写)','',value)
                if '全身' in positive_shot and re.search(r'半身|面部特写|大特写',positive_shot):
                    conflicts.append({'code':'request_conflict','path':'framing',
                                      'message':'单幅景别同时要求全身与局部近取，请明确一个。','values':[value]})
                    continue
            if path=='clothing' and _HELD_OBJECT.match(str(value)):
                # 道具不进服装字段：指路 wardrobe accessory 或场景物件声明。
                unresolved.append({'text':clause,'reason':'伞、箱、包等手持物件不是服装；请用 ds wardrobe 配饰或场景物件声明，避免画成穿在身上。'})
                continue
            known=person(path,value,clause) if path in _SUBJECT_LABELS else True
            if path not in _SUBJECT_LABELS: put(path,value,clause)
            if not known:
                unresolved.append({'text':clause,'reason':'人物字段需明确唯一主体，或使用 subjects.<id>.* 精确字段。'})
            else: positive.append(clause)
            continue
        masked = _recognition_view(clause)
        physical, embedded, ambiguous, dangling = _embedded_person_view(masked)
        crosses_locative = pending_locative and _has_person_cue(physical)
        pending_locative = dangling
        if ambiguous or crosses_locative:
            unresolved.append({'text': clause, 'reason': '照片、屏幕等画内人物的归属未能按明确范围区分；请声明实际人物。原句仍保留。'})
            if 'scene' not in labelled:
                put('scene', clause, clause, append=True)
            continue
        if masked != clause:
            # For mixed free prose, preserve the whole environmental clause
            # only when its non-literal context establishes that domain. We
            # intentionally do not derive person/action fields from a quoted
            # span or guess how parenthetical instructions bind.
            if ('scene' not in labelled and not _NEGATED.match(masked)
                    and not _COMPLEX_NEGATION.search(masked)
                    and not _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('', masked))
                    and (_ENVIRONMENT.search(masked) or _EMBEDDED.search(masked))):
                put('scene', clause, clause, append=True)
            else:
                unresolved.append({'text': clause, 'reason': '带引号或括注的原句保留；请明确所属视觉字段，画内文字不按控制项解析。'})
            continue
        # Modal/double negatives cannot be converted to an opposite action or
        # a simple exclusion. Preserve the entire original relation for review.
        if _COMPLEX_NEGATION.search(clause):
            unresolved.append({'text':clause,'reason':'否定范围、意愿或时态尚未明确；原句保留，不生成相反的动作或排除项。'})
            continue
        if re.match(r'^(?:无人(?!机|车|船|驾驶)|没有人物|不出现人物|不要人物|空镜)',clause):
            # "无人山谷里的一条溪流" has one negative constraint and a
            # positive environment. Do not send the whole scene to negative.
            negative.append('不出现人物')
            clause=re.sub(r'^(?:无人(?!机|车|船|驾驶)|没有人物|不出现人物|不要人物|空镜)(?:的)?','',clause).strip()
            if not clause: continue
        elif _NEGATED.match(clause):
            negative.append(clause); continue
        if embedded:
            # Keep the full scene description, but only the unmasked physical
            # person's identity is an authored person fact. Never infer a
            # face/age/hair from a person represented in the image.
            if len(owners) == 1:
                identify_physical_person(physical)
            put('product' if _product_context(text) else 'scene',clause,original,append=True)
            continue
        inline_negatives = _SIGNAL_NEGATION.findall(clause)
        if inline_negatives and len(owners) != 1:
            unresolved.append({'text':clause,'reason':'局部否定尚未绑定唯一人物；保留原句，不扩大为全局排除项。'})
            continue
        positive_clause = _SIGNAL_NEGATION.sub('',clause).strip()
        # These established visual/material nouns are not negative operators.
        # All other unmatched negative scope stays unparsed, not guessed away.
        if _NEGATION_REMAINDER.search(_NON_NEGATIVE_TERMS.sub('',positive_clause)):
            unresolved.append({'text':clause,'reason':'否定范围尚未明确；原句保留，不将其中的动作转为正向字段。'})
            continue
        negative.extend(inline_negatives)
        clause = positive_clause
        if not clause: continue
        positive.append(clause)
        known = False
        if m := re.fullmatch(_RATIO_CLAUSE,clause):
            put('aspect_ratio',re.sub(r'\s','',m[1]).replace('：',':').replace('/',':'),clause); known=True
        if m := re.fullmatch(_LENS_CLAUSE,clause,re.I):
            put('camera.lens_mm',float(m[1]),clause); known=True
            if m[2]: put('camera.angle',m[2],clause)
        if re.fullmatch(r'(?:机位)?(?:平视|俯拍|仰拍|顶视|低机位|轻微俯拍|轻微仰拍)',clause):
            put('camera.angle',clause,clause); known=True
        if re.fullmatch(_SHOT_CLAUSE,clause):
            put('framing',clause,clause); known=True
        if re.fullmatch(_STYLE_CLAUSE,clause):
            put('style',clause,clause); known=True
        if re.search(r'(?:光线|侧光|柔光|逆光|顶光|散射光|轮廓光|暖光|自然光|霓虹反光|霓虹灯光)',clause):
            put('light',clause,clause,append=True); known=True
            if m:=re.search(r'清晨|早晨|午后|傍晚|黄昏|夜晚|正午|黎明',clause):
                put('time_of_day',m[0],clause)
        if re.search(r'薄雾|浓雾|雾气|细雨|大雨|下雪|晴天|阴天',clause):
            put('atmosphere',clause,clause,append=True); known=True
            if m:=re.search(r'清晨|早晨|午后|傍晚|黄昏|夜晚|正午|黎明',clause):
                put('time_of_day',m[0],clause)
        if re.search(r'(?:(?:人物|主体)(?:位于|在|居)|三分线|三分位|三分构图|留白|负空间|[STVZ形]形?构图|中心构图|对称构图|对角线构图)',clause):
            put('composition',clause,clause,append=True); known=True
        if re.match(r'^(?:前景|中景|后景|背景|远景)(?:为|是|有|少量|一|些|：|:)',clause):
            put('depth',clause,clause,append=True); known=True
        # Only explicit color-bearing clauses with a joining relation become
        # palette: an isolated object color is not an invented global palette.
        color=r'(?:蓝灰|暖棕|青绿|浅蓝|冷白|雾蓝|米白|深蓝|奶油白|蓝色|绿色|红色|白色|黑色)'
        if re.search(color,clause) and re.search(r'和|与|搭配|为主|为辅',clause):
            put('palette',clause,clause,append=True); known=True
        if len(owners)==1:
            known = identify_physical_person(clause) or known
            if m := re.search(r'(?:穿着|身穿|穿)([^，,；;。]+?)(?=坐在|站在|倚靠|蹲在|'+_EXACT_LOCATION.pattern+r'|(?<=[衫裙衣裤鞋帽袍])(?:在|位于)|回头|回眸|回望|转头|微笑|看向|看着|$)', clause):
                if 'clothing' not in labelled: person('clothing',m[1],m[0])
                known=True
            if m := re.search(r'(?:坐在|站在|倚靠|蹲在)(.+?)(?=回头|回眸|回望|转头|修补|阅读|整理|编织|擦拭|微笑|大笑|浅笑|看镜头|看向|看着|注视|对视镜头|看相机|$)',clause):
                if 'pose' not in labelled: person('pose',m[0],m[0],append=True)
                known=True
            if m:=re.search(r'(?:修补|阅读|整理|编织|擦拭)(.+)',clause):
                if 'action' not in labelled: person('action',m[0],m[0],append=True)
                known=True
            if m:=re.search(_UMBRELLA_ACTION,clause):
                if 'action' not in labelled: person('action',m[0],m[0],append=True)
                elif m[0] in fields.get(_subject_path(owners[0],'action'),{}).get('value',''): cover(m[0])
                known=True
            if m:=re.search(r'回眸|回头|回望|转头',clause):
                person('head_pose',m[0]+'；具体转向未指定',m[0]); known=True
            if re.fullmatch(r'(?:人物)?(?:看镜头|看向镜头|对视镜头|看相机)',clause) or clause.endswith(('看镜头','看向镜头')):
                gaze_phrase=re.search(r'看向镜头|看镜头|对视镜头|看相机',clause)[0]
                person('gaze',{'target':'camera:lens'},gaze_phrase); known=True
            elif m:=re.search(r'(?:看着|看向|注视)(.+)',clause):
                if 'gaze' not in labelled: person('gaze',m[0],m[0])
                known=True
            if m:=re.search(r'微笑|大笑|浅笑|平静|惊喜|好奇|专注',clause):
                if 'expression' not in labelled: person('expression',m[0],m[0],append=True)
                known=True
            if re.fullmatch(r'(?:人物)?(?:屏息|屏住呼吸|呼吸平缓)',clause):
                person('physiology',clause,clause); known=True
        # Environment recognition copies the user's text, not catalogue props,
        # and never creates blocking IDs or support/contact relationships.
        location = _EXACT_LOCATION.search(clause)
        if location and (location.start() == 0 or re.search(r'穿着|身穿|穿',clause)) and not re.search(r'画作|图案|卡片|文字|写有',clause):
            if 'scene' not in labelled: put('scene',location[0],location[0],append=True)
            known=True
        elif _ENVIRONMENT.search(clause) and not re.search(r'画作|图案|卡片|文字|写有|身穿|穿着',clause):
            if 'scene' not in labelled: put('scene',clause,clause,append=True)
            known=True
        if _product_context(text) and re.fullmatch(r'(?:(?:拍|拍摄))?一(?:部|个|只|台).+',clause):
            put('product',clause,clause); known=True
        if re.fullmatch(r'.{1,12}背景',clause):
            put('scene',clause,clause,append=True); known=True
        # Report uncovered spans even when appearance/head/gaze already matched.
        # A copied complete scene/light clause covers all its literal words.
        start=None
        for index in range(len(clause)+1):
            missing=index<len(clause) and index not in covered and not clause[index].isspace()
            if missing and start is None: start=index
            if not missing and start is not None:
                fragment=clause[start:index].strip(' ，,；;')
                if fragment:
                    unresolved.append({'text':fragment,'clause':clause,'span':[start,index],
                                       'reason':'这部分尚未转换成字段；请按场景、动作、光影或创作意图明确归类。原文仍保留。'})
                start=None
    if identity_fragments and len(owners)==1:
        path=_subject_path(owners[0],'appearance')
        existing=fields.get(path,{}).get('value')
        identity='；'.join(identity_fragments)
        combined = identity + '；' + str(existing or '')
        recognition = _recognition_view(combined)
        age_terms = re.findall('(' + _NUMBER + ')岁', recognition)
        ages = {_number_value(term) for term in age_terms}
        if None in ages:
            ages.discard(None)
            unresolved.append({'text': combined, 'reason': '年龄表达无法唯一转换为数值；请确认。'})
        gender_conflict=bool(re.search(r'女生|女孩|女子|女性|女人|女士',recognition) and re.search(r'男生|男孩|男子|男性|男人|男士',recognition))
        if len(ages)>1 or gender_conflict:
            conflicts.append({'code':'request_conflict','path':path,
                              'message':'同一主体的年龄或性别描述不一致，请明确身份或多人归属。','values':[identity,existing]})
        elif existing:
            if not all(x in existing for x in identity_fragments):
                fields[path]['value']=identity+'；'+existing
        else:
            from .person_defaults import complete_identity
            person('appearance', identity, identity)
            completed = complete_identity(identity)
            if completed != identity:
                fields[path].update(value=completed, source='intent:literal + default:person')
    if negative:
        put('negative','；'.join(dict.fromkeys(negative)),'；'.join(negative))
    return {'fields':fields,'evidence':evidence,'conflicts':conflicts,'unresolved':unresolved,'positive':positive}



def _protected(scene: dict, path: str) -> str | None:
    fields = scene['fields']; old=fields.get(path,{})
    if old.get('locked') or appearance_lock_owner(scene,path): return 'locked_field'
    if path in scene.get('coherence',{}).get('fixed',{}): return 'fixed_field'
    if old.get('status')=='not_applicable': return 'not_applicable'
    if old.get('status') in _ACTIVE and old.get('source') != 'default:person': return 'authored_field'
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
        for row in discover_choices(clause,limit=6,profile=scene.get('profile') if count==0 else None)['results']:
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
    # Keep one practical option per field/catalog before repeated alternatives.
    # Full discovery remains available; selections are never truncated here.
    distinct=[]; targets=set()
    for item in result:
        key=(item['kind'],item['target'] or item['id'])
        if key in targets: continue
        targets.add(key); distinct.append(item)
        if len(distinct)==6: break
    return distinct


def plan_intent(request: Any, *, scene: dict | None = None) -> dict:
    """Return a reproducible read-only plan; authored values are never replaced."""
    request=_normalize_request(request)
    base=_json_copy(scene) if scene is not None else None
    if base is not None and not validate_scene(base,strict=False)['ok']:
        raise PlanError('plan_invalid_scene','原场景格式错误；先运行 ds validate 修正。')
    if base is None and 'goal_mode' in request:
        raise PlanError('plan_goal_mode_requires_scene','goal_mode 用于已有场景；新简报直接写 goal 或 text。')
    text=request.get('text',request.get('goal'))
    natural='text' in request
    goal_mode = request.get('goal_mode')
    goal_question = base is not None and not natural and text != base['goal'] and goal_mode is None
    clauses=_clauses(text) if natural else []
    inferred, uncertain_plural = _count(clauses) if natural else (None, False)
    ids=request.get('subjects')
    if ids is not None and (not isinstance(ids,list) or any(not isinstance(i,str) or not re.fullmatch(_SUBJECT_ID, i) for i in ids) or len(set(ids))!=len(ids)):
        raise PlanError('plan_invalid_subjects','subjects 使用不重复的小写稳定 ID 数组。')
    if ids is None and isinstance(request.get('fields'),dict):
        declared = _owners({'fields':request['fields']})
        if declared: ids = declared
    if base is None and ids is None and inferred is None and not uncertain_plural and request.get('profile') == 'portrait':
        ids = ['a']
    original_owners=_owners(base) if base is not None else None
    if original_owners is not None:
        owners = original_owners
    elif ids is not None:
        owners = ids
    elif inferred in (1, 2, 3) and not uncertain_plural:
        owners = [chr(97+i) for i in range(inferred)]
    else:
        owners = []
    conflicts=[]; fatal=False
    roster_needed = (base is None and ids is None and (uncertain_plural or (inferred or 0) > 3))
    if inferred == -1 or (not roster_needed and inferred is not None and inferred != len(owners)) or (
            original_owners is not None and ids is not None and set(ids) != set(original_owners)):
        conflicts.append({'code':'subject_count_conflict','path':'subjects','message':'明确人数或主体与现有场景/声明冲突；不自动增删人物。',
                          'inferred_count': inferred, 'declared_count': len(owners)})
        fatal=True
    detail_level=request.get('detail_level') or (base.get('detail_level','professional') if base is not None else ('core' if natural else 'professional'))
    if base is not None and detail_level != base.get('detail_level','professional'):
        conflicts.append({'code':'detail_level_conflict','path':'detail_level','message':'已有场景沿用原验收层级；改层级请先明确修改原场景再重新计划。'}); fatal=True
    profile=request.get('profile') or (base['profile'] if base is not None else (
        'portrait' if owners or roster_needed else 'product' if _product_context(text) else 'scene'))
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
        brief={'goal':text, 'profile':profile,'detail_level':detail_level,'fields':requested}
        # Real subjects (even one whose ID is 'character') and the historical
        # character.* alias occupy different namespaces. Explicit roster+alias
        # mixing still fails normal draft validation.
        if owners != [_ALIAS_OWNER] or 'subjects' in request:
            brief['subjects'] = owners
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
        if goal_mode == 'replace':
            from .scene_context import revise_goal_context
            revise_goal_context(base,candidate,{'goal':text})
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
    if goal_question:
        questions.append({'path':'goal','code':'goal_mode_required','blocking':True,
                          'message':'已明确提供不同 goal；选择 goal_mode=replace 修改目标，或 preserve 明确保留原目标。',
                          'choices':['replace','preserve']})
    if natural and not roster_needed and inferred is None and base is None and ids is None and profile == 'scene' and 'scene' not in parsed['fields']:
        questions.append({'path':'subjects','message':'主体类型尚未明确；当前未创建人物，可声明产品、无人场景或人物。'})
    if natural and not roster_needed and inferred is None and base is None and ids is None and profile not in {'product','scene'}:
        questions.append({'path':'subjects','message':'未明确实体人物；当前未创建人物。请显式给出 subjects 或无人物场景。'})
    if roster_needed or (uncertain_plural and len(owners) < 2):
        message = ('检测到多个人物词或未明确人数；当前不会猜测人物名单。'
                   '请用 subjects 显式声明并分别描述。')
        questions.append({'path':'subjects','message':message, 'inferred_count': inferred})
    # 同一子句只问一次：去重后再进待答列表。
    _asked: set[tuple] = set()
    for item in parsed['unresolved']:
        key=(item['reason'],item['text'])
        if key in _asked: continue
        _asked.add(key)
        questions.append({'path':item.get('path','request'),'message':f"待明确「{item['text']}」：{item['reason']}",
                          'text':item['text'], **{key:item[key] for key in ('clause','span') if key in item}})
    for question in questions:
        # A new literal brief keeps unresolved prose verbatim for a draft; an
        # unresolved roster or a dropped source-context request is not usable.
        question.setdefault('blocking', question['path'] != 'request' or (
            base is not None and (goal_mode != 'replace' and question.get('text','') not in base['goal'])))
    for c in candidates:
        c['ready'] = c['ready'] and not questions and not conflicts
        c['can_apply'] = not conflicts and not any(q['blocking'] for q in questions)
        if base is not None:
            c['goal_change'] = {'before':base['goal'],'after':c['scene']['goal'],
                                'changed':base['goal'] != c['scene']['goal'],
                                'authorization':'explicit_replace' if goal_mode == 'replace' else
                                                'explicit_preserve' if goal_mode == 'preserve' else 'preserve_existing'}
            c['change_status'] = ('needs_confirmation' if not c['can_apply'] else 'changed'
                                  if c['patch'] or c['goal_change']['changed'] else 'unchanged')
    result = {'plan_version':1,'scope':'single_frame_prompt_only','request':request,'source_scene':base,
            'applied':False,'constraints':{'subject_count':len(owners),'profile':profile,'detail_level':detail_level,'preserve_authored':True,
                                        'templates_auto_apply':False,'max_clauses':MAX_CLAUSES},
            'candidates':candidates,'conflicts':conflicts,'questions':questions,
            'choices':_choices(parsed['positive'],candidate,len(owners)) if candidate is not None else [],
            'limits':['有限短语/标签解析，不是任意自然语言理解。','unknown 不自动补成审美默认值。',
                      '只编译单幅提示词，不生成图片、不承诺成图命中。'],
            }
    result['next_commands'] = _plan_next_commands(result)
    return result


def _plan_next_commands(plan: dict, *, saved_path: str = 'PLAN', source_path: str | None = None) -> list[str]:
    choices = [row for row in plan['candidates'] if row.get('can_apply')]
    if not choices:
        return ['ds plan REQUEST.json' + (' --scene ' + shlex.quote(source_path or 'SOURCE.json') if plan.get('source_scene') is not None else '') + ' --json', 'ds schema --json']
    selection = next((row for row in choices if row['id'] == 'selected'), choices[0])
    source_arg = (' --scene '+shlex.quote(source_path or 'SOURCE.json')) if plan.get('source_scene') is not None else ''
    commands = [f"ds apply-plan {shlex.quote(saved_path)} --candidate {selection['id']}{source_arg} --out scene.json"]
    if selection['ready']:
        commands.extend(['ds validate scene.json --strict --json','ds compile scene.json --prompt-style compact'])
        if selection['validation'].get('coordination_status') == 'ready':
            delivery = validate_scene(selection['scene'],delivery=True)
            if delivery['ok'] and delivery.get('coordination_status') == 'ready':
                commands.append('ds compile scene.json --delivery --require-coordination --prompt-style compact --handoff --json')
    else:
        commands.append('ds schema --json')
    return commands



def summarize_plan(plan: dict, *, saved_path: str, source_path: str | None = None) -> dict:
    """Small terminal receipt; the saved plan retains the complete apply input.

    Never silently omit an authored constraint or a conflict. Large data such
    as repeated scene/patch/validation payloads stay in the saved JSON.
    """
    candidates=[]
    for candidate in plan['candidates']:
        changes=[{'path':p['path'],'value':deepcopy(p['after'].get('value'))}
                 for p in candidate['patch'] if p['after'].get('status') in _ACTIVE]
        candidates.append({'id':candidate['id'],'ready':candidate['ready'], 'can_apply':candidate['can_apply'],
                           'recognized':changes, 'next':deepcopy(candidate['next']),
                           **({'goal_change':deepcopy(candidate['goal_change']), 'change_status':candidate['change_status']} if 'goal_change' in candidate else {})})
    return {'view':'summary','saved_plan':saved_path,'scope':plan['scope'],
            'constraints':deepcopy(plan['constraints']), 'candidates':candidates,
            'conflicts':deepcopy(plan['conflicts']),'questions':deepcopy(plan['questions']),
            'choices':[{'id':c['id'],'kind':c['kind'],'target':c['target']}
                       for c in plan['choices'][:5]],
            'choice_count':len(plan['choices']),
            'details':'完整来源、差异及候选保存在 saved_plan；--verbose 输出完整计划。',
            'next_commands':_plan_next_commands(plan,saved_path=saved_path,source_path=source_path),
            'note':'ready 只表示提示词规则通过，不是成图验收；专业细节按需补充。'}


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
    if blocking := [q for q in rebuilt['questions'] if q.get('blocking')]:
        raise PlanError('plan_questions','先明确待确认的目标、主体或未保留的输入；不会用旧场景冒充新请求。',details=blocking)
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
