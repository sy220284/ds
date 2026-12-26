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
    return {'family':family} if family else {}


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
