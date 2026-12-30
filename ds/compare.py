"""Repeatable offline one-factor prompt comparisons. Never calls an image model."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import re
from typing import Any

from .compiler import compile_scene
from .core.json_input import read_json_input, strict_json_loads
from .frame_coordination import require_coordination as _require_coordination
from .render.handoff_receipt import handoff_receipt
from .render.render_service import (prepare_render_prompt, PROMPT_STYLES,
                                    HISTORICAL_PROMPT_STYLES, canonical_prompt_style)

# Subject identity, clothing and location are deliberately not experiment axes.
_FIELDS = {"composition", "framing", "camera.angle", "camera.lens_mm", "camera.equivalent_focal_mm", "camera.aperture",
           "focus", "light", "palette", "style", "aesthetics", "post"}
_SUBJECT = re.compile(r"(?:subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?:pose|action|expression|mouth_expression|gaze)")
_ACTIVE = ("specified", "inherited", "variable")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _pointer(pointer: str) -> list[str]:
    if not isinstance(pointer, str) or (pointer and not pointer.startswith("/")):
        raise ValueError("pointer 须为空串或以 / 开头的 JSON Pointer。")
    if not pointer:
        return []
    parts = pointer[1:].split("/")
    if any(re.search(r"~(?![01])", part) for part in parts):
        raise ValueError("JSON Pointer 只支持 ~0 与 ~1 转义。")
    return [part.replace("~1", "/").replace("~0", "~") for part in parts]


def _key(container: Any, token: str) -> str | int:
    if type(container) is dict and token in container:
        return token
    if type(container) is list and re.fullmatch(r"0|[1-9][0-9]*", token):
        index = int(token)
        if index < len(container):
            return index
    raise ValueError("pointer 必须指向已有值，不能新增字段或数组元素。")


def _leaf(value: Any, pointer: str) -> Any:
    for token in _pointer(pointer):
        value = value[_key(value, token)]
    if type(value) not in (str, int, float, bool) or value is None:
        raise ValueError("一次仅比较一个标量值；复合字段请用 --pointer 选择一个叶节点。")
    _json(value)
    return value


def _replace(value: Any, pointer: str, after: Any) -> Any:
    parts = _pointer(pointer)
    if not parts:
        return deepcopy(after)
    result = deepcopy(value)
    current = result
    for token in parts[:-1]:
        current = current[_key(current, token)]
    current[_key(current, parts[-1])] = deepcopy(after)
    return result



def _check_common_goal(scene: dict, candidate: dict) -> None:
    from .scene_context import goal_literal_review
    if review := goal_literal_review(scene, candidate):
        details = "；".join(f'{row["path"]}: {"、".join(row["previous_fragments"])}'
                           for row in review["conflicts"])
        raise ValueError(f"COMPARISON_GOAL_CONFLICT：比较会移除共同 goal 明确保留的旧描述（{details}）。"
                         "请先由作者用 ds revise 明确修订并保存共同的中性 goal（不指定被比较变量的取值），"
                         "核对新场景后重新 create；不会自动改写 A/B 任一侧的 goal。")


def build_comparison(scene: dict, path: str, value: Any, *, pointer: str = "",
                     prompt_style: str = "unified", require_coordination: bool = False,
                     _historical_version: int | None = None) -> dict:
    """Change one authored scalar only; keep brief, identity and all other data.

    Both variants must pass delivery admission before either prompt is returned.
    This verifies a structural single-variable experiment, not the semantic
    simplicity of a prose sentence or the causal response of an image model.
    All new comparisons use the unified renderer; only saved comparisons
    may request replay of the historical renderer.
    """
    historical = _historical_version in (1, 2)
    if prompt_style not in (HISTORICAL_PROMPT_STYLES if historical else PROMPT_STYLES) or type(require_coordination) is not bool:
        raise ValueError("比较策略须使用统一提示词样式和布尔协调门禁（旧样式参数为兼容别名）。")
    if not historical:
        prompt_style = canonical_prompt_style(prompt_style)
    if type(scene) is not dict or type(path) is not str or not (path in _FIELDS or _SUBJECT.fullmatch(path)):
        raise ValueError("请选择构图、镜头、光色或动作表情字段；人物身份、服装与场景保持不变。")
    try:
        _json(scene)
        _leaf(value, "")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError(f"场景和值须为有限、可序列化 JSON：{exc}") from exc
    fields = scene.get("fields")
    entry = fields.get(path) if type(fields) is dict else None
    if type(entry) is not dict or entry.get("status") not in _ACTIVE or "value" not in entry:
        raise ValueError("比较字段必须已经存在且有指定值。")
    if entry.get("locked", False):
        raise ValueError("比较不能改动已锁定字段。")
    before = _leaf(entry["value"], pointer)
    if _json(before) == _json(value):
        raise ValueError("比较值与基线相同；请选择真实变化。")
    candidate = deepcopy(scene)
    candidate["fields"][path]["value"] = _replace(entry["value"], pointer, value)
    variants = {}
    for name, spec in (("a", scene), ("b", candidate)):
        compiled = compile_scene(spec, delivery=True)
        if require_coordination:
            compiled = _require_coordination(compiled)
        prepared = prepare_render_prompt(compiled, prompt_style, None, historical=historical)
        receipt = handoff_receipt(prepared, spec, prompt_style=prompt_style,
                                  delivery=True, require_coordination=require_coordination, historical=historical)
        if not receipt["ok"]:
            errors=[row for row in receipt["issues"] if row["severity"] == "error"]
            # A stricter unified goal gate can now reject B before the old
            # post-admission review. Preserve its more specific repair path
            # only when no unrelated admission or shape error is present.
            if name=="b" and errors and all(row["code"] in ("GOAL_LITERAL_CONFLICT","GOAL_STALE_VALUE") for row in errors):
                _check_common_goal(scene,candidate)
            details = "；".join(f'{row["code"]}: {row["message"]}' for row in errors)
            raise ValueError(f"{name.upper()} 规格未通过 CLI 交付校验：{details}。"
                             "请先修正对应场景或比较值，重新 create；可用 ds compile SCENE --delivery --handoff --json 检查。")
        variants[name] = {"scene": deepcopy(spec), **{key: receipt[key] for key in (
            "prompt", "issues", "prompt_style", "source_scene_sha256", "source_hash_basis", "coordination_status")}}
    # Both scenes are valid in isolation, but a free-prose goal can still
    # explicitly assert the old value. Use the shared exact, unquoted goal
    # mutation guard only after both source shapes were admitted. Never rewrite
    # the brief or return either compiled prompt from a conflicting experiment.
    _check_common_goal(scene,candidate)
    return {
        "schema_version": 2 if historical else 4, "kind": "ds-offline-one-factor",
        "policy": {"delivery": True, "prompt_style": prompt_style,
                   "require_coordination": require_coordination},
        "factor": {"field": path, "pointer": pointer, "before": deepcopy(before), "after": deepcopy(value)},
        "variants": variants,
        "budget": {"planned_images": 2, "actual_generated_images": 0, "actual_model_calls": 0,
                   "actual_cost": None},
        "assessment": {
            "cli_specification": "passed", "structural_one_factor": "passed",
            "generator_compliance": "not_tested", "actual_image_quality": "not_inspected",
            "semantic_one_factor": "author_review_required",
        },
        "external_review": [
            "生成前确认这个字段或叶节点只表达一个变化；复合自然语言由作者复核。",
            "人工选择同一生成模型版本、设置、身份参考与随机种子（若支持），每个版本独立生成一张；本工具不发送请求。",
            "实际成图比较目标变化是否出现、身份与场景是否保持，以及未指定细节是否漂移。",
            "用实际回执记录模型调用、成本与尺寸；同种子也不保证跨模型或多次生成完全一致。",
            "如需扩大样本量，先另定预算；当前两张只是首轮计划，并非已生成或模型端费用上限。",
        ],
    }


def verify_comparison(bundle: Any) -> dict:
    """Recompile both prompt artifacts and reject any unrecorded spec changes.

    Self-consistency only: there is no identity attestation or image inspection.
    """
    try:
        if (type(bundle) is not dict or bundle.get("kind") != "ds-offline-one-factor"
                or type(bundle.get("schema_version")) is not int or bundle["schema_version"] not in (1, 2, 3, 4)):
            raise ValueError("需要 v1、v2 或 v4 离线单变量比较包；可从原场景重新 create。")
        version = bundle["schema_version"]
        if version == 3:
            raise ValueError("旧统一提示词比较包 v3 不能按当前投影复核；请从原场景重新 create。")
        # Historical v1 packets are exact legacy prompts with no saved policy.
        # Re-admit both scenes under today's delivery rules; never upgrade a
        # draft by silently replacing the saved prompts or granting acceptance.
        policy = ({"delivery": True, "prompt_style": "legacy", "require_coordination": False}
                  if version == 1 else bundle["policy"])
        if (type(policy) is not dict or set(policy) != {"delivery", "prompt_style", "require_coordination"}
                or policy["delivery"] is not True or type(policy["require_coordination"]) is not bool
                or policy["prompt_style"] not in (HISTORICAL_PROMPT_STYLES if version < 3 else ("unified",))):
            raise ValueError("比较包交付策略无效；请由原场景重新 create，不接受草稿作为交付。")
        factor = bundle["factor"]
        expected = build_comparison(bundle["variants"]["a"]["scene"], factor["field"], factor["after"],
                                    pointer=factor["pointer"], prompt_style=policy["prompt_style"],
                                    require_coordination=policy["require_coordination"],
                                    _historical_version=version if version < 3 else None)
        if version == 1:
            expected["schema_version"] = 1
            expected.pop("policy")
            expected["variants"] = {name: {key: row[key] for key in ("scene", "prompt", "issues")}
                                    for name, row in expected["variants"].items()}
        if _json(bundle) != _json(expected):
            raise ValueError("比较包与当前重新编译结果不一致：规格、提示词、变量记录或未执行状态发生变化。请核对记录后从原场景重新 create。")
        checks = ["single_authored_leaf", "same_brief_identity_scene", "recompiled_prompts", "unexecuted_budget",
                  "delivery_admission"]
        if version >= 2:
            checks.extend(["source_scene_digests", "prompt_style"])
        return {"ok": True, "schema_version": version, "policy": policy, "checks": checks,
                "generator_compliance": "not_tested", "actual_image_quality": "not_inspected"}
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        return {"ok": False, "issues": [{"code": "COMPARISON_INVALID", "message": str(exc)}],
                "generator_compliance": "not_tested", "actual_image_quality": "not_inspected"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="导出不调用模型的单变量 A/B 统一提示词包",
                            description="用同一统一提示词规范离线比较单变量变化。")
    create.add_argument("scene")
    create.add_argument("--field", required=True)
    create.add_argument("--pointer", default="")
    create.add_argument("--value", required=True, help="JSON 编码的单个值，例如 '\"轻微俯拍\"'")
    create.add_argument("--prompt-style", choices=PROMPT_STYLES, default="unified",
                        help=argparse.SUPPRESS)
    create.add_argument("--require-coordination", action="store_true",
                        help="与 compile 同样要求协调复核通过")
    create.add_argument("--json", action="store_true", help="结果总是 JSON；保留此选项便于统一调用")
    verify = sub.add_parser("verify", help="重新编译比较包，检查是否只有记录中的一个变化")
    verify.add_argument("bundle")
    verify.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        filename = args.scene if args.command == "create" else args.bundle
        source = "stdin" if filename == "-" else filename
        try:
            data = read_json_input(filename)
            if args.command == "create":
                source = "--value"
                value = strict_json_loads(args.value)
        except (ValueError, RecursionError) as exc:
            print(json.dumps({"ok": False, "issues": [{"code": "invalid_json",
                  "message": f"{source}: {exc}", "source": source}]}, ensure_ascii=False))
            return 2
        result = (build_comparison(data, args.field, value, pointer=args.pointer,
                                   prompt_style=args.prompt_style, require_coordination=args.require_coordination)
                  if args.command == "create" else verify_comparison(data))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("ok", True) else 2
    except (OSError, UnicodeError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        print(json.dumps({"ok": False, "issues": [{"code": "COMPARISON_INVALID", "message": str(exc)}]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
