"""Bind manual shot checks to an authored series and, opt-in, local still bytes."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from typing import Any
import warnings

from .delivery_contract import expected_manifest, geometry_mismatch, _reduced_aspect
from .frame_review import FrameReviewError, frame_review_plan, review_frame

__all__ = ["SeriesReceiptError", "series_review_plan", "review_series"]

_VERSION = 1
_SHOT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_MAX_FILE_BYTES = 256 * 1024 * 1024
_FORMATS = ("PNG", "JPEG", "WEBP")


class SeriesReceiptError(ValueError):
    def __init__(self, code: str, message: str, path: str, *, details: dict | None = None):
        self.code = code
        self.path = path
        self.details = details
        super().__init__(message)


def _digest(data: Any) -> str:
    try:
        payload = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                             allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as error:
        raise SeriesReceiptError("SERIES_REVIEW_INVALID_PLAN", "系列计划须为有效 JSON。", "series") from error
    return sha256(payload).hexdigest()


def _rebase(error: FrameReviewError, path: str) -> SeriesReceiptError:
    _, _, suffix = error.path.partition(".")
    return SeriesReceiptError(error.code, str(error), f"{path}.{suffix}" if suffix else path,
                              details=error.details or None)


def _replay_shot(scene: dict, shot: dict, policy: dict | None, shot_path: str, *, version: int) -> dict:
    from .compiler import compile_scene
    from .core.domain_errors import OperationError
    from .flow_contract import intent_delivery_issue, intent_review
    from .frame_coordination import require_coordination
    from .render.render_service import prepare_render_prompt
    from .render.handoff_receipt import handoff_receipt
    from .series_plan_contract import HISTORICAL_PROMPT_STYLES, prompt_scope

    if policy is None:
        # No policy or baseline was saved by v1. A styled legacy prompt may
        # have come from either historical delivery mode. Verify its text
        # without guessing which policy was authorized.
        if "prompt_style" not in shot:
            return {"prompt_binding": "unverified_manual_or_legacy", "admission_status": "legacy_unverified"}
        # The full renderer has historically returned the name "layered".
        # Both old spelling "full" and actual spelling "layered" refer to it.
        style = "full" if shot["prompt_style"] == "layered" else shot["prompt_style"]
        if style not in HISTORICAL_PROMPT_STYLES:
            raise SeriesReceiptError("SERIES_REVIEW_INVALID_STYLE", "未知镜头提示词样式。", shot_path + ".prompt_style")
        for delivery in (False, True):
            compiled = compile_scene(scene, delivery=delivery)
            if (compiled["ok"] and prepare_render_prompt(compiled, style, None, historical=True)["prompt"] == shot["prompt"]):
                return {"prompt_binding": "recompiled", "admission_status": "legacy_unverified"}
        raise SeriesReceiptError("SERIES_REVIEW_PROMPT_MISMATCH",
                                 "镜头提示词与当前规格编译结果不一致；重新运行 series-plan。", shot_path + ".prompt")

    compiled = compile_scene(scene, delivery=policy["delivery"])
    if policy["require_coordination"]:
        compiled = require_coordination(compiled)
    if not compiled["ok"]:
        raise SeriesReceiptError("SERIES_REVIEW_ADMISSION_BLOCKED",
                                 "镜头未通过保存的交付策略；请修正规格后重新运行 series-plan。", shot_path,
                                 details={"issues": compiled["issues"]})
    historical = version == 2
    try:
        prepared = prepare_render_prompt(compiled, policy["prompt_style"], policy["backend"],
                                         historical=historical)
    except OperationError as error:
        raise SeriesReceiptError("SERIES_REVIEW_ADMISSION_BLOCKED",
                                 "镜头生成端预检未通过；重新运行 series-plan。", shot_path,
                                 details=dict(error.data)) from error
    receipt = handoff_receipt(prepared, scene, prompt_style=policy["prompt_style"],
                              delivery=policy["delivery"], require_coordination=policy["require_coordination"],
                              historical=historical)
    for key in ("prompt", "source_scene_sha256", "source_hash_basis", "prompt_style",
                "coordination_status", "issues"):
        if key not in shot or _digest(shot[key]) != _digest(receipt[key]):
            code = "SERIES_REVIEW_PROMPT_MISMATCH" if key == "prompt" else "SERIES_REVIEW_REPLAY_MISMATCH"
            raise SeriesReceiptError(code, "镜头记录与保存策略的重编译结果不一致；重新运行 series-plan。",
                                     shot_path + "." + key)
    if ("render_preflight" in shot) != ("render_preflight" in receipt) or (
            "render_preflight" in shot and _digest(shot["render_preflight"]) != _digest(receipt["render_preflight"])):
        raise SeriesReceiptError("SERIES_REVIEW_REPLAY_MISMATCH", "镜头预检记录与当前策略不一致。",
                                 shot_path + ".render_preflight")
    pending = bool(intent_delivery_issue(scene))
    scope = prompt_scope(policy["delivery"], pending)
    if (shot.get("prompt_scope") != scope or
            (pending and (shot.get("intent_review") != intent_review(scene)
                          or shot.get("next_action") != {"beat_id": shot["id"], "accept_prose": shot["purpose"]}))
            or (not pending and ("intent_review" in shot or "next_action" in shot))):
        raise SeriesReceiptError("SERIES_REVIEW_REPLAY_MISMATCH", "镜头的草稿或交付状态与原规格不一致。",
                                 shot_path + ".prompt_scope")
    return {"prompt_binding": "recompiled", "admission_status": scope,
            "source_scene_sha256": receipt["source_scene_sha256"], "prompt_style": receipt["prompt_style"],
            "coordination_status": receipt["coordination_status"]}


def series_review_plan(series: Any) -> dict[str, Any]:
    """Export manual checks after independently replaying available series evidence."""
    from .series_plan_contract import (is_series_plan, stored_contract,
                                       series_status, coordination_status)
    from .series import audit_series
    from .validation.scene_validation import validate_scene

    if (not is_series_plan(series) or not 1 <= len(series["shots"]) == len(series["scenes"]) <= 32):
        raise SeriesReceiptError("SERIES_REVIEW_INVALID_PLAN",
                                 "需要 series-plan 输出，包含一一对应的 scenes 和 shots。", "series")
    try:
        baseline, policy = stored_contract(series)
    except (TypeError, ValueError, RecursionError, OverflowError) as error:
        raise SeriesReceiptError("SERIES_REVIEW_INVALID_PLAN", str(error), "series") from error
    version = series.get("series_plan_version", _VERSION)
    if baseline is not None:
        validation = validate_scene(baseline)
        if not validation["ok"]:
            raise SeriesReceiptError("SERIES_REVIEW_INVALID_PLAN", "系列基准规格无效；重新运行 series-plan。",
                                     "series.baseline", details={"issues": validation["issues"]})
        expected_count = (expected_manifest(baseline)["delivery"] or {}).get("count")
        if expected_count is not None and expected_count != len(series["shots"]):
            raise SeriesReceiptError("SERIES_REVIEW_COUNT_MISMATCH", "基准声明的交付图数与镜头数不符。",
                                     "series.baseline.production.delivery.count")

    shot_rows, bindings, shot_ids = [], [], set()
    for index, (scene, shot) in enumerate(zip(series["scenes"], series["shots"], strict=True)):
        shot_path = f"series.shots.{index}"
        scene_path = f"series.scenes.{index}"
        if (type(shot) is not dict or type(shot.get("id")) is not str or not _SHOT_ID.fullmatch(shot["id"])
                or type(shot.get("purpose")) is not str or not shot["purpose"].strip()
                or type(shot.get("prompt")) is not str or not shot["prompt"].strip()):
            raise SeriesReceiptError("SERIES_REVIEW_INVALID_SHOT", "镜头须包含有效的 id、purpose 和 prompt。", shot_path)
        identity = shot["id"]
        if identity in shot_ids:
            raise SeriesReceiptError("SERIES_REVIEW_DUPLICATE_SHOT", "计划中不能重复使用镜头 ID。", shot_path + ".id")
        shot_ids.add(identity)
        if type(scene) is not dict or scene.get("goal") != shot["purpose"]:
            raise SeriesReceiptError("SERIES_REVIEW_SHOT_SCENE_MISMATCH",
                                     "当前镜头与场景的画面目标不一致。", scene_path + ".goal")
        try:
            checks = frame_review_plan(scene)
        except FrameReviewError as error:
            raise _rebase(error, scene_path) from error
        replay = _replay_shot(scene, shot, policy, shot_path, version=version)
        delivery = expected_manifest(scene)["delivery"]
        if delivery is not None and delivery["count"] != len(series["shots"]):
            raise SeriesReceiptError("SERIES_REVIEW_COUNT_MISMATCH", "声明的交付图数与镜头数不符。",
                                     scene_path + ".production.delivery.count")
        ratio = scene["fields"].get("aspect_ratio", {})
        aspect = (ratio.get("value")
                  if ratio.get("status") in {"specified", "inherited", "variable"} else None)
        binding = [identity, shot["prompt"], checks["plan_id"]]
        if policy is not None:
            binding.extend([replay["source_scene_sha256"], replay["prompt_style"]])
        bindings.append(binding)
        shot_rows.append({"shot_id": identity, "aspect_ratio": aspect, "delivery": delivery,
                          "frame_review": checks, **replay})

    # Never adopt the saved audit. On old packets the baseline and variation
    # owner are missing; audit the available shots/timeline without fabricating
    # a baseline from the first shot. Keep the narrow legacy review usable.
    variation = series.get("variation") if baseline is not None else None
    audit = audit_series(series["scenes"], baseline=baseline, variation=variation)
    replay_evidence = {"complete": baseline is not None,
                       "baseline": "stored_digest_checked" if baseline is not None else "missing_legacy",
                       "variation": ("recomputed" if variation is not None else "not_declared"
                                     if "variation" not in series else "not_replayed_missing_baseline"),
                       "scope": "authored_specifications_only"}
    if policy is not None:
        delivery_status, admission = series_status([row["admission_status"] for row in shot_rows])
        coordination = coordination_status([row["coordination_status"] for row in shot_rows])
        if (series["delivery_status"] != delivery_status or series["prompt_scope"] != admission
                or series["coordination_status"] != coordination):
            raise SeriesReceiptError("SERIES_REVIEW_REPLAY_MISMATCH", "系列汇总的交付或协调状态不一致。",
                                     "series.delivery_status")
        if not audit.get("ok"):
            raise SeriesReceiptError("SERIES_REVIEW_AUDIT_CONFLICT",
                                     "系列当前规格的连续性、变化预算或制作检查失败；请重新规划。",
                                     "series.scenes", details={"audit": audit})
        series_id = _digest(["series", version, series["baseline_sha256"], policy, variation, bindings])
    else:
        admission = "legacy_unverified"
        coordination = "not_replayed"
        # Preserve v1 identifiers for the old manual receipts, while explicitly
        # declining to extrapolate from their narrower evidence.
        series_id = _digest(["series", version, bindings])
    for row in shot_rows:
        row["plan_id"] = _digest(["shot", version, series_id, row["shot_id"], row["frame_review"]["plan_id"]])
    return {"version": version, "scope": "plan_only", "series_plan_id": series_id, "media_read": False,
            "admission_status": admission, "coordination_status": coordination, "policy": policy,
            "audit_replay": replay_evidence, "recomputed_audit": audit, "shots": shot_rows}


def _relative_path(value: Any, path: str) -> list[str]:
    if (type(value) is str and len(value) <= 512 and value.strip()
            and not any(char in value for char in ("\\", ":", "\0"))
            and all(piece not in ("", ".", "..") for piece in value.split("/"))):
        try:
            value.encode("utf-8")
        except UnicodeError:
            pass
        else:
            return value.split("/")
    raise SeriesReceiptError("SERIES_REVIEW_INVALID_PATH",
                             "path 须为产物目录内的相对路径，不允许盘符、上级目录或网址。", path)


def _read_receipt(series: dict, plan: dict, receipt: Any) -> dict:
    if (type(receipt) is not dict or set(receipt) != {"series_plan_id", "shots"}
            or type(receipt["shots"]) is not list or len(receipt["shots"]) > 32):
        raise SeriesReceiptError("SERIES_REVIEW_INVALID_RECEIPT",
                                 "记录须包含 series_plan_id 和有界 shots 数组。", "receipt")
    if receipt["series_plan_id"] != plan["series_plan_id"]:
        raise SeriesReceiptError("SERIES_REVIEW_STALE_PLAN", "记录不对应当前系列。", "receipt.series_plan_id")
    planned = {row["shot_id"]: (scene, row) for scene, row in zip(series["scenes"], plan["shots"], strict=True)}
    records = {}
    for index, entry in enumerate(receipt["shots"]):
        path = f"receipt.shots.{index}"
        if type(entry) is not dict or "shot_id" not in entry or entry.keys() - {"shot_id", "path", "observations"}:
            raise SeriesReceiptError("SERIES_REVIEW_INVALID_RECEIPT_SHOT",
                                     "每项须包含 shot_id，可附 path 和 observations。", path)
        shot_id = entry["shot_id"]
        if type(shot_id) is not str or shot_id not in planned:
            raise SeriesReceiptError("SERIES_REVIEW_UNKNOWN_SHOT", "镜头 ID 不在当前系列中。", path + ".shot_id")
        if shot_id in records:
            raise SeriesReceiptError("SERIES_REVIEW_DUPLICATE_SHOT", "同一镜头只能提交一次。", path + ".shot_id")
        parts = _relative_path(entry["path"], path + ".path") if "path" in entry else None
        manual = claimed_digest = None
        if "observations" in entry:
            raw = entry["observations"]
            obs_path = path + ".observations"
            if type(raw) is not dict or set(raw) != {"plan_id", "artifact_sha256", "items"}:
                raise SeriesReceiptError("SERIES_REVIEW_INVALID_OBSERVATIONS",
                                         "观察须包含镜头 plan_id、artifact_sha256 和 items。", obs_path)
            scene, shot = planned[shot_id]
            if raw["plan_id"] != shot["plan_id"]:
                raise SeriesReceiptError("SERIES_REVIEW_STALE_SHOT_PLAN", "观察不对应当前镜头的检查计划。",
                                         obs_path + ".plan_id")
            claimed_digest = raw["artifact_sha256"]
            if type(claimed_digest) is not str or not _SHA256.fullmatch(claimed_digest):
                raise SeriesReceiptError("SERIES_REVIEW_INVALID_DIGEST", "artifact_sha256 须为 64 位小写十六进制。",
                                         obs_path + ".artifact_sha256")
            try:
                manual = review_frame(scene, {"plan_id": shot["frame_review"]["plan_id"],
                                              "items": raw["items"], "frame_id": shot_id})
            except FrameReviewError as error:
                raise _rebase(error, obs_path) from error
        records[shot_id] = parts, claimed_digest, manual, path
    return records


class _FileProblem(Exception):
    def __init__(self, code: str, message: str, *, media_read: bool = False):
        self.code = code
        self.media_read = media_read
        super().__init__(message)


def _open_artifact(root: Path, parts: list[str]) -> int:
    read_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY"):
        # Anchor opens at the user-selected directory. Reject symlinks in every
        # component, so validating the path and opening it cannot diverge.
        directory_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
        parent = os.open(root, directory_flags)
        try:
            for part in parts[:-1]:
                child = os.open(part, directory_flags, dir_fd=parent)
                os.close(parent)
                parent = child
            return os.open(parts[-1], read_flags | os.O_NOFOLLOW, dir_fd=parent)
        finally:
            os.close(parent)
    target = root.joinpath(*parts)
    if target.resolve(strict=True) != target or not target.is_file():
        raise OSError("artifact is not a regular file beneath the selected directory")
    return os.open(target, read_flags)


def _inspect_file(root: Path, parts: list[str], image: Any) -> dict[str, Any]:
    media_read = False
    try:
        fd = _open_artifact(root, parts)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise OSError("not a regular file")
            if before.st_size <= 0 or before.st_size > _MAX_FILE_BYTES:
                raise _FileProblem("SERIES_REVIEW_FILE_SIZE_LIMIT", "文件必须非空且不超过 256 MiB。")
            with open(fd, "rb", closefd=False) as stream:
                digest, size = sha256(), 0
                while True:
                    media_read = True
                    block = stream.read(1024 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > _MAX_FILE_BYTES:
                        raise _FileProblem("SERIES_REVIEW_FILE_SIZE_LIMIT", "文件不超过 256 MiB。", media_read=True)
                    digest.update(block)
                stream.seek(0)
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", image.DecompressionBombWarning)
                        with image.open(stream, formats=_FORMATS) as picture:
                            raw_width, raw_height = picture.size
                            # EXIF orientations 5–8 swap display axes. Read
                            # metadata only: no pixel transformation/analysis.
                            exif = image.Exif()
                            raw_exif = picture.info.get("exif")
                            if isinstance(raw_exif, bytes):
                                exif.load(raw_exif)
                            orientation = exif.get(274, 1)
                            width, height = ((raw_height, raw_width) if orientation in (5,6,7,8)
                                             else (raw_width, raw_height))
                            format_ = picture.format.lower()
                            frame_count = getattr(picture, "n_frames", 1)
                            alpha = ("A" in picture.getbands() or "transparency" in picture.info)
                            picture.verify()
                except (OSError, SyntaxError, ValueError, EOFError, OverflowError, IndexError,
                        image.DecompressionBombError, image.DecompressionBombWarning) as error:
                    raise _FileProblem("SERIES_REVIEW_INVALID_IMAGE", "无法读取支持的 PNG、JPEG 或 WebP 容器。",
                                       media_read=True) from error
                after = os.fstat(fd)
            if (size != after.st_size or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                    != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
                raise _FileProblem("SERIES_REVIEW_FILE_CHANGED", "验收期间文件变化，请完成写入后重试。", media_read=True)
        finally:
            os.close(fd)
    except (OSError, RuntimeError, ValueError) as error:
        raise _FileProblem("SERIES_REVIEW_FILE_UNAVAILABLE",
                           "未找到可读的本地普通文件，或路径包含符号链接。", media_read=media_read) from error

    return {"status": "inspected", "sha256": digest.hexdigest(), "size_bytes": size,
            "width_px": width, "height_px": height, "raw_width_px": raw_width, "raw_height_px": raw_height,
            "format": format_, "frame_count": frame_count,
            "alpha": alpha}


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


def _metadata_issues(shot: dict, artifact: dict, path: str, *, pixel_rounding: bool = False) -> list[dict[str, str]]:
    spec = shot["delivery"] or {}
    issues = []
    width, height = artifact["width_px"], artifact["height_px"]
    mismatch = geometry_mismatch(spec, _reduced_aspect(shot['aspect_ratio']), width, height,
                                 pixel_rounding=pixel_rounding)
    if mismatch == 'size':
        issues.append(_issue("SERIES_REVIEW_SIZE_MISMATCH", path,
                             f"文件宽高为 {width}×{height}，要求 {spec['width_px']}×{spec['height_px']}。"))
    elif mismatch == 'aspect':
        issues.append(_issue("SERIES_REVIEW_ASPECT_MISMATCH", path, f"文件画幅与 {shot['aspect_ratio']} 不一致。"))
    for name, label in (("format", "格式"), ("alpha", "透明通道元数据")):
        if name in spec and spec[name] != artifact[name]:
            issues.append(_issue("SERIES_REVIEW_" + name.upper() + "_MISMATCH", path,
                                 f"文件{label}与交付要求不一致。"))
    if artifact["frame_count"] != 1:
        issues.append(_issue("SERIES_REVIEW_NOT_STILL", path, "每镜须为一个单帧图像文件。"))
    return issues


def review_series(series: Any, receipt: Any, *, artifact_root: str | os.PathLike | None = None) -> dict[str, Any]:
    """Review manual observations; verify local artifact identity only when opted in."""
    plan = series_review_plan(series)
    records = _read_receipt(series, plan, receipt)
    image = root = None
    if artifact_root is not None:
        try:
            root = Path(artifact_root).resolve(strict=True)
            if not root.is_dir():
                raise ValueError("not a directory")
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise SeriesReceiptError("SERIES_REVIEW_INVALID_ROOT", "本地产物根目录不存在或不可用。",
                                     "artifact_root") from error
        if any(record[0] for record in records.values()):
            try:
                from PIL import Image as image
            except ImportError as error:
                raise SeriesReceiptError("SERIES_REVIEW_PILLOW_REQUIRED",
                                         "核对本地图像须安装可选依赖 ds-visual-workflow[review]；"
                                         "也可不传产物目录，仅汇总人工记录。", "artifact_root") from error

    rows, by_digest = [], defaultdict(list)
    media_read = False
    for shot in plan["shots"]:
        shot_id = shot["shot_id"]
        parts, digest, manual, path = records.get(shot_id, (None, None, None, "receipt.shots"))
        artifact: dict[str, Any] = {"status": "not_inspected"}
        issues = []
        binding = "receipt_only" if manual is not None else "not_submitted"
        if root is not None and parts is not None:
            try:
                artifact = _inspect_file(root, parts, image)
            except _FileProblem as error:
                artifact["status"] = "inspection_failed"
                issues.append(_issue(error.code, path + ".path", str(error)))
                media_read |= error.media_read
            else:
                media_read = True
                issues.extend(_metadata_issues(shot, artifact, path + ".path"))
                by_digest[artifact["sha256"]].append((shot_id, issues, path + ".path"))
                if digest is not None:
                    if digest == artifact["sha256"]:
                        binding = "local_digest_match"
                    else:
                        binding = "stale_artifact"
                        issues.append(_issue("SERIES_REVIEW_STALE_ARTIFACT", path + ".observations.artifact_sha256",
                                             "文件内容与观察时绑定的摘要不同，请查看当前文件后重交。"))
        if root is not None and parts is None:
            issues.append(_issue("SERIES_REVIEW_MISSING_ARTIFACT", path, "该镜未提交本地文件路径。"))
        if manual is None:
            issues.append(_issue("SERIES_REVIEW_MISSING_OBSERVATIONS", path, "该镜尚未提交人工检查结果。"))
        rows.append({"shot_id": shot_id, "plan_id": shot["plan_id"], "artifact": artifact,
                     "observation_binding": binding, "review": manual, "issues": issues})

    for duplicates in by_digest.values():
        if len(duplicates) > 1:
            identities = "、".join(shot_id for shot_id, _, _ in duplicates)
            for _, issues, path in duplicates:
                issues.append(_issue("SERIES_REVIEW_DUPLICATE_ARTIFACT", path,
                                     f"这些镜头文件的字节完全相同：{identities}。"))

    missing = []
    if plan["admission_status"] != "delivery_admitted":
        missing.append("series_delivery_not_admitted")
    if not plan["audit_replay"]["complete"]:
        missing.append("baseline_audit_not_replayed")
    if not plan["recomputed_audit"].get("ok"):
        missing.append("series_spec_audit_not_passed")
    for row, shot in zip(rows, plan["shots"], strict=True):
        row["ready"] = (row["observation_binding"] == "local_digest_match"
                        and row["review"]["ready"] and not row["issues"])
        row["admission_status"] = shot["admission_status"]
        row["production_ready"] = bool(row["ready"] and row["review"]["production_ready"]
                                       and shot["admission_status"] == "delivery_admitted"
                                       and not missing)
    ready = all(row["ready"] for row in rows)
    if not ready:
        missing.append("local_metadata_or_manual_checks_not_ready")
    if any(not row["review"] or not row["review"]["production_ready"] for row in rows):
        missing.append("frame_review_production_not_ready")
    production_ready = not missing and all(row["production_ready"] for row in rows)
    return {"version": plan["version"], "ok": ready, "ready": ready, "series_plan_id": plan["series_plan_id"],
            "admission_status": plan["admission_status"], "coordination_status": plan["coordination_status"],
            "policy": plan["policy"], "audit_replay": plan["audit_replay"], "recomputed_audit": plan["recomputed_audit"],
            "production_ready": production_ready, "production_missing_evidence": missing,
            "production_ready_scope": "admitted_series_specifications_and_local_metadata_and_configured_manual_checks_only",
            "scope": "local_metadata_and_manual_observations" if root is not None else "receipt_only",
            "ready_scope": "local_container_metadata_and_configured_manual_checks_only",
            "media_read": media_read, "pixel_analysis": False, "shots": rows,
            "unverified": ["decoded_pixel_integrity", "pixel_quality", "transparency_contents",
                           "reference_fidelity", "perceptual_duplicates", "generation_provenance"]}
