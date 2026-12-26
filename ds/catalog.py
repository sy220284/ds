"""Lossless, offline atlas catalog import and lookup.

Import accepts a Markdown atlas ZIP and optional source PDFs. Poppler is needed
only to index PDF inputs; a built pack is searchable using Python's stdlib.
No source files, asset locations, or source identifiers are built in.
"""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


class CatalogError(ValueError):
    """Invalid or inconsistent catalog structure or input content."""


SCHEMA_VERSION = 1
_ARCHIVE_LIMIT = 128 * 1024 * 1024
_MEMBER_LIMIT = 32 * 1024 * 1024
_PDF_LIMIT = 256 * 1024 * 1024
_CHAPTER = re.compile(r"references/([0-9]{2})\.md\Z")
_HEADING = re.compile(r"^#{2,6}\s+([0-9]{2})\s+(.+)$", re.M)
_LINK = re.compile(r"(?<!\\)!?\[([^\[\]\n]+)\]\(([^()\n]+)\)")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_IMAGE = {".jpg", ".jpeg", ".png", ".webp"}
_DIMENSION_TAGS = (
    (("lens",), ("镜头", "焦距", "透视")),
    (("framing",), ("景别", "裁切")),
    (("angle", "camera"), ("机位", "角度")),
    (("composition",), ("构图", "动线")),
    (("lighting",), ("光向", "明暗")),
    (("color",), ("色彩", "配色")),
    (("material", "texture"), ("材质", "表面质感")),
    (("space",), ("层次", "纵深")),
    (("focus", "lens"), ("对焦", "景深", "光学")),
    (("shutter", "motion"), ("快门", "动感")),
    (("narrative", "interaction"), ("叙事", "调度")),
    (("style",), ("媒介", "表现风格")),
    (("motion", "camera"), ("运镜", "取景变化")),
    (("aspect", "framing"), ("画幅", "边界")),
    (("pose",), ("姿态", "重心")),
    (("interaction", "pose"), ("接触", "受力")),
    (("expression", "gaze"), ("眼神", "表情")),
    (("clothing", "texture"), ("服装", "衣纹")),
    (("continuity",), ("连续性",)),
    (("postprocessing",), ("合成", "后期")),
)
_PARAM_HINT = re.compile(
    r"(?<![\w.])(?P<first>[0-9]+(?:\.[0-9]+)?)"
    r"(?:[ ]*[–—~～−-][ ]*(?P<last>[0-9]+(?:\.[0-9]+)?))?\s*"
    r"(?P<unit>mm|cm|°|EV|K)(?![A-Za-z])", re.I
)
_CATEGORY = re.compile(r"^([0-9]{2})\s+(.+?)\s+([0-9]{2})\s*/\s*([0-9]{2})$")


def _key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold()
                   if c.isalnum())


def _identity(kind: str, namespace: str, name: str) -> str:
    title_key = hashlib.sha256(_key(name).encode("utf-8")).hexdigest()[:12]
    return f"{kind}-{namespace}-{title_key}"


def _dimensions(name: str) -> tuple[list[str], list[str]]:
    dimensions = []
    aliases = []
    for tags, terms in _DIMENSION_TAGS:
        if any(term in name for term in terms):
            dimensions.extend(tags)
            aliases.extend(terms)
    return list(dict.fromkeys(dimensions)) or ["other"], list(dict.fromkeys(aliases))


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _file_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _dump(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2,
                               sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"),
                          object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"无效目录 JSON：{path.name}") from exc


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogError(f"JSON 属性不唯一：{key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise CatalogError(f"目录不接受非有限数值：{value}")


def _relative(name: str) -> str:
    if (not isinstance(name, str) or not name or "\\" in name or ":" in name
            or any(ord(c) < 32 for c in name)
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise CatalogError(f"不是干净的包内相对路径：{name!r}")
    return name


def _pack_path(root: Path, name: str) -> Path:
    path = root
    for component in _relative(name).split("/"):
        path /= component
        if path.is_symlink():
            raise CatalogError(f"目录文件不可为符号链接：{name}")
    if not path.is_file():
        raise CatalogError(f"目录文件不存在：{name}")
    return path


def _archive(zip_path: Path) -> tuple[dict[str, bytes], str]:
    if zip_path.stat().st_size > _ARCHIVE_LIMIT:
        raise CatalogError("源 ZIP 大小超限")
    out = {}
    seen = set()
    try:
        with zip_path.open("rb") as handle:
            zip_digest = hashlib.file_digest(handle, "sha256").hexdigest()
            handle.seek(0)
            with zipfile.ZipFile(handle) as archive:
                members = archive.infolist()
                if len(members) > 2_000 or sum(m.file_size for m in members) > _ARCHIVE_LIMIT:
                    raise CatalogError("源 ZIP 展开大小或文件数量超限")
                for member in members:
                    name = _relative(member.orig_filename.removesuffix("/") if member.is_dir()
                                     else member.orig_filename)
                    mode = stat.S_IFMT(member.external_attr >> 16)
                    expected = stat.S_IFDIR if member.is_dir() else stat.S_IFREG
                    if mode not in (0, expected):
                        raise CatalogError(f"源 ZIP 仅接受普通文件和目录：{name}")
                    canonical = unicodedata.normalize("NFC", name).casefold()
                    if canonical in seen:
                        raise CatalogError(f"源 ZIP 的文件名重复：{name}")
                    seen.add(canonical)
                    if member.is_dir():
                        continue
                    if member.file_size > _MEMBER_LIMIT or member.flag_bits & 1:
                        raise CatalogError(f"源 ZIP 文件超限或已加密：{name}")
                    with archive.open(member) as stream:
                        data = stream.read(_MEMBER_LIMIT + 1)
                    if len(data) != member.file_size or len(data) > _MEMBER_LIMIT:
                        raise CatalogError(f"源 ZIP 文件大小不符：{name}")
                    out[name] = data
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as exc:
        raise CatalogError("源 ZIP 读取失败") from exc
    if "SKILL.md" in out:
        root = ""
    else:
        anchors = [n for n in out if n.count("/") == 1 and n.endswith("/SKILL.md")]
        if len(anchors) != 1:
            raise CatalogError("源 ZIP 必须有唯一的 SKILL.md 根目录")
        root = anchors[0].rsplit("/", 1)[0] + "/"
        if not all(n.startswith(root) for n in out):
            raise CatalogError("源 ZIP 包含技能根目录以外的文件")
        out = {n[len(root):]: data for n, data in out.items()}
    return out, zip_digest


def _local_link(files: dict, owner: str, target: str) -> str:
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or parts.query:
        raise CatalogError(f"不支持外部技能引用：{owner}")
    local = unquote(parts.path)
    if not local:
        return owner
    if local.startswith("/") or "\\" in local:
        raise CatalogError(f"无效的技能引用：{owner}")
    key = _relative(posixpath.normpath(posixpath.join(posixpath.dirname(owner), local)))
    if key not in files:
        raise CatalogError(f"无法定位技能引用：{owner} -> {target}")
    return key


def _links(files: dict) -> tuple[dict[str, str], int]:
    markdown = {}
    count = 0
    for path in sorted(files):
        if path.lower().endswith(".md"):
            try:
                body = files[path].decode("utf-8")
            except UnicodeError as exc:
                raise CatalogError(f"Markdown 不是 UTF-8：{path}") from exc
            markdown[path] = body
            for _, target in _LINK.findall(body):
                _local_link(files, path, target)
                count += 1
    return markdown, count


def _hints(source: str) -> dict:
    hints = []
    for match in _PARAM_HINT.finditer(source):
        first, last, unit = match.group("first", "last", "unit")
        hints.append({"text": match[0], "unit": unit, "first": float(first),
                      "last": float(last) if last else None})
    return {"status": "source_hints" if hints else "unstructured",
            "hints": hints, "validated_ranges": False}


def _parse_atlas(files: dict, md: dict) -> tuple[list, list, list, list]:
    categories = []
    entries = []
    examples = []
    assets = {}
    for path, body in sorted(md.items()):
        chapter = _CHAPTER.fullmatch(path)
        if not chapter:
            continue
        cid = chapter[1]
        title = _HEADING.search(body)
        if not title or title[1] != cid:
            raise CatalogError(f"找不到章标题：{path}")
        name = title[2].strip()
        tags, cat_aliases = _dimensions(name)
        cat = {"id": cid, "name": name, "aliases": cat_aliases, "dimensions": tags,
               "entry_ids": [], "source": {"id": "skill-zip", "path": f"source/skill/{path}"}}
        in_table = False
        seen_names = set()
        for line_no, line in enumerate(body.splitlines(), 1):
            if not line.lstrip().startswith("|"):
                continue
            stripped = line.strip()
            if not stripped.endswith("|"):
                raise CatalogError(f"手法表缺少末尾分隔符：{path}:{line_no}")
            parts = [s.strip() for s in re.split(r"(?<!\\)\|", stripped[1:-1])]
            if len(parts) != 4 or not all(parts):
                raise CatalogError(f"手法行不是四列：{path}:{line_no}")
            if parts[0] == "手法":
                in_table = True
                continue
            if all(re.fullmatch(r":?-{3,}:?", part) for part in parts):
                continue
            if not in_table:
                raise CatalogError(f"手法表缺少表头：{path}:{line_no}")
            title_cell, applies_to, method, checks = parts
            method_name = _LINK.sub("", title_cell).strip()
            identity = _identity("atl", cid, method_name)
            if not _key(method_name) or identity in seen_names:
                raise CatalogError(f"手法名不唯一或为空：{path}:{line_no}")
            seen_names.add(identity)
            asset_paths = []
            for _, target in _LINK.findall(title_cell):
                key = _local_link(files, path, target)
                if PurePosixPath(key).suffix.lower() not in _IMAGE:
                    continue
                pack_path = f"source/skill/{key}"
                asset_paths.append(pack_path)
                asset = assets.setdefault(pack_path, {"path": pack_path, "kind": "sample",
                    "source_id": "skill-zip", "source_path": key, "bytes": len(files[key]),
                    "sha256": _digest(files[key]), "entry_ids": []})
                asset["entry_ids"].append(identity)
            cat["entry_ids"].append(identity)
            entries.append({
                "id": identity, "name": method_name, "aliases": [],
                "category_id": cid, "category_name": name, "dimensions": tags,
                "applies_to": applies_to, "method": method, "checks": checks,
                "parameters": _hints(method), "asset_paths": asset_paths,
                "references": [], "source_row": line,
                "source": {"id": "skill-zip", "path": f"source/skill/{path}",
                           "line": line_no, "row": len(cat["entry_ids"]),
                           "row_sha256": _digest(line.encode("utf-8"))},
            })
        if not cat["entry_ids"]:
            raise CatalogError(f"章节没有手法：{path}")
        categories.append(cat)
    index = md.get("references/index.md", "")
    match = re.search(r"([0-9]+)\s*类\s*([0-9]+)\s*项", index)
    if not match or (len(categories), len(entries)) != tuple(map(int, match.groups())):
        raise CatalogError("速查目录声明的类别数或手法数与实际不符")
    inventory = {f"source/skill/{key}" for key in files
                 if key.startswith("assets/samples/") and PurePosixPath(key).suffix.lower() in _IMAGE}
    if inventory != set(assets):
        raise CatalogError("样图清单与手法引用不一致")
    example_file = "references/examples.md"
    example_doc = md.get(example_file, "")
    headings = list(re.finditer(r"^###\s+(.+)$", example_doc, re.M))
    for i, header in enumerate(headings):
        name = header[1].strip()
        examples.append({"id": _identity("example", "skill", name), "name": name,
            "body": example_doc[header.end():headings[i + 1].start()
                               if i + 1 < len(headings) else len(example_doc)].strip(),
            "references": [],
            "source": {"id": "skill-zip", "path": f"source/skill/{example_file}",
                       "line": example_doc.count("\n", 0, header.start()) + 1}})
    if not examples:
        raise CatalogError("找不到可索引的案例")
    return categories, entries, sorted(assets.values(), key=lambda a: a["path"]), examples


def _poppler(tool: str, args: list[str]) -> str:
    try:
        process = subprocess.run([tool, *args], check=True,
                                 capture_output=True, timeout=120, env={**os.environ, "LC_ALL": "C"})
    except FileNotFoundError as exc:
        raise CatalogError(f"索引 PDF 需安装 Poppler（缺少 {tool}）") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise CatalogError(f"PDF 无法用 {tool} 完整读取") from exc
    return process.stdout.decode("utf-8", errors="strict")


def _pdf(path: Path, kind: str, stage: Path, entries: list, examples: list) -> dict:
    if not path.is_file() or path.stat().st_size > _PDF_LIMIT:
        raise CatalogError(f"{kind} PDF 不存在或大小超限")
    with path.open("rb") as handle:
        if not handle.read(8).startswith(b"%PDF-"):
            raise CatalogError(f"{kind} 不是 PDF")
    pdf_rel = f"source/{kind}.pdf"
    txt_rel = f"source/{kind}.txt"
    local = stage / pdf_rel
    shutil.copyfile(path, local)
    header = _poppler("pdfinfo", [str(local)])
    count_text = re.search(r"^Pages:\s+([0-9]+)$", header, re.M)
    if not count_text:
        raise CatalogError(f"无法确定 {kind} PDF 页数")
    page_count = int(count_text[1])
    if not 1 <= page_count <= 500:
        raise CatalogError(f"{kind} PDF 页数超限")
    extracted = _poppler("pdftotext", ["-layout", "-enc", "UTF-8", str(local), "-"])
    if len(extracted) > _MEMBER_LIMIT:
        raise CatalogError(f"{kind} PDF 文本过大")
    (stage / txt_rel).write_text(extracted, encoding="utf-8")
    pages = extracted.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    if len(pages) != page_count or any(not page.strip() for page in pages):
        raise CatalogError(f"{kind} PDF 的可读页与声明不符")
    image_counts: dict[int, int] = {}
    for line in _poppler("pdfimages", ["-list", str(local)]).splitlines():
        if (found := re.match(r"^\s*([0-9]+)\s+[0-9]+\s+image\s", line)):
            page_no = int(found[1])
            image_counts[page_no] = image_counts.get(page_no, 0) + 1
    by_header = {(e["category_id"], _key(e["name"])): e for e in entries}
    selected = {e["id"]: e for e in entries if bool(e["asset_paths"]) == (kind == "supplement")}
    references, matched, linked_examples = [], set(), []
    supplement_serials: dict[int, str] = {}
    by_example = {_key(e["name"]): e for e in examples}
    for page_no, text in enumerate(pages, 1):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) < 2:
            raise CatalogError(f"{kind} 参考页无法读取：{page_no}")
        banner, title = lines[:2]
        item = {"page": page_no, "title": title, "images": image_counts.get(page_no, 0),
                "role": "reference"}
        norm = unicodedata.normalize("NFKC", banner)
        if (caption := _CATEGORY.fullmatch(norm)):
            cid, title_category, serial, _ = caption.groups()
            entry = by_header.get((cid, _key(title)))
            if (entry is None or entry["id"] not in selected or entry["id"] in matched
                    or _key(entry["category_name"]) != _key(title_category)):
                raise CatalogError(f"{kind} PDF 第 {page_no} 页手法与技能目录不符")
            if kind == "supplement":
                filenames = {PurePosixPath(asset).name for asset in entry["asset_paths"]}
                if (int(serial) + 3 != page_no or f"p-{page_no:02d}.jpg" not in filenames
                        or not item["images"]):
                    raise CatalogError(f"补充 PDF 第 {page_no} 页样图与手法不符")
                supplement_serials[int(serial)] = entry["name"]
            entry["references"].append({"source_id": kind, "path": pdf_rel, "page": page_no})
            matched.add(entry["id"])
            item.update({"role": "method", "entry_id": entry["id"]})
        elif "场景搭配" in norm and (case := by_example.get(_key(title))):
            case["references"].append({"source_id": kind, "path": pdf_rel, "page": page_no})
            item.update({"role": "example", "example_id": case["id"]})
            linked_examples.append(case["id"])
        elif "场景练习" in norm and kind == "supplement":
            # Case titles were edited in the skill; match the source's explicit
            # method list against each case rather than assuming positional parity.
            names = []
            for part in unicodedata.normalize("NFKC", lines[2]).split("×"):
                numbered = re.fullmatch(r"\s*([0-9]{2})\s+(.+?)\s*", part)
                if not numbered or _key(numbered[2]) != _key(supplement_serials.get(int(numbered[1]), "")):
                    raise CatalogError(f"补充场景练习的方法索引不符：第 {page_no} 页")
                names.append(_key(numbered[2]))
            candidates = [case for case in examples
                          if all(name in _key(case["body"]) for name in names)]
            if len(candidates) != 1 or len(names) < 2 or not item["images"]:
                raise CatalogError(f"补充场景练习无法唯一关联案例：第 {page_no} 页")
            case = candidates[0]
            case["references"].append({"source_id": kind, "path": pdf_rel, "page": page_no})
            item.update({"role": "example", "example_id": case["id"]})
            linked_examples.append(case["id"])
        references.append(item)
    if matched != set(selected):
        raise CatalogError(f"{kind} PDF 方法覆盖不完整：{len(matched)}/{len(selected)}")
    record = {"id": kind, "path": pdf_rel, "extracted_text": txt_rel, "title": path.name,
              "bytes": local.stat().st_size, "sha256": _file_digest(local),
              "page_count": page_count, "method_count": len(matched),
              "example_count": len(linked_examples), "image_objects": sum(image_counts.values()),
              "pages": references}
    try:
        record["library_id"] = os.getxattr(path, "user.library-file-id").decode("utf-8")
    except (OSError, AttributeError, UnicodeError):
        pass
    return record


def import_skill(zip_path: str | Path, output_dir: str | Path, *,
                 original_pdf: str | Path | None = None,
                 supplement_pdf: str | Path | None = None) -> dict:
    """Import a ZIP and optionally the related PDFs into a new offline pack."""
    src = Path(zip_path)
    out = Path(output_dir)
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise CatalogError("输出必须是尚不存在或完全空的目录")
    files, zip_digest = _archive(src)
    md, links = _links(files)
    categories, entries, assets, examples = _parse_atlas(files, md)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ds-catalog-", dir=out.parent) as temp:
        stage = Path(temp) / "pack"
        stage.mkdir(mode=0o700)
        inventory = []
        for key, data in sorted(files.items()):
            pack_key = f"source/skill/{key}"
            dest = stage / pack_key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            inventory.append({"path": pack_key, "bytes": len(data), "sha256": _digest(data)})
        refs = []
        sources = [{"id": "skill-zip", "title": src.name, "sha256": zip_digest,
                    "bytes": src.stat().st_size, "archive_members": len(files),
                    "markdown_links": links}]
        for kind, pdf in (("original", original_pdf), ("supplement", supplement_pdf)):
            if pdf:
                record = _pdf(Path(pdf), kind, stage, entries, examples)
                refs.append(record)
                for key in (record["path"], record["extracted_text"]):
                    local = stage / key
                    inventory.append({"path": key, "bytes": local.stat().st_size,
                                      "sha256": _file_digest(local)})
                sources.append({k: v for k, v in record.items() if k != "pages"})
        if original_pdf and supplement_pdf and any(not case["references"] for case in examples):
            raise CatalogError("有案例未与 PDF 原件关联")
        counts = {"categories": len(categories), "entries": len(entries),
                  "sample_images": len(assets), "examples": len(examples), "pdfs": len(refs)}
        version_hash = _digest("\n".join([zip_digest, *(r["sha256"] for r in refs)]).encode("ascii"))
        data = {"schema_version": SCHEMA_VERSION, "catalog_version": f"atlas-{version_hash[:16]}",
                "counts": counts, "categories": categories, "entries": entries, "assets": assets,
                "examples": examples, "references": refs, "sources": sources, "files": inventory}
        _dump(stage / "catalog.json", data)
        manifest = {k: data[k] for k in ("schema_version", "catalog_version", "counts", "sources")}
        manifest.update({"catalog_path": "catalog.json", "catalog_sha256": _file_digest(stage / "catalog.json"),
                         "files_count": len(inventory)})
        _dump(stage / "manifest.json", manifest)
        verify_catalog(stage)
        if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
            raise CatalogError("打包期间输出位置已发生变化")
        stage.rename(out)
    return manifest


def _resolved_catalog(path: str | Path) -> Path:
    path = Path(path)
    return path / "catalog.json" if path.is_dir() else path


def load_catalog(path: str | Path) -> dict:
    """Read a catalog from a pack directory or explicit JSON filename."""
    return _load(_resolved_catalog(path), verify=False)


def verify_catalog(path: str | Path) -> dict:
    """Also check cryptographic checksums of every private pack file."""
    return _load(_resolved_catalog(path), verify=True)


def _searchable_text(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _load(path: Path, *, verify: bool) -> dict:
    data = _read_json(path)
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != SCHEMA_VERSION
            or not isinstance(data.get("catalog_version"), str)):
        raise CatalogError("目录格式版本不受支持")
    for key in ("categories", "entries", "assets", "examples", "references", "sources", "files"):
        if not isinstance(data.get(key), list) or not all(isinstance(v, dict) for v in data[key]):
            raise CatalogError(f"无效的目录列表：{key}")
    # Validate searchable fields for both search and show at JSON ingress.
    for group in ("categories", "entries"):
        for i, item in enumerate(data[group]):
            prefix = f"{group}[{i}]"
            if not _searchable_text(item.get("name")):
                raise CatalogError(f"{prefix}.name 须为非空 UTF-8 字符串")
            for key in ("aliases", "dimensions"):
                if key in item and (not isinstance(item[key], list)
                                    or any(not _searchable_text(v) for v in item[key])):
                    raise CatalogError(f"{prefix}.{key} 须为 UTF-8 字符串数组")
    inventory = {}
    for item in data["files"]:
        name = _relative(item.get("path"))
        sha = item.get("sha256")
        size = item.get("bytes")
        if name in inventory or not isinstance(sha, str) or not _SHA.fullmatch(sha) or (
                type(size) is not int or size < 0):
            raise CatalogError(f"无效或重复的目录文件记录：{name}")
        local = _pack_path(path.parent, name)
        if local.stat().st_size != size or (verify and sha != _file_digest(local)):
            raise CatalogError(f"目录文件校验失败：{name}")
        inventory[name] = item
    expected = {"categories": len(data["categories"]), "entries": len(data["entries"]),
                "sample_images": len(data["assets"]), "examples": len(data["examples"]),
                "pdfs": len(data["references"])}
    if data.get("counts") != expected:
        raise CatalogError("目录计数错误")
    categories = {c.get("id"): c for c in data["categories"] if isinstance(c.get("id"), str)}
    assets = {a.get("path"): a for a in data["assets"] if isinstance(a.get("path"), str)}
    if (len(categories) != expected["categories"] or len(assets) != expected["sample_images"]
            or any(name not in inventory or asset.get("sha256") != inventory[name]["sha256"]
                   for name, asset in assets.items())):
        raise CatalogError("无效或重复的类别及样图")
    ids = set()
    by_cat = {cid: [] for cid in categories}
    for item in data["entries"] + data["examples"]:
        uid, name = item.get("id"), item.get("name")
        source = item.get("source")
        if (not isinstance(uid, str) or not uid or uid in ids or
            not isinstance(name, str) or not name or not isinstance(source, dict)
            or not isinstance(source.get("path"), str) or source["path"] not in inventory):
            raise CatalogError("目录条目内容缺失或 ID 重复")
        ids.add(uid)
    for entry in data["entries"]:
        cid, links = entry.get("category_id"), entry.get("asset_paths")
        if (not isinstance(cid, str) or cid not in categories or
            not isinstance(links, list) or any(not isinstance(n, str) or n not in assets for n in links)):
            raise CatalogError(f"手法有无效类别或样图引用：{entry['id']}")
        if any(not isinstance(entry.get(key), str) for key in ("applies_to", "method", "checks")):
            raise CatalogError(f"手法缺少适用条件、方法或检查说明：{entry['id']}")
        if not isinstance(entry["source"].get("row"), int):
            raise CatalogError(f"手法缺少有效来源行：{entry['id']}")
        by_cat[cid].append(entry["id"])
    if any(categories[cid].get("entry_ids") != ids for cid, ids in by_cat.items()):
        raise CatalogError("类别索引与手法条目不一致")
    pdfs = {ref.get("id"): ref for ref in data["references"] if isinstance(ref.get("id"), str)}
    if len(pdfs) != expected["pdfs"]:
        raise CatalogError("PDF 来源索引不一致")
    for ref in pdfs.values():
        if (not isinstance(ref.get("path"), str) or ref["path"] not in inventory or
            not isinstance(ref.get("extracted_text"), str) or ref["extracted_text"] not in inventory or
            not isinstance(ref.get("pages"), list) or ref.get("page_count") != len(ref["pages"])):
            raise CatalogError("无效的 PDF 索引")
    for item in data["entries"] + data["examples"]:
        refs = item.get("references")
        if not isinstance(refs, list):
            raise CatalogError("无效的参考页")
        for link in refs:
            if not isinstance(link, dict) or not isinstance(link.get("source_id"), str):
                raise CatalogError("无效的 PDF 页引用")
            pdf = pdfs.get(link["source_id"])
            page = link.get("page")
            if (pdf is None or link.get("path") != pdf["path"] or type(page) is not int
                    or not 1 <= page <= pdf["page_count"]):
                raise CatalogError("无效的 PDF 页引用")
    if verify:
        manifest = _read_json(path.parent / "manifest.json")
        if (not isinstance(manifest, dict) or
            manifest.get("catalog_sha256") != _file_digest(path) or
            manifest.get("files_count") != len(inventory) or
            any(manifest.get(k) != data[k] for k in ("schema_version", "catalog_version", "counts", "sources"))):
            raise CatalogError("目录清单校验失败")
    return data


def show_entry(catalog: dict, id: str) -> dict:
    """Return one record by exact entry ID, without guessing on names."""
    for entry in catalog["entries"]:
        if entry["id"] == id:
            return entry
    raise KeyError(id)


def search_catalog(catalog: dict, query: str, limit: int = 10) -> list:
    """Deterministic search with exact, name, category and prose ranking."""
    if type(limit) is not int or limit < 0:
        raise CatalogError("命中上限必须是非负整数")
    if not isinstance(query, str):
        raise CatalogError("查询必须为文本")
    query_key = _key(query)
    terms = [_key(term) for term in query.split() if _key(term)]
    if not terms or not limit:
        return []
    categories = {c["id"]: c for c in catalog["categories"]}
    scored = []
    for entry in catalog["entries"]:
        category = categories[entry["category_id"]]
        name, uid = _key(entry["name"]), _key(entry["id"])
        aliases = [_key(x) for x in entry.get("aliases", ())]
        contexts = [_key(category["name"]), *(_key(x) for x in category.get("aliases", ())),
                    *(_key(x) for x in entry.get("dimensions", ()))]
        descriptions = [_key(entry[k]) for k in ("applies_to", "method", "checks")]
        groups = ((name, uid, *aliases), contexts, descriptions)
        weights = (25, 10, 3)
        matches = [max((weight for weight, group in zip(weights, groups, strict=True)
                        if any(term in field for field in group)), default=0) for term in terms]
        if not all(matches):
            continue
        exact = 100 if query_key in groups[0] else 40 if query_key in contexts else 0
        scored.append((-(exact + sum(matches)), entry["category_id"],
                       entry["source"]["row"], entry["id"], entry))
    return [match[-1] for match in sorted(scored)[:limit]]
