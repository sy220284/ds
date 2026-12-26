"""Only omitted-person portrait drafts seed one unnamed role, never other inputs."""
import json
from pathlib import Path
import tempfile
import unittest

from ds.draft import build_draft
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def actors(scene):
    return {path.split('.')[1] for path in scene['fields'] if path.startswith('subjects.')}


class SinglePortraitDefault(unittest.TestCase):
    def test_schema_and_default_portrait_draft(self):
        code, result = run('schema', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(result.get('draft_subject_defaults'), {
            'portrait': ['a'], 'scene': [], 'product': [],
        })
        brief = {'goal': '一张独立人物肖像', 'profile': 'portrait',
                 'prepare': ['subjects.a.mouth_expression']}
        code, result = run('draft', '-', '--json', data=json.dumps(brief))
        self.assertEqual(code, 0, result)
        self.assertFalse(result['ready'])
        self.assertEqual(actors(result['scene']), {'a'})
        self.assertEqual(result['scene']['fields']['subjects.a.appearance']['value'], '20岁女性')
        self.assertEqual(result['scene']['fields']['subjects.a.mouth_expression'], {'status': 'unknown', 'value': None})
        self.assertNotIn('interaction', result['scene']['fields'])
        self.assertNotIn('subjects', result['coverage']['missing'])

    def test_existing_people_and_alias_precede_default(self):
        for profile, ids in [('portrait', ['x']), ('portrait', ['x','y','z']), ('scene', ['x']), ('product', ['x'])]:
            with self.subTest(profile=profile, ids=ids):
                brief = {'goal': '按名单起稿', 'profile': profile, 'subjects': ids}
                self.assertEqual(actors(build_draft(brief)['scene']), set(ids))
        entry = {'value': '虚构人物', 'status': 'specified'}
        for path in ('subjects.x.appearance','character.appearance'):
            result = build_draft({'goal':'按已写人物起稿','profile':'portrait','fields':{path:entry}})
            self.assertNotIn('subjects.a.appearance',result['scene']['fields'])
            self.assertEqual(result['scene']['fields'][path],entry)

    def test_scene_product_empty_and_null_differ_from_omission(self):
        for profile in ('scene','product'):
            self.assertEqual(actors(build_draft({'goal':'只表现物与空间','profile':profile})['scene']),set())
        brief = {'goal':'空名单不代填','profile':'portrait','subjects':[]}
        code, result = run('draft','-','--json',data=json.dumps(brief))
        self.assertEqual(code,0,result)
        self.assertEqual(actors(result['scene']),set())
        self.assertIn('subjects',result['coverage']['missing'])
        brief['subjects'] = None
        code, result = run('draft','-','--json',data=json.dumps(brief))
        self.assertEqual(code,2,result)
        self.assertEqual(result['error']['code'],'draft_invalid_subjects')

    def test_second_pass_assets_preserve_explicit_empty_cast(self):
        with tempfile.TemporaryDirectory() as directory:
            selection = Path(directory)/'choices.json'
            selection.write_text(json.dumps({'selections':[{'id':'palette-mist-brown-muted'}]}))
            for supplied, expected in (({}, {'a'}), ({'subjects': []}, set())):
                brief = {'goal':'只搭配色，不改人物','profile':'portrait', **supplied}
                code, result = run('draft','-','--assets',str(selection),'--json',data=json.dumps(brief))
                self.assertEqual(code,0,result)
                self.assertEqual(actors(result['scene']),expected)
                self.assertEqual(result['scene']['fields']['palette']['source'],'asset:palette-mist-brown-muted')

    def test_existing_single_and_double_fixtures_compile_and_fork_exact_cast(self):
        for filename, expected in [('00-portrait-single.json', {'a'}), ('01-portrait.json', {'a','b'})]:
            with self.subTest(filename=filename):
                path = ROOT/'examples'/filename
                code, checked = run('validate', str(path), '--strict', '--json')
                self.assertEqual(code, 0, checked)
                code, compiled = run('compile', str(path), '--json')
                self.assertEqual(code, 0, compiled)
                self.assertEqual(actors(compiled['scene']), expected)
                code, forked = run('round', str(path), '--goal', '独立新画面', '--json')
                self.assertEqual(code, 0, forked)
                self.assertEqual(actors(forked), expected)
        # Compile itself never synthesizes the draft actor.
        empty = {'schema_version':1,'profile':'portrait','goal':'缺少人物','fields':{}}
        code, compiled = run('compile','-','--json',data=json.dumps(empty))
        self.assertEqual(code,2,compiled)
        self.assertIsNone(compiled['scene'])
        self.assertEqual(compiled['source_trace']['status'], 'omitted')
        code, explicit = run('compile','-','--json','--include-source',data=json.dumps(empty))
        self.assertEqual(code,2,explicit)
        self.assertEqual(actors(explicit['scene']),set())
