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
                    "从 ds start 开始；示例是格式说明，按自己的任务改写，未填内容保持 unknown。",
            "example": minimal_brief()}


def example(name: str) -> dict:
    if name == "blocking":
        return {"production": {"blocking": blocking_example()}}
    if name == "params":
        return {"actor": "a", "stair": "stair", "actor_side": "left", "actor_height": 0.12}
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
        "camera.angle": "从较远的高处轻俯拍，保留整座旋梯与人物全身。",
        "camera.lens_mm": 35,
        "light": "窗外柔和侧光照亮半边楼梯，另一半保留层次清楚的阴影。",
        "palette": "灰白建筑与深蓝衣物为主，肤色保留自然暖色。",
        "material": "石质台阶、金属栏杆与哑光棉布。",
        "texture": "墙面局部剥落与细密棉布织纹，避免每处都过度锐化。",
        "style": "自然环境人像摄影。",
        "aesthetics": "先读旋梯结构，再发现回眸的人物；人物的小体量服务建筑尺度。",
    }
    brief["fields"].update({k: {"status": "specified", "value": v} for k, v in values.items()})
    brief["production"] = {"blocking": blocking_example()}
    return deepcopy(brief)


def guide() -> dict:
    return {
        "title": "新手从这里开始：单人旋梯回眸",
        "scope": "single_frame_prompt_only",
        "note": "以下是主动选择的教学样例，不是默认人物或默认画风；只输出提示词，不生成图片。",
        "steps": [
            {"title": "1 写简报", "commands": [
                "ds start --example brief > brief.json",
                "ds draft brief.json --json",
                "ds draft brief.json --scene-only > scene.json"],
             "next": "先编辑 brief.json 的人物、场景与光色；draft 列出尚未填写的字段。"},
            {"title": "2 选素材与构图", "commands": [
                "ds assets list --dimension expression --query 欣喜 --json",
                "ds start --example selections > selections.json",
                "ds assets compose scene.json --selections selections.json > selected.json",
                "ds template show spiral-stair-scale --json",
                "ds start --example params > params.json",
                "ds template preview selected.json spiral-stair-scale --params params.json",
                "ds template apply selected.json spiral-stair-scale --params params.json > ready.json"],
             "next": "preview 查看差异；构图冲突时仅对确认要修改的路径加 --replace，不批量覆盖。"},
            {"title": "3 校验与导出", "commands": [
                "ds validate ready.json --strict --json",
                "ds compile ready.json > prompt.txt",
                "ds frame-review ready.json > review-plan.json"],
             "next": "将 prompt.txt 交给你选择的生图工具。按 review-plan.json 检查实际成图；参数通过不是成图通过。"},
        ],
        "intent_workflow": {
            "commands": ["ds plan --text '女生在螺旋楼梯上回眸，画幅3:4，全身' --out plan.json",
                         "ds apply-plan plan.json --candidate literal --out scene.json",
                         "ds validate scene.json --strict --json", "ds compile scene.json"],
            "note": "plan 只识别有限短语/带标签字段，不是任意自然语言三步出图。先审 candidates.patch、conflicts、questions、next；缺口须填写。已有场景加 --scene，素材另行显式选择，模板从不自动应用。"
        },
        "blocking_example": example("blocking"),
        "scale_note": "actor_height=0.12 指人物全身约占画高12%，不是12%的画面面积；"
                      "远景无法同时保证读出细微表情、生理线索。想看清神态应明确调整景别或换模板。"
                      "实际人物若占60%画高，尺度项不合格，不因其他项通过而放行。",
        "handoff": "此 CLI 不处理外部工具登录、凭证或请求注入；提示词文件可独立复制/读取。",
    }


def plain_guide(data: dict) -> str:
    lines = [data["title"], data["note"], ""]
    for step in data["steps"]:
        lines.extend([step["title"], *("  " + cmd for cmd in step["commands"]), step["next"], ""])
    if "intent_workflow" in data:
        lines.extend(["可选：先做需求计划与差异预览", *data["intent_workflow"]["commands"], data["intent_workflow"]["note"], ""])
    lines.extend([data["scale_note"], "支撑物完整结构：ds start --example blocking", data["handoff"]])
    return "\n".join(lines)
