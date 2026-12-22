from copy import deepcopy
import json
from pathlib import Path
import unittest
from ds.assets import AssetError, apply_asset, load_asset_catalog
from ds.compiler import compile_scene
from ds.series import audit_series
from test_method_cli import run
ROOT=Path(__file__).resolve().parents[1]
SOURCE='curated-emotion-beats-v2'

def base():
    scene=json.loads((ROOT/'examples/01-portrait.json').read_text())
    scene['fields']['subjects.a.expression']={'status':'specified','value':'自然放松'}
    scene['fields']['subjects.a.gaze']={'status':'specified','value':{'target':'subject:b'}}
    return scene

class EmotionBeatsRound6(unittest.TestCase):
    def setUp(self):
        self.catalog=load_asset_catalog()
        self.rows=[r for r in self.catalog['assets'] if r['provenance'].get('source_id')==SOURCE]

    def test_eight_distinct_choices_have_different_visible_cues(self):
        self.assertEqual(len(self.rows),8)
        self.assertEqual(len({r['value']['description'] for r in self.rows}),8)
        for tag in ('欣喜期待','意外追问','低落克制','含笑'):
            code,rows=run('assets','list','--tag','反应瞬间','--query',tag,'--json')
            self.assertEqual(code,0,rows)
            self.assertEqual(len(rows),2)
        for r in self.rows:
            self.assertEqual(r['target'],'subjects.{subject}.expression')
            self.assertFalse(r.get('patches'))
            self.assertNotIn('target',r['value'])
            self.assertNotIn('lids',r['value']) # no forced eye opening or gaze direction

    def test_only_authored_expression_changes_at_cli_and_full_compact_output(self):
        self.assertEqual(len(self.rows),8)
        scene=base(); before=deepcopy(scene)
        for r in self.rows:
            code,out=run('assets','apply','-',r['id'],'--subject','a','--json',data=json.dumps(scene))
            self.assertEqual(code,0,out)
            changed={p for p in out['fields'] if out['fields'][p]!=scene['fields'].get(p)}
            self.assertEqual(changed,{'subjects.a.expression'})
            self.assertEqual(out.get('production'),scene.get('production'))
            for mode in ('full','compact'):
                code,compiled=run('compile','-','--prompt-style',mode,'--json',data=json.dumps(out))
                self.assertEqual(code,0,compiled)
                self.assertIn(r['value']['description'].rstrip('。'),compiled['prompt'])
                self.assertNotIn('teeth_visible',compiled['prompt'])
            self.assertEqual(out['fields']['subjects.a.gaze'],before['fields']['subjects.a.gaze'])
        self.assertEqual(scene,before)

    def test_lock_and_typed_mouth_conflict_fail_atomically(self):
        scene=base(); scene['fields']['subjects.a.expression']['locked']=True
        before=deepcopy(scene)
        with self.assertRaises(AssetError) as locked:
            apply_asset(scene,'emotion-beat-surprise-question',subject='a',catalog=self.catalog)
        self.assertEqual(locked.exception.code,'asset_locked_field')
        self.assertEqual(scene,before)
        scene=base()
        scene['fields']['subjects.a.mouth_expression']={'status':'specified','value':{'state':'closed'}}
        before=deepcopy(scene)
        with self.assertRaises(AssetError) as e:
            apply_asset(scene,'emotion-beat-surprise-question',subject='a',catalog=self.catalog)
        self.assertEqual(e.exception.code,'asset_invalid_output')
        self.assertEqual(scene,before)

    def test_different_prose_is_not_claimed_as_verified_visual_variety(self):
        a=apply_asset(base(),'emotion-beat-anticipation-first',subject='a',catalog=self.catalog)
        b=apply_asset(base(),'emotion-beat-anticipation-answer',subject='a',catalog=self.catalog)
        report=audit_series([a,b])
        self.assertTrue(report['ok'],report)
        performance=report['facial_performance']
        self.assertEqual(performance['actual_image'],'not_inspected')
        self.assertEqual(performance['pairs'][0]['classification'],'unconfirmed_change')

    def test_cropped_face_warns_and_never_auto_changes_the_composition(self):
        scene=apply_asset(base(),'emotion-beat-smile-downcast',subject='a',catalog=self.catalog)
        scene['fields']['framing']['value']={'shot':'近景','excluded':['face']}
        before=deepcopy(scene)
        report=audit_series([scene,scene])
        self.assertTrue(report['ok'],report)
        self.assertTrue(any(w['code']=='FACIAL_FACE_EXCLUDED'
                            for f in report['facial_performance']['frames'] for w in f['warnings']))
        self.assertEqual(scene,before)
