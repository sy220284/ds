"""User-facing grouping of registered shared-control families.

Grouping means a shared control contract, not equal rendered images. Exact
queries still expose individual effects; broad recommendations try independent
families before repeating siblings, without changing ready/conditional rank.
"""
FAMILY_LABELS={
    'ratio_skeleton':'比例构造',
    'visual_skeleton':'视觉骨架与节奏',
    'camera_look':'相机观感',
}


def method_family(record:dict)->dict|None:
    category,identity=record['category'],record['id']
    key=(
        'ratio_skeleton' if category=='29' and identity.startswith('ratio-')
        else 'visual_skeleton' if category=='30' and identity.startswith('pattern-')
        else 'camera_look' if category=='33' and identity.startswith('ds-camera-look-')
        else None
    )
    return {'id':key,'label':FAMILY_LABELS[key],'scope':'shared_controls_not_equal_visual_effect'} if key else None


def family_details(record:dict)->dict:
    family=method_family(record)
    if not family:return {}
    result={'family':family}
    if family['id']=='camera_look':
        from .camera_look import camera_look_preset_summary
        result['camera_look_preset']=camera_look_preset_summary(record)
    return result


def diverse_family_order(rows:list[dict],records:dict,*,preserve_status:bool=False)->list[dict]:
    """Keep rank of first sibling; defer subsequent same-family siblings.

    This is a diversity preference, not a disabled/filtered decision. No
    member is lost and verified ready rows cannot be demoted below conditional.
    """
    if preserve_status:
        ready=[r for r in rows if r['status']=='ready']
        other=[r for r in rows if r['status']!='ready']
        return diverse_family_order(ready,records)+diverse_family_order(other,records)
    first=[];later=[];seen=set()
    for row in rows:
        family=method_family(records[row['id']])
        if not family or family['id'] not in seen:
            first.append(row)
            if family:seen.add(family['id'])
        else:later.append(row)
    return first+later


def collapse_equal_camera_looks(rows:list[dict],records:dict)->tuple[list[dict],int]:
    """One visible-intent candidate per verified complete camera vector.

    Retain named alternate reference IDs and counts, never claim equivalent
    source receipts or image pixels. Incomplete/conditional choices do not
    prove equality. This affects only recommendation presentation.
    """
    from .camera_look import camera_look_visual_signature,camera_look_effect_summary
    seen={};out=[];collapsed=0
    for row in rows:
        record=records[row["id"]]
        witness=row.get("recommended") or {}
        params=witness.get("parameters")
        if "camera_look" in record and row.get("status")=="ready":
            signature=camera_look_visual_signature(params)
            if signature is not None:
                if signature in seen:
                    seen[signature].setdefault("same_effect_reference_ids",[]).append(row["id"])
                    collapsed+=1;continue
                row["camera_look_selected_effect"]=camera_look_effect_summary(params)
                seen[signature]=row
        out.append(row)
    return out,collapsed
