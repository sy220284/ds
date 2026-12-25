"""Read-only, frame-local wardrobe facts shared by readiness and prompt rendering.

The authored item records are the source. These adapters do not fill SceneSpec
fields, invent a fabric, or declare that every object in a scene has a material.
Only exact body/shot tags and conservative known region labels affect visibility.
"""
from copy import deepcopy
import re

_ACTIVE={'specified','inherited','variable'}
_SHOTS={
    'half_body':'upper','half-body':'upper','waist_up':'upper','medium':'upper',
    '半身':'upper','上半身':'upper','半身人像':'upper','上半身人像':'upper',
    'knee_up':'knee','knee-up':'knee','膝上':'knee','膝上景':'knee','七分身':'knee','three_quarter':'knee','three-quarter':'knee',
    'close_up':'face','close-up':'face','face_close_up':'face','headshot':'face',
    '面部特写':'face','脸部特写':'face','头像':'face',
}
_REGION_PARTS={
    '双脚':{'feet'},'脚部':{'feet'},'足部':{'feet'},'双脚及小腿':{'feet'},'双脚至脚踝':{'feet'},
    '下身':{'legs'},'小腿':{'legs'},'腿部':{'legs'},'下肢':{'legs'},
    '上身':{'torso'},'上身外层':{'torso'},'上身内层':{'torso'},'躯干':{'torso'},
    '领口':{'neck'},'颈部':{'neck'},'肩部':{'shoulders'},'腰部':{'torso'},
    '左手':{'left_hand'},'右手':{'right_hand'},'双手':{'hands'},'袖口':{'cuffs'},
}
_LOCATION_PARTS={
    'left_ear':{'face'},'right_ear':{'face'},'both_ears':{'face'},
    'left_wrist':{'left_hand','left_arm'},'right_wrist':{'right_hand','right_arm'},
    'neck':{'neck'},'chest':{'torso'},'waist':{'torso'},
    'hair_left':{'hair'},'hair_right':{'hair'},'hair_front':{'hair'},'hair_back':{'hair'},
}
_GROUPS={'face':{'eyes','nose','mouth','brows'},'hands':{'left_hand','right_hand'},
         'arms':{'left_arm','right_arm'},'feet':{'left_foot','right_foot'},
         'cuffs':{'left_cuff','right_cuff'}}
_TEXTURE_SIGNAL=re.compile(r'纹[路理样]|织纹|斜纹|平纹|绒条|凹槽|颗粒|粗糙|磨损|折痕|折脊|缎面|哑光|拉丝|针脚|线圈|褶皱|绒毛')


def _obj(value):return value if isinstance(value,dict) else {}

def _value(fields,path):
    entry=_obj(fields.get(path))
    return entry.get('value') if entry.get('status') in _ACTIVE else None


def _expand(parts):
    result=set(parts)
    for p in parts: result.update(_GROUPS.get(p,()))
    return result


def _tokens(framing,key):
    result=[]
    for mapping in (framing,_obj(framing.get('controls'))):
        if isinstance(mapping.get(key),list):result.extend(mapping[key])
    return result


def _owner_parts(raw,owner):
    if not isinstance(raw,str):return None
    prefixes=(owner+'.','subject:'+owner+'.','subjects.'+owner+'.')
    for prefix in prefixes:
        if raw.startswith(prefix):return raw[len(prefix):]
    if raw in ('subject:'+owner,'subjects.'+owner):return '*'
    return None


def visible_wardrobe(scene):
    """Return (look copy, omitted item trace). Full source scene remains untouched.

    A visible item/body tag overrides a shot-size hint. Explicit subject exclusion
    or partial scope is authoritative. Unrecognized prose/regions are retained.
    """
    from .frame_visibility import _PARTS
    look=deepcopy(_obj(_obj(scene.get('production')).get('look')))
    fields=_obj(scene.get('fields')); raw=_value(fields,'framing')
    framing=_obj(raw); controls=_obj(framing.get('controls'))
    shot=next((value for key in ('shot','shot_size','scale') for value in (framing.get(key),controls.get(key)) if isinstance(value,str) and value in _SHOTS),None)
    if isinstance(raw,str):
        if raw.strip() in _SHOTS:
            shot=raw.strip()
        else:
            # Only a declared opening shot label, not garment descriptions
            # such as 半身裙 or arbitrary later mentions.
            aliases = "|".join(re.escape(name) for name in sorted(_SHOTS,key=len,reverse=True))
            declared = re.match(r"(?:横幅|竖幅)?(?:单人|双人|人物|拍摄)?("+aliases+r")(?=$|[，,；;。])",raw.strip())
            if declared:
                shot=declared[1]
    level=_SHOTS.get(shot)
    scopes=_obj(framing.get('subject_visibility')); omitted=[]
    for owner,wardrobe in list(_obj(look.get('subjects')).items()):
        scope=_obj(scopes.get(owner)); mode=scope.get('mode'); parts=_expand(scope.get('parts',[]))
        visible={p for token in _tokens(framing,'visible') if (p:=_owner_parts(token,owner)) is not None}
        excluded={p for token in _tokens(framing,'excluded') if (p:=_owner_parts(token,owner)) is not None}
        required=_expand(visible); hidden=_expand(excluded)
        for bucket in ('garments','accessories'):
            kept=[]
            for item in wardrobe.get(bucket,[]):
                path=f"production.look.subjects.{owner}.{bucket}.{item['id']}"
                region=_REGION_PARTS.get(item.get('region'),set()) if bucket=='garments' else _LOCATION_PARTS.get(item.get('location'),set())
                if not region and bucket=='garments':
                    region={key for key,label in _PARTS.items() if item.get('region') in (key,label)}
                region=_expand(region)
                reason=None
                explicit_item=any(token in (path,'item:'+owner+':'+item['id']) for token in _tokens(framing,'visible'))
                explicit_hide=any(token in (path,'item:'+owner+':'+item['id']) for token in _tokens(framing,'excluded'))
                if mode=='offscreen' or '*' in hidden:reason='subject_outside_frame'
                elif explicit_hide or region&hidden:reason='item_region_excluded'
                elif mode=='partial':
                    allowed=bool(region&parts)
                    if bucket=='garments' and 'clothing' in parts:allowed=True
                    if bucket=='accessories' and 'accessories' in parts:allowed=True
                    if not allowed and not explicit_item:reason='outside_subject_visible_parts'
                if not reason and not explicit_item and not (region&required):
                    if level in ('upper','knee') and 'feet' in region:reason='outside_authored_shot'
                    elif level=='upper' and 'legs' in region:reason='outside_authored_shot'
                    elif level=='face' and region and not region&{'face','hair','neck'}:reason='outside_authored_shot'
                if reason:omitted.append({'path':path,'reason':reason})
                else:kept.append(item)
            if bucket in wardrobe:
                if kept:wardrobe[bucket]=kept
                else:wardrobe.pop(bucket)
        if not wardrobe:look['subjects'].pop(owner)
    if 'subjects' in look and not look['subjects']:look.pop('subjects')
    return look,omitted


def wardrobe_coverage(scene):
    """Author-owned visible sources that already answer clothing/material/texture.

    Call after structural validation. Global material/texture entries mean the
    prompt contains scoped authored evidence, not a guess about other objects.
    Consumers must not override a supplied field or not_applicable marker.
    """
    look,_=visible_wardrobe(scene); coverage={}
    def add(path,source):coverage.setdefault(path,[]).append(source)
    for owner,wardrobe in _obj(look.get('subjects')).items():
        for bucket in ('garments','accessories'):
            for item in wardrobe.get(bucket,[]):
                if item.get('state')=='absent':continue
                root=f"production.look.subjects.{owner}.{bucket}.{item['id']}"
                if bucket=='garments' and item.get('kind','garment')=='garment' and any(item.get(k) for k in ('cut','material','pattern','colors','construction','fiber','weave','finish','thickness','body','fold_response')):
                    add(f'subjects.{owner}.clothing',root)
                    if owner=='main':add('character.clothing',root)
                for key in ('material','fiber'):
                    if isinstance(item.get(key),str) and item[key].strip():add('material',root+'.'+key)
                for key in ('weave','finish','fold_response','pattern'):
                    if isinstance(item.get(key),str) and item[key].strip():add('texture',root+'.'+key)
                material=item.get('material')
                if isinstance(material,str) and _TEXTURE_SIGNAL.search(material):add('texture',root+'.material')
    return {path:list(dict.fromkeys(sources)) for path,sources in coverage.items()}
