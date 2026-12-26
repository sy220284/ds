"""Explicit opt-in single-image metadata and manual evidence binding.

Share the series container inspection and exact geometry defaults. No
image backend, decoding for artistic analysis, or generation provenance.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def artifact_contract(handoff: Any, path: Any, aspect_policy: Any) -> dict | None:
    from .frame_review import FrameReviewError
    if path is None and aspect_policy is None:
        return None
    if handoff is None:
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_HANDOFF_REQUIRED",
                               "绑定本地图像须提供同一场景的 compile --handoff 回执。", "handoff")
    if aspect_policy is None:
        aspect_policy = "exact"
    if aspect_policy not in ("exact", "nearest-pixel"):
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_ASPECT_POLICY_INVALID",
                               "画幅检查策略须为 exact 或 nearest-pixel。", "artifact_aspect")
    return {"version": 1, "aspect_policy": aspect_policy}


def inspect_frame_artifact(scene: dict, path: Any, contract: dict) -> tuple[dict, list[dict]]:
    from .delivery_contract import expected_manifest
    from .frame_review import FrameReviewError
    from .series_receipt import _FileProblem, _inspect_file, _metadata_issues
    if path is None:
        return {"status": "not_inspected"}, []
    if not isinstance(path, (str, os.PathLike)):
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_FILE_UNAVAILABLE",
                               "须提供本地普通图像文件。", "artifact_image")
    try:
        from PIL import Image as image
    except ImportError as error:
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_PILLOW_REQUIRED",
                               "核对本地图像文件须安装可选依赖 ds-visual-workflow[review]。", "artifact_image") from error
    try:
        file = Path(path)
        root = file.parent.resolve(strict=True)
        artifact = _inspect_file(root, [file.name], image)
    except _FileProblem as error:
        raise FrameReviewError(error.code.replace("SERIES_REVIEW_", "FRAME_REVIEW_ARTIFACT_"),
                               str(error), "artifact_image", details={"media_read": error.media_read}) from error
    except (OSError, ValueError, RuntimeError, TypeError) as error:
        raise FrameReviewError("FRAME_REVIEW_ARTIFACT_FILE_UNAVAILABLE",
                               "未找到可读的本地普通图像文件。", "artifact_image") from error
    delivery = expected_manifest(scene)["delivery"]
    ratio = scene.get("fields", {}).get("aspect_ratio", {})
    aspect = ratio.get("value") if ratio.get("status") in ("specified", "inherited", "variable") else None
    issues = [{"severity": "error", **issue,
               "code": issue["code"].replace("SERIES_REVIEW_", "FRAME_REVIEW_ARTIFACT_")}
              for issue in _metadata_issues({"delivery": delivery, "aspect_ratio": aspect},
                                             artifact, "artifact_image",
                                             pixel_rounding=contract["aspect_policy"] == "nearest-pixel")]
    if delivery is not None and delivery["count"] != 1:
        issues.append({"severity": "error", "code": "FRAME_REVIEW_ARTIFACT_COUNT_MISMATCH",
                       "path": "artifact_image",
                       "message": "当前交付要求不止一张图，单张文件不能证实整批交付；请使用 series-review 核对全部产物。"})
    return artifact, issues
