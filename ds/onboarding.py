"""Opt-in, executable first-task guide. Examples never alter an input scene."""
from __future__ import annotations

from copy import deepcopy
import json


def blocking_example() -> dict:
    return {"objects": {"stair": {"kind": "support", "label": "螺旋楼梯"}},
            "actors": {"a": {"support": {"target": "object:stair", "weight": "both"}}}}


def blocking_hint() -> str:
    return ('完整嵌套示例（放在 production.blocking 下，人物 a 须已声明）：'
            + json.dumps(blocking_example(), ensure_ascii=False)
            + '。weight 可选 left/right/both；objects 的键不带 object:，引用 target 才带前缀。'
              '更多可复制示例：ds start --example blocking。')


def minimal_brief() -> dict:
    return {"profile": "portrait", "goal": "女生在螺旋楼梯上回眸", "subjects": ["a"],
            "fields": {"aspect_ratio": {"status": "specified", "value": "3:4"}}}


def brief_help() -> dict:
    return {"hint": "使用 profile/goal/subjects/fields；fields 使用点路径和 {status,value} 记录。"
                    "从 ds start 开始；示例是格式说明，按自己的任务改写，未指定外貌和发型时默认 20 岁女性、披肩散发，其他待填项保持 unknown。",
            "example": minimal_brief()}


def example(name: str) -> dict:
    if name == "blocking":
        return {"production": {"blocking": blocking_example()}}
    if name == "params":
        return {"actor": "a", "stair": "stair", "actor_side": "right", "actor_height": 0.55}
    if name == "selections":
        return {"selections": [
            {"id": "emotion-beat-anticipation-first", "subject": "a"},
            {"id": "gaze-camera", "subject": "a"},
            {"id": "phys-breath-held-throat", "subject": "a"},
        ]}
    if name != "brief":
        raise ValueError("请选择 brief、params、selections 或 blocking。")
    brief = minimal_brief()
    values = {
        "scene": "旧建筑中的螺旋楼梯，灰白墙面有少量剥落痕迹。",
        "subjects.a.appearance": "一位25岁的成年女性，鹅蛋脸，深棕眼睛，自然肤色。",
        "subjects.a.hair": "深棕色长发松散扎起，耳旁留少量碎发。",
        "subjects.a.clothing": "奶油白棉衬衫、深蓝长裤与平底鞋，领口自然合拢。",
        "subjects.a.pose": "站在梯段上，双脚踩实台阶，身体向上层，头部自然回转。",
        "subjects.a.action": "听到身后熟悉的人唤她，停步回头回应。",
        "camera.angle": "从相邻较高梯段近距离斜俯拍，保留人物全身及一段开放旋梯弧线。",
        "camera.lens_mm": 35,
        "light": "窗外柔和侧光照亮半边楼梯，另一半保留层次清楚的阴影。",
        "palette": "灰白建筑与深蓝衣物为主，肤色保留自然暖色。",
        "material": "石质台阶、金属栏杆与哑光棉布。",
        "texture": "墙面局部剥落与细密棉布织纹，避免每处都过度锐化。",
        "style": "自然环境人像摄影。",
        "aesthetics": "先读回眸的人物，再沿近侧弧线读到阶梯及开敞背景；人物神情、完整鞋尖与真实支撑优先。",
    }
    brief["fields"].update({k: {"status": "specified", "value": v} for k, v in values.items()})
    brief["production"] = {"blocking": blocking_example()}
    return deepcopy(brief)


def guide() -> dict:
    return {
        "title": "新手从这里开始：先描述画面，再按需精修",
        "scope": "single_frame_prompt_only",
        "note": "素材可以丰富，单次提示词不必填满全部维度。新简报统一全维度评估；已有专业场景不降级。只生成提示词，不生成图片。",
        "steps": [
            {"title": "1 描述并预览", "commands": [
                "ds plan --text '一位成年女生在海边回眸，右三分构图，左侧留白，全身，竖幅3:4，自然摄影' --out plan.json"],
             "next": "例子需改为你的任务。阅读 recognized、conflicts、questions 和 next；只补当前必需信息。完整计划保存在文件。"},
            {"title": "2 明确采用", "commands": [
                "ds apply-plan plan.json --candidate literal --out scene.json"],
             "next": "有冲突先改请求再预览。apply 不补写缺少的衣服、神态或光线，也不默认套模板。"},
            {"title": "3 导出草稿或最终投送凭据", "commands": [
                "ds compile scene.json > prompt.txt",
                "ds compile scene.json --delivery --require-coordination --handoff --json > handoff.json"],
             "next": "先读计划中的待答项，再用最终投送命令核对交付和协调；保留源 scene.json。规则通过不代表画面已经生成；成图仍需另验。"},
        ],
        "detail_levels": {
            "unified": "单一创作模式：全维度判断适用性，尊重显式要求；未知的画面细节不虚构。",
            "legacy_compatibility": "已有 core / professional 规格按记录的验收约束保留。",
            "specialist": "精确光学、人体细节、物理接触等继续用原专业命令；不自动加入每次工作流。",
        },
        "quick_portrait": {
            "compare": "ds create '雨后的街角，一个女生回头微笑' --count 5 --out candidates.json",
            "choose": "ds choose candidates.json --number 1 --out scene.json",
            "refine": "ds recommend scene.json --atlas --out recommendations.json；ready 用 ds choose recommendations.json --id ID --scene scene.json --out revised.json。conditional 按 next_command 和 binding_parameters 补真实绑定，再 choose 新报告；无 ready 可保留原场景。",
            "deliver": "选定最新规格（scene.json 或 revised.json），仅有待确认原文时修订请求或 ds confirm-intent SCENE --accept-prose --out confirmed.json；已 ready 跳过。以当前最终规格替换 SCENE：ds compile SCENE --delivery --require-coordination --handoff --json > handoff.json；通过才将 prompt 交给外部生成器。",
            "review": "外部成图后用同一最终规格：ds frame-review SCENE --json；回填真实观察再复核，不使用旧版场景。",
        },
        "expert_workflow": {
            "structured_brief": "ds start --example brief > brief.json；编辑后 ds draft brief.json --scene-only > scene.json",
            "find_options": "ds discover 回眸；选定后用 assets/method/wardrobe 对应 preview/apply。",
            "inspect_controls": "先用 ds schema --summary --json、ds method coverage --summary --json、ds assets coverage --summary --json 浏览简洁索引；用 schema --section PATH 或 coverage --dimension AXIS 查看完整区段。素材列表为空可加 --summary --json 查看原因。",
            "compose_methods": "ds composition-plan preview；多个手法只有需要时才组合，不叠加相互矛盾的职责。",
            "full_output": "ds compile scene.json --prompt-style full；--prompt-style legacy 保留旧格式。",
            "full_plan": "ds plan --text '你的需求' --out plan.json --verbose；不带 --out 时输出完整 JSON，方便管道。",
        },
        "blocking_example": example("blocking"),
        "scale_note": "环境人像样例使用 open-curve-stair-close，actor_height=0.55：从较近的上方斜俯，完整人物约占画高55%。仅明确建筑远景才选 spiral-stair-scale（默认12%）；远景不要求眼睑微细节。",
        "handoff": "此 CLI 不处理外部工具登录或凭证，也不调用生成端。最终 handoff.json 的 prompt 与明确绑定的参考图分别投送；有必需结构化布局时还须投送预检 handoff，不把审计字段当作提示词。",
    }


def plain_guide(data: dict) -> str:
    lines = [data["title"], data["note"], ""]
    lines.extend(["单人快速创作（推荐）：", *data["quick_portrait"].values(), "", "结构化专业入口："])
    for step in data["steps"]:
        lines.extend([step["title"], *("  " + cmd for cmd in step["commands"]), step["next"], ""])
    lines.extend(["需要时再打开专业能力：", *data["expert_workflow"].values(), ""])
    lines.extend([data["scale_note"], "支撑物完整结构：ds start --example blocking", data["handoff"]])
    return "\n".join(lines)
