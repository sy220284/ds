"""Optional single-frame body contacts: authored relations, not physics proof."""
from __future__ import annotations
import re

PARTS = {f'{side}_{part}': f'{cn}{label}' for side,cn in (('left','左'),('right','右'))
         for part,label in (('hand','手'),('forearm','前臂'),('elbow','肘'),('knee','膝'),('foot','脚'),('shoulder','肩'))}
PARTS.update(hips='臀部',back='背部',head='头部')
MODES = {'touch':'轻触','grip':'握持','bear':'由其承托重量','lean':'倚靠承托','pull':'拉住'}
GRIPS = {'edge_pinch':'拇指与指腹捏住边缘','precision':'以指尖精细握持',
         'palm_cradle':'掌心从下方托住','handle_wrap':'手指环握把手','hanging_carry':'手指勾住提携',
         'forearm_embrace':'前臂环抱','fingertip_press':'指腹平压','interlaced':'双手手指交扣'}
ROLES = {'stabilize':'负责稳定','operate':'负责操作','carry':'负责承重',
         'receive':'负责接入','pass':'负责递出'}
_BODY = re.compile(r'body:([a-z0-9][a-z0-9_-]{0,47}):([a-z_]+)\Z')


def body_contact_schema():
    return {'path':'production.blocking.actors.<id>.contacts',
            'items':'最多32项，每个 body part 一个主要接触；必填 part/target/mode，可选 grip/role。',
            'parts':dict(PARTS),'modes':dict(MODES),'grips':dict(GRIPS),'roles':dict(ROLES),
            'target':'object:<已声明ID> 或 body:<已声明人物ID>:<part>；自我接触可用后者，不可同部位接触自身。',
            'example':[{'part':'left_hand','target':'object:cup','mode':'grip','grip':'palm_cradle','role':'stabilize'},
                       {'part':'right_hand','target':'object:cup','mode':'touch','grip':'fingertip_press','role':'operate'}],
            'scope':'单帧、明确声明、可不填；当可见保留锚点明确声明主体部位角色和物件绑定时，可排除布局框分离的接触关系。仅核验声明冲突，不证明人体可达、力学可行或成图接触正确。',
            'grip_scope':'前臂仅用 forearm_embrace；其他握法需要手。interlaced 已占用双手手指，另一只手不能同时明确握持或拉住不同目标。'}


def _choice(value, choices):
    return isinstance(value,str) and value in choices


def contact_hand_targets(actor):
    """Bridge new contacts to legacy hand checks without mutating either shape."""
    hands = actor.get('hands',{})
    result = dict(hands) if isinstance(hands,dict) else {}
    rows = actor.get('contacts',[])
    if isinstance(rows,list):
        for row in rows:
            if not isinstance(row,dict):continue
            for side in ('left','right'):
                if row.get('part')==side+'_hand' and isinstance(row.get('target'),str):
                    result.setdefault(side,row['target'])
    return result


def explicit_empty_hand_path(actor, path):
    """Distinguish explicitly empty hands from absent/partial hand evidence."""
    if contact_hand_targets(actor):
        return None
    if actor.get('hands') == {}:
        return path + '.hands'
    if actor.get('contacts') == []:
        return path + '.contacts'
    return None


def hand_contact_path(actor, side, path):
    """Point diagnostics at the authored contact rather than a synthetic bridge."""
    if isinstance(actor.get('hands'), dict) and side in actor['hands']:
        return f'{path}.hands.{side}'
    for index, row in enumerate(actor.get('contacts', []) if isinstance(actor.get('contacts'), list) else []):
        if isinstance(row, dict) and row.get('part') == side + '_hand':
            return f'{path}.contacts.{index}.target'
    return f'{path}.hands.{side}'



def contact_layout_issues(scene, actors, declared_objects, anchors, bindings, excluded, detached):
    """Disprove only incompatible, retained, explicitly bound endpoint boxes.

    A whole-person box, ambiguous prose label, reflected entity, missing
    endpoint, or off-frame part is not a hand/joint measurement. Even
    overlapping boxes do not prove contact pixels or physical reachability.
    """
    from .frame_visibility import subject_part_visible
    from .joint_geometry import outline_gap

    if not actors or not anchors:
        return []
    by_role = {**{label: part for part, label in PARTS.items()},
               **{part: part for part in PARTS}}
    body, objects = {}, {}
    retained = {key: row for key, row in anchors.items()
                if key not in excluded and row.get("keep", True)}
    for key, row in retained.items():
        target = bindings.get(key, "")
        if target.startswith("subject:") and (part := by_role.get(row["role"])):
            actor = target[8:]
            if subject_part_visible(scene, actor, part):
                body.setdefault((actor, part), []).append(key)
        elif target.startswith("object:"):
            objects.setdefault(target, []).append(key)

    issues = []
    for actor, record in actors.items():
        path = f"production.blocking.actors.{actor}"
        rows = record.get("contacts", [])
        claims = [(r["part"], r["target"], f"{path}.contacts.{i}.target")
                  for i, r in enumerate(rows)]
        detailed = {r["part"] for r in rows}
        # The detailed contact and legacy hand path already share ownership.
        # Do not diagnose the same relation twice, or guess a whole-person
        # legacy target's particular contact region.
        claims.extend((side+"_hand", target, f"{path}.hands.{side}")
                      for side, target in record.get("hands", {}).items()
                      if side+"_hand" not in detailed)
        for part, target, loc in claims:
            source = body.get((actor, part), [])
            if endpoint := _BODY.fullmatch(target):
                receivers = body.get((endpoint[1], endpoint[2]), [])
            else:
                receivers = list(objects.get(target, []))
                # A direct bound target supplies its own frame evidence.
                # Attached declared parts can also be the site of a contact
                # on that target; a detached part cannot. If the target's own
                # frame is missing, a part alone cannot rule out contact
                # elsewhere on the larger object.
                if receivers:
                    receivers.extend(key for ref, ids in objects.items()
                                     if ref != target and object_contact_matches(
                                         ref, target, declared_objects, detached=detached)
                                     for key in ids)
            if not source or not receivers:
                continue
            # Each explicit endpoint can have more than one retained region.
            # Reject only when EVERY possible available endpoint pair is
            # disjoint, not when a particular candidate pair misses.
            if min(outline_gap(retained[a]["box"], retained[b]["box"])
                   for a in source for b in receivers) > 1e-9:
                issues.append({"severity":"error","code":"HARMONY_CONTACT_GEOMETRY_CONFLICT",
                               "path":loc,"related_path":"fields.layout.value.anchors",
                               "message":"已声明接触的可见部位与目标布局框完全分离；请明确修订布局或接触关系。重叠或相切仅表示规格不矛盾，不证明真实接触或人体力学。",
                               "source_anchors":sorted(source),"target_anchors":sorted(receivers)})
    return issues


def object_contact_matches(contact, target, objects, *, detached=()):
    """Match exact targets or explicit structural parts, never names/prose.

    A separately declared detached part cannot be counted toward its parent.
    Invalid/cyclic graphs are diagnosed by blocking validation, not here.
    """
    if contact == target:
        return True
    seen = set()
    while isinstance(contact, str) and contact.startswith('object:') and contact not in seen:
        if contact in detached:
            return False
        seen.add(contact)
        row = objects.get(contact[7:], {})
        if not isinstance(row, dict):
            return False
        contact = row.get('part_of')
        if contact == target:
            return True
    return False


def validate_contacts(actor, identity, objects, subjects, path):
    rows=actor.get('contacts');issues=[]
    def error(code,where,message,**details):
        issues.append({'severity':'error','code':code,'path':where,'message':message,**details})
    if not isinstance(rows,list) or not 0<=len(rows)<=32:
        error('BODY_CONTACT_INVALID',path,'contacts 须为0–32项数组；空数组明确表示没有接触。');return issues
    seen=set();hands=actor.get('hands',{})
    interlaced=[]; hand_grips={}
    for i,row in enumerate(rows):
        loc=f'{path}.{i}'
        if not isinstance(row,dict) or not {'part','target','mode'}<=row.keys() or row.keys()-{'part','target','mode','grip','role'}:
            error('BODY_CONTACT_INVALID',loc,'接触项必填 part、target、mode，可选 grip、role。');continue
        part,target,mode=(row.get(x) for x in ('part','target','mode'))
        if not _choice(part,PARTS):
            error('BODY_CONTACT_PART',loc+'.part','选择 schema 中明确的身体部位。');continue
        if part in seen:error('BODY_CONTACT_CONFLICT',loc+'.part','同一部位只声明一个主要接触，不能分配到两处。')
        seen.add(part)
        if not _choice(mode,MODES):
            error('BODY_CONTACT_MODE',loc+'.mode','mode 使用 touch、grip、bear、lean 或 pull。');continue
        body=_BODY.fullmatch(target) if isinstance(target,str) else None
        object_id=target[7:] if isinstance(target,str) and target.startswith('object:') else None
        if body:
            if body[1] not in subjects or body[2] not in PARTS:
                error('BODY_CONTACT_TARGET',loc+'.target','body 引用须为已声明人物及有效部位。')
            elif body[1]==identity and body[2]==part:
                error('BODY_CONTACT_SELF',loc+'.target','同一部位不能接触它自身；请声明另一部位。')
        elif object_id not in objects:
            error('BODY_CONTACT_TARGET',loc+'.target','目标须为已声明 object:<id> 或 body:<人物>:<部位>。')
        elif mode in ('bear','lean') and objects[object_id]['kind']!='support':
            error('BODY_CONTACT_SUPPORT',loc+'.target','承托或倚靠物需明确声明 kind: support。')
        if (actor.get('airborne') is True or actor.get('phase')=='airborne') and mode in ('bear','lean') and not (body and body[1]==identity):
            error('BODY_CONTACT_AIRBORNE',loc,'腾空声明与外部承托接触冲突；只保留此瞬间的实际状态。')
        if 'grip' in row:
            if not _choice(row['grip'],GRIPS) or not part.endswith(('hand','forearm')):
                error('BODY_CONTACT_GRIP',loc+'.grip','grip 仅用于手/前臂，并选择已定义的8种握法。')
            elif part.endswith('forearm') and row['grip'] not in ('forearm_embrace','interlaced'):
                error('BODY_CONTACT_GRIP_RELATION',loc+'.grip','指尖、掌心或手指握法须声明 left_hand 或 right_hand，不能由前臂执行。')
        if row.get('grip')=='interlaced':
            if not (part in ('left_hand','right_hand') and body and body[1]==identity and body[2] in ('left_hand','right_hand') and body[2]!=part):
                error('BODY_CONTACT_GRIP_RELATION',loc+'.grip','双手交扣须引用自己的另一只手。')
            else:
                interlaced.append((part,body[2],loc))
        if row.get('grip')=='forearm_embrace' and not part.endswith('forearm'):
            error('BODY_CONTACT_GRIP_RELATION',loc+'.grip','前臂环抱应声明 left_forearm 或 right_forearm。')
        if 'role' in row and (not _choice(row['role'],ROLES) or not part.endswith(('hand','forearm'))):
            error('BODY_CONTACT_ROLE',loc+'.role','手/前臂分工选择 stabilize、operate、carry、receive 或 pass。')
        if mode=='touch' and row.get('role')=='carry':
            error('BODY_CONTACT_ROLE_MODE',loc+'.role','轻触不承托重量；承担物件重量时请选择握持或托握，不要同时声称轻触。')
        if part in ('left_hand','right_hand') and mode in ('grip','pull') and isinstance(target,str):
            hand_grips[part]=(target,loc)
        if part in ('left_hand','right_hand') and isinstance(hands,dict):
            prior=hands.get(part.split('_')[0])
            if prior is not None and prior!=target:
                error('BODY_CONTACT_LEGACY_CONFLICT',loc+'.target','此手的 contacts 与既有 hands 目标不一致。')
    # A clasp is a two-hand finger arrangement even if declared from only
    # one side. Only an explicitly independent grip/pull of the target hand
    # proves a contradiction; a light touch, a supporting surface, or
    # legacy contact without a grip mode is not evidence of another grip.
    for part, other, loc in interlaced:
        if other in hand_grips:
            target, other_loc=hand_grips[other]
            if target!=f'body:{identity}:{part}':
                error('BODY_CONTACT_GRIP_RELATION',loc+'.grip','双手交扣的另一只手不能同时明确握持或拉住不同目标。',
                      related_paths=[other_loc+'.target'])
    return issues


def describe_contacts(actor, objects, names=None):
    clauses=[]
    for row in actor.get('contacts',[]):
        target=row['target'];body=_BODY.fullmatch(target)
        label=(f'{(names or {}).get(body[1], "主体 "+body[1])}的{PARTS[body[2]]}'
               if body else ' '.join(objects[target[7:]]['label'].split()))
        mode=row['mode']
        phrase=(f'{PARTS[row["part"]]}由{label}承托重量' if mode=='bear'
                else f'{PARTS[row["part"]]}{MODES[mode]}{label}')
        if 'grip' in row:phrase+='，'+GRIPS[row['grip']]
        if 'role' in row:phrase+='，'+ROLES[row['role']]
        clauses.append(phrase)
    return clauses


def literal_primary_hand_conflicts(fields, goal, prefixes):
    """Use the same physical object/hand atoms as semantic projection.

    One hand has one primary grip or support target at a single instant.
    Light touches need not consume that capacity. Distinct owner, depicted,
    conditional, sequential and unbound clauses are not pooled. A two-hand
    primary contact consumes one slot on each side.
    """
    from .author_facts import scoped_clauses, field_text, HAIR_ADJUST, book_turn_hands
    from .intent_planner import _hand_parts
    from .semantic_domains import hand_gesture_atom, page_corner_claim, page_corner_value
    aliases={"伞":"雨伞","墙":"墙面","书本":"书","书籍":"书","书底":"书","page_corner":"书"}
    result=[]
    for prefix in prefixes:
        path=prefix+"hand_gesture"
        sources=[goal] if len(prefixes)==1 else []
        for key in (path,prefix+"action"):
            row=fields.get(key,{})
            if not str(row.get("source","")).startswith("default:"):
                sources.append(field_text(fields,key))
        occupied={}
        seen=set()
        for source in sources:
            if not isinstance(source,str):
                continue
            for origin,clause,uncertain in scoped_clauses(source):
                if uncertain or clause!=source[origin:origin+len(clause)]:
                    continue
                raw=clause.strip()
                corner=page_corner_claim(raw)
                phrases = _hand_parts(raw) or ([raw] if HAIR_ADJUST.fullmatch(raw) or corner or book_turn_hands(raw) else [])
                for phrase in phrases:
                    actual=phrase
                    if corner and ("书页" in corner["target"] or page_corner_value(phrase) in re.split(r"[，,；;。]",field_text(fields,path))):
                        actual=page_corner_value(phrase)
                    hands=book_turn_hands(actual)
                    atom=({"hand":"both" if len(hands)==2 else hands[0],"object":"书","contact":"operate"}
                          if hands else hand_gesture_atom(actual))
                    if not atom or atom.get("contact")=="touch":
                        continue
                    # A missing contact mode in hand_atom means a bounded
                    # possession/carry verb, not a light touch or no contact.
                    target=aliases.get(atom["object"],atom["object"])
                    sides=("left","right") if atom["hand"]=="both" else (atom["hand"],)
                    for side in sides:
                        key=(side,target)
                        if key in seen:
                            continue
                        seen.add(key)
                        for previous,raw in occupied.get(side,{}).items():
                            if previous!=target:
                                result.append((path,raw,phrase))
                        occupied.setdefault(side,{})[target]=phrase
    return result
