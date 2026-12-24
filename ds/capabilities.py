"""Read-only command readiness, separate from required prompt coverage.

These are input capabilities, not evidence of rendered image quality. Examples
are opt-in shapes only: they are never inserted into a user's scene.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any
from .core.scene_types import Assessment


_ACTIVE = ('specified', 'inherited', 'variable')
_COVERAGE_CODES = ('MISSING_REQUIRED', 'REQUIRED_NOT_APPLICABLE')
_COMMANDS = ('prompt', 'lighting-report', 'layout-map', 'camera-report')


def _state(issues: list[dict], **details: Any) -> dict:
    return {'ready': not issues, 'issues': issues, **details}


def _issue(code: str, path: str, message: str, fix: str, **details: Any) -> dict:
    return {'code': code, 'path': path, 'message': message, 'fix': fix, **details}


def _active(fields: dict, path: str) -> Any:
    entry = fields.get(path, {})
    return entry.get('value') if entry.get('status') in _ACTIVE else None


def capability_readiness(scene: Any, validation: Assessment, report_validation: Assessment | None = None) -> dict[str, object]:
    """Describe prompt coverage and the actual preconditions of optional reports.

    ``validation`` follows the caller's strict/delivery request; optional reports
    only require baseline-valid fields, not complete prompt/delivery coverage.
    """
    from .lighting import is_typed_light
    from .optics import camera_report

    baseline = report_validation if report_validation is not None else validation
    errors = [row for row in baseline['issues']
              if row['severity'] == 'error' and row['code'] not in _COVERAGE_CODES]
    if errors:
        blocked = [_issue('invalid_scene_output', row['path'], row['message'],
                         '先按 validate 的 issues 修正该字段，再运行此报告。') for row in errors]
        return {command: _state(deepcopy(blocked)) for command in _COMMANDS}

    fields = scene['fields']
    prompt_issues = [_issue(row['code'], row['path'], row['message'],
                            '补齐或修正该画面值，然后重新 compile；无需填写与当前任务无关的可选参数。')
                     for row in validation['issues']
                     if row['severity'] == 'error' or row['code'] in _COVERAGE_CODES]
    light = is_typed_light(_active(fields, 'light'))
    layout = _active(fields, 'layout') is not None
    result: dict[str, object] = {
        'prompt': _state(prompt_issues),
        'lighting-report': _state([] if light else [_issue(
            'light_rig_required', 'fields.light.value.lights',
            '当前没有可检查的结构化灯组；文字光照仍可编译为提示词。',
            '仅需灯组报告时，将 fields.light 设为有效状态并填写 value.lights；'
            '按实际意图选择灯的 id、role、target 和方位，示例不会自动应用。',
            example={'status': 'specified', 'value': {'lights': [{
                'id': 'key', 'role': 'key', 'target': {'kind': 'scene'},
                'azimuth_deg': -30, 'elevation_deg': 25,
            }]}})]),
        'layout-map': _state([] if layout else [_issue(
            'layout_required', 'fields.layout.value.anchors',
            '当前没有可导出的布局框位；文字构图仍可编译为提示词。',
            '仅需坐标导出时，填写 fields.layout.value.anchors；box 为归一化 '
            '[x,y,宽,高]，原点在左上。请按实际构图调整示例，或显式应用构图模板。',
            example={'status': 'specified', 'value': {'anchors': [{
                'id': 'main', 'label': '主视觉区域', 'role': '主视觉',
                'box': [0.25, 0.2, 0.5, 0.6],
            }]}})]),
    }
    camera = camera_report(fields)
    fov_ready = camera['fov_deg'] is not None
    dof = camera['depth_of_field']
    dof_ready = dof['status'] in ('finite', 'infinite_far')
    blockers = camera.get('estimate_blockers', {})
    fov_issue = _issue('camera_fov_unavailable', 'fields.camera.sensor',
                       blockers.get('field_of_view', '当前参数不足以估算视场角。'),
                       '视场角需要有效 camera.sensor（width_mm、height_mm）和 camera.lens_mm；'
                       '特殊投影请使用适配该投影的模型，不自动改成普通透视。')
    dof_issue = _issue('camera_dof_unavailable', 'fields.camera.focus_distance_m',
                       blockers.get('depth_of_field', '当前参数不足以估算景深。'),
                       '景深需要焦距、光圈、对焦距离及弥散圈标准（可由已声明的有效感光区推导）；'
                       '检查数值范围。特殊投影或焦平面请使用对应模型，不自动改写。',
                       missing=dof['missing'], reason=dof['reason'])
    result['camera-report'] = _state([], estimates={
        'field_of_view': _state([] if fov_ready else [fov_issue]),
        'depth_of_field': _state([] if dof_ready else [dof_issue]),
    })
    return result
