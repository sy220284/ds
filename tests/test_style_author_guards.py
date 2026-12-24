"""A confirmed style binding must not contradict exact authored camera/time facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_style_preset_expansions import architecture_case, bluehour_case, overhead_case, put
from test_style_presets import call, request_cli


class StyleAuthorGuardTests(unittest.TestCase):
    def test_exact_registered_tokens_do_not_guess_positional_or_negated_prose(self):
        from ds.optics import explicit_pitch_conflict
        for angle,pitch,conflict in (
            (' 平视 ', -90,True),('机位平视',0,False),('仰拍',0,True),
            ('俯拍',-90,False),('机位顶视',0,True),('垂直仰拍',0,True),
            ('轻微俯拍',-90,True),('低机位',0,False),
            ('避免仰拍，保持原位置',0,False),('不是垂直俯拍',0,False),
            ({'vertical':'平视','horizontal':'斜侧'},-90,True),
        ):
            with self.subTest(angle=angle,pitch=pitch):
                self.assertEqual(explicit_pitch_conflict({'camera.angle':{'status':'specified','value':angle}},pitch),conflict)
        self.assertFalse(explicit_pitch_conflict({'camera.angle':{'status':'unknown','value':None}},-90))

    def assert_blocked(self, scene, preset, request, expected):
        before = deepcopy(scene)
        rc, report = request_cli(scene, preset, request)
        self.assertEqual(rc, 0, report)
        self.assertNotEqual(report['status'], 'ready', report)
        self.assertIsNone(report['recommended'], report)
        self.assertTrue(any(r['code'] == expected for r in report['reasons']), report)
        self.assertEqual(scene, before)
        return report

    def assert_ready_replay(self, scene, preset, request):
        before = deepcopy(scene)
        rc, report = request_cli(scene, preset, request)
        self.assertEqual((rc, report['status']), (0, 'ready'), report)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'witness.json'
            p.write_text(json.dumps(report['recommended']['selection'], ensure_ascii=False))
            rc, after = call('method', 'compose', '-', '--selections', p, data=scene)
        self.assertEqual(rc, 0, after)
        self.assertEqual(after['goal'], scene['goal'])
        self.assertEqual(after.get('production'), scene.get('production'))
        self.assertEqual(scene, before)
        rc, compiled = call('compile', '-', '--delivery', '--require-coordination', data=after)
        self.assertEqual(rc, 0, compiled)
        self.assertTrue(compiled['ok'])
        return after

    def test_architecture_confirmed_cannot_overwrite_exact_up_angle_without_pitch(self):
        scene, req = architecture_case()
        scene['fields'].pop('camera.orientation')
        scene['goal'] = '从低机位仰拍既有中庭端面，保留建筑层次'
        put(scene, 'camera.angle', '仰拍')
        report = self.assert_blocked(scene, 'architectural-corrected', req,
                                     'STYLE_ARCHITECTURE_ORIENTATION_CONFLICT')
        self.assertEqual(report['status'], 'disabled')
        # Positional height is not a direction: a low but horizontal camera is legal.
        scene['goal'] = '以低机位保持已有中庭的端面对称'
        put(scene, 'camera.angle', '低机位')
        after = self.assert_ready_replay(scene, 'architectural-corrected', req)
        self.assertIn('低机位', after['fields']['camera.angle']['value'])
        put(scene, 'camera.angle', '平视')
        self.assert_ready_replay(scene, 'architectural-corrected', req)

    def test_overhead_typed_pitch_does_not_override_explicitly_level_camera(self):
        scene, req = overhead_case()
        scene['goal'] = '四件陶器平榻静物，平视观察'
        put(scene, 'camera.angle', '平视')
        blocked = self.assert_blocked(scene, 'overhead-modular', req, 'STYLE_TOP_VIEW_CONFLICT')
        self.assertEqual(blocked['status'], 'disabled')
        put(scene,'camera.angle',{'vertical':'平视','horizontal':'正面'})
        self.assert_blocked(scene,'overhead-modular',req,'STYLE_TOP_VIEW_CONFLICT')
        put(scene,'camera.angle','轻微俯拍')
        self.assert_blocked(scene,'overhead-modular',req,'STYLE_TOP_VIEW_CONFLICT')
        scene['goal'] = '既有四件陶器平榻静物，正顶拍点阵。'
        put(scene,'camera.angle','垂直顶拍')
        after = self.assert_ready_replay(scene,'overhead-modular',req)
        self.assertEqual(after['fields']['camera.orientation'],scene['fields']['camera.orientation'])

    def test_noon_cannot_be_relabelled_as_dusk_by_confirmation(self):
        scene, req = bluehour_case()
        scene['goal'] = '正午中庭，已有实景阅读灯和石面倒影，保留桌椅、拱廊。'
        put(scene,'time_of_day','正午')
        put(scene,'scene','正午的中庭，明亮日光，阅读灯在石面留下暖色倒影')
        blocked = self.assert_blocked(scene,'blue-hour-reflection',req,'STYLE_DUSK_TIME_CONFLICT')
        self.assertEqual(blocked['status'],'disabled')
        scene,req=bluehour_case()
        put(scene,'time_of_day','黎明')
        self.assertEqual(self.assert_blocked(scene,'blue-hour-reflection',req,'STYLE_DUSK_TIME_REVIEW_REQUIRED')['status'],'conditional')
        put(scene,'time_of_day','夜晚')
        after=self.assert_ready_replay(scene,'blue-hour-reflection',req)
        self.assertEqual(after['fields']['time_of_day'],scene['fields']['time_of_day'])
        # No invented time: compatible original confirmed fixture keeps absence.
        scene['fields'].pop('time_of_day')
        after=self.assert_ready_replay(scene,'blue-hour-reflection',req)
        self.assertNotIn('time_of_day',after['fields'])
