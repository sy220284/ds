"""Compatibility imports; implementation lives in ds.cli.workflows."""

from .cli.workflows import (
    annotations as annotations,
    Any as Any,
    register_plan_parsers as register_plan_parsers,
    register_wardrobe_parser as register_wardrobe_parser,
    register_template_parser as register_template_parser,
    register_composition_parser as register_composition_parser,
    dispatch_workflow as dispatch_workflow,
)

__all__ = [
    "annotations",
    "Any",
    "register_plan_parsers",
    "register_wardrobe_parser",
    "register_template_parser",
    "register_composition_parser",
    "dispatch_workflow",
]
