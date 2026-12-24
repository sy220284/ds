"""Structured operation errors shared by domain services and CLI adapters."""
from __future__ import annotations

from .scene_types import OperationErrorData


class OperationError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 2, **details: object) -> None:
        super().__init__(message)
        self.status: int = status
        self.data: OperationErrorData = {"ok": False, "error": {"code": code, "message": message, **details}}
