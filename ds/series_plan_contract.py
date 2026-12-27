"""Shared, versioned series-plan envelope and offline replay policy."""
from __future__ import annotations

from typing import Any

from .flow_contract import scene_digest

from .render.render_service import HISTORICAL_PROMPT_STYLES, PROMPT_STYLES, canonical_prompt_style

SERIES_PLAN_VERSION = 4
_COMMON = {"scenes", "shots", "audit"}
_LEGACY_OPTIONAL = {"variation", "prompt_scope", "delivery_status"}
_CURRENT_REQUIRED = _COMMON | {"series_plan_version", "policy", "baseline",
                              "baseline_sha256", "coordination_status", "prompt_scope", "delivery_status"}


def is_series_plan(series: Any) -> bool:
    if (type(series) is not dict or not _COMMON <= series.keys()
            or type(series["scenes"]) is not list or type(series["shots"]) is not list
            or type(series["audit"]) is not dict):
        return False
    if "series_plan_version" not in series:
        return not set(series) - (_COMMON | _LEGACY_OPTIONAL)
    return (type(series["series_plan_version"]) is int
            and series["series_plan_version"] in (2, 3, SERIES_PLAN_VERSION)
            and _CURRENT_REQUIRED <= series.keys()
            and not set(series) - (_CURRENT_REQUIRED | {"variation"}))


def replay_policy(delivery: bool, require_coordination: bool, prompt_style: str,
                  backend: dict | None, *, historical: bool = False) -> dict:
    if (type(delivery) is not bool or type(require_coordination) is not bool
            or prompt_style not in (HISTORICAL_PROMPT_STYLES if historical else PROMPT_STYLES) or (backend is not None and type(backend) is not dict)):
        raise ValueError("系列交付策略无效：须为布尔门禁、有效提示词样式与可选生成端档案。")
    return {"delivery": delivery, "require_coordination": require_coordination,
            "prompt_style": prompt_style if historical else canonical_prompt_style(prompt_style), "backend": backend}


def stored_contract(series: dict) -> tuple[dict | None, dict | None]:
    """Read policy/baseline, not the saved audit; old plans have neither."""
    if not is_series_plan(series):
        raise ValueError("需要有效的旧系列或 v2/v4 series-plan 输出。")
    if "series_plan_version" not in series:
        return None, None
    if series["series_plan_version"] == 3:
        raise ValueError("旧统一提示词系列 v3 不能按当前投影复核；请从原基准重新运行 series-plan。")
    if "variation" in series and type(series["variation"]) is not dict:
        raise ValueError("系列变化预算必须为明确的对象；请重新运行 series-plan。")
    baseline, policy = series["baseline"], series["policy"]
    if (type(baseline) is not dict or scene_digest(baseline) != series["baseline_sha256"]):
        raise ValueError("系列基准摘要不一致；请保存原基准并重新运行 series-plan。")
    if type(policy) is not dict or set(policy) != {"delivery", "require_coordination", "prompt_style", "backend"}:
        raise ValueError("系列交付策略缺失或无效；请重新运行 series-plan。")
    historical = series["series_plan_version"] == 2
    if not historical and policy["prompt_style"] != "unified":
        raise ValueError("当前系列交付策略须使用统一提示词样式。")
    return baseline, replay_policy(**policy, historical=historical)


def prompt_scope(delivery: bool, pending: bool) -> str:
    return "draft_preview" if pending else "delivery_admitted" if delivery else "specification_preview"


def series_status(scopes: list[str]) -> tuple[str, str]:
    if "draft_preview" in scopes:
        return "needs_confirmation", "draft_preview"
    if all(scope == "delivery_admitted" for scope in scopes):
        return "ready", "delivery_admitted"
    return "not_requested", "specification_preview"


def coordination_status(statuses: list[str]) -> str:
    return "blocked" if "blocked" in statuses else "needs_review" if "needs_review" in statuses else "ready"
