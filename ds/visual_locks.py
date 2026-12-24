"""Resolve explicit visual locks through typed production references.

No prose matching or media access: a color token and a reference region have
an owner only through their authored bindings, regardless of entry point.
"""
from __future__ import annotations

from .appearance_controls import appearance_lock_owner
from .wardrobe_controls import WARDROBE_AXES


_IDENTITY_ROLES = {'identity', 'body', 'hair', 'clothing', 'edit_base', 'other'}
# A performance-only reference is distinct even when its region is an eye or
# mouth. Identity sources resolve the corresponding stable morphology instead.
_PART_AXES = {
    'face': ('face_shape', 'eye_shape', 'brow_shape', 'nose_shape', 'lip_shape',
             'iris_color', 'ear_structure', 'natural_asymmetry', 'facial_placement',
             'brow_detail', 'nose_detail', 'lip_detail', 'skin_tone', 'skin_region'),
    'eyes': ('eye_shape', 'iris_color'),
    'nose': ('nose_shape', 'nose_detail'),
    'mouth': ('lip_shape', 'lip_detail'),
    'skin': ('skin_tone', 'skin_region', 'skin_finish'),
    'body': ('body_proportion',),
    'hands': ('body_proportion',),
    'marks': ('skin_detail',),
    'hair': ('hair_style', 'hair_color', 'hair_topology'),
    'clothing': ('clothing', *WARDROBE_AXES),
}
_CAST_PARTS = {
    'face': ('face',), 'eyes': ('face',), 'nose': ('face',), 'mouth': ('face',),
    'skin': ('face', 'body'), 'body': ('body',), 'hands': ('body',),
    'marks': ('marks',), 'hair': ('hair',),
}


def _obj(value):
    return value if type(value) is dict else {}


def direct_lock_owner(scene: dict, path: str) -> str | None:
    """Exact field lock or fixed value; a main/character alias is the same owner."""
    fields = _obj(scene.get('fields'))
    fixed = _obj(_obj(scene.get('coherence')).get('fixed'))
    aliases = [path]
    if path.startswith('character.'):
        aliases.append('subjects.main.' + path[len('character.'):])
    elif path.startswith('subjects.main.'):
        aliases.append('character.' + path[len('subjects.main.'):])
    return next((key for key in aliases
                 if _obj(fields.get(key)).get('locked') is True or key in fixed), None)


def field_lock_owner(scene: dict, path: str) -> str | None:
    return direct_lock_owner(scene, path) or appearance_lock_owner(scene, path)


def _actor_head(scene: dict, subject: str) -> str:
    if subject == 'main' and any(type(key) is str and key.startswith('character.')
                                 for key in _obj(scene.get('fields'))):
        return 'character'
    return 'subjects.' + subject


def reference_part_lock_owner(scene: dict, subject: str, role: str, part: str) -> str | None:
    """Canonical lock owner for a specifically bound stable part, not its crop."""
    if type(subject) is not str or type(role) is not str or role not in _IDENTITY_ROLES:
        return None
    if type(part) is not str or part not in _PART_AXES:
        return None
    head = _actor_head(scene, subject)
    umbrella = ('hair' if part == 'hair' else 'clothing' if part == 'clothing' else 'appearance')
    if owner := direct_lock_owner(scene, f'{head}.{umbrella}'):
        return owner
    for axis in _PART_AXES[part]:
        if owner := direct_lock_owner(scene, f'{head}.{axis}'):
            return owner
    cast = _obj(_obj(_obj(scene.get('production')).get('cast')).get(subject))
    fixed, allowed = cast.get('fixed'), cast.get('approved_changes')
    for axis in _CAST_PARTS.get(part, ()):
        if (type(fixed) is list and axis in fixed
                or type(allowed) is list and axis in cast and axis not in allowed):
            return f'production.cast.{subject}.{axis}'
    return None


def reference_binding_rows(scene: dict):
    """Join only exact, explicitly declared reference IDs and subject ownership."""
    raw_refs = scene.get('refs')
    refs = {row['id']: row for row in raw_refs
            if type(row) is dict and type(row.get('id')) is str} if type(raw_refs) is list else {}
    rows = _obj(scene.get('production')).get('reference_bindings')
    if type(rows) is not list:
        return
    for row in rows:
        if type(row) is not dict or type(rid := row.get('ref_id')) is not str or rid not in refs:
            continue
        ref = refs[rid]
        subject = row.get('subject', ref.get('subject'))
        if type(subject) is str:
            yield rid, subject, ref, row


def protected_reference_bindings(scene: dict, policy: dict) -> dict:
    """Effective fixed identity-source metadata, scoped to the protected parts.

    Candidate projection always uses baseline locks. Contextual crops on the
    same image are independent of the fixed face/hair/body portion.
    """
    result = {}
    for rid, subject, ref, row in reference_binding_rows(scene):
        parts = row.get('parts')
        if type(parts) is not list:
            continue
        scoped = sorted(part for part in parts if reference_part_lock_owner(policy, subject, ref.get('role'), part))
        if scoped:
            regions = _obj(row.get('regions'))
            result.setdefault(subject, {})[rid] = {
                'parts': scoped, 'regions': {part: regions[part] for part in scoped if part in regions},
                'priority': row.get('priority'), 'role': ref.get('role'), 'path': ref.get('path'),
            }
    return result



# One typed property may be a fact of more than one authored axis: changing a
# fabric can affect both its material and the combination of garment fabrics.
_WARDROBE_PROPERTIES = {
    'material': ('garment_material', 'garment_pairing'),
    'fiber': ('garment_material', 'garment_pairing'),
    'weave': ('garment_material', 'garment_pairing'),
    'thickness': ('garment_material',), 'body': ('garment_material',),
    'fold_response': ('garment_material',), 'finish': ('garment_finish',),
    'colors': ('garment_palette',), 'construction': ('clothing_detail',),
    'cut': ('silhouette',), 'pattern': ('garment_pattern',),
}


def wardrobe_property_axes(kind: str, key: str) -> tuple[str, ...]:
    """Shared ownership mapping for item planning and full production patches."""
    if key in {'id', 'motion', 'wind_response'}:
        return ()
    return ('clothing', *(('ornament',) if kind == 'accessory' else ()), *_WARDROBE_PROPERTIES.get(key, ()))


def wardrobe_lock_owner(scene: dict, subject: str, kind: str, key: str) -> str | None:
    head = _actor_head(scene, subject)
    return next((owner for axis in wardrobe_property_axes(kind, key)
                 if (owner := direct_lock_owner(scene, f'{head}.{axis}'))), None)

def resolved_wardrobe_items(look: dict, subject: str, bucket: str, axis: str = 'clothing'):
    """Non-transient wardrobe facts including dereferenced local color values."""
    rows = _obj(_obj(look.get('subjects')).get(subject)).get(bucket)
    if type(rows) is not list:
        return rows if axis == 'clothing' else {}
    palette = _obj(look.get('palette'))
    result = []
    for row in rows:
        if type(row) is not dict:
            result.append(row)
            continue
        record = {key: value for key, value in row.items() if key not in {'wind_response', 'motion'}}
        if type(colors := record.get('colors')) is dict:
            record['colors'] = {part: _obj(palette.get(ref)).get('color', ref) if type(ref) is str else ref
                                for part, ref in colors.items()}
        result.append(record)
    if axis == 'clothing':
        return result
    # Narrow locks protect only the corresponding authored properties. Stable
    # item IDs keep two colors or materials on different garments distinct.
    kind = 'accessory' if bucket == 'accessories' else 'garment'
    selected = {}
    for row in result:
        if type(row) is not dict or type(row.get('id')) is not str:
            continue
        properties = {key: value for key, value in row.items() if axis in wardrobe_property_axes(kind, key)}
        if properties:
            selected[row['id']] = properties
    return selected


def palette_lock_owner(scene: dict, path: str) -> str | None:
    """Identify a palette leaf already used by a locked visible-fact owner."""
    prefix = 'production.look.palette.'
    if path == prefix[:-1] or path.startswith(prefix):
        if owner := direct_lock_owner(scene, 'palette'):
            return owner
    if not path.startswith(prefix) or not path.endswith('.color'):
        return None
    color_id = path[len(prefix):-len('.color')]
    look = _obj(_obj(scene.get('production')).get('look'))
    for subject, wardrobe in _obj(look.get('subjects')).items():
        if type(subject) is not str:
            continue
        for bucket in ('garments', 'accessories'):
            rows = _obj(wardrobe).get(bucket)
            kind = 'accessory' if bucket == 'accessories' else 'garment'
            owner = wardrobe_lock_owner(scene, subject, kind, 'colors')
            if owner and type(rows) is list and any(color_id in _obj(_obj(row).get('colors')).values() for row in rows):
                return owner
    return None
