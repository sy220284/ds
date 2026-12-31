"""New-user entry points are exercised via CLI, not private constructors."""
import json
from importlib.util import find_spec
import shlex
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_series_receipt import png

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
            # Execute the tutorial's actual delivery block, not a separate preview
            # command reconstructed in the test. Only ds CLI commands are allowed.
            section = (ROOT/'docs/first-task.md').read_text(encoding='utf-8').split(
                '## 3. 校验、导出、交接', 1)[1]
            block = '\n'.join(re.findall(r'```sh\n(.*?)```', section, re.S))
            can_review = find_spec('PIL') is not None
            if can_review:
                # Synthetic metadata fixture only, never evidence of visual quality.
                (path/'actual.png').write_bytes(png(size=(900, 1200)))
            delivered = review_planned = review_checked = False
            for line in block.strip().splitlines():
                if not line.strip():
                    continue
                argv = shlex.split(line)
                self.assertEqual(argv[:3], ['python', '-m', 'ds'])
                args = argv[3:]
                destination = None
                if '>' in args:
                    index = args.index('>')
                    destination = path/args[index+1]
                    args = args[:index]
                if args[0] == 'frame-review' and not can_review:
                    continue
                args = [str(path/arg) if arg.endswith(('.json', '.png')) else arg for arg in args]
                p, result = self.cli(*args)
                if destination:
                    destination.write_text(p.stdout, encoding='utf-8')
                if args[0] == 'compile':
                    self.assertEqual(p.returncode, 0, result)
                    self.assertIsInstance(result, dict, '教程不能将规格预览当作正式投送')
                    self.assertEqual(result['prompt_scope'], 'delivery_admitted')
                    handoff = json.loads((path/'handoff.json').read_text(encoding='utf-8'))
                    self.assertEqual(handoff['prompt_scope'], 'delivery_admitted')
                    self.assertEqual(handoff['coordination_status'], 'ready')
                    self.assertIn('螺旋楼梯', handoff['prompt'])
                    self.assertIn('镜头', handoff['prompt'])
                    self.assertNotIn('unknown', handoff['prompt'])
                    delivered = True
                elif args[0] == 'frame-review' and '--strict-production' in args:
                    self.assertEqual(p.returncode, 2, result)
                    self.assertFalse(result['production_ready'])
                    self.assertFalse(result['artifact_delivery_ready'])
                    self.assertEqual(result['observation_binding'], 'local_digest_match')
                    review_checked = True
                elif args[0] == 'frame-review':
                    self.assertEqual(p.returncode, 0, result)
                    self.assertTrue(result['media_read'])
                    self.assertFalse(result['pixel_analysis'])
                    self.assertEqual(result['observation_template']['artifact_sha256'],
                                     result['artifact']['sha256'])
                    (path/'observations.json').write_text(
                        json.dumps(result['observation_template']), encoding='utf-8')
                    review_planned = True
                else:
                    self.assertEqual(p.returncode, 0, result)
            self.assertTrue(delivered)
            if can_review:
                self.assertTrue(review_planned)
                self.assertTrue(review_checked)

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
        self.assertIn('ds confirm-intent scene.json --accept-prose --out confirmed.json', text)
        self.assertIn('pip install ".[review]"', text)
        self.assertIn('仅规格预览', text)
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
