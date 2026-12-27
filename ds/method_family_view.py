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
    """Spend each round on distinct families, preserving explicit hits.

    Shared controls do not establish visual equivalence. Every row survives,
    and ready rows cannot be demoted below conditional ones.
    """
    if preserve_status:
        ready=[r for r in rows if r['status']=='ready']
        other=[r for r in rows if r['status']!='ready']
        return diverse_family_order(ready,records)+diverse_family_order(other,records)
    # Explicit identity hits remain ahead of broad hits and already occupy
    # their family's seats. Within each subsequent round preserve input rank.
    explicit=[];other=[]
    for row in rows:
        (explicit if row.get('match',{}).get('kind') in ('id','exact_name','alias') else other).append(row)
    seats={}
    for row in explicit:
        if family:=method_family(records[row['id']]):
            seats[family['id']]=seats.get(family['id'],0)+1
    rounds={}
    for row in other:
        family=method_family(records[row['id']])
        key=family['id'] if family else row['id']
        seat=seats.get(key,0)
        seats[key]=seat+1
        rounds.setdefault(seat,[]).append(row)
    return explicit+[row for seat in sorted(rounds) for row in rounds[seat]]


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
