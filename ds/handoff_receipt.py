"""Compatibility imports; implementation lives in ds.render.handoff_receipt."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .render import handoff_receipt as _implementation
else:
    from importlib import import_module as _import_module
    _implementation = _import_module(".render.handoff_receipt", __package__)
from .render.handoff_receipt import (
    annotations as annotations,
    Mapping as Mapping,
    deepcopy as deepcopy,
    sha256 as sha256,
    json as json,
    Any as Any,
    DeliveryError as DeliveryError,
    expected_manifest as expected_manifest,
    project_frame as project_frame,
    HandoffReceipt as HandoffReceipt,
    SceneSpec as SceneSpec,
    handoff_receipt as handoff_receipt,
)

__all__ = [
    "annotations",
    "Mapping",
    "deepcopy",
    "sha256",
    "json",
    "Any",
    "DeliveryError",
    "expected_manifest",
    "project_frame",
    "HandoffReceipt",
    "SceneSpec",
    "handoff_receipt",
]

_obj = _implementation._obj
_source_sha256 = _implementation._source_sha256
