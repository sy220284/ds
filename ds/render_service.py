"""Compatibility imports; implementation lives in ds.render.render_service."""

from .render.render_service import (
    annotations as annotations,
    Any as Any,
    OperationError as OperationError,
    CompileResult as CompileResult,
    prepare_render_prompt as prepare_render_prompt,
)

__all__ = [
    "annotations",
    "Any",
    "OperationError",
    "CompileResult",
    "prepare_render_prompt",
]
