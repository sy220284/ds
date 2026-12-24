"""Same-frame detached prop ownership across all action stage origins."""
import json
import unittest

from test_compiler import add_subject, field, make_scene
from test_method_cli import run


def scene():
    base = make_scene('portrait')
    add_subject(base, 'a')
    base['production'] = {'blocking': {'objects': {
        'jar': {'kind': 'prop', 'label': '陶罐'},
        'lid': {'kind': 'prop', 'label': '罐盖', 'part_of': 'object:jar'},
        'knob': {'kind': 'prop', 'label': '盖上把钮', 'part_of': 'object:lid'},
        'handle': {'kind': 'prop', 'label': '罐身把手', 'part_of': 'object:jar'},
        'other': {'kind': 'prop', 'label': '另一个罐子'},
    }, 'actors': {}}}
    return base


def separated():
    return {'action': 'jar_open', 'phase': 'separated', 'target': 'object:jar', 'part': 'object:lid'}


def compile_(base):
    return run('compile', '-', '--delivery', '--json', data=json.dumps(base, ensure_ascii=False))


class DetachedStageContactOwnership(unittest.TestCase):
    def test_detached_part_cannot_belong_to_another_prop(self):
        base = scene()
        blocking = base['production']['blocking']
        blocking['actors']['a'] = {'action_stage': separated(),
                                   'hands': {'left': 'object:jar', 'right': 'object:lid'}}
        blocking['objects']['lid']['part_of'] = 'object:other'
        code, result = compile_(base)
        self.assertEqual(code, 2, result)
        self.assertIsNone(result['prompt'])
        issue = next(row for row in result['issues'] if row['code'] == 'ACTION_STAGE_PART_OWNER_CONFLICT')
        self.assertEqual(issue['path'], 'production.blocking.actors.a.action_stage.part')
        self.assertIn('production.blocking.objects.lid.part_of', issue['related_paths'])

    def test_independent_or_explicitly_nested_lid_is_allowed(self):
        for parent in (None, 'object:jar', 'object:handle'):
            with self.subTest(parent=parent):
                base = scene()
                blocking = base['production']['blocking']
                blocking['actors']['a'] = {'action_stage': separated(),
                                           'hands': {'left': 'object:handle', 'right': 'object:knob'}}
                if parent is None:
                    blocking['objects']['lid'].pop('part_of')
                else:
                    blocking['objects']['lid']['part_of'] = parent
                code, result = compile_(base)
                self.assertEqual(code, 0, result)
                self.assertIn('盖已经离开罐口', result['prompt'])

    def test_detached_components_do_not_count_as_contacts_on_jar_for_other_stage(self):
        for origin in ('actor', 'frame', 'field'):
            for contact in ('object:lid', 'object:knob'):
                with self.subTest(origin=origin, contact=contact):
                    base = scene()
                    add_subject(base,'b')
                    base['fields']['interaction'] = field('两位人物在同一场景内')
                    blocking = base['production']['blocking']
                    blocking['actors']['a'] = {'action_stage': {'action':'prop_lift','phase':'held','target':'object:jar'},
                                               'hands': {'left': contact, 'right': contact}}
                    if origin == 'actor':
                        blocking['actors']['b'] = {'action_stage': separated()}
                    elif origin == 'frame':
                        blocking['frame_action'] = {**separated(), 'subject': 'b'}
                    else:
                        base['fields']['subjects.b.action'] = field({'action_stage': separated()})
                    code, result = compile_(base)
                    self.assertEqual(code, 2, result)
                    self.assertIsNone(result['prompt'])
                    issue = next(row for row in result['issues'] if row['code']=='ACTION_STAGE_HAND_CONTACT_CONFLICT')
                    self.assertEqual(issue['subject'],'a')
                    self.assertEqual(issue['target'],'object:jar')
                    self.assertEqual(set(issue['related_paths']), {
                        'production.blocking.actors.a.hands.left', 'production.blocking.actors.a.hands.right'})

    def test_detached_lid_itself_and_still_attached_handle_remain_valid_targets(self):
        for target, contact in [('object:lid','object:knob'),('object:jar','object:handle')]:
            with self.subTest(target=target):
                base = scene()
                add_subject(base,'b')
                base['fields']['interaction'] = field('两位人物在同一场景内')
                blocking = base['production']['blocking']
                blocking['actors']['a'] = {'action_stage': {'action':'prop_lift','phase':'held','target':target},
                                           'hands': {'left': contact,'right': contact}}
                base['fields']['subjects.b.action'] = field({'action_stage': separated()})
                code, result = compile_(base)
                self.assertEqual(code,0,result)
                self.assertIn('被双手持稳',result['prompt'])
