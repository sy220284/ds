"""Optional static morphology detail axes; never transient emotion or physiology."""

STATIC_APPEARANCE_AXES = {
    'ear_structure': '耳廓与耳垂结构',
    'natural_asymmetry': '局部自然不对称',
    'facial_placement': '五官相对位置',
    'brow_detail': '眉毛局部密度与毛流',
    'nose_detail': '鼻小柱与鼻翼基底',
    'lip_detail': '唇珠与唇缘细节',
    'body_proportion': '稳定身体比例',
    'hair_topology': '多发束与编结拓扑',
    'skin_region': '局部皮肤结构与色差',
}

STATIC_APPEARANCE_ALIASES = {
    'ear_structure': ('耳廓耳垂', '耳廓与耳垂结构'),
    'natural_asymmetry': ('自然不对称', '局部自然不对称'),
    'facial_placement': ('五官相对位置',),
    'brow_detail': ('眉毛疏密', '眉毛局部密度与毛流'),
    'nose_detail': ('鼻小柱', '鼻小柱与鼻翼基底'),
    'lip_detail': ('唇珠唇缘', '唇珠与唇缘细节'),
    'body_proportion': ('稳定身材比例', '稳定身体比例'),
    'hair_topology': ('发束拓扑', '多发束与编结拓扑'),
    'skin_region': ('局部肤质', '局部皮肤结构与色差'),
}

STATIC_APPEARANCE_UMBRELLAS = {
    'ear_structure': 'appearance',
    'natural_asymmetry': 'appearance',
    'facial_placement': 'appearance',
    'brow_detail': 'appearance',
    'nose_detail': 'appearance',
    'lip_detail': 'appearance',
    'body_proportion': 'appearance',
    'hair_topology': 'hair',
    'skin_region': 'appearance',
}

STATIC_APPEARANCE_CAST = {
    'ear_structure': ('face',),
    'natural_asymmetry': ('face',),
    'facial_placement': ('face',),
    'brow_detail': ('face',),
    'nose_detail': ('face',),
    'lip_detail': ('face',),
    'body_proportion': ('body',),
    'hair_topology': ('hair',),
    'skin_region': ('face', 'body'),
}

# Only the axes with a determinate local scope are automatically projected.
# skin_region/body_proportion may span cropped body regions; require authors
# to opt in using include_fields when their prose applies to the visible part.
STATIC_APPEARANCE_VISIBLE_PARTS = {
    'ear_structure': ('face',),
    'natural_asymmetry': ('face',),
    'facial_placement': ('face',),
    'brow_detail': ('face', 'brows'),
    'nose_detail': ('face', 'nose'),
    'lip_detail': ('face', 'mouth'),
    'hair_topology': ('hair',),
}
