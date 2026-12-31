"""Read-only parameter feasibility and deterministic complete witnesses.

The catalog and render_method remain the authority. Interval propagation only
proves restrictions supported by registered pairwise constraints; bounded
sampling that cannot find a witness is *conditional*, not proof of infeasibility.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math
import re
from typing import Any

from .actor_applicability import actor_count_matches, method_requirements, resolve_method_path, scene_actor_ids
from .methods import MethodError, _get, _validate_value, render_method, numeric_parameter_domain

MAX_NODES = 512
MAX_WITNESSES = 64
MAX_QUERY_NODES = 2048
MAX_QUERY_ATTEMPTS = 384
_NUMERIC = {'integer', 'number'}


def _reason(code, message, path, **extra):
    return {'code':code,'message':message,'path':path,**extra}


def _method_reason(exc: MethodError):
    path = f'params.{exc.parameter}' if exc.parameter and '.' not in exc.parameter else (exc.parameter or 'method')
    return _reason(exc.code,str(exc),path)


def _constraint_reason(rule):
    return _reason('CONSTRAINT_FAILED',rule['message'],f"params.{rule['left']}",related_path=f"params.{rule['right']}",operator=rule['op'])


@dataclass
class _Domain:
    spec: dict
    low: Any = None
    high: Any = None
    low_closed: bool = True
    high_closed: bool = True
    values: list | None = None
    excluded: list = field(default_factory=list)
    reasons: list = field(default_factory=list)

    @classmethod
    def build(cls,spec,name="",method_id=""):
        kind=spec['type']
        if kind in _NUMERIC:
            lo,hi,lc,hc=numeric_parameter_domain(name,spec,method_id)
            if kind=='integer':
                lo=(math.ceil(lo) if lc else math.floor(lo)+1) if lo is not None else None
                hi=(math.floor(hi) if hc else math.ceil(hi)-1) if hi is not None else None
                lc=hc=True
            return cls(spec,lo,hi,lc,hc)
        return cls(spec, values=list(spec['choices']) if kind=='enum' else ([False,True] if kind=='boolean' else None))

    @property
    def numeric(self):return self.spec['type'] in _NUMERIC

    def bounds(self):
        return {'min':self.low,'max':self.high,'min_inclusive':self.low_closed,'max_inclusive':self.high_closed,'excluded':sorted(self.excluded)}

    def contains(self, value):
        if value in self.excluded:return False
        if self.values is not None:return value in self.values
        if not self.numeric:return True
        return ((self.low is None or value>self.low or value==self.low and self.low_closed)
                and (self.high is None or value<self.high or value==self.high and self.high_closed))

    def _integer_bound(self, value, closed, lower):
        if self.spec['type']!='integer': return value,closed
        if lower:return (math.ceil(value) if closed else math.floor(value)+1),True
        return (math.floor(value) if closed else math.ceil(value)-1),True

    def tighten(self, value, closed, lower, reason):
        if value is None:return False
        value,closed=self._integer_bound(value,closed,lower)
        side='low' if lower else 'high'; bound=getattr(self,side); attr=side+'_closed'; old_closed=getattr(self,attr)
        if bound is not None and (value<bound if lower else value>bound):return False
        if value==bound and (not old_closed or closed):return False
        setattr(self,side,value);setattr(self,attr,closed)
        if reason not in self.reasons:self.reasons.append(reason)
        return True

    def remove(self,value,reason):
        if not self.contains(value):return False
        if self.values is not None:self.values.remove(value)
        else:self.excluded.append(value)
        if reason not in self.reasons:self.reasons.append(reason)
        # Closed endpoint exclusion also narrows the visible interval. Moving
        # integer endpoints one unit at a time is bounded by the exclusion set.
        if self.numeric:
            for lower in (True,False):
                side='low' if lower else 'high'
                while getattr(self,side) in self.excluded and getattr(self,side+'_closed'):
                    self.tighten(getattr(self,side),False,lower,reason)
        return True

    def fixed(self,value):
        if self.numeric:
            self.low=self.high=value;self.low_closed=self.high_closed=True
        else:self.values=[value]

    def singleton(self):
        if self.values is not None and len(self.values)==1:return True,self.values[0]
        if self.numeric and self.low is not None and self.low==self.high and self.contains(self.low):return True,self.low
        return False,None

    def impossible(self):
        if self.values is not None:return not self.values
        if not self.numeric:return False
        if self.low is None or self.high is None:return False
        return self.low>self.high or self.low==self.high and not self.contains(self.low)

    def samples(self, extras=()):
        default=self.spec['default']; raw=[*extras,default]
        if self.values is not None:
            raw.extend(self.values)
        elif self.numeric:
            lo,hi=self.low,self.high
            # Recommendations supply sampling bounds only. If a selected
            # relation moves beyond them, generate nearest valid witnesses.
            if lo is None:
                lo=min(self.spec.get("min",default),hi) if hi is not None else self.spec.get("min",default)
                if hi is not None and lo==hi:
                    lo=hi-max(1,abs(hi)*.1)
            if hi is None:
                hi=max(self.spec.get("max",default),lo)
                if hi==lo:
                    hi=lo+max(1,abs(lo)*.1)
            if lo is not None and hi is not None:
                a=lo if self.low_closed else math.nextafter(float(lo),math.inf)
                b=hi if self.high_closed else math.nextafter(float(hi),-math.inf)
                if self.spec['type']=='integer':
                    a,b=int(a),int(b)
                    raw.extend([max(a,min(b,default)),a,b,(a+b)//2])
                    if 0<=b-a<=24:raw.extend(range(a,b+1))
                    else:raw.extend([a+1,b-1])
                else:
                    # Prefer a legible interior witness near the default rather
                    # than treating floating epsilon as a meaningful increment.
                    if not self.contains(default):
                        nearest=a if default< a else b
                        interior=(a+b)/2
                        raw.extend([interior, nearest, a, b])
                    else:raw.extend([(a+b)/2,a,b])
                    raw.extend([a+(b-a)*.25,a+(b-a)*.75])
        result=[]
        for value in raw:
            if value not in result and self.contains(value):result.append(value)
        return result


def _propagate(domains, constraints):
    """Arc restrictions from the same registered relations used by render."""
    # Real registry has <=9 parameters and acyclic ordering. Iteration cap is
    # defense in depth: returning unresolved is safer than an unbounded cycle.
    for _ in range(len(domains)*len(domains)+1):
        changed=False
        for rule in constraints:
            a,b=domains[rule['left']],domains[rule['right']];op=rule['op'];reason=_constraint_reason(rule)
            if op=='ne':
                sa,va=a.singleton();sb,vb=b.singleton()
                if sb:changed|=a.remove(vb,reason)
                if sa:changed|=b.remove(va,reason)
            else:
                if op in ('gt','gte'):a,b=b,a
                strict=op in ('lt','gt')
                changed|=a.tighten(b.high,b.high_closed and not strict,False,reason)
                changed|=b.tighten(a.low,a.low_closed and not strict,True,reason)
            if a.impossible() or b.impossible():return False,[reason]
        if not changed:return True,[]
    return None,[_reason('SEARCH_LIMIT','约束传播已达安全上限；需明确更多参数。','params')]


def recommendation_subject(scene, method, subject):
    """Only a unique declared actor can fill an omitted advisor subject.

    This is a read-only recommendation binding, not inferred identity or
    permission to bypass the canonical apply command's explicit subject.
    Multiple actors, missing rosters and explicit invalid IDs stay unresolved.
    """
    if (subject is None and isinstance(scene, dict) and isinstance(scene.get('fields'), dict)
            and any('{subject}' in p for p in (method['target'], *method.get('writes', {})))):
        roster = scene_actor_ids(scene)
        if len(roster) == 1:
            return next(iter(roster))
    return subject


def recipe_write_blockers(scene,method,subject,*,sparse=False,selected=None):
    """The invariant write guard shared by parameter search and candidate budgeting.

    Unknown actor ownership, optional no-op and unselected sparse recipes are
    not proven impossible. No validation or parameter enumeration is done here.
    """
    needs_subject=any('{subject}' in p for p in (method['target'],*method.get('writes',{})))
    if (sparse and not selected) or (needs_subject and subject is None) or method['id']=='atl-24-c3831e358467':
        return []
    from .appearance_controls import appearance_lock_owner
    for template in (method['target'],*method.get('writes',{})):
        path=resolve_method_path(scene['fields'],template,subject)
        existing=scene['fields'].get(path,{})
        owner=appearance_lock_owner(scene,path)
        if owner or existing.get('locked') is True:
            return [_reason('locked_field','该字段或其身份所有者已锁定。',path,related_path=owner or path)]
        if existing.get('status')=='not_applicable':
            return [_reason('not_applicable','该字段已明确不适用。',path)]
    return []


def _context(scene,method,selected,subject,sparse,*,defer_linked_context=False):
    from .validation.scene_validation import validate_scene
    reasons=[]
    needs_subject=any('{subject}' in p for p in (method['target'],*method.get('writes',{})))
    actor_params=method_requirements(method).get('actor_parameters',[])
    if subject is not None and not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}',subject):
        return None,[_reason('method_subject_invalid','主体须为小写 ID。','subject')],True
    if subject is not None and not needs_subject:
        return None,[_reason('method_subject_unused','此方法无需主体绑定。','subject')],True
    if scene is None:
        if needs_subject or actor_params or method_requirements(method, selected)['min_actors']:
            reasons.append(_reason('SCENE_CONTEXT_REQUIRED','尚无场景角色与绑定证据。','scene.fields'))
        return None,reasons,False
    checked=validate_scene(scene,strict=False)
    from .linked_method_contract import LINKED_REVIEW_CODES
    errors=[i for i in checked['issues'] if i['severity']=='error' and not (defer_linked_context and i['code'] in LINKED_REVIEW_CODES)]
    if not checked['ok'] and errors:
        return None,[{**_reason(i['code'],i['message'],i['path']),'source':'validate_scene'} for i in errors],True
    reasons.extend({**_reason(i['code'],i['message'],i['path']),'source':'validate_scene'}
                   for i in checked['issues'] if i['code']=='GLOBAL_LOOK_REGION_REVIEW_REQUIRED')
    roster=scene_actor_ids(scene)
    base=method_requirements(method)
    base_min=base.get('base_min_actors',base['min_actors'])
    if not actor_count_matches(roster,{'min_actors':base_min,'max_actors':base.get('max_actors',64)}):
        return roster,[_reason('method_actor_count','当前声明主体数量不满足该手法。','fields',actual_actors=len(roster),min_actors=base_min)],True
    if needs_subject and subject is None:
        reasons.append(_reason('method_subject_required','请明确选择已声明主体，不自动推断多人归属。','subject', subjects=sorted(roster)))
    elif subject is not None and (not needs_subject or subject not in roster):
        return roster,[_reason('method_subject_not_found' if needs_subject else 'method_subject_unused','此主体绑定与当前场景或方法不符。','subject')],True
    if any(key not in selected for key in actor_params):
        reasons.append(_reason('ACTOR_ROLE_CONFIRMATION_REQUIRED','请明确确认各角色归属；候选 ID 不代表已指定角色。','params',
                               actor_parameters=[k for k in actor_params if k not in selected]))
    if blockers := recipe_write_blockers(scene,method,subject,sparse=sparse,selected=selected):
        return roster,blockers,True
    if not sparse or selected:
        from .adaptive_context import context_conflicts, parameter_hints
        from .adaptive_bindings import pending_bindings, hidden_binding_conflicts, actual_slot_blockers
        if known:=context_conflicts(scene,method,selected,subject):
            return roster,known,True
        if hidden:=hidden_binding_conflicts(scene,method,selected):
            return roster,hidden,True
        if actual := actual_slot_blockers(scene,method['id'],selected):
            if any(r['code'] != 'ATLAS_VISIBLE_BINDING_REQUIRED' for r in actual):
                return roster,actual,True
            reasons.extend(actual)
        reasons.extend(pending_bindings(scene,method,selected,parameter_hints(scene,method,subject,selected)))
    return roster,reasons,False


def _scope_check(scene, rendered, subject, witness, append=False, *, goal_context_origin=None):
    """Use canonical application on a copy; classify unresolved authored facts."""
    if scene is None:return 'ready',[],None
    from .method_application import apply_method, _apply_method_step
    from .core.domain_errors import OperationError
    try:
        apply = apply_method if goal_context_origin is None else _apply_method_step
        candidate=apply(deepcopy(scene),rendered,subject=subject,append=append,overrides=witness)
    except MethodError as exc:
        conditional=exc.code in {'APPEARANCE_TEXT_REQUIRES_STRUCTURE'}
        return ('conditional' if conditional else 'disabled'),[_method_reason(exc)],None
    except OperationError as exc:
        error=exc.data['error'];code=error['code']
        if code=='invalid_scene_output' and exc.data.get('issues'):
            return 'disabled',[{**_reason(i['code'],i['message'],i['path']),'source':'validate_scene', **({'related_path':i['related_path']} if i['code'].startswith('METHOD_LINKED_') and 'related_path' in i else {})} for i in exc.data['issues'] if i['severity']=='error'],None
        conditional=code in {'method_subject_required','method_gaze_target_unresolved',
                             'camera_look_grading_review_required','camera_look_binding_required',
                             'atlas_reframe_required','ATLAS_VISIBLE_BINDING_REQUIRED','ATLAS_BINDING_LABEL_REQUIRED',
                             'ATLAS_VISIBLE_ACTOR_REQUIRED','ATLAS_VISIBLE_FACE_REQUIRED',
                             'method_pose_support_required','method_pose_phase_required','method_pose_geometry_required',
                             'method_catchlight_source_required','method_catchlight_receiver_review','method_catchlight_owner_required',
                             'method_catchlight_secondary_required','method_light_binding_required'}
        return ('conditional' if conditional else 'disabled'),[_reason(code,error['message'],error.get('path','method'), **({'related_path':error['related_path']} if 'related_path' in error else {}), **({'scene_invariant':True} if error.get('scene_invariant') is True else {}))],None
    from .adaptive_context import preview_changes
    preview=preview_changes(scene,candidate)
    if preview['omitted_changed_fields']:
        return 'disabled',[_reason('ADAPTIVE_OUTSIDE_FRAME_SCOPE','配方写入会被显式逐镜可见范围省略。','fields.'+p,related_path='fields.framing.value') for p in preview['omitted_changed_fields']],None
    if goal_context_origin is not None:
        from .scene_context import goal_literal_review
        provisional=[]
        if review := goal_literal_review(goal_context_origin, candidate):
            # Compare against the authored original, not intermediate prose.
            provisional.append(_reason(
                'goal_context_review_required',
                '当前组合前缀仍缺少 goal 引用的原描述；完整组合必须恢复该描述或明确修订目标。',
                'goal', related_path=review['related_path'], conflicts=review['conflicts'],
                deferred_in_scheme=True))
        from .linked_method_contract import linked_method_issues
        for issue in linked_method_issues(candidate["fields"]):
            provisional.append({k:v for k,v in issue.items() if k!="severity"}|{"deferred_in_scheme":True})
        if provisional:return 'conditional',provisional,preview
    return 'ready',[],preview


def _domains(method,selected,roster,subject,sparse,scene=None,*,append=False):
    params=method['params']; result={k:_Domain.build(p,k,method['id']) for k,p in params.items()}
    issues=[]
    for k,v in selected.items():
        try:_validate_value(k,v,params[k],method['id'])
        except MethodError as exc:issues.append(_method_reason(exc));continue
        result[k].fixed(v)
    if issues:
        return result,issues
    from .adaptive_bindings import COUNTERWEIGHT, counterweight_hints
    if roster is not None and method['id']==COUNTERWEIGHT and 'size' not in selected:
        width=counterweight_hints(scene,selected).get("size")
        if width is not None and result['size'].contains(width):
            result['size'].fixed(width)
            result['size'].reasons.append(_reason('COUNTERWEIGHT_LAYOUT_WIDTH',
                '已选或唯一可用配重锚点的布局宽度固定该数值。','params.size',derived_width_pct=width))
    req=method_requirements(method)
    roles=[selected[k] for k in req.get('actor_parameters',[]) if k in selected]
    if subject is not None:roles.append(subject)
    if len(roles)!=len(set(roles)):
        issues.append(_reason('method_duplicate_actor','各角色须不同。','params'))
    if roster is not None:
        for key,counts in req.get('min_actors_by_choice',{}).items():
            for option,n in counts.items():
                if n>len(roster):
                    reason=_reason('method_actor_count','该枚举值需要更多已声明人物。',f'params.{key}',min_actors=n,actual_actors=len(roster))
                    if key in selected and selected[key]==option:issues.append(reason)
                    else:result[key].remove(option,reason)
        from .adaptive_bindings import visible_choice_restrictions
        for key,options in visible_choice_restrictions(scene,method,append=append).items():
            for option,reason in options.items():
                if key in selected and selected[key]==option:issues.append(reason)
                else:result[key].remove(option,reason)
        for key in req.get('actor_parameters',[]):
            allowed=sorted(roster-{subject}) if subject is not None else sorted(roster)
            if key in selected:
                if selected[key] not in allowed:issues.append(_reason('method_unknown_actor','角色须为已声明且不同的人物。',f'params.{key}'))
            else:result[key].values=allowed
    return result,issues


def _extras(method,key,domains):
    # An optional witness hint for the canonical conserved-area guard. It is
    # not a second validator; render_method still proves the returned values.
    if method['id']=='ds-spatial-value-masses' and key in ('dark_pct','mid_pct','light_pct'):
        others=[domains[k].singleton() for k in ('dark_pct','mid_pct','light_pct') if k!=key]
        if all(fixed for fixed,_ in others):return [100-sum(v for _,v in others)]
    return []


def _fixed_light_role_conflict(method,reasons):
    """Only complete primary light methods cannot change the conflicting actor/intent."""
    if not any(r["code"]=="REGISTERED_LIGHT_ROLE_CONFLICT" for r in reasons):
        return False
    from .portrait_cues import is_registered_portrait_light_method
    return is_registered_portrait_light_method(method["id"])


def _search(method, domains, selected, *, scene, subject, bundle, sparse, pending, append=False, max_nodes=MAX_NODES, max_attempts=MAX_WITNESSES, goal_context_origin=None, domain_policy=None):
    constraints=method.get('constraints',[])
    from .adaptive_context import equivalent_hint, parameter_hints
    hints=parameter_hints(scene,method,subject,selected)
    from .adaptive_bindings import enum_pending, pending_bindings
    binding_needs=pending_bindings(scene,method,selected,hints)
    derived_equivalent=equivalent_hint(scene,method)
    from .adaptive_policy import preference_values
    policy=domain_policy or {}
    def extras(key,domains):
        return [*([hints[key]] if key in hints else []),*preference_values(policy.get(key,{}),domains[key]),*_extras(method,key,domains)]
    def provenance(key,value):
        if key in selected:return "selected"
        if key in hints and value==hints[key]:
            if key in derived_equivalent:return "scene_derived_equivalent"
            if ((method["id"]=="atl-04-05aa77ec19ba" and key=="edge_start")
                    or (method["id"]=="atl-23-725c9f8d4f6d" and key=="size")):
                return "scene_derived_geometry"
            return "scene_authored"
        rule=policy.get(key,{})
        if "fixed" in rule:return "preset_fixed"
        if value in preference_values(rule,domains[key]):return "style_preferred"
        return "catalog_default" if value==method["params"][key]["default"] else "constraint_adjusted"
    req=method_requirements(method)
    # All distinct role pairs use the existing actor requirement, even if the
    # original method did not encode a duplicate ne row.
    role_keys=req.get('actor_parameters',[])
    constraints=[*constraints,*[{'left':a,'right':b,'op':'ne','message':'各角色须为不同主体。'} for i,a in enumerate(role_keys) for b in role_keys[i+1:] if not any(r['op']=='ne' and {r['left'],r['right']}=={a,b} for r in constraints)]]
    active=list(selected) if sparse else list(method['params'])
    nodes=0;attempts=0;last=[];conditional=None;scene_invariant_block=False
    def visit(ds):
        nonlocal nodes,attempts,last,conditional,scene_invariant_block
        nodes+=1
        if nodes>max_nodes or attempts>=max_attempts:return None
        valid,why=_propagate(ds,constraints)
        if valid is not True:
            last=why;return None
        if any(d.impossible() for d in ds.values()):return None
        remaining=[k for k in active if not ds[k].singleton()[0]]
        if not remaining:
            values={k:ds[k].singleton()[1] for k in active}
            attempts+=1
            try: rendered=render_method(method['id'],values,bundle=bundle)
            except MethodError as exc:last=[_method_reason(exc)];return None
            if any(r['code']=='method_subject_required' for r in pending):
                status,why,preview='conditional',pending,None
            else:
                status,why,preview=_scope_check(scene,rendered,subject,values,append,goal_context_origin=goal_context_origin)
                if pending and status!='disabled':
                    status,why='conditional',[*pending,*why]
            # A scene hint proves only its exact value. If the bounded solver
            # backtracks to an example default, the former binding proof must
            # not be transferred to the new text.
            if status!='disabled':
                exact_hints={k:v for k,v in hints.items() if values.get(k)==v}
                unresolved=(binding_needs if exact_hints==hints else
                            pending_bindings(scene,method,selected,exact_hints))
                needed=[*unresolved,*enum_pending(scene,method,values,selected)]
                if needed:
                    status,why='conditional',[*why,*[r for r in needed if r not in why]]
            candidate={'parameters':values,'sources':{k:provenance(k,values[k]) for k in values},'status':status,'reasons':why,
                       **({'preview':preview} if preview is not None else {})}
            if status=='ready':return candidate
            if status=='conditional' and conditional is None:conditional=candidate
            last=why
            # These scene-side pose failures are independent of every
            # catalog knob. Do not exhaust parameter samples to rediscover
            # the same original silhouette or occupied-hand conflict.
            if _fixed_light_role_conflict(method,why) or any(r.get('scene_invariant') is True or r['code'] in {'method_pose_geometry_required','method_pose_hand_conflict'}
                   or r['code']=='method_light_binding_required' and r['path'].startswith('params.') and r['path'][7:] in selected
                   for r in why):
                scene_invariant_block=True
            return None
        # Solve the most restricted numeric/finite domain first, with a stable
        # order tie-break. Unselected free strings never invent subject prose.
        key=min(remaining,key=lambda k:(len(ds[k].samples(extras(k,ds))),active.index(k)))
        for value in ds[key].samples(extras(key,ds)):
            if scene_invariant_block or nodes>=max_nodes or attempts>=max_attempts:break
            ds_next=deepcopy(ds);ds_next[key].fixed(value)
            if found:=visit(ds_next):return found
            if conditional is not None and pending:return conditional
        return None
    result=visit(deepcopy(domains)) or conditional
    return result,last,nodes,attempts


def recommend_parameters(method_id: str, selected: dict | None = None, *, scene=None, subject=None, bundle=False, append=False, domain_policy=None) -> dict:
    """Return parameter choices, restrictions and a common feasible witness.

    The output is advice, not a scene edit. ``ready`` means the recommended
    witness passes render and (if present) canonical scene application. A failed
    bounded search is conditional unless the supplied facts prove conflict.
    """
    return _recommend_parameters(method_id, selected, scene=scene, subject=subject, bundle=bundle, append=append, domain_policy=domain_policy)


def _recommend_parameters(method_id: str, selected: dict | None = None, *, scene=None, subject=None,
                          bundle=False, append=False, goal_context_origin=None, domain_policy=None) -> dict:
    """Private advisor entry for an explicitly composed transaction prefix."""
    method=deepcopy(_get(method_id));params=method['params']
    if selected is None:selected={}
    if type(selected) is not dict or any(type(k) is not str for k in selected):
        raise MethodError('INVALID_PARAMETERS','参数须为 JSON 对象。',method_id=method_id)
    if unknown:=sorted(selected.keys()-params.keys()):
        raise MethodError('UNKNOWN_PARAMETER',f'未登记参数：{unknown[0]}。',unknown[0],method_id)
    if type(bundle) is not bool or (bundle and method.get('parameter_policy')!='explicit'):
        raise MethodError('INVALID_BUNDLE','仅独立外貌方法支持显式 bundle。',method_id=method_id)
    if subject is not None and type(subject) is not str:
        raise MethodError('INVALID_SUBJECT','subject 须为主体 ID。',method_id=method_id)
    subject = recommendation_subject(scene, method, subject)
    if type(append) is not bool:
        raise MethodError('INVALID_APPEND','append 须为布尔值。',method_id=method_id)
    from .adaptive_policy import validate_domain_policy, intersect_policy, policy_accepts
    policy=validate_domain_policy(method,domain_policy)
    selected=deepcopy(selected);sparse=method.get('parameter_policy')=='explicit' and not bundle
    roster,pending,blocked=_context(scene,method,selected,subject,sparse,defer_linked_context=goal_context_origin is not None)
    domains,issues=_domains(method,selected,roster,subject,sparse,scene,append=append)
    if not issues and policy:
        issues.extend(intersect_policy(domains,policy,selected))
    reasons=[*pending,*issues]
    valid,why=_propagate(domains,method.get('constraints',[])) if not issues else (False,[])
    reasons.extend(why)
    blocked=blocked or bool(issues) or valid is False or any(d.impossible() for d in domains.values())
    witness=None; nodes=attempts=0
    if not blocked:
        witness,last,nodes,attempts=_search(method,domains,selected,scene=scene,subject=subject,bundle=bundle,sparse=sparse,pending=pending,append=append,goal_context_origin=goal_context_origin,domain_policy=policy)
        if witness is not None:
            reasons.extend(r for r in witness['reasons'] if r not in reasons)
        if witness is None:
            reasons.extend(last)
            # With every active parameter explicitly supplied, canonical
            # failure is definitive. Otherwise a bounded search proves no such
            # thing even when all sampled candidates failed.
            if _fixed_light_role_conflict(method,last) or sparse or set(selected)==set(params):blocked=bool(last)
            if not blocked:reasons.append(_reason('NO_WITNESS','有界检索未找到完整可行方案；请补充或调整未选择参数。','params'))
    from .adaptive_bindings import binding_options, string_slots, slot_spec
    rows={}; total_nodes=nodes;total_attempts=attempts
    for name,spec in params.items():
        dom=domains[name]
        # A selected value stays fixed. Do not pretend an alternative value
        # can overwrite the user's selection. Other choices are read-only.
        row={'type':spec['type'],'state':'selected' if name in selected else 'unselected','default':deepcopy(spec['default']),
             'reasons':deepcopy([*dom.reasons,*[r for r in reasons if r not in dom.reasons]]) if blocked else deepcopy(dom.reasons),'status':'disabled' if blocked else ('conditional' if pending or witness is None or witness['status']=='conditional' else 'ready')}
        if name in selected:row['selected']=selected[name]
        if dom.numeric:
            row['range']=dom.bounds()
            row['recommended_range']={'min':dom.spec.get('min'),'max':dom.spec.get('max')}
            row['range_scope']=('registered_bounds_style_policy_and_pairwise_constraints; full candidate requires render witness'
                                if name in policy else 'registered_bounds_and_pairwise_constraints; full candidate requires render witness')
            if any(r.get('code')=='COUNTERWEIGHT_LAYOUT_WIDTH' for r in dom.reasons):
                row['range_scope']='current_layout_anchor_width; full candidate requires render witness'
            row['range_status']='disabled' if blocked else 'conditional'  # Bounds are an envelope, not a proof for every real number.
        elif spec['type'] in ('enum','boolean') or ('actor_parameters' in method_requirements(method) and name in method_requirements(method)['actor_parameters'] and roster is not None):
            values=spec.get('choices',[False,True] if spec['type']=='boolean' else sorted(roster or ()))
            row['choices']=[]
            for value in values:
                if name in selected and value!=selected[name]:
                    state='disabled';rs=[_reason('SELECTED_VALUE_PRESERVED','已选值不会被其他候选替换。',f'params.{name}')]
                elif not dom.contains(value):
                    state='disabled';rs=deepcopy(dom.reasons) or [_reason('CONSTRAINT_FAILED','不满足已声明参数/角色限制。',f'params.{name}')]
                elif blocked:
                    state='disabled';rs=deepcopy(reasons)
                else:
                    fixed={**selected,name:value}
                    _,choice_pending,choice_blocked=_context(scene,method,fixed,subject,sparse,defer_linked_context=goal_context_origin is not None) if sparse and name not in selected else (roster,pending,False)
                    fork=deepcopy(domains);fork[name].fixed(value)
                    pv,pwhy=_propagate(fork,method.get('constraints',[]))
                    if choice_blocked:state='disabled';rs=choice_pending
                    elif pv is False:state='disabled';rs=pwhy
                    else:
                        if witness and witness['parameters'].get(name)==value:choice=witness;last=[];n=a=0
                        elif total_nodes>=MAX_QUERY_NODES or total_attempts>=MAX_QUERY_ATTEMPTS:
                            choice,last,n,a=None,[_reason('SEARCH_LIMIT','已达到本次候选检索预算。',f'params.{name}')],0,0
                        else:choice,last,n,a=_search(method,fork,fixed,scene=scene,subject=subject,bundle=bundle,sparse=sparse,pending=choice_pending,append=append,
                                                     max_nodes=min(128,MAX_QUERY_NODES-total_nodes),
                                                     max_attempts=min(MAX_WITNESSES,MAX_QUERY_ATTEMPTS-total_attempts),
                                                     goal_context_origin=goal_context_origin,domain_policy=policy)
                        total_nodes+=n;total_attempts+=a
                        if choice:
                            state=choice['status'];rs=choice['reasons']
                            if sparse and name not in selected:
                                state='conditional';rs=[*rs,_reason('EXPLICIT_APPEARANCE_REQUIRED','仅在明确选择此外貌参数时应用。',f'params.{name}')]
                        elif sparse and last and all(r['code'] not in {'SEARCH_LIMIT','NO_WITNESS'} for r in last) and a:
                            # A sparse query explicitly changes only these leaves.
                            state='disabled';rs=last
                        else:state='conditional';rs=[*last,_reason('NO_WITNESS','尚未找到此选择的完整可行见证。',f'params.{name}')]
                row['choices'].append({'value':value,'status':state,'reasons':rs})
            row['available']=[x['value'] for x in row['choices'] if x['status']!='disabled']
            if not row['available'] and row['choices']:
                row['status']='disabled'
                for choice in row['choices']:
                    row['reasons'].extend(r for r in choice['reasons'] if r not in row['reasons'])
            elif sparse and name not in selected:
                row['status']='conditional'
        else:
            row['input']='explicit_text_or_catalog_default'
            if name in string_slots(method) or slot_spec(method['id'],name) is not None:
                row['binding_options']=binding_options(scene,method,name) if roster is not None else []
                row['binding_required']=name not in selected and (witness is None or witness.get('sources',{}).get(name)!='scene_authored')
                row['reasons'].extend(r for r in reasons if r['path']==f'params.{name}' and r not in row['reasons'])
        if witness is not None and name in witness['parameters']:row['recommended']=witness['parameters'][name]
        rows[name]=row
    baseline=None
    binding_reasons=[r for r in reasons if r['code'] in {'CATALOG_BINDING_REQUIRED','CATALOG_TEMPLATE_REVIEW_REQUIRED'}]
    if scene is None:
        binding_reasons.extend(_reason('CATALOG_BINDING_REQUIRED','暂无场景；示例文字只用于参数渲染，不代表实体已存在。',f'params.{k}') for k in sorted(string_slots(method)-selected.keys()))
    if witness:
        # Compare the same explicit selections with author defaults for the
        # remaining knobs. This is a spec-level A/B, never an image metric.
        try:
            standard=render_method(method_id,selected,bundle=bundle)
        except MethodError as exc:
            baseline={'status':'disabled','reasons':[_method_reason(exc)],'parameters':None}
        else:
            values=standard['parameters']
            _,base_reasons,base_blocked=_context(scene,method,values,subject,sparse,defer_linked_context=goal_context_origin is not None)
            incompatible=[k for k in policy if k in values and not policy_accepts(policy[k],values[k])]
            if incompatible:
                base_status,preview='disabled',None
                base_reasons=[*base_reasons,*[_reason('STYLE_PARAMETER_CONFLICT','作者默认值不满足此风格硬域。',f'params.{k}') for k in incompatible]]
            elif base_blocked:base_status,preview='disabled',None
            elif any(r['code']=='method_subject_required' for r in pending):
                base_status,base_reasons,preview='conditional',pending,None
            else:
                base_status,base_reasons,preview=_scope_check(scene,standard,subject,values,append,goal_context_origin=goal_context_origin)
                if pending and base_status!='disabled':
                    base_status,base_reasons='conditional',[*pending,*base_reasons]
                from .adaptive_bindings import pending_bindings, enum_pending
                from .adaptive_context import parameter_hints
                exact_hints={k:v for k,v in parameter_hints(scene,method,subject,selected).items() if values.get(k)==v}
                missing=[*pending_bindings(scene,method,selected,exact_hints),*enum_pending(scene,method,values,selected)]
                if missing and base_status!='disabled':
                    base_status='conditional'
                    base_reasons.extend(r for r in missing if r not in base_reasons)
            baseline={'status':base_status,'reasons':base_reasons,'parameters':values,
                      **({'preview':preview} if preview is not None else {})}
    return {'schema_version':1,'scope':'authored_specification_only','actual_image':'not_inspected','method_id':method_id,'subject':subject,
            'selected':selected,'append':append,'scene_validation':'not_requested' if scene is None else 'authored_scene', 'binding_review':{'status':'conditional' if binding_reasons else 'reviewed_or_explicit','pending':binding_reasons,'catalog_text_slots':sorted(string_slots(method))},'catalog_baseline':baseline,'parameter_mode':'sparse' if sparse else 'bundle' if bundle else 'default_recipe',
            'status':'disabled' if blocked else witness['status'] if witness else 'conditional','reasons':reasons,
            'parameters':rows,'recommended':witness,'search':{'nodes':total_nodes,'complete_attempts':total_attempts,'max_nodes_per_witness':MAX_NODES,'max_nodes':MAX_QUERY_NODES,'max_complete_attempts':MAX_QUERY_ATTEMPTS,'bounded':True},
            'applied':False,'note':'只推荐通过已知规格约束的完整参数见证；不测真实画面审美。',
            **({'domain_policy':policy} if domain_policy is not None else {})}
