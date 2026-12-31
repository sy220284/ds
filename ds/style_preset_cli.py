"""Additive parser/dispatch adapter; only calls the shared style service."""
def register_style_preset_parser(sub,scene_input,json_flag):
    style=sub("style-preset","按明确已有场景推荐可复用构图和视觉风格。")
    actions=style.add_subparsers(dest="style_preset_action",required=True)
    listing=actions.add_parser("list",help="风格预设目录")
    json_flag(listing)
    listing.add_argument("--family",choices=("composition","visual_direction"))
    listing.add_argument("--profile",choices=("portrait","product","scene"))
    listing.add_argument("--query")
    show=actions.add_parser("show",help="查看真实方法、槽位与参数策略")
    json_flag(show)
    show.add_argument("preset_id")
    rec=actions.add_parser("recommend",help="只读完整共同见证")
    json_flag(rec)
    scene_input(rec)
    rec.add_argument("--preset",required=True,metavar="ID")
    rec.add_argument("--bindings","--request",dest="bindings",metavar="JSON")
    rec.add_argument("--atlas",action="store_true",help="复核镜头职责和严格交付")
    rec.add_argument("--out",metavar="OUT",help="保存可重放推荐报告，随后 choose")
    rec.add_argument("--summary",action="store_true",help="简洁推荐对比")
    apply=actions.add_parser("apply",help="明确应用已就绪的共同见证并编译")
    json_flag(apply)
    apply.add_argument("scene",nargs="?",metavar="SCENE")
    apply.add_argument("--brief",help="单人简报，或可明确解析的产品/场景简报")
    apply.add_argument("--preset",required=True,metavar="ID")
    apply.add_argument("--bindings","--request",dest="bindings",metavar="JSON")


def dispatch_style_preset(ns,read_object,read_pair):
    from .style_presets import list_style_presets,get_style_preset,recommend_style_preset,apply_style_preset
    if ns.style_preset_action=="list":
        return list_style_presets(family=ns.family,profile=ns.profile,query=ns.query)
    if ns.style_preset_action=="show":
        return get_style_preset(ns.preset_id)
    if ns.style_preset_action=="apply":
        from .workflow import WorkflowError
        if bool(ns.scene) == bool(ns.brief):
            raise WorkflowError("style_preset_input","请选择 SCENE 或 --brief，不能同时使用。","scene")
        if ns.brief and not ns.bindings:
            from .directions import DIRECTION_ALIASES,list_directions
            from .create import create_portraits
            direction=DIRECTION_ALIASES.get(ns.preset,ns.preset)
            if any(row["id"]==direction for row in list_directions()):
                report=create_portraits(ns.brief,count=1,direction=direction)
                option=report["options"][0]
                return {"status":"applied_spec" if report["delivery_status"]=="ready" else "needs_confirmation",
                        "preset":ns.preset,"direction":direction,"scene":option["scene"],
                        "prompt":option["prompt"],"actual_image":"not_inspected"}
        if ns.brief:
            request=read_object(ns.bindings) if ns.bindings else {}
            from .intent_planner import plan_intent,apply_plan
            from .create import create_portraits
            plan=plan_intent({"text":ns.brief})
            literal=apply_plan(plan,"literal")
            candidates = ([row["scene"] for row in create_portraits(ns.brief,count=4)["options"]]
                          if plan["constraints"]["profile"]=="portrait" else [literal])
            failures=[]
            for scene in candidates:
                try:
                    return apply_style_preset(scene,ns.preset,request)
                except WorkflowError as exc:
                    failures.append({"message":str(exc),"details":exc.details})
            raise WorkflowError("style_preset_not_ready","简报候选未找到完整共同见证；请补齐真实绑定或明确原场景。","preset",
                                details={"candidates":failures})
        scene,request=read_pair(ns.scene,ns.bindings) if ns.bindings else (read_object(ns.scene),{})
        return apply_style_preset(scene,ns.preset,request)
    scene,request=read_pair(ns.scene,ns.bindings) if ns.bindings else (read_object(ns.scene),{})
    report=recommend_style_preset(scene,ns.preset,request)
    if ns.atlas:
        from .atlas_recommendation import atlas_scheme
        report=atlas_scheme(scene,report,preset=True)
    from .flow_contract import recommendation_response, recommendation_summary
    report=recommendation_response(scene,report,source_path=ns.scene,output_path=ns.out)
    if ns.summary and ns.out is None:
        return recommendation_summary(report)
    return report
