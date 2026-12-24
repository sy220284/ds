"""Compatibility imports; implementation lives in ds.core.domain_errors."""

from .core.domain_errors import (
    annotations as annotations,
    OperationErrorData as OperationErrorData,
    OperationError as OperationError,
)

__all__ = [
    "annotations",
    "OperationErrorData",
    "OperationError",
]
