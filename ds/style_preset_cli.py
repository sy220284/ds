"""Thin visual-direction entry; no scene-dependent preset binding engine."""
from copy import deepcopy


def register_style_preset_parser(sub,scene_input,json_flag):
    style=sub("style-preset","查看和应用视觉方向，不需要场景内容绑定。")
    actions=style.add_subparsers(dest="style_preset_action",required=True)
    listing=actions.add_parser("list",help="统一视觉方向目录")
    json_flag(listing)
    listing.add_argument("--query")
    show=actions.add_parser("show",help="查看方向的视觉领域")
    json_flag(show)
    show.add_argument("preset_id")
    apply=actions.add_parser("apply",help="应用视觉方向")
    json_flag(apply)
    apply.add_argument("scene",nargs="?",metavar="SCENE")
    apply.add_argument("--brief",help="自然语言简报")
    apply.add_argument("--preset",required=True,metavar="ID")


def dispatch_style_preset(ns,read_object,read_pair):
    from .directions import DIRECTION_ALIASES,list_directions,apply_direction,switch_direction,_selected_direction
    from .workflow import WorkflowError
    from .compiler import _compile_with_projection
    from .render.render_service import prepare_render_prompt
    from .frame_coordination import require_coordination
    from .default_lifecycle import replaceable_default
    rows=list_directions(include_writes=True)
    by_id={row["id"]:row for row in rows}
    if ns.style_preset_action=="list":
        return {"presets":[row for row in rows if not ns.query or ns.query.casefold() in
                           (row["id"]+" "+row["label"]).casefold()],"actual_image":"not_inspected"}
    identity=ns.preset_id if ns.style_preset_action=="show" else ns.preset
    direction=DIRECTION_ALIASES.get(identity,identity)
    if direction not in by_id:
        raise WorkflowError("unknown_direction","请选择统一视觉方向目录中的 ID。","direction")
    if ns.style_preset_action=="show":
        return by_id[direction]
    if bool(ns.scene)==bool(ns.brief):
        raise WorkflowError("style_preset_input","请选择 SCENE 或 --brief，不能同时使用。","scene")
    if ns.brief:
        from .create import create_portraits
        report=create_portraits(ns.brief,count=1,direction=direction)
        option=report["options"][0]
        return {"status":"applied_spec" if report["delivery_status"]=="ready" else "needs_confirmation",
                "direction":direction,"scene":option["scene"],"prompt":option["prompt"],
                "actual_image":"not_inspected"}
    scene=read_object(ns.scene)
    if _selected_direction(scene.get("fields",{})):
        result=switch_direction(scene,direction)
        candidate=result["scene"]
    else:
        candidate=deepcopy(scene)
        for path in by_id[direction]["fields"]:
            if replaceable_default(scene,path):
                candidate["fields"].pop(path,None)
        candidate=apply_direction({**candidate,"direction":direction})
    compiled,frame=_compile_with_projection(candidate,delivery=True)
    check=require_coordination(compiled)
    if not check["ok"]:
        raise WorkflowError("direction_apply_conflict","新方向与当前规格不相容；保留原规格。","direction",
                            details={"issues":check["issues"]})
    return {"status":"applied_spec","direction":direction,"scene":candidate,
            "prompt":prepare_render_prompt(check,"compact",None,_frame=frame)["prompt"],"actual_image":"not_inspected"}
