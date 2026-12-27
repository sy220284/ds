"""New-user entry points are exercised via CLI, not private constructors."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class OnboardingTests(unittest.TestCase):
    def cli(self, *args, data=None):
        p = subprocess.run([sys.executable, '-m', 'ds', *args], cwd=ROOT,
                           input=json.dumps(data, ensure_ascii=False) if data is not None else None,
                           text=True, capture_output=True)
        return p, json.loads(p.stdout) if p.stdout.lstrip().startswith(('{','[')) else p.stdout

    def test_help_points_to_start(self):
        p, text = self.cli('--help')
        self.assertEqual(p.returncode, 0)
        self.assertIn('ds start', text)
        self.assertIn('新手', text)

    def test_unknown_brief_gives_copyable_structure(self):
        p, error = self.cli('draft', '-', '--json', data={'subject':'回眸女生'})
        self.assertEqual(p.returncode, 2)
        self.assertEqual(error['error']['code'], 'draft_unknown_key')
        example = error['error']['details']['example']
        self.assertIn('goal', example)
        self.assertIn('subjects', example)
        self.assertIn('fields', example)
        p, draft = self.cli('draft', '-', '--json', data=example)
        self.assertEqual(p.returncode, 0, draft)

    def test_start_guide_and_full_spiral_journey(self):
        p, guide = self.cli('start', '--json')
        self.assertEqual(p.returncode, 0, guide)
        self.assertIn('steps', guide)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            for name in ('brief', 'params', 'selections'):
                p, example = self.cli('start', '--example', name)
                self.assertEqual(p.returncode, 0, example)
                (path/(name+'.json')).write_text(json.dumps(example,ensure_ascii=False))
            p, draft = self.cli('draft', str(path/'brief.json'), '--scene-only')
            self.assertEqual(p.returncode, 0, draft)
            (path/'scene.json').write_text(json.dumps(draft))
            p, selected = self.cli('assets', 'compose', str(path/'scene.json'), '--selections', str(path/'selections.json'))
            self.assertEqual(p.returncode, 0, selected)
            (path/'selected.json').write_text(json.dumps(selected))
            p, preview = self.cli('template', 'preview', str(path/'selected.json'), 'open-curve-stair-close', '--params', str(path/'params.json'))
            self.assertEqual(p.returncode, 0, preview)
            p, scene = self.cli('template', 'apply', str(path/'selected.json'), 'open-curve-stair-close', '--params', str(path/'params.json'))
            self.assertEqual(p.returncode, 0, scene)
            (path/'ready.json').write_text(json.dumps(scene))
            p, result = self.cli('validate', str(path/'ready.json'), '--strict', '--json')
            self.assertEqual(p.returncode, 0, result)
            p, prompt = self.cli('compile', str(path/'ready.json'))
            self.assertEqual(p.returncode, 0, prompt)
            self.assertIn('螺旋楼梯', prompt)
            self.assertIn('镜头', prompt)
            self.assertNotIn('unknown', prompt)

    def test_blocking_error_supplies_all_nested_levels(self):
        brief = {'profile':'portrait','goal':'旋梯回眸','subjects':['a'],'fields':{},
                 'production':{'blocking':{'objects':{'stair':'螺旋楼梯'},'actors':{'a':{'support':'stair'}}}}}
        p, error = self.cli('draft', '-', '--json', data=brief)
        self.assertEqual(p.returncode, 2)
        text = json.dumps(error, ensure_ascii=False)
        self.assertIn('object:stair', text)
        self.assertIn('weight', text)
        self.assertIn('kind', text)
        self.assertIn('ds start', text)


    def test_plain_start_and_global_json_remain_separate(self):
        p, text = self.cli('start')
        self.assertEqual(p.returncode, 0)
        self.assertIsInstance(text, str)
        self.assertIn('ds draft', text)
        self.assertIn('12%', text)
        p, guide = self.cli('--json', 'start')
        self.assertEqual(p.returncode, 0)
        self.assertEqual(guide['scope'], 'single_frame_prompt_only')
        p, error = self.cli()
        self.assertEqual(p.returncode, 2)
        self.assertIn('ds start', error['error']['message'])

    def test_missing_template_object_suggests_complete_structure(self):
        p, brief = self.cli('start', '--example', 'brief')
        brief.pop('production')
        p, scene = self.cli('draft', '-', '--scene-only', data=brief)
        self.assertEqual(p.returncode, 0, scene)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'scene.json'
            path.write_text(json.dumps(scene))
            p, error = self.cli('template', 'preview', str(path), 'spiral-stair-scale', '--params', '-',
                                data={'actor':'a','stair':'stair'})
            self.assertEqual(p.returncode, 2)
            self.assertEqual(error['error']['code'], 'template_binding')
            self.assertIn('object:stair', error['error']['message'])
            self.assertIn('weight', error['error']['message'])

if __name__ == '__main__': unittest.main()
