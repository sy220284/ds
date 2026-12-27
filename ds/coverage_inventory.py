"""Count selectable records separately from reviewed specification capabilities.

This is an inventory, not an aesthetic score or a rendered-image assessment.
Only explicitly reviewed technique scopes are classified; unknown is not single-frame.
"""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
import json


@lru_cache(maxsize=1)
def _scope_review_data() -> dict:
    return json.loads(files('ds').joinpath('review_data', 'scope_reviews.json').read_text(encoding='utf-8'))


def _scope_review(method: dict) -> dict | None:
    data = _scope_review_data()
    # Non-atlas or extension categories are not a reviewed numeric atlas
    # batch. Their feasibility remains discoverable as unreviewed.
    category = method.get('category')
    if not (type(category) is int or isinstance(category, str) and category.isdecimal()):
        return None
    category = int(category)
    override = data['overrides'].get(method['id'])
    if override:
        return {**override, 'reviewed_at': data['reviewed_at'], 'review_batch': category}
    batch = next((row for row in data['batches'] if row['category'] == category), None)
    if batch is None:
        return None
    return {'scope': batch['scope'], 'note': batch['note'],
            'reviewed_at': data['reviewed_at'], 'review_batch': batch['category']}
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
        'structured_paths': ['coherence.fixed', 'fields.mood', 'fields.grading'],
        'commands': ['ds directions --json', 'ds assets list --dimension mood --json',
                     'ds assets list --dimension grading --json', 'ds frame-review --help'],
        'contract': 'aesthetics 记录审美目标；mood 与 grading 是独立显式字段。固定方向冲突会报告，不把素材数量当审美分数。',
        'related_template_ids': [],
    },
    'mood': {
        'structured_paths': ['fields.mood'],
        'commands': ['ds assets list --dimension mood --json', 'ds draft --help', 'ds frame-review --help'],
        'contract': '显式选择叙事情绪和感知温度；可留空，不把情绪词自动套到每个人物。',
        'related_template_ids': [],
    },
    'grading': {
        'structured_paths': ['fields.grading'],
        'commands': ['ds assets list --dimension grading --json', 'ds method list --dimension grading --json', 'ds draft --help', 'ds light-study --help'],
        'contract': '影调、调色、黑白场和颗粒是整体成像目标；可选择填空式结构素材或独立参数方法，与光位分工，仍须真实图片验收。',
        'related_template_ids': [],
    },
    'material': {
        'structured_paths': ['fields.material.value.controls.surfaces'],
        'commands': ['ds assets list --dimension material --summary --json', 'ds method list --dimension material --json', 'ds schema --section global_controls.look --json'],
        'contract': '结构化材质表面 ID 与纹理联动；作者确认已有可见物件，填空素材不覆盖现有材质。',
        'related_template_ids': [],
    },
    'texture': {
        'structured_paths': ['fields.texture.value.controls.surfaces'],
        'commands': ['ds assets list --dimension texture --summary --json', 'ds method list --dimension texture --json', 'ds schema --section global_controls.look --json'],
        'contract': '可以引用同镜已声明材质表面 ID，不凭空增加物件或声称实物测量。',
        'related_template_ids': [],
    },
    'product': {
        'structured_paths': [],
        'commands': ['ds route list --profile product --json', 'ds method list --dimension product --json', 'ds schema --section required --json'],
        'contract': '商品身份必须由原场景明确声明；可使用既有单物商品路线或方法改善可读性，不自动填入商品身份。',
        'related_template_ids': [],
    },
    'scene': {
        'structured_paths': ['fields.scene.value.controls'],
        'commands': ['ds route list --profile scene --json', 'ds assets list --dimension scene --summary --json', 'ds schema --section global_controls.scene --json'],
        'contract': '复用既有场景和可见空间参照；主题场景素材是显式选择而非默认新增故事。',
        'related_template_ids': [],
    },
    'clothing': {
        'structured_paths': ['fields.subjects.<id>.clothing',
                             'production.look.subjects.<id>.garments',
                             'production.look.subjects.<id>.accessories'],
        'commands': ['ds wardrobe list --json', 'ds wardrobe schema --json', 'ds wardrobe preview --help'],
        'contract': '概括服装可走 clothing 素材；逐件服装、鞋袜与配饰走 wardrobe，复用已声明色板并保留锁定。',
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
    """Return the frozen manual review for this exact bundled instruction body."""
    review = _scope_review(method)
    if review is None:
        return {'scope': 'unreviewed', 'single_frame': None,
                'note': '该条目不在当前批次复核清单；不据名称推断，也不计入已复核单帧数。'}
    scope = review['scope']
    return {**review, 'single_frame': True if scope == 'single_frame' else False,
            'evidence': 'instruction_body_review'}


def _scope_counts(records) -> dict:
    counts = Counter(method_applicability(record)['scope'] for record in records)
    result = {scope: counts[scope] for scope in _SCOPES}
    result.update({scope: count for scope, count in sorted(counts.items()) if scope not in result})
    return result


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
    from .assets import _axis, _asset_write_paths
    from .dimensions import matching_write_paths
    from .directions import list_directions
    from .scene_templates import get_scene_template, list_scene_templates

    result = deepcopy(report)
    review_data = _scope_review_data()
    by_category = Counter(int(m['category']) for m in methods.values())
    mismatches = {row['category']: {'expected': row['count'], 'actual': by_category[row['category']]}
                  for row in review_data['batches'] if by_category[row['category']] != row['count']}
    unknown_overrides = sorted(set(review_data['overrides']) - set(methods))
    if mismatches or unknown_overrides or set(by_category) - {row['category'] for row in review_data['batches']}:
        raise RuntimeError(f'method scope review is stale: counts={mismatches}, unknown={unknown_overrides}')
    scope_counts = _scope_counts(methods.values())
    directions = list_directions(include_writes=True)
    templates = [get_scene_template(row['id']) for row in list_scene_templates()]
    by_id = {row['id']: row for row in catalog['assets']}
    linked_assets, preset_writes, linked_methods = Counter(), Counter(), Counter()
    for asset in catalog['assets']:
        linked_assets.update({_axis(path) for path in asset.get('patches', {})}
                             - {_axis(asset['target'])})
    for preset in catalog['presets']:
        preset_writes.update({_axis(path) for path in _asset_write_paths(preset, by_id)})
    for method in methods.values():
        linked_methods.update({_axis(path) for path in method.get('writes', {})}
                              - {_axis(method['target'])})

    from .validation.scene_schema import scene_schema
    controls = scene_schema()['global_controls']
    controlled = set(controls['look']['fields']) | set(controls['scene']['paths']) | {'layout'}
    for row in result['dimensions']:
        axis = row['dimension']
        primary = [m for m in methods.values() if _axis(m['target']) == axis]
        route = deepcopy(_ROUTES.get(axis, {}))
        row.update(
            primary_assets=row['assets'] if axis != 'preset' else 0,
            preset_count=len(catalog['presets']) if axis == 'preset' else 0,
            linked_assets=linked_assets[axis], preset_writes=preset_writes[axis],
            linked_methods=linked_methods[axis], primary_methods_by_scope=_scope_counts(primary),
            direction_ids=sorted(d['id'] for d in directions if axis in d['writes']),
            direction_write_modes={d['id']: d['writes'][axis]['mode'] for d in directions if axis in d['writes']},
            template_output_ids=sorted(t['id'] for t in templates if matching_write_paths(t['write_fields'], axis)),
            template_input_ids=sorted(t['id'] for t in templates if 'fields.' + axis in t['requires']),
            related_template_ids=route.get('related_template_ids', []),
            structured_paths=route.get('structured_paths', []),
            capability_routes=[route] if route else [],
            image_verification='not_performed',
        )
        if axis in controlled:
            path = f'fields.{axis}.value.controls'
            row['structured'] = True
            if path not in row['structured_paths']:
                row['structured_paths'].append(path)
            if not route:
                row['capability_routes'].append({'structured_paths':[path], 'commands':['ds schema --summary --json'],
                                                'contract':'在 schema.global_controls 查阅结构化字段契约；只校验已声明控制。'})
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
                  'directions': 'registered_possible_writes_including_conditional',
                  'legacy_assets_preset_row': 'assets equals preset_count only for dimension=preset'},
        count_sources={'assets': 'selected_catalog', 'presets': 'selected_catalog',
                       'methods': 'bundled', 'templates': 'bundled', 'directions': 'bundled'},
        catalog_methods=len(methods), catalog_method_parameters=sum(len(m['params']) for m in methods.values()),
        catalog_templates=len(templates), catalog_directions=len(directions),
        method_scopes=[{'id': m['id'], 'name': m['name'], **method_applicability(m)}
                       for m in methods.values() if method_applicability(m)['scope'] != 'unreviewed'],
        method_scope_summary={
            'counts': scope_counts,
            'reviewed': len(methods) - scope_counts['unreviewed'],
            'total': len(methods),
            'unreviewed_ids': sorted(m['id'] for m in methods.values()
                                     if method_applicability(m)['scope'] == 'unreviewed'),
            'reviewed_at': review_data['reviewed_at'],
            'review_method': review_data['method'],
            'scope_definitions': deepcopy(review_data['scope_definitions']),
            'batch_count': len(review_data['batches']),
            'note': '分类描述指令与制作依赖，不是图片质量评分，也不禁用任何手法。',
        },
        target_balance={'subject_primary_assets': subjects,
                        'global_primary_assets': len(catalog['assets']) - subjects,
                        'subject_primary_asset_share': subjects / len(catalog['assets']) if catalog['assets'] else 0,
                        'is_project_capability_share': False,
                        'note': '仅按subjects.*主target统计；interaction等全局条目也可能涉及人物。'},
    )
    return result
