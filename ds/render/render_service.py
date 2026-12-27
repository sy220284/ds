"""Prepare compiled prompts for requested style and offline renderer admission."""
from __future__ import annotations

from typing import Any

from ..core.domain_errors import OperationError
from ..core.scene_types import CompileResult

HISTORICAL_PROMPT_STYLES = ("full", "compact", "legacy")
PROMPT_STYLES = ("unified", *HISTORICAL_PROMPT_STYLES)


def canonical_prompt_style(style: str) -> str:
    if style not in PROMPT_STYLES:
        raise ValueError("未知提示词样式。")
    return "unified"


def prepare_render_prompt(compiled: CompileResult | dict[str, Any], prompt_style: str,
                           backend: dict[str, Any] | None, *, beat_index: int | None = None,
                           layout_policy: dict[str, str] | None = None,
                           historical: bool = False, _frame: tuple[Any, Any] | None = None) -> CompileResult | dict[str, Any]:
    if historical:
        if prompt_style not in HISTORICAL_PROMPT_STYLES:
            raise ValueError("历史回执的提示词样式无效。")
    else:
        canonical_prompt_style(prompt_style)
    if not compiled.get("ok"):
        return compiled
    preflight = None
    if backend is not None:
        from ..render_preflight import preflight_render

        preflight = preflight_render(compiled["scene"], backend, layout_policy=layout_policy, _frame=_frame)
        if not preflight["ok"]:
            position = {} if beat_index is None else {"beat_index": beat_index}
            message = ("必需的布局控制未通过，不输出纯文字提示词作为替代。"
                       if preflight["status"] == "layout_blocked"
                       else "预检未确认原生尺寸，不输出可直接投送的提示词。")
            error = OperationError("render_preflight_blocked", message, **position)
            error.data["preflight"] = preflight
            raise error
    if not historical:
        from .unified_prompt import unified_prompt

        # This offline preflight never proves actual acceptance of exact
        # authored coordinates by a backend. Keep precise hard literals even
        # when structured conditioning is declared, and replay the same text.
        compiled = unified_prompt(compiled, exact_layout_control=False, _frame=_frame)
    elif isinstance(compiled.get("prompt_blocks"), list) and compiled["prompt_blocks"]:
        if prompt_style == "compact":
            from .compact_prompt import compact_prompt

            compiled = compact_prompt(compiled)
        elif prompt_style == "full":
            from .compact_prompt import layered_prompt

            compiled = layered_prompt(compiled)
    if preflight is not None:
        compiled["render_preflight"] = preflight
    return compiled
