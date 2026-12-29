"""Read-only scene-aware method discovery, using the parameter advisor."""
from __future__ import annotations

from .adaptive_parameters import recommend_parameters, _recommend_parameters, recommendation_subject, MAX_QUERY_ATTEMPTS, MAX_QUERY_NODES
from .methods import load_methods, MethodError

MAX_CANDIDATES=24
MAX_RESULTS=12


def recommend_methods(scene, *, query=None, dimension=None, subject=None, limit=6, selections=None, atlas=False):
    """Inspect a bounded set of lexical catalog candidates against real scene facts."""
    if type(limit) is not int or not 1<=limit<=MAX_RESULTS:
        raise MethodError('INVALID_RECOMMEND_LIMIT',f'候选显示上限须在 1–{MAX_RESULTS} 内。')
    if query is None and dimension is None and not atlas:
        raise MethodError('RECOMMEND_QUERY_REQUIRED','输入 --query 或 --dimension。')
    from .validation.scene_validation import validate_scene
    checked=validate_scene(scene,strict=False)
    base={'schema_version':1,'scope':'authored_specification_only','actual_image':'not_inspected',
          'applied':False,'query':query,'dimension':dimension,'subject':subject}
    if not checked['ok']:
        return {**base,'status':'disabled','results':[],'disabled':[],'reasons':[i for i in checked['issues'] if i['severity']=='error'],
                **({'atlas':{'classification':None,'actual_image':'not_inspected','status':'disabled'}} if atlas else {})}
    if atlas:
        from .atlas_recommendation import classify_for_recommend, preferred_dimension, role_preference, role_preference_report, admit_report, method_selection
        policy=classify_for_recommend(scene)
        if query is None and dimension is None:
            dimension=preferred_dimension(policy)
        base['atlas']={'classification':policy,'search_dimension':dimension,'actual_image':'not_inspected',
                       'scope':'authored_specification_only'}
    from .adaptive_context import context_summary, preview_changes
    from .core.domain_errors import OperationError
    base['context']=context_summary(scene)
    origin=scene;prefix=None;resolved_prefix=None
    if selections is not None:
        prefix,scene,resolved_prefix=_scheme_preview(origin,selections,allow_extension=True)
        base['selected_scheme']=prefix
        if scene is None:
            if atlas:base['atlas']['status']=prefix['status']
            return {**base,'status':prefix['status'],'results':[],'disabled':[],'reasons':prefix['reasons']}
        if len(resolved_prefix)>=MAX_SCHEME_METHODS:
            if atlas:base['atlas']['status']='conditional'
            return {**base,'status':'conditional' if prefix['status']=='conditional' else 'no_available_match',
                    'results':[],'disabled':[],'preferred':None,'alternatives':[],
                    'reasons':[{'code':'SCHEME_LIMIT','path':'selections',
                                'message':'已达到推荐方案手法数量上限；保留已验证前缀。' if prefix['status']=='ready' else '已达到推荐方案手法数量上限；前缀仍待复核。',
                                'max_methods':MAX_SCHEME_METHODS},
                               *prefix['reasons']]}
    records=load_methods()
    from .method_family_view import diverse_family_order,collapse_equal_camera_looks
    if query is not None:
        from .intent_search import discover_choices
        discovered=discover_choices(query,kind='method',dimension=dimension,limit=len(records))
        choices=discovered['results'];total=discovered['total']
        suggestions=discovered['suggestions']
    else:
        from .dimensions import resolve_method_dimension
        from .discovery import discover_methods, method_discovery_row
        axis=resolve_method_dimension(dimension,{p for m in records.values() for p in (m['target'],*m.get('writes',{}))})
        options=discover_methods([row for item in records.values() if (row:=method_discovery_row(item,axis)) is not None],'')
        if atlas:
            # Only reorder the actual registered inventory. No new candidates
            # or relaxed constraints; keep search bounded by the same limits.
            options.sort(key=lambda row:role_preference(row['id'],policy))
        choices=options;total=len(options);suggestions=[]
    available=[]; disabled=[]; nodes=attempts=0; binding_required=0
    static_evaluated=static_disabled=0
    from .atlas_recommendation import static_method_blockers
    feasible=[]; reference_only=[]
    # Scope is an existing review of the instruction body, not guessed from
    # the title. Deliberate explicit requests still reach the exact advisor.
    # Unknown scopes remain candidates, not presumed forbidden.
    for row in choices:
        method=records[row['id']]
        row={**row,'next_command':['ds','method','schema',method['id'],'--json']}
        explicit=row.get('match',{}).get('kind') in ('id','exact_name','alias')
        if row['applicability']['single_frame'] is False and not explicit:
            reference_only.append({**row,'status':'reference_only','recommended':None})
            continue
        static_evaluated+=1
        # Keep exact ordinary queries on the full parameter advisor. Broad
        # browsing and atlas use parameter-independent exclusions first.
        scoped=any('{subject}' in p for p in (method['target'],*method.get('writes',{})))
        candidate_subject=recommendation_subject(scene,method,subject) if scoped else None
        reasons=static_method_blockers(scene,method,subject=candidate_subject,atlas=atlas) if atlas or not explicit else []
        if reasons:
            static_disabled+=1
            disabled.append({**row,'status':'disabled','reasons':reasons,'recommended':None,
                             'parameters':{},'catalog_baseline':None,'subject':candidate_subject,
                             **({'atlas':{'canonical_status':'not_evaluated','status':'disabled',
                                         'actual_image':'not_inspected','classification':policy,
                                         'validation':None,'scope':'parameter_independent_static_evidence'}} if atlas else {})})
        else:
            feasible.append(row)
    ordered=diverse_family_order(feasible,records)
    choices=ordered[:MAX_CANDIDATES]
    # Distinguish actual budget omissions from proven exclusions and from
    # reference-only techniques. Exact re-query can inspect any omitted ID.
    unexamined=[{'id':row['id'],'name':row['name'],'status':'unexamined'}
                for row in ordered[MAX_CANDIDATES:]]
    for row in choices:
        method=records[row['id']]
        scoped=any('{subject}' in p for p in (method['target'],*method.get('writes',{})))
        if prefix is not None:
            report=_recommend_parameters(row['id'],{},scene=scene,subject=subject if scoped else None,
                                         goal_context_origin=origin)
        else:
            report=recommend_parameters(row['id'],{},scene=scene,subject=subject if scoped else None)
        nodes+=report['search']['nodes'];attempts+=report['search']['complete_attempts']
        binding_required+=bool(report['binding_review']['pending'])
        result={**row,'status':report['status'],'reasons':report['reasons'],'subject':report['subject'],
                'recommended':report['recommended'],'parameters':report['parameters'],'catalog_baseline':report['catalog_baseline']}
        # A sparse appearance no-op must not win as an active recommendation.
        if report['parameter_mode']=='sparse' and (result['status']=='ready' or _deferred_goal_only(result)) and not report['selected']:
            result['status']='conditional'
            result['reasons']=[{'code':'EXPLICIT_APPEARANCE_REQUIRED','path':'params',
                                'message':'请先选择需要调整的外貌参数；不自动填身份属性。'}]
        if prefix is not None and (result['status']=='ready' or _deferred_goal_only(result)):
            from .semantic_parameters import recommendation_replay_parameters
            item={'id':row['id'],'params':recommendation_replay_parameters(row['id'],report['recommended'])}
            if scoped:item['subject']=report['subject']
            full={'selections':[*resolved_prefix,item]}
            try:
                assembled=_compose_preview(origin,full)
                preview=preview_changes(origin,assembled)
                if preview['omitted_changed_fields']:
                    result['status']='conditional'
                    result['reasons']=[{'code':'ADAPTIVE_OUTSIDE_FRAME_SCOPE','path':'fields.framing.value','message':'完整组合省略了候选写入。'}]
                else:result['whole_scheme']={'selection':full,'preview':preview,'evidence':'canonical_method_compose'}
            except (MethodError,OperationError) as exc:
                result['reasons']=_scheme_error(exc)
                result['status']='disabled' if any(r['code'] in ('method_compose_overlap','METHOD_SINGLE_FRAME_PRIMARY_CONFLICT') for r in result['reasons']) else 'conditional'
        if atlas:
            selection=(result.get('whole_scheme') or {}).get('selection') if prefix is not None else method_selection(row['id'],report)
            admit_report(origin,result,policy,selection,broad=row.get("match",{}).get("kind") not in ("id","exact_name","alias"))
        (disabled if result['status']=='disabled' else available).append(result)
    if atlas:
        def atlas_rank(row):
            canonical_rank=_rank_candidate(row,records[row['id']])
            role_rank=role_preference(row['id'],policy)
            row['atlas']['role_preference']=role_preference_report(row['id'],policy)
            return (*canonical_rank[:2],role_rank,*canonical_rank[2:])
        available.sort(key=atlas_rank)
    else:
        available.sort(key=lambda row:_rank_candidate(row,records[row['id']]))
    available=diverse_family_order(available,records,preserve_status=True)
    available_total=len(available)
    available,same_effect_reference_count=collapse_equal_camera_looks(available,records)
    visible_results=available[:limit]
    # A displayed preference must be a selectable row in this exact report.
    # Keep the total evaluated count separate from the user-facing limit.
    ready=[r for r in visible_results if r['status']=='ready']
    if atlas:
        base['atlas'].update(status='ready' if ready else 'conditional' if available or total>len(choices)+static_disabled+len(reference_only) else 'disabled',
                             ranking_order=['complete_delivery_and_coordination','explicit_query_match','scene_role','preserve_values','minimize_edits','stable_id'])
    # A complete unchanged plan and a selectable refinement are different
    # deliverables. Do not treat no-ready discovery as proof the source fails.
    if atlas and not ready and prefix is None and query is None:
        from .atlas_recommendation import current_plan_admission
        base['current_plan']=current_plan_admission(origin,axis)
    def brief(row):return {k:row[k] for k in ('id','name','status','recommended','preference','whole_scheme','atlas','family','applicability','camera_look_selected_effect','same_effect_reference_ids') if k in row}
    from .adaptive_bindings import catalog_coverage
    unresolved_prefix=prefix is not None and prefix['status']=='conditional' and not ready
    return {**base,'binding_coverage':{**catalog_coverage(records),'requires_confirmation':binding_required},
            'status':'conditional' if unresolved_prefix or (atlas and available and not ready) else 'matches' if available else 'no_available_match',
            **({'reasons':prefix['reasons']} if unresolved_prefix else {}),'results':visible_results,
            'disabled':disabled,'reference_only':reference_only,'reference_only_total':len(reference_only),'available_total':available_total,'available_effect_total':len(available),
            'same_effect_reference_count':same_effect_reference_count,'total_matches':total,
            'preferred':brief(ready[0]) if ready else None,'alternatives':[brief(r) for r in ready[1:3]],
            'ranking':{'actual_image':'not_inspected','evidence':'rule_based_only',
                       'order':(base['atlas']['ranking_order'] if atlas else ['feasibility','registered_intent_match','preserve_active_field_values','minimize_field_edits','prefer_catalog_or_scene_values','stable_id']),
                       'note':'首选是当前已验证候选中的规格偏好，不是实图审美最优。',
                       'family_diversity':True,
                       'family_note':'保留明确编号、名称和别名及可行状态排序；其余共享控制族先展示不同族的代表，不认为同族画面等价。'},
            'unexamined':len(unexamined), 'unexamined_candidates':unexamined, 'suggestions':suggestions,
            'search':{'evaluated':len(choices),'max_candidates':MAX_CANDIDATES,'nodes':nodes,'complete_attempts':attempts,
                      'static_evaluated':static_evaluated,'static_disabled':static_disabled,
                      'max_nodes':MAX_CANDIDATES*MAX_QUERY_NODES,'max_complete_attempts':MAX_CANDIDATES*MAX_QUERY_ATTEMPTS,'bounded':True},
            'note':'默认结果不显示已证明不适用项；disabled 保留原因。reference_only 是已复核的跨帧、运动设计或合成等专用条目，仍可精确查询。未检索项不代表禁用。仅验证已知规格，不验证实图。'}


def _rank_candidate(row,method):
    """Evidence hierarchy, not a numeric aesthetic score."""
    match=row.get('match',{})
    kind=match.get('kind')
    witness=row.get('recommended') or {}
    preview=witness.get('preview',{})
    metadata={k:method[k] for k in ('aesthetic_effect','moods','impact') if k in method}
    aesthetic={'status':'registered_match' if kind=='aesthetic' and metadata else 'conditional',
               'registered':metadata,
               'reason':'命中作者登记的审美读感；尚非实图审美评测。' if kind=='aesthetic' and metadata else '没有明确的登记审美命中证据；仅按规格及改动排序。'}
    row['preference']={'feasibility':row['status'],'intent_match':match or None,
                       'aesthetic_evidence':aesthetic,
                       'replaced_active_fields':preview.get('replaced_active_fields',[]),
                       'changed_fields':preview.get('changed_fields',[]),
                       'scene_authored_parameters':sorted(k for k,v in witness.get('sources',{}).items() if v=='scene_authored'),
                       'constraint_adjusted_parameters':sorted(k for k,v in witness.get('sources',{}).items() if v=='constraint_adjusted'),
                       'evidence_scope':'authored_specification_only'}
    lexical={'id':0,'exact_name':1,'alias':2,'intent':3,'aesthetic':3,'title':4}
    return (0 if row['status']=='ready' else 1,lexical.get(kind,5),
            len(preview.get('replaced_active_fields',[])),
            len(preview.get('changed_fields',[])),
            len(row['preference']['constraint_adjusted_parameters']),row['id'])


MAX_SCHEME_METHODS=12


def _scheme_error(exc):
    from .core.domain_errors import OperationError
    from .adaptive_parameters import _method_reason
    if isinstance(exc,MethodError):return [_method_reason(exc)]
    if isinstance(exc,OperationError):
        if exc.data.get('issues'):
            return [i for i in exc.data['issues'] if i['severity']=='error']
        e=exc.data['error']
        return [{**e,'path':e.get('path','selections')}]
    raise exc


def _compose_preview(scene,selection):
    from .method_application import compose_methods
    from .methods import render_method
    return compose_methods(scene,selection,render_method)


def _compose_prefix(scene,selection):
    from .method_application import _compose_method_steps
    from .methods import render_method
    return _compose_method_steps(scene,selection,render_method)


def _deferred_goal_only(report):
    """Do not advance any incomplete witness except exact provisional transaction reviews."""
    from .linked_method_contract import LINKED_REVIEW_CODES
    return (report['status']=='conditional' and report['recommended'] is not None
            and bool(report['reasons']) and all(
                r['code'] in LINKED_REVIEW_CODES|{'goal_context_review_required'} and r.get('deferred_in_scheme') is True
                for r in report['reasons']))


def _scheme_preview(scene,selection, *, allow_extension=False, domain_policies=None):
    """Resolve explicit selections sequentially and validate the full original transaction.

    A bounded greedy prefix can miss some other feasible combination. Do not
    call a sampling failure impossible unless the authoritative apply proves
    an invariant (e.g. overlapping writes or an independent explicit conflict).
    """
    from copy import deepcopy
    from .core.domain_errors import OperationError
    from .validation.scene_validation import validate_scene
    from .adaptive_context import context_summary, preview_changes
    if (type(selection) is not dict or set(selection)!={'selections'} or
            type(selection['selections']) is not list or not 1<=len(selection['selections'])<=MAX_SCHEME_METHODS):
        raise MethodError('INVALID_RECOMMEND_SELECTIONS',f'推荐方案需包含 1–{MAX_SCHEME_METHODS} 条 selections。')
    for item in selection['selections']:
        if (type(item) is not dict or set(item)-{'id','subject','bundle','append','params'}
                or type(item.get('id')) is not str or ('subject' in item and type(item['subject']) is not str)
                or ('params' in item and type(item['params']) is not dict)
                or any(k in item and type(item[k]) is not bool for k in ('append','bundle'))):
            raise MethodError('INVALID_RECOMMEND_SELECTION','使用 id/subject/params/append/bundle 手法记录。')
    if domain_policies is not None and (type(domain_policies) is not dict or domain_policies.keys()-{item["id"] for item in selection["selections"]}):
        raise MethodError("INVALID_DOMAIN_POLICY","组合的参数策略须对应本次明确选择的方法。")
    base={'schema_version':1,'scope':'authored_specification_only','actual_image':'not_inspected',
          'applied':False,'selected':deepcopy(selection),'recommended':None,'reasons':[],'steps':[]}
    checked=validate_scene(scene,strict=False)
    if not checked['ok']:
        return {**base,'status':'disabled','reasons':[i for i in checked['issues'] if i['severity']=='error']},None,None
    base['context']=context_summary(scene)
    original=deepcopy(scene); current=original; resolved=[]
    # Resolve only the one declared actor for advisor selections, before
    # checking shared write paths. Keep the original request in base.selected;
    # the executable witness records the resolved subject explicitly.
    from .methods import _get
    steps=[]
    for item in selection['selections']:
        bound=recommendation_subject(original,_get(item['id']),item.get('subject'))
        steps.append({**item,**({'subject':bound} if bound is not None else {})})
    from .default_lifecycle import has_atlas_shot_geometry
    # A single explicit selection is already final, not a speculative
    # prefix. Check it through public apply; extending a partial scheme
    # must still use the established prefix checks without this guard.
    atlas_single_final = (not allow_extension and len(selection['selections']) == 1
                          and has_atlas_shot_geometry(original))
    attempts=nodes=0
    def finish(status,reasons,rec=None):
        return {**base,'status':status,'reasons':reasons,'recommended':rec,
                'search':{'nodes':nodes,'complete_attempts':attempts,'max_methods':MAX_SCHEME_METHODS,
                          'max_nodes':2*MAX_SCHEME_METHODS*MAX_QUERY_NODES,
                          'max_complete_attempts':2*MAX_SCHEME_METHODS*MAX_QUERY_ATTEMPTS,'bounded':True}}
    from .single_frame_method_contract import selection_primary_conflicts
    if conflicts:=selection_primary_conflicts(steps,original):
        return finish('disabled',conflicts),None,None
    for index,item in enumerate(steps,1):
        options={'subject':item.get('subject'),'bundle':item.get('bundle',False),'append':item.get('append',False)}
        if domain_policies is not None and item['id'] in domain_policies:
            options['domain_policy']=domain_policies[item['id']]
        report=_recommend_parameters(item['id'],item.get('params',{}),scene=current,
                                     goal_context_origin=None if atlas_single_final else original,**options)
        base['steps'].append({'index':index,'method_id':item['id'],'report':report})
        nodes+=report['search']['nodes'];attempts+=report['search']['complete_attempts']
        if not report['recommended'] or (report['status']!='ready' and not _deferred_goal_only(report)):
            status=report['status']
            if status=='disabled' and resolved:
                independent=recommend_parameters(item['id'],item.get('params',{}),scene=original,**options)
                nodes+=independent['search']['nodes'];attempts+=independent['search']['complete_attempts']
                if independent['status']!='disabled':status='conditional'
            return finish(status,report['reasons']),None,None
        from .semantic_parameters import recommendation_replay_parameters
        resolved.append({**item,'params':recommendation_replay_parameters(item['id'],report['recommended'],bundle=options['bundle'])})
        if atlas_single_final:
            continue
        try:current=_compose_prefix(original,{'selections':resolved})
        except (MethodError,OperationError) as exc:
            reasons=_scheme_error(exc)
            status='disabled' if any(r['code'] in ('method_compose_overlap','METHOD_SINGLE_FRAME_PRIMARY_CONFLICT') for r in reasons) else 'conditional'
            return finish(status,reasons),None,None
    # The complete transaction always replays through the public canonical
    # boundary. An incomplete goal prefix is never a ready recommendation.
    try:current=_compose_preview(original,{'selections':resolved})
    except (MethodError,OperationError) as exc:
        reasons=_scheme_error(exc)
        status='disabled' if any(r['code'] in ('method_compose_overlap','METHOD_SINGLE_FRAME_PRIMARY_CONFLICT') for r in reasons) else 'conditional'
        report=finish(status,reasons)
        if allow_extension and reasons and all(r['code']=='goal_context_review_required' for r in reasons):
            # Keep the checked prefix only for a subsequent whole-scheme
            # search. No public recommendation/replay witness is delivered.
            if not preview_changes(original,current)['omitted_changed_fields']:
                return report,current,resolved
        return report,None,None
    preview=preview_changes(original,current)
    if preview['omitted_changed_fields']:
        return finish('conditional',[{'code':'ADAPTIVE_OUTSIDE_FRAME_SCOPE','path':'fields.framing.value','message':'完整组合的最终逐镜可见性省略了候选写入。','omitted_fields':preview['omitted_changed_fields']}]),None,None
    return finish('ready',[],{'selection':{'selections':resolved},'preview':preview,
                             'status':'ready','evidence':'canonical_method_compose'}),current,resolved


def recommend_scheme(scene,selection,*,domain_policies=None):
    return _scheme_preview(scene,selection,domain_policies=domain_policies)[0]
