"""Nine opt-in physiology combinations use existing asset composition."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.assets import AssetError, apply_asset, apply_assets, expand_preset, load_asset_catalog
from ds.compiler import compile_scene
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]
_SOURCE='curated-physiology-presets-v1'


def scene():
    sample=json.loads((ROOT/'examples/01-portrait.json').read_text(encoding='utf-8'))
    sample['fields']['subjects.a.gaze']['value']={'target':'subject:b'}
    return sample


def builtins():
    data=load_asset_catalog()
    return data,[row for row in data['presets'] if row.get('provenance',{}).get('source_id')==_SOURCE]


class PhysiologyPresets(unittest.TestCase):
    def test_nine_orthogonal_combinations_compile_as_one_actor_and_three_channels(self):
        catalog, presets=builtins()
        self.assertEqual(len(presets),9)
        rows={asset['id']:asset for asset in catalog['assets']}
        base=scene(); original=deepcopy(base)
        signatures=set()
        for preset in presets:
            with self.subTest(preset=preset['id']):
                expanded=expand_preset(catalog,preset['id'],subject='a')
                self.assertEqual(len(expanded),3)
                self.assertTrue(all(choice['subject']=='a' for choice in expanded))
                channels=set()
                for choice in expanded:
                    asset=rows[choice['id']]
                    self.assertEqual(asset['target'],'subjects.{subject}.physiology')
                    self.assertEqual(len(asset['value']['channels']),1)
                    channels.update(asset['value']['channels'])
                self.assertEqual(len(channels),3)
                signatures.add(frozenset(channels))
                applied=apply_asset(base,preset['id'],subject='a',catalog=catalog)
                self.assertEqual(base,original)
                self.assertEqual(applied['fields'].keys()-base['fields'].keys(),{'subjects.a.physiology'})
                self.assertEqual({k:v for k,v in applied['fields'].items() if k!='subjects.a.physiology'},base['fields'])
                field=applied['fields']['subjects.a.physiology']
                self.assertEqual(set(field['value']['channels']),channels)
                compiled=compile_scene(applied,strict=True)
                self.assertTrue(compiled['ok'],compiled['issues'])
                prefix='physiology-assets:'
                self.assertTrue(field['source'].startswith(prefix))
                sources=json.loads(field['source'][len(prefix):]);self.assertEqual(set(sources),channels)
                self.assertEqual(set(sources.values()),{c['id'] for c in expanded})
                for cue in field['value']['channels'].values():
                    self.assertIn(cue['region'],compiled['prompt'])
                    self.assertIn(cue['cue'],compiled['prompt'])
                for raw in ('physiology-assets:', 'channels：', 'moderate', 'subtle'):
                    self.assertNotIn(raw,compiled['prompt'])
        self.assertEqual(len(signatures),9)

    def test_presets_are_opt_in_and_preserve_independent_existing_cue(self):
        catalog,_=builtins()
        base=scene()
        baseline=compile_scene(base,strict=True)
        self.assertTrue(baseline['ok'],baseline['issues'])
        self.assertNotIn('即时生理状态',baseline['prompt'])
        with_pupil=apply_asset(base,'phys-pupil-mid-balanced',subject='a',catalog=catalog)
        row=with_pupil['fields']['subjects.a.physiology']
        applied=apply_asset(with_pupil,'preset-phys-run-recovery',subject='a',catalog=catalog)
        self.assertEqual(set(applied['fields']['subjects.a.physiology']['value']['channels']),
                         {'pupil','flushing','sweat','breathing'})
        self.assertEqual(applied['fields']['subjects.a.physiology']['value']['channels']['pupil'],
                         row['value']['channels']['pupil'])

    def test_batch_same_channel_rejected_and_authored_lock_is_respected(self):
        catalog,_=builtins()
        base=scene(); original=deepcopy(base)
        with self.assertRaises(AssetError) as failure:
            apply_assets(base,[{'id':'preset-phys-run-recovery','subject':'a'},
                               {'id':'phys-flush-heat-cheeks','subject':'a'}],catalog=catalog)
        self.assertEqual(failure.exception.code,'asset_conflict')
        self.assertEqual(failure.exception.details['channels'],['flushing'])
        self.assertEqual(base,original)
        locked=apply_asset(base,'phys-pupil-mid-balanced',subject='a',catalog=catalog)
        locked['fields']['subjects.a.physiology']['locked']=True
        with self.assertRaises(AssetError) as failure:
            apply_asset(locked,'preset-phys-run-recovery',subject='a',catalog=catalog)
        self.assertEqual(failure.exception.code,'asset_locked_field')
        self.assertEqual(set(locked['fields']['subjects.a.physiology']['value']['channels']),{'pupil'})

    def test_cli_discovers_applies_and_compiles_three_signals_without_retelling(self):
        code,listed=run('assets','list','--dimension','preset','--tag','情境组合','--json')
        self.assertEqual(code,0,listed)
        self.assertEqual(len([r for r in listed if r['id'].startswith('preset-phys-')]),9)
        code,shown=run('assets','show','preset-phys-tear-held','--json')
        self.assertEqual(code,0,shown)
        self.assertEqual(len(shown['selections']),3)
        source=scene()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'selection.json'
            path.write_text(json.dumps({'selections':[{'id':'preset-phys-tear-held','subject':'a'}]}),encoding='utf-8')
            code,applied=run('assets','compose','-','--selections',str(path),'--json',data=json.dumps(source,ensure_ascii=False))
        self.assertEqual(code,0,applied)
        code,output=run('compile','-','--prompt-style','compact','--json',data=json.dumps(applied,ensure_ascii=False))
        self.assertEqual(code,0,output)
        phys=applied['fields']['subjects.a.physiology']['value']['channels']
        self.assertEqual(set(phys),{'tear_film','tremor','swallow'})
        for row in phys.values():
            self.assertIn(row['region'],output['prompt'])
        self.assertNotIn('preset-phys-tear-held',output['prompt'])
        self.assertNotIn('强忍泪',output['prompt'])
        self.assertEqual(output['scene']['fields']['subjects.a.gaze'],source['fields']['subjects.a.gaze'])
