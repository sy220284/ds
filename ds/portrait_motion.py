"""Finite solo-portrait evidence and normalized silhouette planning.

A pose box encloses the visible silhouette. Its height is not an estimate of
stature. Never infer identity, motion or body dimensions from percentage alone.
"""
import re

from .goal_claims import goal_pieces
from .author_facts import (LOCAL_SMALL_OBJECT, HELD_SMALL_RELATION, STATIC_SEATED, STATIC_STANDING, WALK_ACTIVITY, WAIT_ACTIVITY, BOOK_READING, PHONE_USE, local_object_key,
                           excluded_local_objects, held_object_conflicts, visible_text, manner_core, HAIR_ADJUST, CHAIR_BACK_LEAN)

BACKSTEP = r"(?:倒退(?:着)?走|倒着走|向后(?:倒)?退(?:一步)?|后退(?:一步)?|倒退一步)"
STRIDE = r"(?:奔跑|跑步|跑动|迈步|跨步|上楼梯|下楼梯|踢球|" + WALK_ACTIVITY + ")"
JUMP = r"(?:跳跃|跳起|起跳|腾空|跃起)"
JUMP_PREP = r"(?:准备跳起|准备起跳|起跳前|屈膝蓄力)"
LAND = r"(?:落地|刚落地|已经落地|已落地|着地|已经着地|已着地|着地瞬间|落地瞬间|落地后)"
LOW = r"(?:蹲下|蹲着|蹲姿|半蹲|跪姿|跪坐|跪下|蹲在.+|系鞋带|双手触地)"
SEAT = r"(?:坐着|坐姿|坐下|盘腿坐|坐在.+)"
LYING = r"(?:侧躺|侧卧|平躺|仰卧|俯卧|趴着|躺下|躺在.+)(?:一手撑头(?:听人说话)?)?"
STRETCH = r"(?:伸懒腰|伸展身体|伸个懒腰)"
UPPER = r"(?:" + HAIR_ADJUST.pattern + r"|双手抱臂|双臂交叉|双手插兜|双手插袋|抬手遮阳|挥手|双手合十|手指贴在嘴唇上|(?:左手|右手|一手|单手|双手)托腮)"
from .mouth_vocabulary import MOUTH_OPEN_ACTIVITY
FACE = r"(?:打哈欠|哈欠打到一半|打了个哈欠|眨眼|闭眼|眼睛半闭|半闭眼|嘴唇张开|闭眼微笑|抿嘴|微笑|大笑|" + MOUTH_OPEN_ACTIVITY + r")"
FOOT = r"(?:一脚刚落地另一脚脚尖还没离地|脚尖先落地|脚跟抬起|重心后移)"
KINDS = (("lying", LYING), ("seated", SEAT), ("low", LOW), ("backstep", BACKSTEP),
         ("stride", STRIDE), ("jump_prepare", JUMP_PREP), ("landing", LAND), ("jump", JUMP), ("foot", FOOT), ("stretch", STRETCH), ("upper", UPPER), ("face", FACE))
LABELS = {"lying":"卧姿全身", "low":"低姿全身", "seated":"坐姿全身", "jump":"腾跃全身", "jump_prepare":"起跳准备全身", "landing":"落地全身"}
FACE_SIZE = re.compile(r"(?:脸部?|面部|头部)(?:仅|只)?占(?:画高|画面高度)\s*(\d{1,3}(?:\.\d+)?)"
                       r"(?:[%％]?\s*[-–—至~～]\s*(\d{1,3}(?:\.\d+)?))?\s*[%％]")
HEADS = re.compile(r"(?:([四五六七八九十]|[4-9](?:\.\d+)?|10)头身|头身比[:：]?\s*([4-9](?:\.\d+)?|10)\s*[:：]\s*1)")


def kind(text):
    if not isinstance(text, str) or re.search(r'[？?“”「」"否]|不要|未必|或者|还是|图案|画作|海报', text):
        return None
    core=manner_core(text)
    from .body_vocabulary import static_pose_literal
    if literal:=static_pose_literal(core):
        return literal.silhouette
    return next((key for key, pattern in KINDS if re.fullmatch(pattern, core)), None)


def actor_facts(fields):
    """Only inspect the unique actor's current fields, not the surrounding scene."""
    from .body_vocabulary import body_silhouette_facts
    facts = set()
    chair_back=False
    expressly_standing=False
    for path, row in fields.items():
        if not path.startswith(("subjects.", "character.")) or not path.endswith(
                (".pose", ".action", ".hand_gesture", ".footwork", ".expression")):
            continue
        if row.get("status") not in ("specified", "inherited", "variable") or str(row.get("source","")).startswith("default:"):
            continue
        value = row.get("value")
        facts.update(body_silhouette_facts(path.rsplit(".",1)[-1],value))
        if isinstance(value, str):
            for part in re.split("[，,；;。]", value):
                part=part.strip()
                if path.endswith(".pose"):
                    chair_back |= bool(CHAIR_BACK_LEAN.fullmatch(part))
                    expressly_standing |= bool(STATIC_STANDING.fullmatch(manner_core(part))) or part.startswith("站在")
                if k := kind(part):
                    facts.add(k)
    if chair_back and not expressly_standing:
        facts.add("seated")
    return facts


def pose_kind(fields):
    facts = actor_facts(fields)
    return next((name for name, _ in KINDS if name in facts), None)


def _local_action_parts(value):
    """A generic reading predicate may share one proved book-use action.

    Keep both authored clauses, but never convert bare reading to a prop or
    admit arbitrary compound activities just because one part uses a book.
    """
    if not isinstance(value,str):
        return []
    if LOCAL_SMALL_OBJECT.fullmatch(value):
        return [value]
    parts=[p.strip() for p in re.split(r"[，,；;。]",value) if p.strip()]
    if len(parts)==2 and "阅读" in parts and any(re.fullmatch(BOOK_READING,p) for p in parts):
        return parts
    return []


def crop_compatible(value, scale, *, local_object=False):
    """Exempt only wholly understood local actions from the full-body guard."""
    if not isinstance(value, str):
        return False
    allowed = {"face"}
    if scale == "半身":
        allowed.update(("upper", "seated"))
    elif scale == "七分身":
        allowed.add("upper")
    parts = [part.strip() for part in re.split("[，,；;。]", value) if part.strip()]
    from .semantic_domains import hand_atom
    if local_object and scale in ("半身", "七分身") and _local_action_parts(value):
        return True
    return bool(parts) and all(kind(part) in allowed or
                               re.fullmatch(WAIT_ACTIVITY, manner_core(part)) or
                               (scale in ("半身", "七分身") and re.fullmatch(WALK_ACTIVITY, part)) or
                               (local_object and scale in ("半身", "七分身") and (LOCAL_SMALL_OBJECT.fullmatch(part) or hand_atom(part)))
                               for part in parts)


_CHIN_REST = re.compile(r"(左手|右手|一手|单手|双手)托腮")


def chin_rest_gesture(scene, owner):
    fields=scene.get("fields",{})
    path=("character.hand_gesture" if owner=="main" and "character.hand_gesture" in fields
          else f"subjects.{owner}.hand_gesture")
    row=fields.get(path,{})
    value=row.get("value")
    return value if row.get("status") in ("specified","inherited","variable") and isinstance(value,str) and _CHIN_REST.fullmatch(value) else None


def _contact_hidden_parts(scene, owner):
    """Reuse shared typed and exact body-exclusion evidence."""
    from .frame_visibility import explicit_body_part_exclusions, motion_part_visible, _scopes, _covers
    excluded = explicit_body_part_exclusions(scene, owner)
    scope = _scopes(scene).get(owner, {})
    hidden = {part for part in ("left_hand", "right_hand")
              if not motion_part_visible(scene, owner, part, explicit_excluded=excluded)}
    # A cheek contact does not require every face child (e.g. two eyes).
    # Preserve the existing contact endpoint, not a whole-face requirement.
    if ("face" in excluded or scope.get("mode") == "offscreen" or
            scope.get("mode") == "partial" and not _covers(scope.get("parts", []), "face")):
        hidden.add("face")
    return hidden


def chin_rest_crop_conflict(scene, owner, gesture):
    """Only explicit exclusion of the stated cheek/hand endpoints blocks this crop."""
    match=_CHIN_REST.fullmatch(gesture)
    if not match:
        return False
    hidden=_contact_hidden_parts(scene,owner)
    left,right="left_hand" in hidden,"right_hand" in hidden
    side=match[1]
    return ("face" in hidden or
            (left if side=="左手" else right if side=="右手" else left or right if side=="双手" else left and right))


def _paired_primary_contacts(value):
    """Two exactly owned, independent contact endpoints, not a whole prop."""
    from .semantic_domains import hand_atom
    if not isinstance(value,str):
        return []
    parts=[p.strip() for p in re.split(r"[，,；;。]",value) if p.strip()]
    atoms=[hand_atom(part) for part in parts]
    if len(parts)!=2 or any(not atom or atom.get("contact")=="touch" for atom in atoms):
        return []
    if {atom["hand"] for atom in atoms}!={"left","right"}:
        return []
    return parts


def _explicit_contact_pair(scene, prefix, value):
    from .author_facts import BOTH_HANDS_VISIBLE, field_text, _HELD_OBJECT_KEYS
    from .semantic_domains import hand_atom
    from .body_contacts import literal_primary_hand_conflicts
    fields=scene.get("fields",{})
    if not BOTH_HANDS_VISIBLE.fullmatch(field_text(fields,"occlusion")):
        return []
    parts=_paired_primary_contacts(value)
    if not parts or literal_primary_hand_conflicts(fields,scene.get("goal"),[prefix]):
        return []
    excluded=excluded_local_objects(fields,scene.get("goal"))
    for part in parts:
        atom=hand_atom(part)
        key="umbrella" if atom["object"] in ("伞","伞柄","雨伞柄") else _HELD_OBJECT_KEYS.get(atom["object"])
        if key in excluded:
            return []
    return parts


def local_object_capture(scene, owner):
    """Exact local object activity, not a guess from an arbitrary noun.

    A full-body action, unknown gesture, structured blocking/reference, or
    explicitly hidden hand cannot prove local capture. This is a proposal of
    a compatible crop, not evidence of a particular hand/object attachment.
    """
    fields=scene.get("fields",{})
    production=scene.get("production",{})
    if any(production.get(key) for key in ("blocking","timeline","cast","reference_edits")) or scene.get("refs"):
        return None
    prefix="character." if owner=="main" and any(p.startswith("character.") for p in fields) else f"subjects.{owner}."
    if any(fields.get(prefix+a,{}).get("status") in ("specified","inherited","variable")
           and not str(fields[prefix+a].get("source","")).startswith("default:")
           for a in ("footwork","body_balance","body_orientation","interaction")):
        return None
    pose=fields.get(prefix+"pose",{})
    if (pose.get("status") in ("specified","inherited","variable")
            and not str(pose.get("source","")).startswith("default:")):
        # Do not use the broad seated category ("坐在.+") as proof
        # that a transition or a leg-oriented act is local.
        value=pose.get("value")
        if not isinstance(value,str) or not STATIC_SEATED.fullmatch(manner_core(value)):
            return None
    actions=[]
    for axis in ("action","hand_gesture"):
        row=fields.get(prefix+axis,{})
        if row.get("status") not in ("specified","inherited","variable") or str(row.get("source","")).startswith("default:"):
            continue
        value=row.get("value")
        if axis=="hand_gesture" and (pair:=_explicit_contact_pair(scene,prefix,value)):
            actions.extend(pair)
            continue
        if not (local:=_local_action_parts(value)):
            return None
        actions.extend(local)
    if not actions or _contact_hidden_parts(scene,owner) & {"left_hand","right_hand"}:
        return None
    if ({local_object_key(action) for action in actions} & excluded_local_objects(fields,scene.get("goal"))
            or held_object_conflicts(fields,scene.get("goal",""),prefix)):
        return None
    return "，".join(actions)


_HOLD_PROTECTION="持物手与物件完整入画"
_READ_PROTECTION="书本与阅读关系完整入画"
_PHONE_PROTECTION="手机与使用关系完整入画"
_PAIR_PROTECTION="双手及各自接触点完整入画"
_CAPTURE_PROTECTIONS=(_HOLD_PROTECTION,_READ_PROTECTION,_PHONE_PROTECTION,_PAIR_PROTECTION)


def local_capture_protections(capture):
    """Separate witnessed attachment from mere object-directed use."""
    parts=capture.split("，") if capture else []
    if capture and _paired_primary_contacts(capture):
        return (_PAIR_PROTECTION,)
    return tuple(cue for cue,pattern in ((_HOLD_PROTECTION,HELD_SMALL_RELATION),
                                          (_READ_PROTECTION,re.compile(BOOK_READING)),
                                          (_PHONE_PROTECTION,re.compile(PHONE_USE)))
                 if any(pattern.fullmatch(part) for part in parts))


def local_capture_protection_issues(scene):
    """Revalidate the generated local-object visibility witness at delivery.

    The source-owned shot instruction must still be supported by current
    owner, action and visibility, even after arbitrary edits. Author-written
    composition is not removed or treated as a generated binding.
    """
    from .frame_visibility import _owners
    row=scene["fields"].get("composition",{})
    if (row.get("status") not in ("specified","inherited","variable")
            or not str(row.get("source","")).startswith("shot:")
            or not isinstance(value:=row.get("value"),str)):
        return []
    prose=visible_text(value)
    declared={cue for cue in _CAPTURE_PROTECTIONS
              if cue+"，裁边留出余量" in prose or cue+"；" in prose}
    if not declared:
        return []
    owners=_owners(scene)
    capture=local_object_capture(scene,next(iter(owners))) if len(owners)==1 else None
    if declared <= set(local_capture_protections(capture)):
        return []
    return [{"severity":"error","code":"PORTRAIT_LOCAL_CAPTURE_CONFLICT","path":"fields.composition",
             "related_path":"framing",
             "message":"自动局部持物或阅读保护不再得到当前主体动作、物件和可见范围的支持；请重新选取构图或明确修订动作及裁切，不覆盖作者字段。"}]


def face_claims(scene):
    goal = scene.get("goal", "")
    for start, piece in goal_pieces(scene):
        match = FACE_SIZE.fullmatch(piece)
        if match and not re.match(r"\s*(?:[?？吗]|[，,]?\s*(?:或|还是))", goal[start+len(piece):]):
            yield start, piece, float(match[1])/100, float(match[2] or match[1])/100


def _head_counts(scene):
    """Collect affirmative standalone counts from the goal and sole actor appearance."""
    text = scene.get("goal", "")
    values = set()
    def add(piece):
        if m := HEADS.fullmatch(piece.strip()):
            values.add(float(m[2]) if m[2] else
                       ("四五六七八九十".index(m[1])+4 if not m[1].isascii() else float(m[1])))
    for start, piece in goal_pieces(scene):
        if not re.match(r"\s*[？?]",text[start+len(piece):]):
            add(piece)
    fields = scene.get("fields", {})
    appearances = [row.get("value") for path,row in fields.items()
                   if path.endswith(".appearance") and row.get("status") in ("specified","inherited","variable")]
    if len(appearances) == 1 and isinstance(appearances[0],str):
        for piece in re.split(r"[，,；;。]",appearances[0]):
            add(piece)
    return values


def head_count(scene):
    counts = _head_counts(scene)
    return next(iter(counts)) if len(counts) == 1 else None


def geometry(pose, shot, ratio, x, y, height, scale, exact, face_height=None):
    """Fit a pose-specific envelope, keeping authored heights immutable."""
    family = shot.split("-")[0]
    if scale in ("七分身","面部特写","半身","头肩近景"):
        if scale == "面部特写" and face_height is not None:
            height, y = face_height, .5
        return y, height * {"七分身":.52,"面部特写":.72,"半身":.64,"头肩近景":.95}[scale] / ratio, height
    if pose == "lying":
        # A horizontal body fits the width, even on a narrow portrait canvas.
        span = min(.88, 2 * min(x, 1-x) - .06)
        width = (height * 2.4 / ratio if exact else min(span, height / .84 * .9, 1.65 / ratio))
        return (.5 if height > .4 else y), width, (height if exact else width * ratio / 2.4)
    breadth = {"seated":.68, "low":.82, "jump":.62, "jump_prepare":.62, "landing":.62, "stride":.56, "backstep":.54, "stretch": .62}.get(pose, .42)
    if not exact and family in ("portrait", "envfull"):
        # Fit against canvas width, not output pixels. Don't shrink a side
        # candidate just to keep it on a third: reject it and try the centre.
        height = min(height, {"seated":.74, "low":.66, "jump":.72, "jump_prepare":.74, "landing":.80,"stretch":.78}.get(pose, .88), .9*ratio/breadth)
        y = .5 if pose in LABELS else y
    return y, height*breadth/ratio, height


_WALK = r"(?:迈步|跨步|" + WALK_ACTIVITY + ")"
_RUN = r"(?:奔跑|跑步|跑动)"
_YAWN = r"(?:打哈欠|哈欠(?:打到一半)?|打了个哈欠)"
_HEAD_TURN = r"(?:回头|回眸|回望|转头)"


# A current jump phase and separately authored foot contact describe the
# same physical interval. A generic jump or takeoff does not establish
# either endpoint: it can describe a transition spanning both.
_AIRBORNE_PHASE = re.compile(r"(?:腾空|跳起|跃起)")
_GROUNDED_PHASE = re.compile(JUMP_PREP + "|" + LAND)
_FEET_AIRBORNE = re.compile(r"(?:双脚|两脚)(?:(?:仍|已经|已|完全|同时|都|均|全都)){0,2}(?:离地|悬空|离开地面)")
_BOTH_KNEES_CONTACT = re.compile(r"(?:双膝|两膝|两侧膝盖)(?:均|都|同时)?(?:贴地|触地|着地|接地|跪地)")



def support_phase_conflicts(fields, goal_words, prefix, add):
    """Close only proven current-phase/support opposites for one actual actor.

    Neither an asset name nor a guessed action template establishes contact.
    Goal words already exclude questions, quotes and unresolved modal scope.
    """
    from .author_facts import field_text, SEATED_SUPPORT_PREFIX, GROUND_FOOT_CONTACT, LOCAL_FOOT_LOAD, LOCAL_LEG_LOAD, balance_direction_atom
    from .intent_planner import _label

    axes = ("action", "pose", "footwork", "body_balance")
    states = {}
    balance_states = {}

    def claim(phrase, path, axis):
        value = manner_core(phrase)
        state = None
        if axis in (None, "body_balance", "pose"):
            if relative := balance_direction_atom(value):
                channel, direction = relative
                balance_states.setdefault(channel, {}).setdefault(direction, (path, phrase))
        if axis in (None, "action", "pose"):
            from .body_vocabulary import static_pose_literal
            pose=static_pose_literal(value)
            if pose and pose.body_key=="single_knee":
                states.setdefault("single_knee", (path,phrase))
            if re.fullmatch(WALK_ACTIVITY,value) or re.fullmatch(BACKSTEP,value):
                states.setdefault("walking",(path,phrase))
            if _AIRBORNE_PHASE.fullmatch(value):
                states.setdefault("body_airborne", (path, phrase))
                state = "airborne"
            elif _GROUNDED_PHASE.fullmatch(value):
                state = "grounded"
            elif value == "坐着" or SEATED_SUPPORT_PREFIX.fullmatch(value) or CHAIR_BACK_LEAN.fullmatch(value):
                states.setdefault("seat_support", (path, phrase))
        if axis in (None, "body_balance") and value == "坐骨落在支撑面":
            states.setdefault("seat_support", (path, phrase))
        if axis in (None, *axes):
            if _FEET_AIRBORNE.fullmatch(value):
                states.setdefault("feet_airborne",(path,phrase))
                state = "airborne"
            elif _BOTH_KNEES_CONTACT.fullmatch(value):
                states.setdefault("both_knees_contact",(path,phrase))
                state = "grounded"
            elif GROUND_FOOT_CONTACT.fullmatch(value) or LOCAL_FOOT_LOAD.fullmatch(value) or LOCAL_LEG_LOAD.fullmatch(value):
                state = "grounded"
        if state:
            states.setdefault(state, (path, phrase))

    for axis in axes:
        path = prefix + axis
        row = fields.get(path, {})
        if str(row.get("source", "")).startswith(("default:", "reference:", "ref:")):
            continue
        for phrase in _literal_motion_parts(field_text(fields, path)):
            claim(phrase, path, axis)
    for phrase in goal_words:
        label = _label(phrase)
        if label:
            axis, value = label
            if axis in axes:
                claim(value, prefix + axis, axis)
        else:
            claim(phrase, prefix + "action", None)

    for channel, directions in balance_states.items():
        if len(directions) > 1:
            (_,a),(b_path,b) = directions.values()
            add(b_path, a, b, "同一时刻的肩线或同一轴重心方向互斥；请明确当前身体关系。")
    if "walking" in states and "feet_airborne" in states:
        a_path,a=states["walking"]
        _,b=states["feet_airborne"]
        add(a_path,a,b,"明确同一静帧的走路与双脚同时悬空不相容；请明确是行走支撑还是跳跃阶段。")
    if "single_knee" in states and "both_knees_contact" in states:
        a_path,a=states["single_knee"]
        _,b=states["both_knees_contact"]
        add(a_path,a,b,"单膝跪地的当前支撑与双膝同时触地互斥；请明确实际支点。")
    if "airborne" in states and "grounded" in states:
        a_path, a = states["airborne"]
        g_path, g = states["grounded"]
        path = g_path if g_path.endswith((".footwork", ".body_balance")) else a_path
        add(path, a, g, "同一动作当前相位与足部接地状态互斥；请明确腾空、起跳前或落地阶段，不覆盖作者动作或支撑字段。")
    # Raised feet alone are compatible with a stationary seated person.
    # Only a whole-body airborne declaration conflicts with established
    # seated support, not an ungrounded-foot posture.
    if "body_airborne" in states and "seat_support" in states:
        _, a = states["body_airborne"]
        path, support = states["seat_support"]
        add(path, a, support, "身体腾空相位与已明确的坐姿承托互斥；请明确当前相位或支撑关系。")


def _scoped_motion_cue(scene, pattern, states=("affirmed",)):
    """Only source-scoped evidence from the current actor's author text.

    Independently negated actions cannot erase another action's witness.
    Questions and quotations do not establish a current positive condition.
    """
    from .author_facts import field_text, scoped_matches
    return (any(span.state in states for span in scoped_matches(scene.get("goal"), pattern, physical_owner=True))
            or any(("uncertain" if span.state == "uncertain" else "negated") in states
                   for span in scoped_matches(field_text(scene["fields"], "negative"), pattern, physical_owner=True)))


def _negative_motion_pattern(first, family):
    # Use the corresponding action family, but separate distinct walking,
    # running and facial actions even when their coarse silhouette matches.
    if re.fullmatch(_WALK, first):
        return _WALK
    if re.fullmatch(_RUN, first):
        return _RUN
    if re.fullmatch(_YAWN, first):
        return _YAWN
    if re.fullmatch(_HEAD_TURN, first):
        return _HEAD_TURN
    if family in ("face", "stride", "upper"):
        return re.escape(first)
    return next((pattern for key, pattern in KINDS if key == family), re.escape(first))


def motion_witness(path, value, scene):
    """Shared, scoped current-phase interpretation, never inferred pixels.

    Axis clauses describe compatible observable geometry. Authored typed axes
    remain authoritative: the derived phase can supplement a free axis only.
    """
    fields = scene["fields"]
    if not isinstance(value, str):
        return None
    from .intent_planner import _owners
    from .mature_prompt import MATURE_SOURCE
    if len(_owners(scene)) != 1 or (not str(fields.get("layout", {}).get("source","")).startswith("shot:")
                                   and fields[path].get("source") not in ("intent:literal", MATURE_SOURCE)):
        return None
    if (fields[path].get("locked") or path in scene.get("coherence", {}).get("fixed", {})
            or scene.get("refs") or scene.get("production", {}).get("cast")
            or scene.get("production", {}).get("blocking")
            or not path.endswith((".action", ".pose", ".expression", ".hand_gesture", ".head_pose"))):
        return None
    if path.endswith(".head_pose") and fields[path].get("source") == "intent:literal":
        value = value.removesuffix("；具体转向未指定")
        action = fields.get(path.rsplit(".", 1)[0] + ".action", {})
        if (action.get("status") in ("specified", "inherited", "variable")
                and isinstance(action.get("value"), str)
                and re.fullmatch(_HEAD_TURN, action["value"])):
            return None
    parts = [part.strip() for part in re.split("[，,；;。]", value) if part.strip()]
    first = next((part for part in parts if kind(part) or re.fullmatch(_HEAD_TURN, part)), "")
    k = "head_turn" if re.fullmatch(_HEAD_TURN, first) else kind(first)
    if not first or _scoped_motion_cue(scene, _negative_motion_pattern(first, k), ("negated",)):
        return None
    prefix = path.rsplit(".",1)[0]
    owner = prefix.split(".",1)[1] if prefix.startswith("subjects.") else "main"
    axes = {}
    phase = None
    from .figure_scale import full_figure
    anchors = fields.get("layout",{}).get("value",{})
    anchors = anchors.get("anchors",[]) if isinstance(anchors,dict) else []
    own = [a for a in anchors if a.get("subject")==owner]
    from .frame_visibility import explicit_body_part_exclusions, motion_part_visible
    from .visual_locks import direct_lock_owner
    excluded = explicit_body_part_exclusions(scene, owner)
    def visible(part):
        return motion_part_visible(scene, owner, part, explicit_excluded=excluded)
    def add(axis, text, endpoints=(), compatible_values=()):
        # Explicit blank/not-applicable is also an author control; never
        # replace it. The source action's own local field may be elaborated.
        other = prefix+"."+axis
        row = fields.get(other, {})
        if direct_lock_owner(scene, other) or any(not visible(p) for p in endpoints):
            return
        if (other == path or other not in fields or
                row.get("status") in ("specified","inherited","variable") and (
                    str(row.get("source","")).startswith("default:") or
                    isinstance(row.get("value"), str) and row["value"] in compatible_values)):
            axes[axis] = text

    if k == "head_turn" and len(parts) == 1:
        phase = "head_turn"
        add("body_orientation", "头部相对肩线转向回望方向，躯干尚未完全跟转，颈肩转折自然", ("head", "shoulders", "torso"))
    elif "哈欠打到一半" in parts:
        if _scoped_motion_cue(scene, r"口罩|捂嘴|闭嘴"):
            return None
        phase = "yawn_mid"
        add("mouth_expression","下颌轻降，上下唇之间形成较扁的小椭圆，开口纵向小于嘴唇横向宽度，双唇分开但未张到最大", ("mouth",),
            compatible_values=("嘴唇张开","张口","张嘴","嘴巴张开"))
        authored_lids = _scoped_motion_cue(scene, r"闭眼|睁眼|紧闭|闭目|合眼|眼睑|半闭", ("affirmed","negated","uncertain"))
        if not authored_lids and "眼" not in value:
            add("eyelids","上眼睑自然下落至半闭，仍可见部分虹膜", ("eyes",))
    elif k == "backstep" and all(part == first or kind(part) == "foot" for part in parts):
        if _scoped_motion_cue(scene, r"脚跟先|重心前|停步"):
            return None
        phase = "backstep_contact"
        # The rear and front feet have different duties. Do not overwrite
        # the author's double-toe-contact phase with a flat support foot.
        double = "一脚刚落地另一脚脚尖还没离地" in parts
        additional_feet = len(parts) > 1
        support = ("前方支撑脚的脚尖仍贴地" if double else
                   "前方支撑脚全掌贴地并承担支撑" if not additional_feet else
                   "前方支撑脚与后撤脚前后分开")
        add("footwork", support+"，后撤脚向身后探出、前脚掌先触地，脚跟仍抬起")
        if "重心后移" not in parts:
            add("body_balance","重心向后转移，由前方支撑脚过渡至后撤脚，身体未腾空")
        add("body_orientation","躯干朝向与后撤方向相反，身体后撤而非向前迈步")
    elif k == "stretch" and value == first:
        if _scoped_motion_cue(scene, r"对称|同步|双臂平行|双手交握"):
            return None
        phase = "stretch"
        add("hand_gesture","双臂伸展的高度略错开")
        add("body_orientation","肩线不完全对称，胸廓轻抬")
        add("body_balance","重心仍落在支撑处")
    elif k == "lying" and not re.search("纵向|竖向|斜向|蜷缩", value):
        phase = "lying_supported"
        add("body_orientation","身体沿画面横向舒展")
        if first.endswith(("一手撑头", "一手撑头听人说话")):
            # A propped head does not imply its adjacent shoulder lies flat.
            # Keep the authored contact, not an invented support/riser.
            add("body_balance","身体侧面有连续承托，撑头手与头部接触，接触处有自然阴影", ("head", "hands"))
        else:
            add("body_balance","肩胯贴合承托面，接触处有压痕和阴影")
    elif k == "seated":
        phase = "seated_supported"
        add("body_balance","坐骨落在支撑面")
        add("footwork","髋膝自然弯曲，保留腿部前后遮挡")
    elif first in ("蹲下","半蹲","蹲姿","蹲着"):
        phase = "squat_supported"
        add("body_balance","屈髋屈膝，重心落在双脚之间")
        add("footwork","膝盖与脚尖同向")
    elif first in ("奔跑","跑步","跑动"):
        phase = "running_stride"
        add("footwork","前后腿错开")
        add("hand_gesture","手臂与对侧腿同步前摆", ("arms","hands"))
    elif re.fullmatch(_WALK, first):
        phase = "walking"
        # A complete visible figure can describe one grounded walking
        # instant, not a fixed left/right pose. A current foot/weight
        # declaration or explicit local phase remains the author's choice.
        phase_evidence = r"脚跟|脚尖|前脚掌|后脚掌|支撑脚|重心|腾空|落地|触地|着地|贴地|接地|抬脚|脚底|侧向迈步|横向迈步"
        authored_axes = any(axis in fields and not str(fields[axis].get("source", "")).startswith("default:")
                            for axis in (prefix + ".footwork", prefix + ".body_balance"))
        if (len(parts) == 1 and len(own) == 1 and full_figure(own[0])
                and not authored_axes and visible("feet")
                and not _scoped_motion_cue(scene, phase_evidence, ("affirmed", "negated", "uncertain"))):
            add("footwork", "前脚刚踏实，后脚脚跟抬起、前脚掌仍贴地", ("feet",))
            add("body_balance", "重心正向前方支撑脚平稳转移，身体尚未腾空", ("feet", "torso"))
        else:
            add("footwork", "双腿动作与行进方向协调，足部支撑关系清楚", ("feet",))
    elif first == "系鞋带":
        phase = "tie_shoelace"
        add("body_orientation","上身俯向鞋面")
        if visible("feet") and visible("left_hand") and visible("right_hand"):
            add("hand_gesture","手指捏住鞋带两端，鞋面与双手同时入画")
        else:
            add("body_orientation","上身俯向画外的鞋面，保留系鞋带的动作语境")
    elif first == "抬手遮阳":
        phase = "shade_eyes"
        add("hand_gesture","手掌位于眉弓上方，手腕和肘部自然弯曲，阴影落在眼周",
            ("eyes", "hands"))
    elif k == "jump_prepare":
        phase = "jump_prepare"
        add("footwork","双脚仍接地，尚未离地")
        add("body_balance","屈髋屈膝蓄力，重心压低")
    elif k == "landing":
        phase = "landing"
        add("footwork","脚掌已经接触地面")
        add("body_balance","屈膝吸收落地冲击，重心回到支撑脚上")
    elif first == "起跳":
        phase = "takeoff"
        add("footwork","脚掌蹬地，脚跟离地，身体刚开始脱离支撑面")
        add("body_balance","髋膝踝向上伸展，尚非完全腾空阶段")
    elif first in ("跳起","腾空","跃起","跳跃"):
        phase = "airborne"
        add("footwork","双脚离地，脚下与地面投影留出间隔")
    elif first in ("双手插兜","双手插袋"):
        phase = "hands_in_pockets"
        add("hand_gesture","取景保留袋口与两侧手腕，手指藏在袋内")
    # A local hint must survive the same crop as the actor. A seated half
    # portrait does not need a visible knee or a seat-contact point below frame.
    if len(own)==1 and not full_figure(own[0]):
        axes.pop("footwork",None)
        if phase=="seated_supported" or own[0].get("role")=="面部":
            axes.pop("body_balance",None)
        if own[0].get("role")=="面部":
            axes.pop("body_orientation",None)
            axes.pop("hand_gesture",None)
    # Derived cues never put an explicitly hidden body endpoint back into
    # model text or review. The original field remains untouched.
    endpoints = {"footwork": ("feet",), "body_balance": ("torso",),
                 "body_orientation": ("torso",), "hand_gesture": ("hands",),
                 "mouth_expression": ("mouth",), "eyelids": ("eyes",)}
    for axis in list(axes):
        if any(not visible(part) for part in endpoints.get(axis, ())):
            axes.pop(axis)
    if not phase or not axes:
        return None
    return {"actor":owner,"source":path,"phase":phase,"axes":axes,
            "prompt":"，".join(axes.values())+"。",
            "scope":"visible_phase_reference_not_image_measurement","actual_image":"not_inspected"}


def motion_witnesses(scene):
    """Stable per-current-field evidence; renderer and review use this source."""
    out = []
    for path,row in scene.get("fields",{}).items():
        if (path.startswith(("subjects.","character.")) and
                path.endswith((".action",".pose",".expression",".hand_gesture",".head_pose")) and
                row.get("status") in ("specified","inherited","variable") and
                not str(row.get("source","")).startswith("default:")):
            if witness := motion_witness(path,row.get("value"),scene):
                out.append(witness)
    return out


def shot_cue(path, value, scene):
    witness = motion_witness(path,value,scene)
    return witness["prompt"] if witness else None


def _literal_motion_parts(value):
    """Only affirmative recoverable current clauses, not arbitrary dict leaves."""
    from .author_facts import scoped_clauses
    if isinstance(value, dict):
        value = value.get("description")
    if not isinstance(value, str):
        return []
    return [clause.strip() for _, clause, unknown in scoped_clauses(value) if not unknown and clause.strip()]


_NAMED_LEG_ENDPOINT = re.compile(r"(?P<side>左|右|双|两)(?P<part>小腿|大腿|腿|膝盖|膝|脚|足)")


def _footwork_endpoints(value):
    """Finite foot/knee evidence; unknown side supplies alternatives, not both."""
    from .author_facts import scoped_clauses, scoped_matches, GROUND_FOOT_CONTACT
    from .frame_visibility import literal_body_part_exclusions
    if isinstance(value, dict):
        value = value.get("description")
    feet = ("left_foot", "right_foot")
    knees = ("left_knee", "right_knee")
    required, alternatives = set(), set()
    for start, clause, question in scoped_clauses(value):
        if question or literal_body_part_exclusions(clause):
            continue
        text = clause.strip()
        if text == "一脚刚落地另一脚脚尖还没离地":
            required.update(feet)
            continue
        for span in scoped_matches(value, _NAMED_LEG_ENDPOINT, physical_owner=True,
                                   clauses=[(start,clause,question)]):
            # A postfix prohibition is not an affirmative named support.
            # A negated or represented side cannot establish a visible limb.
            if span.state != "affirmed" or re.match(r"\s*(?:不要|不必|不需|不应|别|勿|禁止|避免)", value[span.end:]):
                continue
            match = _NAMED_LEG_ENDPOINT.fullmatch(span.text)
            endpoints = knees if match["part"] in ("小腿","大腿","腿","膝盖","膝") else feet
            side = match["side"]
            required.update(endpoints if side in ("双","两") else (endpoints[0 if side=="左" else 1],))
        if kind(text) == "foot" or GROUND_FOOT_CONTACT.fullmatch(text):
            alternatives.add(feet)
        elif re.fullmatch(r"(?:屈膝|膝盖弯曲|膝部弯曲)", text):
            alternatives.add(knees)
    return required, alternatives


_EXPLICIT_HEAD_TURN = re.compile(
    r"(?:回头|回眸|回望|转头|低头|抬头|侧脸|"
    r"(?:头部?|脸部?)(?:朝向?|转向)(?:左|右|前|后|上|下)(?:边|侧|方)?)"
)


def check_motion_endpoints(scene, add):
    """Hard guard for current visible authored motion and its endpoint evidence.

    Preserve legitimate offscreen history. This check also applies without
    a generated layout or named shot; not every motion is a full-body phase.
    """
    from .frame_visibility import (_subject, _scopes, field_frame_visible,
                                   explicit_body_part_exclusions, motion_part_visible, explicit_partial_view,_extent_excludes)
    lower = {"backstep", "jump", "jump_prepare", "landing"}
    feet = ("left_foot", "right_foot")
    scopes = _scopes(scene)
    for path, row in scene.get("fields", {}).items():
        owner = _subject(path)
        if (not owner or owner[1] not in ("action", "pose", "hand_gesture", "footwork", "head_pose")
                or row.get("status") not in ("specified", "inherited", "variable")
                or str(row.get("source", "")).startswith(("default:","reference:","ref:"))):
            continue
        value = row.get("value")
        # A typed motion description is a single supported text source, not
        # permission to scan unrelated nested metadata or action stages.
        if not isinstance(value, str) and owner[1] not in ("footwork","head_pose"):
            continue
        parts = _literal_motion_parts(value)
        if not parts:
            continue
        actor = owner[0]
        mode = scopes.get(actor, {}).get("mode")
        if mode == "offscreen" or mode == "partial" and not field_frame_visible(scene, path):
            continue
        if not field_frame_visible(scene, path) and owner[1] != "footwork":
            continue
        req, alternatives = set(), set()
        if owner[1] == "head_pose":
            if any(_EXPLICIT_HEAD_TURN.fullmatch(part) for part in parts):
                req.add("head")
        else:
            if any(kind(part) in lower or re.fullmatch(_RUN, part) for part in parts):
                req.update(feet)
            if any(part in ("系鞋带", "双手触地") for part in parts):
                req.update(("left_hand", "right_hand"))
            # An unnamed raised/propping hand needs one available hand,
            # not an arbitrary requirement that both sides be visible.
            if any(part == "抬手遮阳" or kind(part) == "lying" and
                   part.endswith(("一手撑头", "一手撑头听人说话")) for part in parts):
                alternatives.add(("left_hand", "right_hand"))
            # A local foot field (or an exact foot phase in an action)
            # needs its named leg/knee/foot, or one unassigned endpoint.
            source = value if owner[1] == "footwork" else "，".join(
                part for part in parts if kind(part) == "foot")
            named, local = _footwork_endpoints(source)
            req.update(named)
            alternatives.update(local)
            from .author_facts import hand_knee_atom
            for part in parts:
                if contact := hand_knee_atom(part):
                    hand, knee = contact["hand"], contact["object"]
                    req.update(("left_hand", "right_hand") if hand == "both" else (hand + "_hand",))
                    if knee == "both_knees":
                        req.update(("left_knee", "right_knee"))
                    elif knee == "knee":
                        alternatives.add(("left_knee", "right_knee"))
                    else:
                        req.add(knee)
            if "系鞋带" in parts:
                alternatives.add(feet)
        if not req and not alternatives:
            continue
        if explicit_partial_view(scene):
            from .shot_semantics import frame_axes
            axes=frame_axes(scene.get("fields",{}).get("framing",{}).get("value"))
            req={p for p in req if not _extent_excludes(axes,p)}
            alternatives={choice for choice in alternatives if not all(_extent_excludes(axes,p) for p in choice)}
        excluded = explicit_body_part_exclusions(scene, actor)
        def visible(p):
            return motion_part_visible(scene, actor, p, explicit_excluded=excluded)
        if (any(not visible(p) for p in req) or
                any(not any(visible(p) for p in choices) for choices in alternatives)):
            add("PORTRAIT_MOTION_ENDPOINT", path, scene["goal"], 0, len(scene["goal"]),
                "当前可见动作与必需的支撑、头颈或接触部位出画要求冲突，请使对应端点入画，或明确改写动作和取景。")


def check_chin_rest_contact(scene, add):
    fields=scene["fields"]
    # A generated contact requirement survives a subsequent scope-only
    # framing edit; do not skip it merely because a named shot is absent
    # or the original anchor is now projected away.
    from .frame_visibility import _owners, _scopes
    owners=_owners(scene)
    composition=fields.get("composition",{})
    value=composition.get("value")
    if len(owners)==1:
        owner=next(iter(owners))
        gesture=chin_rest_gesture(scene,owner)
        conflict=bool(gesture and _scopes(scene).get(owner,{}).get("mode")!="offscreen"
                      and chin_rest_crop_conflict(scene,owner,gesture))
        if (composition.get("status") in ("specified","inherited","variable")
                and str(composition.get("source","")).startswith("shot:") and isinstance(value,str)):
            from .author_facts import visible_text
            cue=re.search(r"保留((?:左手|右手|一手|单手|双手)托腮)时手与面颊的接触处入画",visible_text(value))
            if cue and (gesture!=cue[1] or chin_rest_crop_conflict(scene,owner,cue[1])):
                conflict=True
        if conflict:
            add("PORTRAIT_CROP_CONTACT","framing",scene["goal"],0,len(scene["goal"]),
                "当前托腮接触目标与作者动作或出画要求冲突；请明确改写动作、裁切或重新选择构图。")


def check_geometry(scene, framing, anchors, pieces, add):
    """Cross-check literal requirements against the final frame, including replays."""
    from .figure_scale import full_figure
    from .scene_context import nonphotographic_medium
    fields = scene["fields"]
    figures = [a for a in anchors if full_figure(a)]
    from .portrait_cues import ESTABLISHING, GROUND
    from .goal_claims import local_question
    for start, text in pieces:
        if text not in (*GROUND, *ESTABLISHING) or local_question(scene["goal"], start, text):
            continue
        if text in ESTABLISHING:
            if framing in ("半身", "面部特写", "七分身") or any(a["box"][3] > .25 + 1e-8 for a in figures):
                add("PORTRAIT_CROP", "layout", text, start, start + len(text),
                    "大远景需要保留环境尺度，当前人物框过大或裁切过近。")
        elif figures or framing in ("七分身", "半身", "面部特写", "全身"):
            if len(figures) != 1 or not figures[0].get("keep", True):
                add("PORTRAIT_CROP", "framing", text, start, start + len(text),
                    "脚下留地需要保留完整人物与脚底。")
            else:
                _, top, _, height = figures[0]["box"]
                if top + height >= 1 - 1e-8:
                    add("PORTRAIT_CROP", "layout", text, start, start + len(text),
                        "人物脚底贴边或越界，请在脚下留出可见地面。")
    faces = [a for a in anchors if a.get("subject") and a.get("role") == "面部"]
    parts = [a for a in anchors if a.get("subject") and a.get("keep", True)
             and a.get("role") in ("人物上半身", "人物大腿以上", "人物头肩")]
    # A generated photographic waist/thigh crop is bounded by the canvas,
    # not an unsupported floating upper-body rectangle. Explicit manual
    # layout/occluder geometry is not silently reinterpreted here.
    if framing in ("半身","七分身") and not nonphotographic_medium(fields):
        layout_source=str(fields.get("layout",{}).get("source",""))
        if layout_source.startswith(("shot:waist-","shot:threequarter-")):
            role="人物上半身" if framing=="半身" else "人物大腿以上"
            target=[a for a in parts if a.get("role")==role]
            if len(target)!=1 or abs(target[0]["box"][1]+target[0]["box"][3]-1.)>1e-8:
                add("PORTRAIT_CROP","layout",scene["goal"],0,len(scene["goal"]),
                    "自动半身/七分身可见身体须连续至画幅下边，不可让人物悬空或假设未声明的下身遮挡；请重新规划取景或提供真实遮挡布局。")
            elif target:
                from .shot_semantics import READABLE_TORSO_CROP_HEIGHT
                if target[0]["box"][3] < READABLE_TORSO_CROP_HEIGHT-1e-9:
                    add("PORTRAIT_CROP","layout",scene["goal"],0,len(scene["goal"]),
                        "当前自动半身/七分身取景虽落底，但人物低于近身构图的可读性设计下限；明确调整构图或画幅，不用过小人物冒充近景。")
    from .frame_visibility import explicit_partial_view
    if framing in ("七分身","半身","面部特写","头肩近景") and not explicit_partial_view(scene):
        lower = {"backstep","jump","jump_prepare","landing","foot","low","stretch"}
        facts = actor_facts(fields)
        # General locomotion can be visible in an upper-body crop without
        # inventing a footfall. A specific stride, running or footwork is
        # still a distinct lower-limb action.
        def requires_stride(token):
            return kind(token) == "stride" and (framing in ("面部特写","头肩近景") or not re.fullmatch(WALK_ACTIVITY, token))
        specific_stride = any(
            requires_stride(part.strip()) for path,row in fields.items()
            if path.startswith(("subjects.","character.")) and path.endswith((".pose",".action",".hand_gesture",".footwork"))
            and row.get("status") in ("specified","inherited","variable")
            and not str(row.get("source","")).startswith("default:") and isinstance(row.get("value"),str)
            for part in re.split(r"[，,；;。]",row["value"]))
        if facts & lower or specific_stride:
            add("PORTRAIT_CROP", "framing", scene["goal"], 0, len(scene["goal"]),
                "下肢动作需要保留脚部，不能使用当前裁切。")
        for start, text in pieces:
            if re.match(r"\s*[?？]",scene["goal"][start+len(text):]):
                continue
            token = re.sub(r"^(?:动作|姿势|手势)[:：]", "", text)
            if kind(token) in lower or requires_stride(token):
                add("PORTRAIT_CROP", "framing", text, start, start+len(text),
                    "该动作需要保留脚部或下肢，当前裁切无法交付。")
    pose = pose_kind(fields)
    if not pose:
        pose = next((kind(text) for start,text in pieces if kind(text) in LABELS
                     and not re.match(r"\s*[?？]",scene["goal"][start+len(text):])), None)
    if len(figures) == 1:
        _, _, w, h = figures[0]["box"]
        if pose in LABELS and figures[0].get("label") != LABELS[pose] and str(fields["layout"].get("source","")).startswith("shot:"):
            add("PORTRAIT_POSE", "layout", scene["goal"], 0, len(scene["goal"]),
                "姿态已改变，请重新选择与动作一致的人物框。")
        if pose == "lying":
            ratio = fields.get("aspect_ratio", {}).get("value")
            if isinstance(ratio, str) and re.fullmatch(r"[1-9]\d*:[1-9]\d*", ratio):
                a, b = map(int, ratio.split(":"))
                if w*a/b < h and str(fields["layout"].get("source","")).startswith("shot:"):
                    add("PORTRAIT_POSE", "layout", scene["goal"], 0, len(scene["goal"]),
                        "横卧人物无法使用直立框，请调整画幅或取消固定画高。")
    if len(_head_counts(scene)) > 1:
        add("PORTRAIT_PROPORTION", "appearance", scene["goal"], 0, len(scene["goal"]),
            "明确的目标与人物外貌含多个不同头身比，请统一人物比例。")
    from .joint_geometry import containment_problem
    for start, text, lo, hi in face_claims(scene):
        reason = None
        if not 0 < lo <= hi <= 1:
            reason = "请给出有效且递增的画高百分比。"
        elif len(parts) == 1 and containment_problem(parts[0]["box"], lo):
            reason = "必保半身或七分身框无法包含所指定的脸或头部画高，请调整比例或景别。"
        elif len(faces) == 1 and not text.startswith("头部"):
            if not lo-.005 <= faces[0]["box"][3] <= hi+.005:
                reason = "面部画高与面部框不一致，请统一目标和布局。"
        elif len(figures) == 1 and pose not in ("lying","seated","low"):
            # Conservative review threshold for realistic standing portraits.
            # Do not impose a fixed head count on every subject or on stylized art.
            count = head_count(scene)
            if count and lo > h/count + .005:
                reason = "脸或头的画高超过指定头身比允许的完整头部高度。"
            elif lo > h*.24 and not nonphotographic_medium(fields):
                reason = "全身与脸部占比不适合常规写实透视，请调整比例或改用面部特写。"
        if reason:
            add("PORTRAIT_PROPORTION", "layout", text, start, start+len(text), reason)


def anatomy_plan(scene, height):
    """Compatible adult reference; moving/foreshortened boxes are not stature."""
    fields = scene["fields"]
    from .scene_context import nonphotographic_medium
    pose = pose_kind(fields)
    if (nonphotographic_medium(fields) or scene.get("refs") or scene.get("production", {}).get("cast")
            or height < .45 and pose != "lying"):
        return None
    if pose == "lying" and height < .15:
        return None
    appearance = [v.get("value") for p, v in fields.items() if p.endswith(".appearance")]
    if len(appearance) != 1 or not isinstance(appearance[0], str):
        return None
    identity = appearance[0]
    age = re.search(r"(?<!\d)(\d{1,3})岁", identity)
    if (not (age and int(age[1]) >= 18 or "成年" in identity)
            or re.search("儿童|小孩|婴儿|幼儿|巨头|大头|小头|头大|长腿|腿短|短腿|夸张|软骨发育|侏儒", identity)):
        return None
    exact = head_count(scene)
    if exact is not None and not 7 <= exact <= 8:
        return None
    from .optics import view_pitch
    pitch = view_pitch(fields)
    perspective = bool(pitch and pitch[0] != "level" or
                       re.search("仰|俯|低机位|高机位", str(fields.get("camera.angle",{}).get("value"))))
    static = pose in (None,"face")
    if static and not perspective:
        return {"head_count_range":[exact,exact] if exact else [7,8],
                "scope":"standing_adult_reference_not_rendered_measurement","actual_image":"not_inspected",
                "prose":"头部大小与肩宽、躯干和腿长协调，双腿从髋部自然延伸，膝关节保持自然位置。"}
    result = {"scope":"perspective_adult_reference_not_rendered_measurement" if perspective else
              "dynamic_adult_reference_not_rendered_measurement","actual_image":"not_inspected",
              "prose":"头部、肩宽、躯干与四肢比例自然，髋膝踝和肩肘腕随动作自然弯曲，前后肢体的遮挡与透视一致。"}
    if exact is not None:
        result["head_count_range"] = [exact,exact]
    return result


def review_notes(scene, height, crop):
    """Report possible optical/detail limits without changing authored controls."""
    fields = scene["fields"]
    notes = []
    from .optics import camera_report
    report = camera_report(fields)
    lens = report["equivalent_focal_intent_mm"]
    if lens is None:
        lens = report["focal_length_35mm_eq"]
    from .optics import view_pitch
    angle = str(fields.get("camera.angle", {}).get("value"))
    pitch = view_pitch(fields)
    perspective = bool(pitch and pitch[0] != "level" or re.search("仰|俯|低机位|高机位", angle))
    if not crop and height >= .75 and isinstance(lens, (float,int)) and lens <= 28 and perspective:
        notes.append("广角配合大占幅与倾斜机位，近摄时易夸大近端肢体。检查机距和头脚透视。")
    elif not crop and height >= .75 and lens is None and report["focal_length_mm"] is not None and perspective:
        notes.append("倾斜机位配合大占幅，检查头脚透视与机距。未声明感光面或等效焦距，不能确认镜头视角。")
    if not crop and pose_kind(fields) != "lying" and height <= .15 and (
            any(k.endswith((".expression",".gaze",".eyelids")) and row.get("value") for k,row in fields.items())
            or any(re.fullmatch(r"(?:面部|脸部|双眼|双目)(?:清晰|清楚|完整)可见", piece)
                   for _, piece in goal_pieces(scene))):
        notes.append("人物占幅很小，细微神情可能不可辨。保留原景别，必要时另拍近景。")
    if any(re.fullmatch(r"侧(?:躺|卧)一手撑头(?:听人说话)?", piece) for _, piece in goal_pieces(scene)):
        notes.append("撑头侧卧易显摆拍；如追求生活抓拍，可改为前臂自然承托、头部轻转。")
    return notes


def reflow_generated_pose(before, after, explicit_paths=()):
    """Adapt an unprotected generated full-body frame after a known pose edit.

    Keep the anchor identity and horizontal reading point. Do not reinterpret
    authored, locked, multi-anchor, reference, or explicitly replaced layout.
    The caller validates the resulting transaction; a frame that cannot fit
    remains unchanged so the strict guard reports the mismatch.
    """
    from .figure_scale import full_figure
    from .goal_claims import figure_height_claims
    from .visual_locks import field_lock_owner
    from math import isfinite
    if "layout" in explicit_paths or "aspect_ratio" in explicit_paths:
        return False
    fields = after.get("fields", {})
    old = before.get("fields", {})
    if pose_kind(old) == pose_kind(fields):
        return False
    row = fields.get("layout", {})
    previous = old.get("layout", {})
    value = row.get("value")
    if (not isinstance(value, dict) or row.get("value") != previous.get("value")
            or not str(row.get("source","")).startswith("shot:") or field_lock_owner(after,"layout")
            or after.get("refs") or value.get("controls") or value.get("relations") or value.get("reserved")
            or len(value.get("anchors",[])) != 1):
        return False
    anchor = value["anchors"][0]
    if not isinstance(anchor, dict) or not full_figure(anchor):
        return False
    if len({path.rsplit(".",1)[0] for path in fields if path.startswith(("subjects.","character."))}) != 1:
        return False
    ratio = fields.get("aspect_ratio",{}).get("value")
    if not isinstance(ratio,str) or not re.fullmatch(r"[1-9]\d*:[1-9]\d*",ratio):
        return False
    a,b = map(int,ratio.split(":"))
    if not (a and b):
        return False
    ratio = a / b
    x0,y0,w,h = anchor["box"]
    x,y = x0+w/2, y0+h/2
    sizes = [r.height for r in figure_height_claims(after)]
    if any(v is None for v in sizes) or len(set(sizes)) > 1:
        return False
    exact = bool(sizes)
    target_h = sizes[0] if exact else h
    if not exact and str(row["source"]).split(":",1)[1].startswith("portrait"):
        target_h = .84
    pose = pose_kind(fields)
    shot = row["source"].removeprefix("shot:")
    y,width,height = geometry(pose,shot,ratio,x,y,target_h,"全身",exact)
    max_width = 2*min(x,1-x) - .02
    if not exact and width > max_width > 0:
        # Fit inside the existing composition column. Do not stretch bodies.
        factor = max_width/width
        width *= factor
        height *= factor
    if not (all(isfinite(v) for v in (width,height,y)) and 0 < width <= 2*min(x,1-x)
            and 0 < height <= 1):
        return False
    y = max(height/2, min(1-height/2, y))
    anchor["box"] = [x-width/2, y-height/2, width, height]
    anchor["label"] = LABELS.get(pose, "人物全身")
    return True
