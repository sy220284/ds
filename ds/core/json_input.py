"""Shared strict JSON ingress for independent offline command entry points."""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> float:
    raise ValueError(f"not a finite JSON number: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        return _reject_nonfinite(value)
    return number


def strict_json_loads(content: str) -> Any:
    """Reject duplicate keys, non-finite numbers and non-UTF-8 string data."""
    result = json.loads(content.removeprefix("\ufeff"), object_pairs_hook=_unique_keys,
                        parse_constant=_reject_nonfinite, parse_float=_finite_float)
    # Escaped lone surrogates must never enter an authored UTF-8 prompt.
    json.dumps(result, ensure_ascii=False).encode("utf-8")
    return result


def read_json_input(path: str) -> Any:
    """Read a UTF-8 JSON document from a file or stdin, with optional BOM."""
    if path == "-":
        content = (sys.stdin.buffer.read().decode("utf-8") if hasattr(sys.stdin, "buffer")
                   else sys.stdin.read())
    else:
        content = Path(path).read_text(encoding="utf-8")
    return strict_json_loads(content)
