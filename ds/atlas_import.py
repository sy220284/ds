"""Import local, headerless atlas TSV text into a standalone asset catalog.

This module performs no file, network, template, or code execution. The caller
reads UTF-8 files. Source references stay in catalog metadata; only the selected
visual value is applied to a SceneSpec. Private atlases are not bundled here.

Schemas (tab-separated, a blank last column still needs its tab):
* Cnnn: id, name, note, space-separated #RRGGBB values, optional color names
* Pnn-nn/Tnn-nn: id, category, name, note, HEX values, optional color names
* Mnn: id, category, space-separated primary samples, comparison, supplement
* Bnn: id, title + whitespace + components separated by ／ (or /)

Source P09/P10 are independent material/ambient color references. Source
material families 26–27 are finishes, 28–29 ornaments, and 30 structure.
Names in supplementary prose are retained as searchable context, never
presented as additional pictured samples or assigned guessed properties.
"""
from __future__ import annotations

import re
from typing import Any

from .assets import normalize_asset_catalog

__all__ = ["AtlasImportError", "import_atlas"]

_IDS = {
    "colors": re.compile(r"(?:C[0-9]{3}|[PT][0-9]{2}-[0-9]{2})\Z"),
    "materials": re.compile(r"M[0-9]{2}\Z"),
    "pairs": re.compile(r"B[0-9]{2}\Z"),
}
_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|\r")
_MAX_TEXT = 2_000_000
_MAX_LINE = 32_768
_MAX_LIST = 64
_MAX_ASSETS = 2048


class AtlasImportError(ValueError):
    """A source-local diagnostic; line numbers refer to physical TSV lines."""

    def __init__(self, code: str, message: str, source: str = "input", line: int = 1, **details: Any):
        self.code = code
        self.line = line
        self.path = f"{source}:{line}"
        self.details = details
        super().__init__(f"{self.path}：{message}")


def _error(source: str, line: int, message: str, code: str = "atlas_invalid_tsv", **details: Any):
    return AtlasImportError(code, message, source, line, **details)


def _literal(value: Any) -> Any:
    """Escape only model values for the asset engine's literal format pass."""
    if isinstance(value, str):
        return value.replace("{", "{{").replace("}", "}}")
    if isinstance(value, list):
        return [_literal(item) for item in value]
    if isinstance(value, dict):
        return {_literal(key): _literal(item) for key, item in value.items()}
    return value


def _rows(source: str, text: str):
    if type(text) is not str:
        raise _error(source, 1, "须提供已读取的 UTF-8 文本。", "atlas_invalid_input")
    if len(text) > _MAX_TEXT:
        raise _error(source, 1, f"文本超过 {_MAX_TEXT} 字符限制。", "atlas_invalid_input")
    seen: dict[str, int] = {}
    found = False
    for line, raw in enumerate(text.removeprefix("\ufeff").split("\n"), 1):
        raw = raw.removesuffix("\r")
        try:
            raw.encode("utf-8")
        except UnicodeError as exc:
            raise _error(source, line, "含无效 Unicode 字符，须使用 UTF-8 文本。") from exc
        if _CONTROL.search(raw):
            raise _error(source, line, "含不支持的控制字符；每条记录只占一行。")
        if len(raw) > _MAX_LINE:
            raise _error(source, line, f"单行超过 {_MAX_LINE} 字符限制。")
        if not raw.strip():
            continue
        parts = [item.strip() for item in raw.split("\t")]
        identifier = parts[0]
        if not _IDS[source].fullmatch(identifier):
            raise _error(source, line, "源编号格式错误，须使用对应的 C/P/T、M 或 B 编号。")
        expected = 5 if source == "materials" or source == "colors" and identifier.startswith("C") else (
            6 if source == "colors" else 2)
        if len(parts) != expected:
            raise _error(source, line, f"应有 {expected} 个制表符分隔字段，实际 {len(parts)} 个；保留空的末列。",
                         expected_columns=expected, actual_columns=len(parts))
        if identifier in seen:
            raise _error(source, line, "源编号重复。", "atlas_duplicate_id", source_id=identifier,
                         first_line=seen[identifier])
        seen[identifier] = line
        found = True
        yield line, parts
    if not found:
        raise _error(source, 1, "输入未包含有效记录。", "atlas_empty_input")


def _required(source: str, line: int, value: str, label: str) -> str:
    if not value:
        raise _error(source, line, f"{label}不能为空。")
    return value


def _words(source: str, line: int, text: str, label: str, *, optional: bool = False) -> list[str]:
    parts = text.split()
    if (not parts and not optional) or len(parts) > _MAX_LIST:
        raise _error(source, line, f"{label}须包含 {'0' if optional else '1'}–{_MAX_LIST} 个空格分隔项。")
    return parts


def _asset(identifier: str, name: str, target: str, value: Any, *, source_id: str,
           description: str, kind: str, extra_tags: tuple[str, ...] = ()) -> dict:
    result = {
        "id": identifier, "name": name, "target": target, "value": _literal(value),
        "description": description,
        "tags": list(dict.fromkeys(["本地图集", f"kind:{kind}", *extra_tags])),
        "provenance": {"kind": "local", "source_id": source_id},
    }
    if target.startswith("subjects."):
        result["bindings"] = {"subject": "subject"}
        result["requirements"] = {"min_actors": 1}
    return result


def _colors(line: int, parts: list[str]) -> list[dict]:
    identifier = parts[0]
    if identifier.startswith("C"):
        _, name, note, hex_text, name_text = parts
        category = "配色色阶"
    else:
        _, category, name, note, hex_text, name_text = parts
    _required("colors", line, category, "类别")
    _required("colors", line, name, "名称")
    colors = _words("colors", line, hex_text, "HEX 色值")
    names = _words("colors", line, name_text, "色名", optional=True)
    if any(not _HEX.fullmatch(color) for color in colors):
        raise _error("colors", line, "色值须为 #RRGGBB；不接受缩写、比重或颜色表达式。")
    target, scope = "palette", "场景配色创作参考"
    usage = "保留色卡组合；具体物体归属与面积由当前画面明确选择。"
    if identifier.startswith("P08-"):
        scope = "人物与服装配色参考"
        usage = "仅参考物色搭配；人物肤色与服装部位颜色分别沿用当前明确设定。"
    elif identifier.startswith("P09-"):
        target, scope = "material_tone_reference", "同素材的材质明暗参考"
        usage = "仅用于比较同类素材的明暗色阶；实际材质、物体固有色和照明分别设定。"
    elif identifier.startswith("P10-"):
        target, scope = "ambient_color_reference", "环境光色参考"
        usage = "仅参考环境中亮部与暗部的色彩关系；实际光源颜色、数量与方向分别设定。"
    description = f"{category}｜{name}。原说明：{note or '无'}。色名：{name_text or '未提供'}。" + usage
    description += "原命名作为创作参考保留，不自动推定情绪、标准色相关系或材质功能。"
    if names and len(names) != len(colors):
        description += f"原色值 {len(colors)} 个、色名 {len(names)} 个，数量不同，未配对。"
    return [_asset(
        f"atlas-{identifier.lower()}", f"{category}·{name}", target,
        {"参考范围": scope, "色值": colors, **({"色名": names} if names else {}), "使用说明": usage},
        source_id=identifier, description=description, kind="palette",
        extra_tags=(f"family:{identifier[0]}", f"palette-scope:{target}", category),
    )]


def _materials(line: int, parts: list[str]) -> list[dict]:
    identifier, category, sample_text, comparison, supplement = parts
    _required("materials", line, category, "材料分类")
    samples = _words("materials", line, sample_text, "主样本选项")
    dimension = {"M26": "garment_finish", "M27": "garment_finish", "M28": "ornament",
                 "M29": "ornament", "M30": "clothing_detail"}.get(identifier, "garment_material")
    target = "subjects.{subject}." + dimension
    description = (f"分类：{category}。主样本候选：{'、'.join(samples)}。"
                   f"分类比较说明：{comparison or '未提供'}。补充资料：{supplement or '未提供'}。"
                   "分类条目只确定方向，各样本可单独选择；补充资料不自动转为带样图的候选。")
    generic_usage = "仅作为造型的材料或工艺选择；具体织法、厚度、反光与实物功能按当前资料分别确定。"
    assets = [_asset(
        f"atlas-{identifier.lower()}-category", f"{category}·分类参考", target,
        {"分类": category, "使用说明": "先确定材料或工艺类别，再从该类独立候选中选用具体项目。"},
        source_id=identifier, description=description, kind="material_category",
        extra_tags=(f"material-family:{identifier}", category),
    )]
    for index, sample in enumerate(samples, 1):
        assets.append(_asset(
            f"atlas-{identifier.lower()}-sample-{index:02}", f"{category}·{sample}", target,
            {"分类": category, "选项": sample, "使用说明": generic_usage},
            source_id=identifier, description=f"{category}的主样本候选：{sample}。" + generic_usage,
            kind="material_sample", extra_tags=(f"material-family:{identifier}", category),
        ))
    return assets


def _pairs(line: int, parts: list[str]) -> list[dict]:
    identifier, text = parts
    heading = text.split(maxsplit=1)
    if len(heading) != 2:
        raise _error("pairs", line, "搭配内容须为名称、空格和以 ／ 分隔的多个材料项。")
    name, components_text = heading
    components = [item.strip() for item in re.split(r"[／/]", components_text)]
    if not 2 <= len(components) <= _MAX_LIST or any(not item for item in components):
        raise _error("pairs", line, f"搭配须有 2–{_MAX_LIST} 个非空材料项，以 ／ 分隔。")
    usage = "具体服装部位、面积与层叠关系按当前造型选择；搭配名称不改变人物性别、年龄或神态。"
    return [_asset(
        f"atlas-{identifier.lower()}", name, "subjects.{subject}.garment_pairing",
        {"搭配项": components, "使用说明": usage}, source_id=identifier,
        description=f"搭配参考：{name}。材料项：{'、'.join(components)}。" + usage,
        kind="garment_pairing", extra_tags=("材质搭配",),
    )]


def import_atlas(*, colors: str | None = None, materials: str | None = None,
                 pairs: str | None = None) -> dict:
    """Return an atomic standalone catalog from one or more local TSV texts.

    Every supplied text must contain at least one valid row. Failures raise
    :class:`AtlasImportError` with ``code``, ``path``, ``line`` and ``details``.
    Only source row IDs determine palette/pair/category IDs; sample IDs also
    use their explicit within-row order. Identical swatches in separate source
    rows remain separate candidates. Supplementary prose remains metadata.
    """
    inputs = (("colors", colors, _colors), ("materials", materials, _materials), ("pairs", pairs, _pairs))
    if all(text is None for _, text, _ in inputs):
        raise AtlasImportError("atlas_missing_input", "至少提供 colors、materials 或 pairs 之一。")
    assets = []
    for source, text, parser in inputs:
        if text is None:
            continue
        for line, parts in _rows(source, text):
            assets.extend(parser(line, parts))
            if len(assets) > _MAX_ASSETS:
                raise _error(source, line, f"候选资产总数超过 {_MAX_ASSETS} 项。", "atlas_too_many_assets")
    return normalize_asset_catalog({"schema_version": 1, "assets": assets, "presets": []})
