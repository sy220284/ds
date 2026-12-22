"""Plan independent light-study shots and optionally assemble an offline PNG."""

from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from math import gcd
import os
from pathlib import Path
import re
from stat import S_ISREG
from struct import error as StructError, pack
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple
import warnings

from .compiler import compile_scene, validate_scene
from .delivery_contract import expected_manifest
from .workflow import WorkflowError

__all__ = ["ContactSheetError", "assemble_contact_sheet", "build_light_study", "plan_contact_sheet"]

_RECIPE = "portrait-light-study"
_ASPECT = re.compile(r"([1-9][0-9]{0,5}):([1-9][0-9]{0,5})")
_SHOT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
_LAYOUTS = {"2x3": (2, 3), "3x2": (3, 2)}
_FRAME_COUNT = 6
_MARGIN_PX, _GAP_PX = 32, 16
_MAX_SPACING_PX = 4096
_MAX_SOURCE_EDGE_PX = 32768
_MAX_PNG_PIXELS = 96_000_000
_INPUT_FORMATS = ("PNG", "JPEG", "WEBP")
_IMAGE_KEYS = {"id", "width_px", "height_px", "independent", "frame_count"}


class ContactSheetError(WorkflowError):
    """Invalid recipe or image metadata, with a stable code and field path."""


class _LightVariant(NamedTuple):
    shot_id: str
    label: str
    azimuth_deg: int
    elevation_deg: int
    role: str
    description: str
    check: str


# Grid order doubles as the comparison order: frontal/off-axis, shadow
# patterns, then top/back contours. All angles use ds.lighting coordinates.
_VARIANTS = (
    _LightVariant(
        "front-soft", "正面柔光", 0, 8, "key",
        "正前光均匀照到两侧面颊，鼻影很浅，眼窝保留层次",
        "对照两侧面颊的亮度是否接近，肤质是否仍可辨认",
    ),
    _LightVariant(
        "loop", "环形鼻影光", -30, 27, "key",
        "左前上方主光在鼻翼右下方投短弧影，鼻影与面颊暗部之间留一线亮区",
        "观察短鼻影是否与面颊暗部保持分离",
    ),
    _LightVariant(
        "rembrandt", "伦勃朗光", -55, 35, "key",
        "较偏侧的上方主光让鼻影接入右颊暗部，右眼下留一小块三角亮面",
        "观察三角亮面是否局限在暗侧眼下",
    ),
    _LightVariant(
        "split", "分割光", -90, 5, "key",
        "侧面主光明确区分左右半脸，明暗交界靠近鼻梁，暗侧五官轮廓仍能辨认",
        "观察左右半脸是否读成两块明暗，而非只在鼻下形成局部阴影",
    ),
    _LightVariant(
        "butterfly", "蝴蝶光", 0, 45, "key",
        "正前上方主光照亮额头与颧骨，鼻下形成居中、近对称的小阴影",
        "观察鼻影是否居中，未向左或向右拖成长影",
    ),
    _LightVariant(
        "rim", "逆向轮廓光", 145, 22, "rim",
        "右后上方主光沿发丝和肩线勾出窄亮边，正面保持较暗但五官可读",
        "观察亮边是否集中在发丝和肩线，暗部脸部层次是否保留",
    ),
)


def _aspect(value: Any) -> tuple[int, int]:
    match = _ASPECT.fullmatch(value) if type(value) is str else None
    if match is None:
        raise ContactSheetError("CONTACT_SHEET_ASPECT_RATIO", "画幅请用两个正整数，例如 4:5。", "aspect_ratio")
    width, height = int(match[1]), int(match[2])
    factor = gcd(width, height)
    return width // factor, height // factor


def _light_field(subject_id: str, variant: _LightVariant) -> dict[str, Any]:
    target = {"kind": "subject", "id": subject_id}
    return {
        "status": "variable",
        "source": f"{_RECIPE}:v1:{variant.shot_id}",
        "value": {
            "description": variant.description,
            "reference_light": "study-light",
            "lights": [
                {
                    "id": "study-light", "role": variant.role, "target": target,
                    "azimuth_deg": variant.azimuth_deg, "elevation_deg": variant.elevation_deg,
                    "distance_m": 1.6, "size_m": 0.8, "modifier": "softbox",
                    "quality": "soft", "kelvin": 5200, "relative_ev": 0,
                },
                {
                    "id": "base-fill", "role": "fill", "target": dict(target),
                    "azimuth_deg": 0, "elevation_deg": 0, "modifier": "bounce",
                    "quality": "diffuse", "kelvin": 5200, "relative_ev": -3,
                },
            ],
            "checks": [variant.check],
        },
    }


def _check_study_scene(scene: Any) -> tuple[str, dict[str, Any]]:
    status = validate_scene(scene, strict=True, delivery=True)
    if not status["ok"]:
        raise ContactSheetError(
            "LIGHT_STUDY_SCENE", "请先修正底稿的场景规格。", "scene", details={"issues": status["issues"]},
        )
    fields = scene["fields"]
    subjects = {
        path.split(".")[1] if path.startswith("subjects.") else "main"
        for path in fields if path.startswith(("subjects.", "character."))
    }
    if scene["profile"] != "portrait" or len(subjects) != 1:
        raise ContactSheetError("LIGHT_STUDY_SUBJECTS", "首版布光配方需要且只接受一个人像主体。", "fields")
    if fields["light"].get("locked") or "light" in scene.get("coherence", {}).get("fixed", {}):
        raise ContactSheetError("LIGHT_STUDY_LOCKED_LIGHT", "底稿已固定布光；请另做可变布光底稿。", "fields.light")

    for index, ref in enumerate(scene.get("refs", [])):
        if ref["role"] == "light":
            raise ContactSheetError(
                "LIGHT_STUDY_LIGHT_REFERENCE", "底稿不能沿用固定光线参考；请保留人物和取景参考。",
                f"refs[{index}]",
            )
    production = scene.get("production", {})
    for index, binding in enumerate(production.get("reference_bindings", [])):
        if {"light", "lighting"}.intersection(binding["parts"]):
            raise ContactSheetError(
                "LIGHT_STUDY_LIGHT_REFERENCE", "底稿不能沿用含布光部位的绑定；请另做可变布光底稿。",
                f"production.reference_bindings[{index}].parts",
            )
    delivery = production.get("delivery", {"count": 1, "independent": True})
    if delivery["count"] != 1 or not delivery["independent"]:
        raise ContactSheetError(
            "LIGHT_STUDY_DELIVERY", "底稿可以不声明交付；声明时须为一张独立图。",
            "production.delivery",
        )
    return next(iter(subjects)), delivery


def build_light_study(scene: Any) -> dict[str, Any]:
    """Expand a one-subject portrait SceneSpec into six independent shot plans.

    Only the light field varies. Every other authored value, lock and
    reference binding is copied as-is; a single-frame contract is added
    only if missing. No image generator, file or reference is used.
    """
    subject_id, delivery = _check_study_scene(scene)
    width, height = _aspect(scene["fields"]["aspect_ratio"]["value"])
    base = deepcopy(scene)
    base.setdefault("production", {}).setdefault("delivery", delivery)
    shots = []
    for variant in _VARIANTS:
        shot = deepcopy(base)
        shot["fields"]["light"] = _light_field(subject_id, variant)
        result = compile_scene(shot, delivery=True)
        if not result["ok"]:
            raise ContactSheetError(
                "LIGHT_STUDY_SCENE", "布光变体与底稿规格冲突。", f"shots.{variant.shot_id}",
                details={"issues": result["issues"]},
            )
        shots.append({
            "shot_id": variant.shot_id, "label": variant.label, "scene": shot,
            "prompt": result["prompt"], "manifest": expected_manifest(shot), "issues": result["issues"],
        })
    return {
        "schema_version": 1, "kind": "ds-portrait-light-study", "recipe": _RECIPE,
        "subject_id": subject_id, "source_aspect_ratio": f"{width}:{height}",
        "variation_field": "fields.light", "shots": shots,
        "budget": {
            "planned_images": len(shots), "actual_generated_images": 0, "actual_model_calls": 0,
            "actual_cost": None,
        },
        "assessment": {
            "specification": "passed", "generator_compliance": "not_tested",
            "actual_image_quality": "not_inspected",
        },
    }


def _image_id(value: Any) -> bool:
    return type(value) is str and 1 <= len(value) <= 160 and value.strip() == value and value.isprintable()


def _shot_ids(shot_order: Any) -> tuple[str, ...]:
    if shot_order is None:
        return tuple(variant.shot_id for variant in _VARIANTS)
    if (type(shot_order) not in (list, tuple) or len(shot_order) != _FRAME_COUNT
            or any(type(key) is not str or not _SHOT_ID.fullmatch(key) for key in shot_order)
            or len(set(shot_order)) != len(shot_order)):
        raise ContactSheetError(
            "CONTACT_SHEET_ORDER", "自定顺序须依次列出六个不同的有效 shot_id。", "shot_order",
        )
    return tuple(shot_order)


def _check_sources(images: Any, ratio: tuple[int, int], order: tuple[str, ...]) -> list[dict]:
    if type(images) is not dict:
        raise ContactSheetError("CONTACT_SHEET_IMAGES", "图片记录须按 shot_id 提供。", "images")

    if any(not _image_id(key) for key in images):
        raise ContactSheetError("CONTACT_SHEET_SHOT_IDS", "shot_id 必须使用有效的非空字符串。", "images")
    expected = set(order)
    if expected != images.keys():
        raise ContactSheetError(
            "CONTACT_SHEET_SHOT_IDS", "请按指定镜头提供六张图片的元数据。", "images",
            details={"missing": sorted(expected - images.keys()), "unknown": sorted(images.keys() - expected)},
        )

    seen: set[str] = set()
    ordered = []
    for shot_id in order:
        path = f"images.{shot_id}"
        item = images[shot_id]
        if type(item) is not dict or item.keys() != _IMAGE_KEYS:
            raise ContactSheetError(
                "CONTACT_SHEET_IMAGE_METADATA",
                "请填写 id、width_px、height_px、independent、frame_count；不需要文件路径。", path,
            )

        source_id = item["id"]
        if not _image_id(source_id):
            raise ContactSheetError("CONTACT_SHEET_IMAGE_METADATA", "图片 ID 须为非空可打印文本。", f"{path}.id")
        if source_id in seen:
            raise ContactSheetError("CONTACT_SHEET_DUPLICATE_IMAGE", "每个镜头须使用不同图片 ID。", f"{path}.id")
        seen.add(source_id)
        width, height = item["width_px"], item["height_px"]
        if not all(type(edge) is int and 1 <= edge <= _MAX_SOURCE_EDGE_PX for edge in (width, height)):
            raise ContactSheetError(
                "CONTACT_SHEET_IMAGE_METADATA", f"图片宽、高须为 1 至 {_MAX_SOURCE_EDGE_PX} 的整数。", path,
            )

        count, independent = item["frame_count"], item["independent"]
        if type(count) is not int or count <= 0 or type(independent) is not bool:
            raise ContactSheetError("CONTACT_SHEET_IMAGE_METADATA", "帧数须为正整数，是否独立须为布尔值。", path)
        if count != 1 or not independent:
            raise ContactSheetError("CONTACT_SHEET_NOT_INDEPENDENT", "每个镜头需要一张独立单帧图。", path)
        if width * ratio[1] != height * ratio[0]:
            raise ContactSheetError(
                "CONTACT_SHEET_IMAGE_ASPECT", "图片画幅与已声明的取景画幅不同；此排版不会裁切或拉伸。", path,
            )

        ordered.append({
            "id": source_id, "width_px": width, "height_px": height, "independent": True, "frame_count": 1,
        })
    return ordered


def plan_contact_sheet(
    images: Any, *, aspect_ratio: str, shot_order: list[str] | tuple[str, ...] | None = None,
    margin_px: int = _MARGIN_PX, gap_px: int = _GAP_PX, layout: str = "2x3",
) -> dict[str, Any]:
    """Return six placements in an explicit columns-by-rows layout.

    Layout defaults to 2x3; 3x2 makes a wider sheet without changing any tile.
    The default order is the classic lighting recipe. Supply six distinct
    shot IDs explicitly for another authored row-major sequence. Dimensional agreement
    is checked using caller-supplied metadata. Tiles inherit the smallest
    source's size and preserve the whole framing. Set margin and gap to
    zero for edge-to-edge tiles.
    The return value is layout data, not an image or a generation prompt.
    """
    if type(layout) is not str or layout not in _LAYOUTS:
        raise ContactSheetError(
            "CONTACT_SHEET_LAYOUT", "排版请用 2x3（两列三行）或 3x2（三列两行）。", "layout",
        )
    columns, rows = _LAYOUTS[layout]
    for key, value in (("margin_px", margin_px), ("gap_px", gap_px)):
        if type(value) is not int or not 0 <= value <= _MAX_SPACING_PX:
            raise ContactSheetError(
                "CONTACT_SHEET_SPACING", f"间距须为 0 至 {_MAX_SPACING_PX} 的整数像素。", key,
            )
    ratio = _aspect(aspect_ratio)
    order = _shot_ids(shot_order)
    ordered = _check_sources(images, ratio, order)
    smallest = min(ordered, key=lambda source: source["width_px"])
    width, height = smallest["width_px"], smallest["height_px"]
    labels = {variant.shot_id: variant.label for variant in _VARIANTS} if shot_order is None else {}
    slots = []
    for index, (shot_id, asset) in enumerate(zip(order, ordered, strict=True)):
        row, column = divmod(index, columns)
        slots.append({
            "shot_id": shot_id, "label": labels.get(shot_id, shot_id),
            "row": row + 1, "column": column + 1, "source": asset,
            "box_px": [margin_px + column * (width + gap_px),
                       margin_px + row * (height + gap_px), width, height],
        })
    return {
        "schema_version": 1, "kind": "ds-contact-sheet-plan",
        "recipe": _RECIPE if shot_order is None else None,
        "status": "planned", "scope": "provided_metadata_only",
        "source_kind": "independent_images", "source_aspect_ratio": f"{ratio[0]}:{ratio[1]}",
        "layout": {
            "columns": columns, "rows": rows, "order": "row-major",
            "margin_px": margin_px, "gap_px": gap_px,
            "width_px": columns * width + (columns - 1) * gap_px + 2 * margin_px,
            "height_px": rows * height + (rows - 1) * gap_px + 2 * margin_px,
            "fit": "whole_image_no_crop_or_upscale",
        },
        "slots": slots,
        "unverified": ["file_existence", "image_pixels", "pixel_independence", "pixel_uniqueness",
                       "visual_identity_and_crop", "lighting_effect"],
    }


def _image_path(value: Any, path: str) -> Path:
    try:
        raw = os.fspath(value)
        if type(raw) is str and raw and "\x00" not in raw:
            os.fsencode(raw)
            return Path(raw)
    except (TypeError, ValueError):
        pass
    raise ContactSheetError("CONTACT_SHEET_PATH", "请提供明确的本地文件路径。", path)


def _open_source(path: Path, seen: set[tuple], loc: str):
    # O_NONBLOCK prevents a supplied pipe from blocking before the file-type check.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    try:
        info = os.fstat(descriptor)
        if not S_ISREG(info.st_mode):
            raise ContactSheetError("CONTACT_SHEET_SOURCE_FILE", "来源必须是普通图片文件。", loc)
        identity = ((info.st_dev, info.st_ino) if info.st_ino else (path.resolve(),))
        if identity in seen:
            raise ContactSheetError("CONTACT_SHEET_REUSED_FILE", "不同镜头不能指向同一个文件。", loc)
        seen.add(identity)
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def _shared_color(pic: Any, loc: str) -> tuple:
    # RGB transparent-color keys and palette modes need conversion, which
    # this first slice deliberately does not perform.
    if pic.mode not in ("RGB", "RGBA") or "transparency" in pic.info:
        raise ContactSheetError(
            "CONTACT_SHEET_COLOR_MODE", "只接收无需转换的 RGB 或 RGBA 原图。", loc,
        )
    return (pic.mode, *(pic.info.get(key) for key in ("icc_profile", "srgb", "gamma", "chromaticity")))


def _write_sheet(canvas: Any, destination: Path, color: tuple, png_info_type: Any) -> None:
    _, icc, srgb, gamma, chromaticity = color
    chunks = png_info_type()
    try:
        if srgb is not None and not icc:
            chunks.add(b"sRGB", pack(">B", srgb))
        if gamma is not None:
            chunks.add(b"gAMA", pack(">I", round(gamma * 100000)))
        if chromaticity is not None:
            chunks.add(b"cHRM", pack(">8I", *(round(item * 100000) for item in chromaticity)))

        # An incomplete write remains in the temporary directory. The final
        # link publishes the complete PNG atomically and cannot overwrite.
        with TemporaryDirectory(prefix=".ds-sheet-", dir=destination.parent) as directory:
            temporary = Path(directory) / "sheet.png"
            canvas.save(temporary, format="PNG", compress_level=6, pnginfo=chunks, icc_profile=icc)
            os.link(temporary, destination)
    except FileExistsError as exc:
        raise ContactSheetError("CONTACT_SHEET_OUTPUT_EXISTS", "目标文件已存在，请使用新路径。", "output") from exc
    except (OSError, TypeError, ValueError, OverflowError, StructError) as exc:
        raise ContactSheetError("CONTACT_SHEET_OUTPUT", "无法写入指定的 PNG。请检查目录或图片的色彩元数据。",
                                "output") from exc


def assemble_contact_sheet(
    images: Any, image_paths: Any, output: str | os.PathLike[str], *,
    aspect_ratio: str, shot_order: list[str] | tuple[str, ...] | None = None,
    margin_px: int = _MARGIN_PX, gap_px: int = _GAP_PX, layout: str = "2x3",
) -> dict[str, Any]:
    """Decode six explicit files and write a new PNG; requires optional Pillow.

    Sources are not changed. Whole tiles can only shrink, using nearest
    sampling so no source sample is recolored. No crop, rotation, grading,
    alpha conversion or caption drawing is performed.
    """
    plan = plan_contact_sheet(
        images, aspect_ratio=aspect_ratio, shot_order=shot_order,
        margin_px=margin_px, gap_px=gap_px, layout=layout,
    )
    slots = plan["slots"]
    if type(image_paths) is not dict or image_paths.keys() != {slot["shot_id"] for slot in slots}:
        raise ContactSheetError("CONTACT_SHEET_PATHS", "请按同一批六个 shot_id 指定本地图片路径。", "image_paths")
    paths = {name: _image_path(value, f"image_paths.{name}") for name, value in image_paths.items()}
    destination = _image_path(output, "output")
    if destination.suffix.lower() != ".png":
        raise ContactSheetError("CONTACT_SHEET_OUTPUT", "输出路径须为 .png 文件。", "output")
    if os.path.lexists(destination):
        raise ContactSheetError("CONTACT_SHEET_OUTPUT_EXISTS", "目标文件已存在，请使用新路径。", "output")
    width, height = plan["layout"]["width_px"], plan["layout"]["height_px"]
    if width * height > _MAX_PNG_PIXELS or any(
        slot["source"]["width_px"] * slot["source"]["height_px"] > _MAX_PNG_PIXELS for slot in slots
    ):
        raise ContactSheetError(
            "CONTACT_SHEET_PNG_LIMIT", "来源或对照页超过可组装的像素上限；仍可以仅规划坐标。", "images",
        )
    try:
        from PIL import Image, PngImagePlugin
    except ImportError as exc:
        raise ContactSheetError(
            "CONTACT_SHEET_PILLOW_REQUIRED", "组装 PNG 需要 Pillow；仅规划坐标不需要。", "output",
        ) from exc

    seen: set[tuple] = set()
    shared_color = canvas = None
    with ExitStack() as session:
        for slot in slots:
            name, source = slot["shot_id"], slot["source"]
            loc = f"image_paths.{name}"
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with _open_source(paths[name], seen, loc) as handle, Image.open(handle, formats=_INPUT_FORMATS) as pic:
                        if pic.size != (source["width_px"], source["height_px"]):
                            raise ContactSheetError(
                                "CONTACT_SHEET_DECODED_SIZE", "文件的实际像素宽高与镜头元数据不同。", loc,
                            )
                        if getattr(pic, "n_frames", 1) != 1:
                            raise ContactSheetError("CONTACT_SHEET_DECODED_FRAMES", "文件须只包含一帧。", loc)
                        if pic.getexif().get(274, 1) != 1:
                            raise ContactSheetError(
                                "CONTACT_SHEET_ORIENTATION", "来源图含待应用的方向标记；本工具不自动旋转。", loc,
                            )
                        color = _shared_color(pic, loc)
                        if canvas is None:
                            shared_color = color
                            background = (24, 24, 24) if pic.mode == "RGB" else (24, 24, 24, 255)
                            canvas = session.enter_context(Image.new(pic.mode, (width, height), background))
                        elif color != shared_color:
                            raise ContactSheetError(
                                "CONTACT_SHEET_COLOR_MISMATCH", "六张图须使用相同的颜色模式与色彩标记。", loc,
                            )
                        x, y, tile_w, tile_h = slot["box_px"]
                        pic.load()
                        if pic.size == (tile_w, tile_h):
                            canvas.paste(pic, (x, y))
                        else:
                            with pic.resize((tile_w, tile_h), resample=Image.Resampling.NEAREST) as tile:
                                canvas.paste(tile, (x, y))
            except ContactSheetError:
                raise
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError,
                    Image.DecompressionBombWarning) as exc:
                raise ContactSheetError(
                    "CONTACT_SHEET_SOURCE_FILE", "无法读取来源图片；请检查文件、图片格式及像素上限。", loc,
                ) from exc
        _write_sheet(canvas, destination, shared_color, PngImagePlugin.PngInfo)
    return {
        "schema_version": 1, "kind": "ds-contact-sheet-assembly", "status": "written",
        "scope": "local_image_geometry", "plan": plan,
        "output": {"path": str(destination), "format": "png", "width_px": width, "height_px": height},
        "verified": ["decoded_dimensions", "single_frame_files", "distinct_source_files", "shared_color_encoding"],
        "unverified": ["pixel_independence", "pixel_uniqueness", "visual_identity_and_crop", "lighting_effect"],
    }
