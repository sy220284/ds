"""A missing selectable refinement must not be confused with an unusable scene."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_adaptive_parameters import cli


class CurrentPlanAdmission(unittest.TestCase):
    def source(self, brief='女生在海岸灯塔旁全身照，人物为主'):
        rc, scene=cli('create',brief,'--scene-only')
        self.assertEqual(rc,0,scene)
        return scene

    def test_exact_current_plan_is_deliverable_not_a_fake_method_candidate(self):
        for brief in ('女生在海岸灯塔旁全身照，人物为主','女生站在海滨石质旋梯上回望，人物为主，全身'):
            with self.subTest(brief=brief), TemporaryDirectory() as tmp:
                scene=self.source(brief)
                src=Path(tmp)/'original scene.json';src.write_text(json.dumps(scene,ensure_ascii=False))
                saved=Path(tmp)/'recommendation.json'
                rc, summary=cli('recommend',src,'--dimension','light','--atlas','--out',saved)
                self.assertEqual(rc,0,summary)
                report=json.loads(saved.read_text())
                self.assertIsNone(report['preferred'])
                self.assertTrue(all(r['status']!='ready' for r in report['results']))
                plan=report['current_plan']
                self.assertEqual(plan['status'],'deliverable')
                self.assertEqual(plan['active_field'],{'path':'light',**scene['fields']['light']})
                self.assertEqual(plan['next_command'],['ds','compile',str(src),'--delivery','--require-coordination'])
                self.assertEqual(summary['current_plan'],plan)
                self.assertTrue(any('compile' in command and '--require-coordination' in command for command in summary['next_commands']))
                self.assertEqual(plan['validation']['actual_image'],'not_inspected')
                self.assertEqual(json.loads(src.read_text()),scene)
                rc,prompt=cli('compile',src,'--delivery','--require-coordination')
                self.assertEqual(rc,0,prompt)
                rc,err=cli('choose',saved,'--number','1','--scene',src)
                self.assertNotEqual(rc,0,err)
                self.assertNotIn('flow_replay',plan)

    def test_current_non_deliverable_scene_remains_needs_review(self):
        # A draft can pass structural validation yet be blocked at delivery.
        draft=self.source('女生在海岸灯塔旁全身照，人物为主，嘴角凝住')
        rc, blocked=cli('compile','-','--delivery','--require-coordination',data=draft)
        self.assertNotEqual(rc,0,blocked)
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'draft.json';src.write_text(json.dumps(draft,ensure_ascii=False))
            rc,report=cli('recommend',src,'--dimension','light','--atlas')
            self.assertEqual(rc,0,report)
            self.assertTrue(all(r['status']!='ready' for r in report['results']))
            self.assertEqual(report['current_plan']['status'],'needs_review')
            self.assertFalse(report['current_plan']['validation']['strict_delivery'])
            self.assertEqual(report['current_plan']['next_command'],['ds','validate',str(src),'--delivery','--require-coordination'])

    def test_ready_candidate_does_not_get_replaced_by_keep_current(self):
        scene=self.source('花店里女生半身人像')
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'scene.json';src.write_text(json.dumps(scene,ensure_ascii=False))
            rc,report=cli('recommend',src,'--dimension','light','--atlas')
            self.assertEqual(rc,0,report)
            self.assertIsNotNone(report['preferred'])
            self.assertNotIn('current_plan',report)
