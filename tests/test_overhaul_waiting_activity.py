"""Waiting is an authored action, not proof of a train, a contact or a gaze."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from test_adaptive_parameters import cli


class WaitingActivityTests(unittest.TestCase):
    def test_transport_waiting_uses_actor_action_and_keeps_real_location(self):
        for brief,action in (
            ('女生在车站等候列车，全身','等候列车'),
            ('女生在站台等待火车进站，全身','等待火车进站'),
            ('女生在公交站安静地等车，全身','安静地等车'),
            ('女生在车站，候车，半身','候车'),
        ):
            with self.subTest(brief=brief):
                rc,scene=cli('create',brief,'--scene-only')
                self.assertEqual(rc,0,scene.get('error'))
                self.assertEqual(scene['fields']['subjects.a.action']['value'],action)
                self.assertNotIn('等候',scene['fields']['scene']['value'])
                self.assertNotIn('subjects.a.hand_gesture', {k:v for k,v in scene['fields'].items() if v.get('source')=='intent:literal'})
                rc,compiled=cli('compile','-','--delivery','--require-coordination',data=scene)
                self.assertEqual(rc,0,compiled.get('issues'))
                self.assertIn(action,compiled['prompt'])

    def test_unresolved_abstract_wait_remains_literal_without_gate(self):
        rc,scene=cli('create','女生在公园等待奇迹，全身','--scene-only')
        self.assertEqual(rc,0,scene.get('error'))
        self.assertNotEqual(scene['fields'].get('subjects.a.action',{}).get('value'),'等待奇迹')
        rc,compiled=cli('compile','-','--delivery','--require-coordination',data=scene)
        self.assertEqual(rc,0,compiled.get('issues'))
        self.assertIn('等待奇迹',compiled['prompt'])
