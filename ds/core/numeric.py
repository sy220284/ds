"""Numerical boundary for quantities consumed by binary64 arithmetic.

Exact JSON integers need not fit binary64 in general; only use this predicate
for physical/geometry values that are subsequently converted to float.
"""
import math
from typing import TypeGuard


def finite_number(value: object) -> TypeGuard[int | float]:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False
