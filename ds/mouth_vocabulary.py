"""Independent aperture, teeth, smile curve, side and phase facts."""
MOUTH_TERMS={
 'mouth_expression':{
  'closed':('闭唇','闭口','嘴唇闭合','双唇闭合'),
  'pressed':('抿嘴','抿唇','双唇轻抿','微抿双唇'),
  'open_any':('张口','张嘴','嘴巴张开','嘴唇张开'),
  'parted':('微张唇','嘴唇微张','嘴唇微启','唇缝微分','唇间微开'),
  'open':('明显张口','大幅张口','张大嘴'),
  'teeth':('露齿','露牙','露出牙齿','牙齿可见','上齿可见','露上齿'),
  'smile':('笑','笑容','笑意'),
  'subtle':('微笑','浅笑','小弧笑','轻微笑意'),
  'clear':('明显笑意','明显微笑'),
  'broad':('大笑','开怀大笑','大幅笑意'),'broad_teeth':('露齿大笑','大笑露齿'),
  'closed_smile':('闭唇浅笑','闭唇微笑','闭唇小弧笑','不露齿闭唇笑'),
  'open_smile':('开口笑','张口笑','张嘴笑'),
  'emerging':('笑意刚起','笑容渐渐展开','笑意渐渐展开','笑弧由静息渐展'),
  'held':('保持笑弧',),
  'fading':('笑意消退','笑容消退','笑意正在回落','笑弧快要回平'),
  'one_corner':('单侧嘴角笑','一侧嘴角上扬'),
  'one_subtle_corner':('单侧嘴角微笑',),
  'left_corner':('左侧嘴角笑','左嘴角微挑'),
  'left_subtle_corner':('左侧嘴角微笑',),
  'right_corner':('右侧嘴角笑','右嘴角微挑'),
  'right_subtle_corner':('右侧嘴角微笑',),
  'both_corners':('双侧嘴角上扬','两侧嘴角微微上扬','双侧嘴角'),
 }
}
# Current action explicitly declares an opening, not its magnitude.
# Its action phase stays in expression; the aperture fact can be checked
# against independent mouth specifications without overwriting them.
MOUTH_OPEN_ACTIVITY = r"(?:正在)?(?:张嘴|张口)打哈欠"

# A full aperture / smile-shape declaration is a mouth control, not the
# shorter emotional keyword contained inside it. Keep the literal spelling.
# Bare affect words such as 微笑/浅笑 remain a general expression choice.
_EXPLICIT_KEYS = ('closed','pressed','open_any','parted','open','closed_smile',
                  'open_smile','broad_teeth','one_corner','left_corner','right_corner',
                  'one_subtle_corner','left_subtle_corner','right_subtle_corner',
                  'both_corners','emerging','held','fading')
MOUTH_LITERAL_PHRASES = frozenset(phrase for key in _EXPLICIT_KEYS
                                  for phrase in MOUTH_TERMS['mouth_expression'][key])
import re as _re
MOUTH_LITERAL_PATTERN = _re.compile('(?:'+'|'.join(_re.escape(p) for p in
    sorted(MOUTH_LITERAL_PHRASES,key=lambda v:(-len(v),v)))+')')

MOUTH_PARENTS={('mouth_expression',k):v for k,v in {
 'pressed':('closed',),'parted':('open_any',),'open':('open_any',),
 'subtle':('smile',),'clear':('smile',),'broad':('smile',),
 'closed_smile':('closed','subtle'),'open_smile':('open_any','smile'),'broad_teeth':('broad','teeth'),
 'left_corner':('one_corner',),'right_corner':('one_corner',),'one_corner':('smile',),
 'one_subtle_corner':('one_corner','subtle'),
 'left_subtle_corner':('left_corner','one_subtle_corner'),
 'right_subtle_corner':('right_corner','one_subtle_corner'),
}.items()}
MOUTH_ASSET_FACTS={k:() for k in ('mouth-motion-level-closed','mouth-motion-subtle-closed-smile','mouth-motion-one-corner-flat','mouth-motion-press-light','mouth-motion-part-small','mouth-motion-part-soft-oval','mouth-motion-teeth-tiny','mouth-motion-teeth-broad','mouth-motion-corner-down','mouth-motion-smile-emerging','mouth-motion-smile-fading')}


def typed_mouth_facts(value:dict,*,expression=False):
    """Return explicit (key, polarity) from the actual canonical state."""
    state=value.get('mouth' if expression else 'state')
    if state in ('closed','pressed','parted','open'):yield state,True
    if expression and state=='smile':yield 'smile',True
    teeth=value.get('teeth_visible')
    if type(teeth) is bool:yield 'teeth',teeth
    if expression:return
    intensity=value.get('smile_intensity')
    if intensity=='none':yield 'smile',False
    elif intensity in ('subtle','clear','broad'):yield intensity,True
    phase=value.get('smile_phase')
    if phase in ('emerging','held','fading'):yield phase,True
    corner=value.get('corner');side={'left':'left_corner','right':'right_corner','both':'both_corners'}.get(corner) if isinstance(corner,str) else None
    if side:yield side,True
    if state in ('closed','pressed') and intensity=='subtle':yield 'closed_smile',True
    if state in ('open','parted') and intensity in ('subtle','clear','broad'):yield 'open_smile',True
