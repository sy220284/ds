"""Structured operation errors shared by domain services and CLI adapters."""
from __future__ import annotations

from typing import Any


class OperationError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 2, **details: Any):
        super().__init__(message)
        self.status = status
        self.data = {"ok": False, "error": {"code": code, "message": message, **details}}
