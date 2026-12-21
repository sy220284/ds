"""Repeatable offline one-factor prompt comparisons. Never calls an image model."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
from typing import Any

from .compiler import compile_scene

# Subject identity, clothing and location are deliberately not experiment axes.
_FIELDS = {"composition", "framing", "camera.angle", "camera.lens_mm", "camera.aperture",
           "focus", "light", "palette", "style", "aesthetics", "post"}
_SUBJECT = re.compile(r"(?:subjects\.[a-z0-9][a-z0-9_-]{0,47}|character)\.(?:pose|action|expression|smile|gaze)")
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


def build_comparison(scene: dict, path: str, value: Any, *, pointer: str = "") -> dict:
    """Change one authored scalar only; keep brief, identity and all other data.

    This verifies a structural single-variable experiment, not the semantic
    simplicity of a prose sentence or the causal response of an image model.
    """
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
        compiled = compile_scene(spec)
        if not compiled["ok"]:
            codes = ", ".join(row["code"] for row in compiled["issues"] if row["severity"] == "error")
            raise ValueError(f"{name.upper()} 规格未通过 CLI 校验：{codes}")
        variants[name] = {"scene": deepcopy(spec), "prompt": compiled["prompt"], "issues": compiled["issues"]}
    return {
        "schema_version": 1, "kind": "ds-offline-one-factor",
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
        if type(bundle) is not dict or bundle.get("kind") != "ds-offline-one-factor" or bundle.get("schema_version") != 1:
            raise ValueError("需要 v1 离线单变量比较包。")
        factor = bundle["factor"]
        expected = build_comparison(bundle["variants"]["a"]["scene"], factor["field"], factor["after"], pointer=factor["pointer"])
        if _json(bundle) != _json(expected):
            raise ValueError("比较包与重新编译结果不一致：规格、提示词、变量记录或未执行状态发生变化。")
        return {"ok": True, "checks": ["single_authored_leaf", "same_brief_identity_scene", "recompiled_prompts", "unexecuted_budget"],
                "generator_compliance": "not_tested", "actual_image_quality": "not_inspected"}
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        return {"ok": False, "issues": [{"code": "COMPARISON_INVALID", "message": str(exc)}],
                "generator_compliance": "not_tested", "actual_image_quality": "not_inspected"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="导出不调用模型的单变量 A/B 提示词包")
    create.add_argument("scene")
    create.add_argument("--field", required=True)
    create.add_argument("--pointer", default="")
    create.add_argument("--value", required=True, help="JSON 编码的单个值，例如 '\"轻微俯拍\"'")
    create.add_argument("--json", action="store_true", help="结果总是 JSON；保留此选项便于统一调用")
    verify = sub.add_parser("verify", help="重新编译比较包，检查是否只有记录中的一个变化")
    verify.add_argument("bundle")
    verify.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        filename = args.scene if args.command == "create" else args.bundle
        data = json.loads(sys.stdin.read() if filename == "-" else Path(filename).read_text(encoding="utf-8"))
        result = (build_comparison(data, args.field, json.loads(args.value), pointer=args.pointer)
                  if args.command == "create" else verify_comparison(data))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("ok", True) else 2
    except (OSError, UnicodeError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        print(json.dumps({"ok": False, "issues": [{"code": "COMPARISON_INVALID", "message": str(exc)}]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
