"""Explicit, non-mutating compact inspection views over complete contracts.

The default CLI machine outputs remain unchanged. An opted-in summary is an
index, not an abridged substitute for a contract; every view exposes replay
commands for the complete original result.
"""
from __future__ import annotations

from copy import deepcopy


class InspectionViewError(ValueError):
    code = "unknown_schema_section"

    def __init__(self, path, available):
        self.path = path
        self.details = {"available_sections": sorted(available)}
        super().__init__("未找到此 schema 路径；可先运行 ds schema --summary --json 查看完整区段索引。")


def _schema_paths(value, prefix=""):
    """Expose useful exact paths, including dict keys containing a literal dot."""
    for key, child in value.items():
        path = prefix + key
        yield path
        if isinstance(child, dict) and not prefix:
            # One nested level is enough for browsing; --section can descend
            # further without materializing the very large nested key index.
            yield from _schema_paths(child, path + ".")


def schema_view(schema, *, summary=False, section=None):
    full_command = ["ds", "schema", "--json"]
    if section is not None:
        original = section
        cursor = schema
        # Longest exact dictionary key first, so dimensions.camera.lens_mm
        # resolves the literal key camera.lens_mm rather than fabricated nodes.
        while section:
            if not isinstance(cursor, dict):
                raise InspectionViewError(original, [])
            if section in cursor:
                cursor = cursor[section]
                break
            prefix = next((k for k in sorted(cursor, key=len, reverse=True) if section.startswith(k + ".")), None)
            if prefix is None:
                raise InspectionViewError(original, cursor)
            cursor, section = cursor[prefix], section[len(prefix) + 1:]
            if not section:
                raise InspectionViewError(original, cursor if isinstance(cursor, dict) else [])
        if not original.strip():
            raise InspectionViewError(original, schema)
        return {"view":"section", "schema_version":schema["schema_version"], "section":original,
                "data":deepcopy(cursor), "full_command":full_command}
    if not summary:
        return schema
    keys = ("schema_version", "top_level_keys", "required_top_level_keys", "profiles", "detail_levels",
            "draft_subject_defaults", "person_defaults", "field_entry", "dimensions", "required", "subject_attributes")
    return {"view":"summary", **{k:deepcopy(schema[k]) for k in keys},
            "sections":list(schema), "nested_sections":list(p for p in _schema_paths(schema)
                                                            if "." in p and (p.startswith("global_controls.") or p.startswith("production."))),
            "omitted_sections":[k for k in schema if k not in keys],
            "section_command":["ds","schema","--section","<path>","--json"],
            "full_command":full_command,
            "note":"摘要索引不包含全部类型/结构契约；使用 --section 精确查看原值或无选项完整输出。"}


def method_coverage_view(rows, *, summary=False, dimension=None):
    filtered=[r for r in rows if dimension is None or r["dimension"]==dimension]
    if not summary:
        return filtered
    keys=("dimension","label","coverage","primary_rules","linked_rules","primary_rules_by_scope")
    result=[{**{k:r[k] for k in keys}, "parameter_labels":len(r["parameters"]),
             "linked_parameter_labels":len(r["linked_parameters"])} for r in filtered]
    return {"view":"summary","status":"known_dimension_no_method_coverage" if not result else "matches",
            **({"next_command":["ds","assets","coverage","--dimension",dimension,"--json"]} if not result and dimension else {}),
            "total_dimensions":len(rows),"shown_dimensions":len(result),
            "dimension":dimension,"primary_rules_total":sum(r["primary_rules"] for r in rows),
            "dimensions":result,"count_basis":"primary_target_only; linked counted separately; labels are distinct strings",
            "image_verification":"not_performed",
            "full_command":["ds","method","coverage","--json"],
            "dimension_command":["ds","method","coverage","--dimension","<dimension>","--json"],
            "method_command":["ds","method","list","--dimension","<dimension>","--json"],
            "omitted_row_keys":["aliases","parameters","options","linked_parameters","linked_options","scope_note","count_basis","image_verification"],
            "note":"摘要保留计数与方法范围；不把计数当审美得分，完整 ID 和参数标签按维度查看。"}


def _asset_cmd(action, catalog_path=None):
    return ["ds","assets",action,* (["--catalog",catalog_path] if catalog_path else [])]


def asset_coverage_view(report, *, summary=False, dimension=None, catalog_path=None):
    if not summary and dimension is None:
        return report
    command=_asset_cmd("coverage",catalog_path)
    rows=report["dimensions"]
    filtered=[r for r in rows if dimension is None or r["dimension"]==dimension]
    base={"view":"summary" if summary else "dimension","scope":report["scope"],
          "report_version":report["report_version"], "dimension":dimension,
          "full_command":[*command,"--json"],
          "dimension_command":[*command,"--dimension","<dimension>","--json"],
          "count_sources":deepcopy(report["count_sources"]), "counting":deepcopy(report["counting"]),
          "interpretation":report["interpretation"]}
    if not summary:
        return {**base,"coverage":deepcopy(filtered[0]),"method_list_command":["ds","method","list","--dimension",dimension,"--json"]}
    names=("dimension","label","primary_assets","conditional_assets","preset_count","linked_assets",
           "preset_writes","primary_methods","linked_methods","structured_capability")
    summaries=[{**{k:r[k] for k in names}, "capability_route_count":len(r["capability_routes"])}
               for r in filtered]
    totals={k:report[k] for k in ("catalog_assets","catalog_presets","catalog_methods","catalog_method_parameters",
                                "catalog_templates","catalog_directions","target_balance","method_scope_summary")}
    return {**base,**deepcopy(totals),"total_dimensions":len(rows),"shown_dimensions":len(summaries),
            "dimensions":summaries,"image_verification":"not_performed",
            "omitted_details":["per-dimension option/route IDs and paths","method_scopes","manual_production_domains"],
            "note":"每项计数区分主素材、关联写入、方法及结构入口；用 --dimension 查看该项原始完整能力说明。"}


def _asset_empty_status(catalog, dimension):
    """Classify the actual selected catalog; do not widen the user's filter."""
    from .assets import _dimension, list_assets
    axis = _dimension(dimension) if dimension is not None else None
    if dimension is not None and not list_assets(catalog, dimension=dimension):
        return axis, "known_dimension_no_primary_assets", "当前素材目录此已知维度没有可直接选择的条目；不等于没有参数方法、关联写入或结构化/手填路径。"
    return axis, "no_matching_assets", "当前关键词、标签或维度筛选无匹配素材；未自动放宽筛选。"


def asset_empty_notice(catalog, filters, *, catalog_path=None):
    """One human-readable stderr line for a successful, empty default list."""
    from shlex import join
    axis, status, reason = _asset_empty_status(catalog, filters.get("dimension"))
    coverage = _asset_cmd("coverage", catalog_path)
    if axis is None:
        routes = [join([*coverage, "--summary", "--json"])]
    else:
        routes = [join([*coverage, "--dimension", axis, "--json"]),
                  join(["ds", "method", "list", "--dimension", axis, "--json"])]
    if catalog_path is None and isinstance(filters.get("query"), str) and filters["query"].strip():
        routes.append(join(["ds", "discover", filters["query"], "--json"]))
    return f"ds assets [{status}]：{reason} 在原命令加入 --summary --json 查看原因；回查：{'；'.join(routes)}。"


def asset_list_view(catalog, rows, filters, *, catalog_path=None):
    from .assets import asset_coverage
    query_filters={k:v for k,v in filters.items() if v is not None}
    command=[*_asset_cmd("list",catalog_path), *(s for k,v in query_filters.items() for s in ("--"+k,v)), "--json"]
    base={"view":"summary","filters":deepcopy(query_filters),"total":len(rows),
          "full_command":command,"asset_command":[*_asset_cmd("show",catalog_path),"<id>","--json"],
          "results":[{k:deepcopy(r[k]) for k in ("id","name","kind","dimension","target","match","requirements") if k in r} for r in rows]}
    if rows:
        from .physiology_families import physiology_families_view
        families=physiology_families_view(rows)
        if families:base["physiology_families"]=families
        return {**base,"status":"matches","reason":"摘要列出全部匹配的素材 ID；按原命令查完整值、依赖和适用条件。"}
    axis,status,reason=_asset_empty_status(catalog,filters.get("dimension"))
    if axis is not None:
        coverage=next(r for r in asset_coverage(catalog)["dimensions"] if r["dimension"]==axis)
        base.update(coverage=coverage,
                    coverage_command=[*_asset_cmd("coverage",catalog_path),"--dimension",axis,"--json"],
                    method_command=["ds","method","list","--dimension",axis,"--json"])
    if catalog_path is None and isinstance(filters.get("query"), str) and filters["query"].strip():
        base["discover_command"] = ["ds", "discover", filters["query"], "--json"]
    return {**base,"status":status,"reason":reason}
