"""Regressions for explicit single-frame contact and object state conflicts."""
import json
from pathlib import Path
import unittest

from test_method_cli import run
from ds.timeline_contract import validate_timeline

ROOT = Path(__file__).resolve().parents[1]


def scene():
    s = json.loads((ROOT / 'examples/single-frame/body-contacts.json').read_text())
    s['goal'] = '窗边单人，观察这一瞬间明确的身体接触与道具状态。'
    s['production']['blocking']['actors']['a'] = {'phase': 'hold'}
    s['fields']['subjects.a.pose']['value'] = '在椅子上坐稳'
    s['fields']['subjects.a.gaze']['value'] = '看向窗外'
    return s


def contact(part, target, mode='grip', **details):
    return {'part': part, 'target': target, 'mode': mode, **details}


def compile_handoff(s):
    return run('compile', '-', '--delivery', '--require-coordination', '--handoff', '--json',
               data=json.dumps(s, ensure_ascii=False))


class R11ContactContracts(unittest.TestCase):
    def blocked(self, s, expected):
        code, result = compile_handoff(s)
        self.assertEqual(code, 2, result)
        self.assertEqual(result['prompt_scope'], 'blocked')
        self.assertIsNone(result['prompt'])
        self.assertIn(expected, {row['code'] for row in result['issues']})
        return result

    def admitted(self, s):
        code, result = compile_handoff(s)
        self.assertEqual(code, 0, result)
        self.assertEqual(result['prompt_scope'], 'delivery_admitted')
        return result['prompt']

    def test_finger_grips_cannot_belong_to_forearm(self):
        for grip in ('precision', 'edge_pinch', 'palm_cradle', 'handle_wrap',
                     'hanging_carry', 'fingertip_press'):
            with self.subTest(grip=grip):
                s = scene()
                s['production']['blocking']['actors']['a']['contacts'] = [
                    contact('right_forearm', 'object:cup', grip=grip)
                ]
                self.blocked(s, 'BODY_CONTACT_GRIP_RELATION')

    def test_precision_hand_and_forearm_embrace_still_usable(self):
        s = scene()
        s['production']['blocking']['actors']['a']['contacts'] = [
            contact('right_hand', 'object:cup', grip='precision'),
            contact('left_forearm', 'object:book', grip='forearm_embrace'),
        ]
        prompt = self.admitted(s)
        self.assertIn('指尖精细握持', prompt)
        self.assertIn('前臂环抱', prompt)

    def test_interlaced_target_hand_cannot_independently_grip_other_object(self):
        for side, opposite in (('left', 'right'), ('right', 'left')):
            with self.subTest(side=side):
                s = scene()
                s['production']['blocking']['actors']['a']['contacts'] = [
                    contact(f'{side}_hand', f'body:a:{opposite}_hand', grip='interlaced'),
                    contact(f'{opposite}_hand', 'object:cup', grip='precision'),
                ]
                result = self.blocked(s, 'BODY_CONTACT_GRIP_RELATION')
                self.assertTrue(any(row['path'].endswith('.grip') for row in result['issues']))

    def test_reciprocal_interlacing_and_non_grasp_touch_are_allowed(self):
        for other in (contact('right_hand', 'body:a:left_hand', grip='interlaced'),
                      contact('right_hand', 'object:cup', mode='touch')):
            with self.subTest(other=other):
                s = scene()
                s['production']['blocking']['actors']['a']['contacts'] = [
                    contact('left_hand', 'body:a:right_hand', grip='interlaced'), other
                ]
                self.assertIn('双手手指交扣', self.admitted(s))

    def test_single_interlaced_record_does_not_infer_reciprocal_grip(self):
        s = scene()
        s['production']['blocking']['actors']['a']['contacts'] = [
            contact('left_hand', 'body:a:right_hand', grip='interlaced')
        ]
        self.assertIn('双手手指交扣', self.admitted(s))

    def _stages(self, umbrella_phase, open_phase, *, same_target=True):
        s = scene()
        blocking = s['production']['blocking']
        blocking['objects'].update(umbrella={'kind':'prop', 'label':'雨伞'},
                                   case={'kind':'prop', 'label':'收纳袋'})
        blocking['frame_action'] = {'subject':'a', 'action':'umbrella_close',
                                    'phase':umbrella_phase, 'target':'object:umbrella'}
        s['fields']['subjects.a.action'] = {
            'status': 'specified',
            'value': {'action_stage': {'action':'open_close', 'phase':open_phase,
                                       'target':'object:umbrella' if same_target else 'object:case'}}}
        return s

    def test_different_action_families_same_object_conflicting_open_state(self):
        for umbrella_phase, open_phase in (('secured','open'), ('fasten_strap','opening'),
                                            ('secured','closing'), ('collapse','closed')):
            with self.subTest(umbrella_phase=umbrella_phase, open_phase=open_phase):
                self.blocked(self._stages(umbrella_phase, open_phase), 'ACTION_STAGE_CONFLICT')

    def test_same_open_state_and_distinct_objects_remain_valid(self):
        self.admitted(self._stages('secured','closed'))
        self.admitted(self._stages('secured','open', same_target=False))

    def test_independent_declared_parts_keep_separate_open_states(self):
        s = self._stages('secured','open', same_target=False)
        s['production']['blocking']['objects']['case']['part_of'] = 'object:umbrella'
        self.admitted(s)

    def test_timeline_handheld_without_holder_invalid_without_blocking(self):
        for state in ('in_hand', '手持'):
            with self.subTest(state=state):
                s = scene()
                s['production'] = {'timeline': {'props': {'cup': {'holder': None, 'state':state}}}}
                self.blocked(s, 'PRODUCTION_HOLDER_CONTACT_CONFLICT')
                self.assertIn('PRODUCTION_HOLDER_CONTACT_CONFLICT', {row['code'] for row in validate_timeline(s)})

    def test_unheld_prop_or_valid_holder_in_timeline_allowed(self):
        for record in ({'holder':None, 'state':'在桌上'}, {'holder':'a','state':'in_hand'}):
            with self.subTest(record=record):
                s = scene()
                s['production'] = {'timeline': {'props': {'cup':record}}}
                self.admitted(s)


if __name__ == '__main__':
    unittest.main()
