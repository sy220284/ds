"""Compatibility imports; implementation lives in ds.core.literal_text."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import literal_text as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".core.literal_text", __package__)
from .core.literal_text import (
    annotations as annotations,
    Iterator as Iterator,
)

__all__ = [
    "annotations",
    "Iterator",
]

_join_clauses = _implementation._join_clauses
_PROSE_LITERALS = _implementation._PROSE_LITERALS
_PROSE_BRACKETS = _implementation._PROSE_BRACKETS
_unquoted_characters = _implementation._unquoted_characters
_opening_clauses = _implementation._opening_clauses
_remaining_goal = _implementation._remaining_goal
_tidy_prose_boundaries = _implementation._tidy_prose_boundaries

_connected_clause_indices = _implementation._connected_clause_indices

_join_model_clauses = _implementation._join_model_clauses
