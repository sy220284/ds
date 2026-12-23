"""Count selectable records separately from reviewed specification capabilities.

This is an inventory, not an aesthetic score or a rendered-image assessment.
Only explicitly reviewed technique scopes are classified; unknown is not single-frame.
"""
from collections import Counter
from copy import deepcopy
from typing import Any


# Stable IDs and actual instruction bodies, rather than a keyword/title heuristic.
_SINGLE_FRAME_METHODS = {
    'atl-08-af21624133c6', 'atl-11-cdcc45ac0e4d',
    'atl-23-480264341fbf', 'atl-23-8939d38db69b',
    'ds-spatial-layered-foreground', 'east-conceal-and-reveal',
    'atl-24-706361bd629b', 'atl-24-c33c975d4565',
    'atl-11-7f4dbf3d3f64',
}
_CROSS_FRAME_METHODS = {
    'atl-19-48605ced8bd8': '轴线控制的正文涉及相关镜头、反切和换侧；不是单帧几何校验。',
    'atl-19-71052e5e9766': '形状匹配转场的正文涉及上一镜与下一镜；仅保留跨镜头参考。',
    'atl-19-c77a69885b49': '动作匹配剪接的正文涉及两个关键帧及切点；仅保留跨镜头参考。',
}
_SCOPES = ('single_frame', 'cross_frame_reference', 'unreviewed')
_ROUTES = {
    'aspect_ratio': {
        'structured_paths': ['fields.aspect_ratio'],
        'commands': ['ds resolutions --ratio 9:16 --json', 'ds reframe --help', 'ds preflight --help'],
        'contract': '宽:高是当前单图的结构参数；常用1:1、3:4、4:5、9:16、16:9均直接指定，不自动裁切。',
        'related_template_ids': [],
    },
    'occlusion': {
        'structured_paths': ['fields.layout.value.relations', 'fields.framing.value.visible',
                             'fields.framing.value.excluded'],
        'commands': ['ds template show inside-container-viewpoint --json',
                     'ds validate --help', 'ds frame-review --help'],
        'contract': '用已有容器模板绑定人物和物件；口沿遮上身、四边避开脸。校验声明的层级/框位/必保区，不识别成图。',
        'related_template_ids': ['inside-container-viewpoint'],
        'example': 'examples/single-frame/occlusion-container-scene.json',
        'parameters': 'examples/single-frame/occlusion-container-params.json',
    },
    'aesthetics': {
        'structured_paths': ['coherence.fixed'],
        'commands': ['ds directions --json', 'ds draft --help', 'ds coordination --help'],
        'contract': '通过简报direction显式选择艺术方向，或手填aesthetics；固定方向冲突会报告，不把数量当审美分数。',
        'related_template_ids': [],
    },
    'continuity': {
        'structured_paths': ['fields.continuity.value.locked_fields',
                             'fields.continuity.value.varied_fields'],
        'commands': ['ds validate --help', 'ds revise --help', 'ds round --help',
                     'ds audit-series --help'],
        'contract': '本轮固定字段必须实际locked=true，不能又标为可变；新独立round清除旧锁和continuity。已有基准审计不等于组图或视频生成。',
        'related_template_ids': [],
    },
}


def method_applicability(method: dict) -> dict:
    """Reviewed applicability metadata; does not change or disable a technique."""
    identity = method['id']
    if identity in _CROSS_FRAME_METHODS:
        return {'scope': 'cross_frame_reference', 'single_frame': False,
                'note': _CROSS_FRAME_METHODS[identity], 'evidence': 'instruction_body_review'}
    if identity in _SINGLE_FRAME_METHODS:
        note = ('正文已限定为只表现一个时刻，不增加过渡小格；按单帧叙事保留。'
                if identity == 'atl-11-7f4dbf3d3f64' else
                '正文描述单帧可见关系；参数化提示不等于已生成画面满足约束。')
        return {'scope': 'single_frame', 'single_frame': True,
                'note': note, 'evidence': 'instruction_body_review'}
    return {'scope': 'unreviewed', 'single_frame': None,
            'note': '此盘点尚未逐条分类适用范围；不据名称推断，也不计入已复核单帧数。'}


def _scope_counts(records) -> dict:
    counts = Counter(method_applicability(record)['scope'] for record in records)
    return {scope: counts[scope] for scope in _SCOPES}


def annotate_method_coverage(rows: list[dict], methods: dict | None = None) -> list[dict]:
    """Optional CLI hook: keep existing method coverage rows, add honest scope counts."""
    if methods is None:
        from .methods import load_methods
        methods = load_methods()
    result = deepcopy(rows)
    for row in result:
        selected = [methods[identity] for identity in row.get('options', []) if identity in methods]
        row['primary_rules_by_scope'] = _scope_counts(selected)
        row['scope_note'] = '主规则数包含全部已登记条目；跨镜头参考与未分类项不计入已复核单帧数。'
        row['count_basis'] = 'primary_target_only'
        row['image_verification'] = 'not_performed'
    return result


def enrich_asset_coverage(report: dict, catalog: dict, methods: dict) -> dict:
    """Enrich the legacy report without changing its count fields or scene data."""
    from .assets import _axis
    from .directions import list_directions
    from .scene_templates import get_scene_template, list_scene_templates

    result = deepcopy(report)
    directions = list_directions()
    templates = [get_scene_template(row['id']) for row in list_scene_templates()]
    by_id = {row['id']: row for row in catalog['assets']}
    linked_assets, preset_writes, linked_methods = Counter(), Counter(), Counter()
    for asset in catalog['assets']:
        linked_assets.update({_axis(path) for path in asset.get('patches', {})}
                             - {_axis(asset['target'])})
    for preset in catalog['presets']:
        axes = set()
        for selection in preset['selections']:
            asset = by_id[selection['id']]
            axes.update(_axis(path) for path in (asset['target'], *asset.get('patches', {})))
        preset_writes.update(axes)
    for method in methods.values():
        linked_methods.update({_axis(path) for path in method.get('writes', {})}
                              - {_axis(method['target'])})

    for row in result['dimensions']:
        axis = row['dimension']
        primary = [m for m in methods.values() if _axis(m['target']) == axis]
        route = deepcopy(_ROUTES.get(axis, {}))
        row.update(
            primary_assets=row['assets'] if axis != 'preset' else 0,
            preset_count=len(catalog['presets']) if axis == 'preset' else 0,
            linked_assets=linked_assets[axis], preset_writes=preset_writes[axis],
            linked_methods=linked_methods[axis], primary_methods_by_scope=_scope_counts(primary),
            direction_ids=sorted(d['id'] for d in directions if axis in d['fields']),
            template_output_ids=sorted(t['id'] for t in templates if axis in t['write_fields']),
            template_input_ids=sorted(t['id'] for t in templates if 'fields.' + axis in t['requires']),
            related_template_ids=route.get('related_template_ids', []),
            structured_paths=route.get('structured_paths', []),
            capability_routes=[route] if route else [],
            image_verification='not_performed',
        )
        row['structured_capability'] = row['structured'] or bool(row['structured_paths'])
        # A supplied value may still be manual even when an existing structural route exists.
        if row.get('manual_specification'):
            row['manual_specification_note'] = '无主目标素材/方法，不表示无结构入口或无法手填。'

    subjects = sum(row['target'].startswith('subjects.') for row in catalog['assets'])
    result.update(
        report_version=2,
        interpretation='素材主target为0只表示没有直接选值条目，不表示功能空白；声明校验不等于成图验收。各层计数不可直接相加为能力总数。',
        counting={'assets': 'primary_target_only', 'conditional_assets': 'subset_of_primary_assets',
                  'presets': 'separate_records_not_assets', 'preset_writes': 'unique_presets_per_written_dimension',
                  'linked_assets': 'unique_assets_per_other_written_dimension',
                  'methods': 'primary_target_only', 'linked_methods': 'unique_methods_per_other_written_dimension',
                  'templates': 'separate_input_output_and_reviewed_relation',
                  'directions': 'actual_written_fields',
                  'legacy_assets_preset_row': 'assets equals preset_count only for dimension=preset'},
        count_sources={'assets': 'selected_catalog', 'presets': 'selected_catalog',
                       'methods': 'bundled', 'templates': 'bundled', 'directions': 'bundled'},
        catalog_methods=len(methods), catalog_method_parameters=sum(len(m['params']) for m in methods.values()),
        catalog_templates=len(templates), catalog_directions=len(directions),
        method_scopes=[{'id': m['id'], 'name': m['name'], **method_applicability(m)}
                       for m in methods.values() if method_applicability(m)['scope'] != 'unreviewed'],
        target_balance={'subject_primary_assets': subjects,
                        'global_primary_assets': len(catalog['assets']) - subjects,
                        'subject_primary_asset_share': subjects / len(catalog['assets']) if catalog['assets'] else 0,
                        'is_project_capability_share': False,
                        'note': '仅按subjects.*主target统计；interaction等全局条目也可能涉及人物。'},
    )
    return result
