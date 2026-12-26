"""Only selected facial dynamics are applied, using the real built-in assets."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import AssetError, apply_asset, apply_assets, load_asset_catalog
from ds.compiler import compile_scene
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
_ORIGIN = 'curated-facial-dynamics-v1'


def base():
    scene = json.loads((ROOT / 'examples/01-portrait.json').read_text(encoding='utf-8'))
    scene['fields']['subjects.a.expression'] = {'status':'specified','value':'表情自然'}
    scene['fields']['subjects.a.gaze'] = {'status':'specified','value': {'target':'subject:b'}}
    return scene


class FaceExpressionAssets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_asset_catalog()
        cls.records = [row for row in cls.catalog['assets'] if row['provenance'].get('source_id') == _ORIGIN]

    def test_oriented_library_has_distinct_moods_and_independent_axes(self):
        self.assertEqual(len(self.records),87)
        moods = [x for x in self.records if x['target'].endswith('.expression')]
        self.assertEqual(len(moods),55)
        expected = {'温柔','欣喜','好奇','欣赏','俏皮','安心','笃定','惊喜','泪中带笑','强忍笑','欲言又止',
                    '苦笑','逆光微眯','专注转为走神','刻意扑克脸'}
        self.assertLessEqual(expected, {x['name'] for x in moods})
        signatures = {x['value']['description'] for x in moods}
        self.assertEqual(len(signatures),len(moods))
        self.assertGreaterEqual(sum('mouth' not in x['value'] for x in moods),10)
        for leaf in ('gaze_expression','eyelids','brow_expression','cheek_expression','mouth_expression','jaw_expression'):
            self.assertGreaterEqual(sum(row['target'].endswith('.'+leaf) for row in self.records), {'gaze_expression':4,'brow_expression':5,'cheek_expression':3,'jaw_expression':4}.get(leaf,6))
        for row in self.records:
            self.assertFalse(row.get('patches'))
            self.assertNotIn('target',row['value'] if isinstance(row['value'],dict) else {})

    def test_social_subtypes_are_discoverable_including_user_wording(self):
        social = [record for record in self.records if '互动神态' in record['tags']]
        self.assertEqual(len(social),28)
        for label in ('撒娇','害羞','傲娇','欲拒还应','欲拒还迎'):
            code, rows=run('assets','list','--tag','互动神态','--query',label,'--json')
            self.assertEqual(code,0,rows)
            self.assertEqual(len(rows),4, label)
            self.assertEqual(len({record['value']['description'] for record in rows}),4,label)
        self.assertTrue(all(record['target']=='subjects.{subject}.expression' for record in social))
        self.assertTrue(all(set(record.get('bindings',{})) <= set(record.get('binding_defaults',{})) for record in social))

    def test_every_asset_changes_one_field_and_compiles_without_overwriting_gaze_or_identity(self):
        scene = base()
        before = deepcopy(scene)
        for record in self.records:
            with self.subTest(asset=record['id']):
                sample = scene
                if record['id'] == 'eyelid-motion-gentle-closed':
                    sample = deepcopy(scene)
                    sample['fields']['subjects.a.gaze'] = {'status':'not_applicable','value':None}
                result = apply_asset(sample, record['id'], subject='a', catalog=self.catalog)
                target = record['target'].replace('{subject}','a')
                changed = {key for key in sample['fields'].keys() | result['fields'].keys() if
                           sample['fields'].get(key) != result['fields'].get(key)}
                self.assertEqual(changed,{target})
                self.assertEqual(result['fields'][target]['source'],f"asset:{record['id']}")
                self.assertEqual(result['fields']['subjects.a.gaze'],sample['fields']['subjects.a.gaze'])
                self.assertEqual(result['fields']['subjects.a.appearance'],before['fields']['subjects.a.appearance'])
                compiled = compile_scene(result)
                self.assertTrue(compiled['ok'],compiled['issues'])
                for raw in ('teeth_visible','half_open','mouth_expression','gaze_expression'):
                    self.assertNotIn(raw,compiled['prompt'])
        self.assertEqual(scene,before)

    def test_unselected_options_absent_and_a_picked_expression_combines_with_six_leaves(self):
        scene = base()
        before = set(scene['fields'])
        compiled = compile_scene(scene)
        self.assertTrue(compiled['ok'],compiled)
        for leaf in ('gaze_expression','eyelids','brow_expression','cheek_expression','mouth_expression','jaw_expression'):
            self.assertNotIn('subjects.a.'+leaf, compiled['scene']['fields'])
        choices = [{'id':key,'subject':'a'} for key in (
          'emotion-gentle','gaze-tone-warm','eyelid-motion-soft-half','brow-motion-inner-up',
          'cheek-motion-lift','mouth-motion-subtle-closed-smile','jaw-motion-soft-rest',
        )]
        composed = apply_assets(scene,choices,catalog=self.catalog)
        self.assertEqual(len(composed['fields'].keys()-before),6)
        code, out=run('compile','-','--prompt-style','compact','--json',data=json.dumps(composed,ensure_ascii=False))
        self.assertEqual(code,0,out)
        self.assertIn('视线从容停在已确定的落点',out['prompt'])
        self.assertIn('不露齿',out['prompt'])
        self.assertNotIn('half_open',out['prompt'])
        self.assertNotIn('teeth_visible',out['prompt'])
        self.assertEqual(out['scene']['fields']['subjects.a.gaze'],scene['fields']['subjects.a.gaze'])

    def test_selected_closed_eyes_does_not_silently_erase_existing_gaze(self):
        scene = base()
        before = deepcopy(scene)
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,'eyelid-motion-gentle-closed',subject='a',catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_invalid_output')
        self.assertIn('FACE_GAZE_EYELIDS_CONFLICT',{row['code'] for row in failure.exception.details['issues']})
        self.assertEqual(scene,before)

    def test_composite_does_not_override_an_explicit_mouth_conflict(self):
        scene = base()
        before = deepcopy(scene)
        with self.assertRaises(AssetError) as failure:
            apply_assets(scene,[
                {'id':'emotion-tearful-smile','subject':'a'},
                {'id':'mouth-motion-teeth-tiny','subject':'a'},
            ],catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_invalid_output')
        self.assertTrue(any(row['code'].endswith('CONFLICT') for row in failure.exception.details['issues']))
        self.assertEqual(scene,before)

    def test_cli_list_and_apply_without_forced_target(self):
        code, rows=run('assets','list','--dimension','gaze_expression','--tag','面部动态','--json')
        self.assertEqual(code,0,rows)
        self.assertEqual(len(rows),4)
        scene = base()
        code, out=run('assets','apply','-','gaze-tone-warm','--subject','a','--json',
                     data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(code,0,out)
        self.assertEqual(out['fields']['subjects.a.gaze'],scene['fields']['subjects.a.gaze'])
        self.assertNotIn('camera:lens',str(out['fields']['subjects.a.gaze_expression']))
        self.assertNotIn('subjects.b.gaze_expression',out['fields'])
