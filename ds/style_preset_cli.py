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


def dispatch_style_preset(ns,read_object,read_pair):
    from .style_presets import list_style_presets,get_style_preset,recommend_style_preset
    if ns.style_preset_action=="list":
        return list_style_presets(family=ns.family,profile=ns.profile,query=ns.query)
    if ns.style_preset_action=="show":
        return get_style_preset(ns.preset_id)
    scene,request=read_pair(ns.scene,ns.bindings) if ns.bindings else (read_object(ns.scene),{})
    return recommend_style_preset(scene,ns.preset,request)
