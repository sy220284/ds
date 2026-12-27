"""Read-only, frame-local wardrobe facts shared by readiness and prompt rendering.

The authored item records are the source. These adapters do not fill SceneSpec
fields, invent a fabric, or declare that every object in a scene has a material.
Only exact body/shot tags and conservative known region labels affect visibility.
"""
from copy import deepcopy
from functools import lru_cache
import re

_ACTIVE={'specified','inherited','variable'}
_SHOTS={
    'half_body':'upper','half-body':'upper','waist_up':'upper','medium':'upper',
    '半身':'upper','上半身':'upper','半身人像':'upper','上半身人像':'upper',
    'knee_up':'knee','knee-up':'knee','膝上':'knee','膝上景':'knee','七分身':'knee','three_quarter':'knee','three-quarter':'knee',
    'close_up':'face','close-up':'face','face_close_up':'face','headshot':'face',
    '面部特写':'face','脸部特写':'face','头像':'face','头肩近景':'headshoulders','头肩特写':'headshoulders',
}
_REGION_PARTS={
    '双脚':{'feet'},'左脚':{'left_foot'},'右脚':{'right_foot'},'脚部':{'feet'},'足部':{'feet'},'双脚及小腿':{'feet'},'双脚至脚踝':{'feet'},
    '左脚及小腿':{'left_foot'},'右脚及小腿':{'right_foot'},'左脚至脚踝':{'left_foot'},'右脚至脚踝':{'right_foot'},
    '下身':{'legs'},'小腿':{'legs'},'腿部':{'legs'},'下肢':{'legs'},
    '上身':{'torso'},'上衣':{'torso'},'上身外层':{'torso'},'上身内层':{'torso'},'躯干':{'torso'},
    '领口':{'neck'},'颈部':{'neck'},'肩部':{'shoulders'},'腰部':{'torso'},
    '左手':{'left_hand'},'右手':{'right_hand'},'双手':{'hands'},'袖口':{'cuffs'},
    '左袖口':{'left_cuff'},'右袖口':{'right_cuff'},'袖型':{'arms'},'袖部':{'arms'},
}
_LOCATION_PARTS={
    'left_ear':{'left_ear'},'right_ear':{'right_ear'},'both_ears':{'ears'},
    'left_wrist':{'left_hand','left_arm'},'right_wrist':{'right_hand','right_arm'},
    'neck':{'neck'},'chest':{'torso'},'waist':{'torso'},
    'hair_left':{'hair'},'hair_right':{'hair'},'hair_front':{'hair'},'hair_back':{'hair'},
}
# Only exact construction keys with known locations. A pocket, hem or closure
# may belong to different garments and cannot be attributed without evidence.
_CONSTRUCTION_PARTS={
    'collar':{'neck'},'sleeve':{'arms'},'waist':{'torso'},'skirt':{'legs'},
    'shoe_type':{'feet'},'toe':{'feet'},'sole':{'feet'},'opening':{'feet'},
    'fastening':{'feet'},'shaft':{'feet'},'sock_length':{'feet'},
}
_TEXTURE_SIGNAL=re.compile(r'纹[路理样]|织纹|斜纹|平纹|绒条|凹槽|颗粒|粗糙|磨损|折痕|折脊|缎面|哑光|拉丝|针脚|线圈|褶皱|绒毛')


def _obj(value):return value if isinstance(value,dict) else {}

def _value(fields,path):
    entry=_obj(fields.get(path))
    return entry.get('value') if entry.get('status') in _ACTIVE else None


def _tokens(framing,key):
    result=[]
    for mapping in (framing,_obj(framing.get('controls'))):
        if isinstance(mapping.get(key),list):result.extend(mapping[key])
    return result


def _owner_parts(raw,owner,owners):
    from .frame_visibility import _token
    decoded=_token(raw,owners)
    return (decoded[1] or '*') if decoded and decoded[0]==owner else None


def palette_has_frame_scope(look):
    """Distinguish a whole-frame color plan from explicitly bound local colors.

    Use the authored look, before visibility projection: a hidden cuff must
    not reclassify a color shared by a visible watch as a new global palette.
    Unknown/global regions remain conservative. Merely using a color ID on
    clothing is not enough to localize a color without a declared region.
    """
    palette = _obj(look).get("palette")
    if not palette:
        return False
    if not isinstance(palette, dict):
        return True
    bound = set()
    for wardrobe in _obj(_obj(look).get("subjects")).values():
        for bucket in ("garments", "accessories"):
            items = _obj(wardrobe).get(bucket, [])
            if not isinstance(items, list):
                continue
            for item in items:
                for region, color in _obj(_obj(item).get("colors")).items():
                    if isinstance(region, str) and isinstance(color, str):
                        bound.add((color, region))
    for key, color in palette.items():
        region = _obj(color).get("region")
        if not isinstance(region, str) or not region:
            return True
        # Explicit frame/background regions cannot be localized by an
        # unrelated item using the same color ID. Other custom region names
        # require an exact local binding, not an inferred garment name.
        if region in ("whole_frame", "whole frame", "全局", "整幅", "全幅", "全画面", "整幅画面",
                      "整个画面", "整张", "整体", "背景", "环境", "前景", "中景", "后景"):
            return True
        if region not in _REGION_PARTS and region not in _LOCATION_PARTS and (key, region) not in bound:
            return True
    return False

def visible_wardrobe(scene):
    """Return (look copy, omitted item trace). Full source scene remains untouched.

    A visible item/body tag overrides a shot-size hint. Explicit subject exclusion
    or partial scope is authoritative. Unrecognized prose/regions are retained.
    """
    from .frame_visibility import _PARTS, _expand, _owners, _covers, explicit_body_part_exclusions, ear_part_visible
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
    scopes=_obj(framing.get('subject_visibility')); omitted=[]; owners=_owners(scene)
    hidden_by_owner={}
    for owner,wardrobe in list(_obj(look.get('subjects')).items()):
        scope=_obj(scopes.get(owner)); mode=scope.get('mode'); parts=_expand(scope.get('parts',[]))
        visible={p for token in _tokens(framing,'visible') if (p:=_owner_parts(token,owner,owners)) is not None}
        excluded={p for token in _tokens(framing,'excluded') if (p:=_owner_parts(token,owner,owners)) is not None}
        required=_expand(visible); hidden=_expand(excluded) | explicit_body_part_exclusions(scene, owner)
        hidden_by_owner[owner]=hidden

        def subregion_hidden(region):
            if not region:
                return False
            # A group is hidden only when all its endpoints are excluded.
            # Excluding one sleeve does not erase the other sleeve's color.
            if all(_covers(hidden, part) for part in region):
                return True
            expanded = _expand(region)
            if mode=='partial' and 'clothing' not in parts and not expanded & parts:
                return True
            if not expanded & required:
                if level in ('upper','knee') and 'feet' in expanded:return True
                if level=='upper' and 'legs' in expanded:return True
                if level=='face' and not expanded & {'face','hair','neck','ears','left_ear','right_ear'}:return True
                if level=='headshoulders' and not expanded & {'face','hair','neck','ears','left_ear','right_ear','shoulders','torso'}:return True
            return False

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
                # A bilateral item's carrier is visible if either endpoint
                # survives. Do not let an excluded child hide its sibling.
                pair = next((group for group in ('feet','hands','ears') if group in region),None)
                pair_parts = {'feet':('left_foot','right_foot'),'hands':('left_hand','right_hand'),
                              'ears':('left_ear','right_ear')}.get(pair,())
                def endpoint_visible(part):
                    if part in ('left_ear','right_ear'):
                        return ear_part_visible(scene,owner,part,explicit_item=explicit_item)
                    if _covers(hidden,part):
                        return False
                    return (mode!='partial' or _covers(parts,part) or explicit_item
                            or 'clothing' in parts)
                surviving = [part for part in pair_parts if endpoint_visible(part)]
                if mode=='offscreen' or '*' in hidden:reason='subject_outside_frame'
                elif explicit_hide or (pair and not surviving) or (not pair and region&hidden):
                    reason='item_region_excluded'
                elif bucket=='accessories' and item.get('location') in ('left_ear','right_ear') and not ear_part_visible(scene,owner,item['location'],explicit_item=explicit_item):
                    reason='item_region_excluded'
                elif mode=='partial':
                    allowed=bool(region&parts)
                    if bucket=='garments' and 'clothing' in parts:allowed=True
                    if bucket=='accessories' and ('accessories' in parts or (region & {'ears','left_ear','right_ear'} and 'face' in parts)):allowed=True
                    if not allowed and not explicit_item:reason='outside_subject_visible_parts'
                if not reason and not explicit_item and not (region&required):
                    if level in ('upper','knee') and region & {'feet','left_foot','right_foot'}:reason='outside_authored_shot'
                    elif level=='upper' and 'legs' in region:reason='outside_authored_shot'
                    elif level=='face' and region and not region&{'face','hair','neck','ears','left_ear','right_ear'}:reason='outside_authored_shot'
                if reason:
                    omitted.append({'path':path,'reason':reason})
                    continue
                if pair and len(surviving)==1:
                    side='左' if surviving[0].startswith('left_') else '右'
                    if bucket=='accessories' and pair=='ears':
                        item['location']=surviving[0]
                        # A total count across both ears is not a count for
                        # the visible ear unless exactly one on each is known.
                        if item.get('count')==2:item['count']=1
                        else:item.pop('count',None)
                    elif bucket=='garments' and pair in ('feet','hands'):
                        old_region=item['region']
                        item['region']=(side+old_region[1:] if old_region.startswith(('双脚','双手'))
                                        else side+('脚' if pair=='feet' else '手'))
                if bucket=='garments':
                    projected_leaf_removed=False
                    for attribute, regions in (('colors', _REGION_PARTS), ('construction', _CONSTRUCTION_PARTS)):
                        choices = item.get(attribute, {})
                        for key in list(choices):
                            if subregion_hidden(regions.get(key, set())):
                                omitted.append({'path':path+'.'+attribute+'.'+key,'reason':'item_subregion_excluded'})
                                choices.pop(key)
                                projected_leaf_removed=True
                        if attribute in item and not choices:
                            item.pop(attribute)
                    # Drop an emptied author detail only if this frame has
                    # actually removed a leaf. Region-only legacy adapter
                    # records were already region-only; preserve their
                    # original visibility behavior without inventing detail.
                    if projected_leaf_removed and not set(item)-{'id','region','kind'}:
                        omitted.append({'path':path,'reason':'no_visible_item_detail'})
                        continue
                kept.append(item)
            if bucket in wardrobe:
                if kept:wardrobe[bucket]=kept
                else:wardrobe.pop(bucket)
        if ('hair' in hidden or '*' in hidden or mode=='offscreen' or
                mode=='partial' and 'hair' not in parts):
            for key in ('hair_motion','hair_wind_response'):
                if key in wardrobe:
                    wardrobe.pop(key)
                    omitted.append({'path':f'production.look.subjects.{owner}.{key}','reason':'hair_outside_frame'})
        if not wardrobe:look['subjects'].pop(owner)
    if 'subjects' in look and not look['subjects']:look.pop('subjects')
    # A global color remains a frame-level declaration. Only omit a color
    # specifically bound to a hidden known body region for the unique subject,
    # when no still-visible item uses it. When shared, omit only the hidden
    # region. Never delete a general palette role.
    if len(owners)==1:
        owner=next(iter(owners))
        # The renderer/validator may have already projected away the entire
        # item; the original frame exclusions still bind the palette region.
        hidden=hidden_by_owner.get(owner)
        if hidden is None:
            excluded={p for token in _tokens(framing,'excluded') if (p:=_owner_parts(token,owner,owners)) is not None}
            hidden=_expand(excluded) | explicit_body_part_exclusions(scene, owner)
        used = {ref for wardrobe in _obj(look.get('subjects')).values()
                for bucket in ('garments','accessories') for item in wardrobe.get(bucket,[])
                for ref in item.get('colors',{}).values()}
        for key,color in list(_obj(look.get('palette')).items()):
            region=_REGION_PARTS.get(color.get('region'),set())
            if region and all(_covers(hidden, part) for part in region):
                if key in used:
                    # Another visible item still needs the actual color.
                    # Its hidden palette-zone annotation is not a target.
                    color.pop('region')
                    omitted.append({'path':f'production.look.palette.{key}.region','reason':'color_region_excluded'})
                else:
                    look['palette'].pop(key)
                    omitted.append({'path':f'production.look.palette.{key}','reason':'color_region_excluded'})
        if 'palette' in look and not look['palette']:look.pop('palette')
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

def wardrobe_goal_review(before, after, *, subject=None):
    """Keep confirmed scene prose bound to actual visible same-owner clothing.

    Cover the first summary-to-item transfer and subsequent structured item
    edits, including whole-look revisions. Unknown or hidden item text cannot
    substitute for an explicit visible author description.
    """
    from .actor_applicability import stored_actor_path
    from .scene_context import _contains_unquoted, goal_literal_review
    from .author_facts import field_text
    old,_=visible_wardrobe(before)
    new,_=visible_wardrobe(after)
    old_subjects=old.get("subjects",{})
    new_subjects=new.get("subjects",{})
    # A summary may be the only prior clothing source.
    from .look_contract import _declared_subjects
    owners=({subject} if subject is not None else _declared_subjects(before))
    goals=(before["goal"],after["goal"])
    def leaves(look,actor,axis):
        bucket="garments" if axis=="clothing" else "accessories"
        keys=("cut","material","pattern","fiber","weave","finish") if axis=="clothing" else ("label","shape","material","finish","attachment")
        return [(f"production.look.subjects.{actor}.{bucket}.{item['id']}.{key}",item[key])
                for item in look.get(actor,{}).get(bucket,[])
                if item.get("state")!="absent" and (axis!="clothing" or item.get("kind","garment")=="garment")
                for key in keys if isinstance(item.get(key),str) and len(item[key].strip())>=2]
    summary=goal_literal_review(before,after)
    summary_rows={row["path"]:row["previous_fragments"] for row in summary["conflicts"]} if summary else {}
    unresolved={}
    for actor in sorted(owners):
        for axis in ("clothing","ornament"):
            path=stored_actor_path(before["fields"],f"subjects.{actor}.{axis}")
            new_path=stored_actor_path(after["fields"],f"subjects.{actor}.{axis}")
            old_leaves=leaves(old_subjects,actor,axis)
            new_leaves=leaves(new_subjects,actor,axis)
            visible=[value for _,value in new_leaves]
            for fragment in summary_rows.get(path,()):
                if not any(_contains_unquoted(value,fragment) for value in visible):
                    unresolved.setdefault(path,[]).append(fragment)
            summary_text=field_text(after["fields"],new_path)
            for old_path,fragment in old_leaves:
                if (all(_contains_unquoted(goal,fragment) for goal in goals)
                        and not any(_contains_unquoted(value,fragment)
                                    for value in [*visible,summary_text])):
                    unresolved.setdefault(old_path,[]).append(fragment)
    if not unresolved:
        return None
    conflicts=[{"path":path,"previous_fragments":list(dict.fromkeys(fragments))}
               for path,fragments in sorted(unresolved.items())]
    return {"related_path":conflicts[0]["path"],"conflicts":conflicts,
            "next_action":"revise_goal_or_field_explicitly"}


_MATERIAL_CLASSES = {
        "针织","亚麻","丝缎","毛呢","防撕裂织物","欧根纱","绉织物","蚕丝","再生纤维",
        "合成纤维","保暖填充","棉","天鹅绒","蕾丝","传统丝织","传统织锦","天然皮革",
        "合成革","金属丝","珠光","树脂","牛仔","灯芯绒","帆布","泡泡纱","法兰绒",
        "人造羊羔绒","棉缎","网布",
}


@lru_cache(maxsize=1)
def _material_registry():
    """Map exact registered material renderings to reviewed category tags."""
    from .assets import load_asset_catalog
    from .wardrobe_options import OPTIONS
    classes = _MATERIAL_CLASSES
    registry={}
    for row in load_asset_catalog()["assets"]:
        if not row["target"].endswith(".garment_material"):
            continue
        value=row["value"]
        if isinstance(value,dict):
            value="；".join(f"{key}：{text}" for key,text in value.items())
        if isinstance(value,str):
            registry.setdefault(value,set()).update(classes & set(row.get("tags",[])))
    # Exact hand-maintained names are small and independently reviewed.
    for row in OPTIONS:
        if "garment" not in row["kinds"] or not isinstance(value:=row["values"].get("material"),str):
            continue
        name=row["name"]
        aliases={c for c in classes if name==c}
        aliases.update(c for c in ("针织","牛仔","网布") if name.endswith(c) or name.startswith(c))
        registry.setdefault(value,set()).update(aliases)
    return registry


def wardrobe_material_issues(scene):
    """Known material exclusions are checked before preview/apply and delivery.

    Only definite garment-material exclusions for one known physical actor,
    and known material values, can block. Mixed/unknown material composition
    cannot be inferred from a surface resemblance or a free scene noun.
    """
    from .actor_applicability import scene_actor_ids, stored_actor_path
    from .author_facts import scoped_clauses, field_text
    fields=scene.get("fields",{})
    if not isinstance(fields,dict):
        return []
    actors=scene_actor_ids(scene)
    if len(actors)!=1:
        return []
    actor=next(iter(actors))
    classes=_MATERIAL_CLASSES
    pattern="|".join(sorted(map(re.escape,classes),key=len,reverse=True))
    excluded={}
    for text in (scene.get("goal"),field_text(fields,"negative")):
        if not isinstance(text,str):continue
        for start,word,uncertain in scoped_clauses(text):
            if uncertain or text[start:start+len(word)]!=word:continue
            phrase=word.strip()
            phrase=re.sub(r"^(?:排除项|排除|负面提示)[：:]\s*","",phrase)
            match=re.fullmatch(r"(?:不穿|不要穿|禁止穿|不采用|不使用)(?:任何)?("+pattern+r")(?:面料|材质|衣物|服装|衣服)?",phrase)
            if not match:
                match=re.fullmatch(r"(?:不要|禁止|避免|排除)(?:任何)?("+pattern+r")(?:面料|材质|衣物|服装|衣服)",phrase)
            if match:excluded.setdefault(match[1],word.strip())
    if not excluded:return []
    registry=_material_registry()
    values=[]
    for axis in ("garment_material","clothing"):
        path=stored_actor_path(fields,f"subjects.{actor}.{axis}")
        item=fields.get(path,{})
        if isinstance(item,dict) and item.get("status") in _ACTIVE:
            value=item.get("value")
            if isinstance(value,dict):
                value="；".join(f"{key}：{text}" for key,text in value.items())
            if isinstance(value,str):values.append((f"fields.{path}",value))
    subject=_obj(_obj(_obj(_obj(scene.get("production")).get("look")).get("subjects")).get(actor))
    for item in subject.get("garments",[]) if isinstance(subject.get("garments"),list) else ():
        if not isinstance(item,dict) or item.get("kind","garment")!="garment":continue
        for axis in ("material","cut","fiber","weave"):
            if isinstance(value:=item.get(axis),str):
                values.append((f"production.look.subjects.{actor}.garments.{item.get('id')}.{axis}",value))
    # Exact author-owned garment labels also survive historical unstructured
    # accepted prose. A generic material/cloth scene noun does not establish
    # the garment's material; no inference from a quoted label or question.
    goal=scene.get("goal")
    if isinstance(goal,str):
        for start,word,uncertain in scoped_clauses(goal):
            if uncertain or goal[start:start+len(word)]!=word:
                continue
            if match:=re.fullmatch(r"(?:服装材质|服装面料|衣料)[：:]\s*("+pattern+r")(?:面料|材质)?",word.strip()):
                if not any(value==match[1] for _,value in values):
                    values.append(("goal",match[1]))
    issues=[]
    for path,value in values:
        categories=set(registry.get(value,()))
        # Exact material names and bounded names of clothing items. Never
        # interpret arbitrary compound blends or prose descriptions as proof.
        if value in classes:categories.add(value)
        if match:=re.fullmatch(r"(?:"+pattern+r")(?:面料|材质|上衣|外套|衬衫|衣服|长裙)",value):
            categories.update(c for c in classes if value.startswith(c))
        # Explicit cut qualifier with a material followed by a garment noun
        # is not needed to disprove exact registry values.
        for category in sorted(categories & set(excluded)):
            issues.append({"severity":"error","code":"WARDROBE_MATERIAL_EXCLUDED","path":path,
                           "related_path":"negative","message":f"衣装材质「{category}」与作者明确排除「{excluded[category]}」冲突。"})
    return issues
