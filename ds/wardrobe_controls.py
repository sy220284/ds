"""Actor-scoped wardrobe details, separate from personal identity and scene materials."""
WARDROBE_AXES = {
    "silhouette": "服装轮廓与衣长",
    "clothing_detail": "服装局部结构",
    "garment_material": "服装面料与物性",
    "garment_finish": "服装表面工艺",
    "garment_pairing": "不同材质的搭配",
    "garment_palette": "服装部位配色",
    "garment_pattern": "服装纹样与位置",
    "ornament": "人物配饰",
}
WARDROBE_ALIASES = {
    "silhouette": ("服装轮廓", "廓形", "衣长"),
    "clothing_detail": ("领肩袖", "服装结构", "款式细节"),
    "garment_material": ("服装材质", "面料", "布料", "织物"),
    "garment_finish": ("面料工艺", "后整理", "涂层"),
    "garment_pairing": ("材质搭配", "面料组合", "材质组合"),
    "garment_palette": ("服装配色", "衣服配色", "穿搭配色"),
    "garment_pattern": ("纹样", "服装图案", "花纹"),
    "ornament": ("配饰", "饰品", "首饰"),
}

from math import fsum
import re

_COLOR_ROW_KEYS = {"color", "region", "percent", "hex", "role"}
_COLOR_ROLES = {"dominant":"主色", "secondary":"辅色", "accent":"点色", "neutral":"中性色"}
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")


def _label(value):
    return isinstance(value, str) and 1 <= len(value.strip()) <= 120


def garment_palette_problem(value):
    """Validate explicit garment-only areas; do not assign roles, areas or swatches."""
    if isinstance(value, str):
        return None
    if not isinstance(value, dict) or set(value) - {"colors", "description"}:
        return "须为可见描述，或包含 colors 数组的服装配色对象。"
    if "description" in value and not _label(value["description"]):
        return "description 须为服装配色说明。"
    colors = value.get("colors")
    if not isinstance(colors, list) or not 1 <= len(colors) <= 12:
        return "colors 需要 1–12 个标明部位的色值。"
    seen = set()
    for row in colors:
        if not isinstance(row, dict) or set(row) - _COLOR_ROW_KEYS or any(
            not _label(row.get(key)) for key in ("color", "region")
        ):
            return "每色只允许 color、region、percent、hex、role；色名和服装部位必填。"
        region = row["region"].strip()
        if region in seen:
            return "同一部位须拆分为不同的色块或只声明一个颜色。"
        seen.add(region)
        if "hex" in row and (not isinstance(row["hex"], str) or not _HEX.fullmatch(row["hex"])):
            return "色值须为 sRGB #RRGGBB。"
        if "role" in row and (not isinstance(row["role"], str) or row["role"] not in _COLOR_ROLES):
            return "role 须为 dominant、secondary、accent 或 neutral。"
        if "percent" in row and (type(row["percent"]) not in (int, float) or not 0 < row["percent"] <= 100):
            return "服装可见面积须为 0–100 之间的正百分点。"
    shares = [row["percent"] for row in colors if "percent" in row]
    if shares and (len(shares) != len(colors) or abs(fsum(shares) - 100) > 1e-6):
        return "一旦声明面积，须给齐所有服装色块，合计 100%；不计背景或光色。"
    return None


def format_garment_palette(value, fields):
    if isinstance(value, str):
        return value
    clauses = []
    if value.get("description"):
        clauses.append(value["description"])
    for row in value["colors"]:
        role = _COLOR_ROLES[row["role"]] if "role" in row else ""
        area = f"（服装可见面积约 {row['percent']:g}%）" if "percent" in row else ""
        hex_label = f" {row['hex'].upper()}" if "hex" in row else ""
        clauses.append(f"{row['region']}：{role}{row['color']}{hex_label}{area}")
    for path in ("style", "palette"):
        entry = fields.get(path, {})
        frame = entry.get("value")
        if entry.get("status") in ("specified","inherited","variable") and isinstance(frame, dict) and (
            frame.get("scope") == "whole_frame" and frame.get("color_mode") in ("black_and_white","grayscale")
        ):
            clauses.append("以上是服装固有色，仅供明度关系参考；成片保持整幅灰阶")
            break
    return "；".join(clauses)
