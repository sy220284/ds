"""Failing CLI responses do not mirror unbounded authored source data."""
import hashlib
import json
import unittest
from pathlib import Path

from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]


def sample():
    return json.loads((ROOT / 'examples/01-portrait.json').read_text())


class BoundedDiagnosticTests(unittest.TestCase):
    def test_failed_compile_omits_normalized_source_by_default(self):
        spec = sample()
        spec['goal'] = 'x' * 5_000_000
        del spec['fields']['scene']
        payload = json.dumps(spec, ensure_ascii=False)
        for flags in (('--json',), ()):
            with self.subTest(flags=flags):
                proc = run_cli('compile', '-', *flags, data=payload)
                self.assertEqual(proc.returncode, 2)
                output = proc.stdout if flags else proc.stderr
                self.assertLess(len(output.encode()), 64 * 1024)
                result = json.loads(output)
                self.assertIsNone(result['scene'])
                self.assertIsNone(result['prompt'])
                self.assertTrue(any(i['code'] == 'MISSING_REQUIRED' and i['path'] == 'scene'
                                    for i in result['issues']))
                self.assertEqual(result['source_trace']['status'], 'omitted')
                self.assertEqual(result['source_trace']['sha256'], hashlib.sha256(
                    json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest())

    def test_explicit_failure_source_compatibility(self):
        spec = sample()
        del spec['fields']['scene']
        proc = run_cli('compile', '-', '--json', '--include-source', data=json.dumps(spec))
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(json.loads(proc.stdout)['scene']['goal'], spec['goal'])

    def test_failed_handoff_and_duplicate_key_are_bounded(self):
        spec = sample()
        spec['fields']['subjects.a.clothing']['value'] = '衣' * 100_000
        del spec['fields']['scene']
        p = run_cli('compile', '-', '--handoff', '--json', data=json.dumps(spec))
        self.assertEqual(p.returncode, 2)
        self.assertLess(len(p.stdout.encode()), 64 * 1024)
        r = json.loads(p.stdout)
        self.assertEqual(r['status'], 'blocked')
        self.assertIsNone(r['prompt'])
        self.assertTrue(r['diagnostic_projection']['truncated'])
        self.assertTrue(any(i['code'] == 'MISSING_REQUIRED' for i in r['issues']))
        key = 'x' * 100_000
        p = run_cli('validate', '-', '--json', data='{"'+key+'":1,"'+key+'":2}')
        self.assertEqual(p.returncode, 2)
        self.assertLess(len(p.stdout.encode()), 64 * 1024)
        r = json.loads(p.stdout)
        self.assertEqual(r['error']['code'], 'invalid_json')
        self.assertIn('duplicate key', r['error']['message'])
        self.assertTrue(r['diagnostic_projection']['truncated'])

    def test_success_preserves_long_prompt_and_scene(self):
        spec = sample()
        spec['fields']['material']['value'] = '保留纹理' * 20_000
        p = run_cli('compile', '-', '--json', data=json.dumps(spec))
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertIn(spec['fields']['material']['value'], r['prompt'])
        self.assertEqual(r['scene']['fields']['material'], spec['fields']['material'])
        self.assertNotIn('diagnostic_projection', r)

    def test_manifest_unspecified_reason(self):
        p = run_cli('manifest', 'examples/02-scene.json', '--json')
        self.assertEqual(p.returncode, 0)
        r = json.loads(p.stdout)
        self.assertEqual(r['status'], 'unspecified')
        self.assertEqual(r['slots'], [])
        self.assertIn('production.delivery', r['reason']['path'])
        self.assertIn('draft', ''.join(r['reason']['next_commands']))

    def test_validate_summary_deduplicates_shared_issue(self):
        spec = sample()
        spec['profile'] = 'wrong'
        p = run_cli('validate', '-', '--json', '--summary', '--strict', '--require-coordination', data=json.dumps(spec))
        self.assertEqual(p.returncode, 2)
        r = json.loads(p.stdout)
        self.assertEqual(r['view'], 'summary')
        self.assertEqual(r['issues'][0]['code'], 'INVALID_PROFILE')
        self.assertEqual(r['coordination_status'], 'blocked')
        for name in ('prompt', 'lighting-report', 'layout-map', 'camera-report'):
            self.assertFalse(r['capabilities'][name]['ready'])
            self.assertEqual(r['capabilities'][name]['issue_refs'], ['issue-1'])
        self.assertEqual(r['issues'][0]['id'], 'issue-1')
        self.assertIn('--strict', r['full_command'])
        self.assertIn('--require-coordination', r['full_command'])

    def test_large_failure_keeps_envelope_and_valid_refs(self):
        spec = sample()
        for i in range(100):
            spec['fields'][f"unknown-{i}-" + '长' * 300] = {'status':'specified','value': 'x'}
        p = run_cli('compile', '-', '--json', data=json.dumps(spec,ensure_ascii=False))
        self.assertEqual(p.returncode, 2)
        r = json.loads(p.stdout)
        self.assertLessEqual(len(p.stdout.encode()), 64*1024)
        self.assertIsNone(r['scene'])
        self.assertIn('coverage', r)
        self.assertEqual(r['source_trace']['hash_basis'], 'canonical_input_json_utf8')
        self.assertTrue(r['diagnostic_projection']['truncated'])
        p = run_cli('validate','-', '--summary','--json',data=json.dumps(spec,ensure_ascii=False))
        self.assertEqual(p.returncode, 2)
        r = json.loads(p.stdout)
        self.assertLessEqual(len(p.stdout.encode()), 64*1024)
        self.assertEqual(r['view'],'summary')
        self.assertIn('full_command',r)
        self.assertIn('capabilities',r)
        self.assertIn('validation_issue_refs',r)
        p = run_cli('compile', '-', '--handoff', '--json', data=json.dumps(spec,ensure_ascii=False))
        h = json.loads(p.stdout)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(h['source_hash_basis'], 'canonical_input_json_utf8')
        self.assertFalse(h['backend_called'])
        self.assertEqual(h['actual_image'], 'not_inspected')
        ids = {i['id'] for i in r['issues'] if 'id' in i}
        def check(x):
            if isinstance(x,dict):
                for k,v in x.items():
                    if k in {'issue_refs','validation_issue_refs'}:
                        self.assertLessEqual(set(v), ids)
                    else:
                        check(v)
            elif isinstance(x,list):
                for v in x: check(v)
        check(r)

    def test_distinct_actor_diagnostics_preserved(self):
        from ds.diagnostic_output import validation_summary
        template = {'severity':'warning','code':'HARMONY_PROP_DUTY_REVIEW','path':'production.blocking',
                    'message':'待复核持物职责'}
        report = {'ok':True,'issues':[{**template,'actor':'a','props':['one','two']},
                                    {**template,'actor':'b','props':['three','four']}],
                  'capabilities':{}}
        summary = validation_summary(report)
        self.assertEqual([i['actor'] for i in summary['issues']], ['a','b'])
        self.assertEqual(summary['validation_issue_refs'], ['issue-1','issue-2'])

        spec = sample()
        spec['production'] = {'blocking': {'objects': {n: {'kind':'prop','label':n} for n in ('one','two','three','four')},
            'actors': {'a':{'hands':{'left':'object:one','right':'object:two'}},
                       'b':{'hands':{'left':'object:three','right':'object:four'}}}}}
        p = run_cli('validate','-','--delivery','--summary','--json',data=json.dumps(spec))
        self.assertEqual(p.returncode, 0, p.stdout)
        summary = json.loads(p.stdout)
        warnings = [i for i in summary['issues'] if i['code'] == 'HARMONY_PROP_DUTY_REVIEW']
        self.assertEqual({i['actor'] for i in warnings}, {'a','b'})
        self.assertTrue(all(i['id'] in summary['validation_issue_refs'] for i in warnings))
