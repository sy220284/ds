"""The precision palette/rig options opt in without replacing other dimensions."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import tempfile
import unittest

from ds.assets import AssetError, apply_asset, apply_assets, load_asset_catalog
from ds.compiler import compile_scene
from ds.lighting import validate_light
from test_method_cli import run

ROOT=Path(__file__).resolve().parents[1]


def base():
    scene=json.loads((ROOT/'examples/01-portrait.json').read_text(encoding='utf-8'))
    scene['fields']['framing']['value']={'shot':'中景','description':'保留现有物件和人物的关系。','visible':['umbrella']}
    scene['production']={
        'look':{'palette':{'cream':{'color':'米白','role':'secondary','region':'现有袖口'}}},
        'blocking':{'objects':{'umbrella':{'kind':'prop','label':'测试用半透折伞'}}, 'actors':{}},
    }
    return scene


def selection(row):
    bindings=row.get('bindings',{})
    return {'id':row['id'], **({'subject':'a'} if 'subject' in bindings else {}),
            **({'bindings':{'prop':'umbrella'}} if 'prop' in bindings else {})}


class PrecisionLook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=load_asset_catalog()
        cls.entries=[a for a in cls.catalog['assets'] if a['provenance'].get('source_id')=='curated-precision-look-v1']

    def test_all_assets_are_single_axis_and_actually_compile(self):
        self.assertEqual(Counter(a['target'] for a in self.entries),{'light':6,'palette':19,'style':6,'post':6})
        scene=base()
        original=deepcopy(scene)
        for row in self.entries:
            with self.subTest(id=row['id']):
                sample=scene
                if row['id'] in ('precision-palette-wood-backdrop','precision-palette-metal-backdrop'):
                    sample=deepcopy(scene)
                    sample['fields']['framing']['value']['visible'].append('wood-backdrop' if 'wood-' in row['id'] else 'metal-backdrop')
                result=apply_assets(sample,[selection(row)],catalog=self.catalog)
                self.assertEqual(set(result['fields'])-set(scene['fields']), {row['target']}-scene['fields'].keys())
                changed={name for name in result['fields'] if result['fields'][name] != sample['fields'].get(name)}
                self.assertEqual(changed,{row['target']})
                self.assertEqual(result['production'],scene['production'])
                self.assertEqual(scene,original)
                compiled=compile_scene(result, strict=True)
                self.assertTrue(compiled['ok'],compiled['issues'])
                self.assertNotIn('color_mode',compiled['prompt'])
                self.assertNotIn('render_medium',compiled['prompt'])
                self.assertNotIn('relative_ev',compiled['prompt'])
                if row['target']=='light':
                    self.assertEqual(validate_light(result['fields']['light']['value'],subject_ids={'a','b'}),[])
                    expected_role = '画内实景灯' if row['id']=='precision-light-practical-pool' else '主光'
                    self.assertIn(expected_role,compiled['prompt'])
                if row['target']=='palette':
                    self.assertIsInstance(result['fields']['palette']['value'],dict)

    def test_original_named_palettes_have_separate_color_area_and_region_facts(self):
        literal=[row for row in self.entries if row['target']=='palette' and row['value'].get('color_mode')=='full_color']
        self.assertEqual(len(literal),13)
        for row in literal:
            v=row['value']; total=0
            for key, cell in v.items():
                if not isinstance(cell,dict):
                    continue
                self.assertRegex(cell['色值'],r'^#[A-F0-9]{6}$')
                self.assertTrue(cell['色名'] and cell['落点'])
                if key=='环境物色':
                    self.assertNotIn('建议可见占比',cell)
                else:
                    total+=int(re.search(r'\d+',cell['建议可见占比']).group())
            self.assertEqual(total,100,row['id'])

    def test_rig_stays_typed_and_explicit_light_lock_applies(self):
        scene=base()
        changed=apply_asset(scene,'precision-light-window-bounce',subject='a',catalog=self.catalog)
        self.assertIn('lights',changed['fields']['light']['value'])
        with self.assertRaises(AssetError) as failure:
            apply_asset(changed,'light-diffuse-window',catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_conflict')
        changed['fields']['light']['locked']=True
        with self.assertRaises(AssetError) as failure:
            apply_asset(changed,'precision-light-hard-with-negative-fill',subject='a',catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_locked_field')

    def test_explicit_monochrome_and_media_protect_author_intent(self):
        scene=base()
        scene['fields']['style']['value']={'scope':'whole_frame','color_mode':'grayscale','description':'保留灰阶片感'}
        original=deepcopy(scene)
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,'precision-palette-triad-clay-leaf-plum',catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_invalid_output')
        self.assertTrue(any(row['code'].endswith('CONFLICT') for row in failure.exception.details['issues']))
        self.assertEqual(scene,original)
        scene['fields']['post']={'status':'specified','value':{
           'scope':'whole_frame','render_medium':'photography','description':'整幅保留摄影成像'} }
        with self.assertRaises(AssetError) as failure:
            apply_asset(scene,'precision-style-dry-pencil',catalog=self.catalog)
        self.assertEqual(failure.exception.code,'asset_invalid_output')
        self.assertTrue(any(row['code'].endswith('CONFLICT') for row in failure.exception.details['issues']))

    def test_hidden_bound_prop_cannot_be_seeded_by_lighting_or_color(self):
        scene=base()
        scene['fields']['framing']['value']['visible']=[]
        for ident in ('precision-light-transmitted-edge','precision-palette-bound-accent'):
            with self.subTest(ident=ident):
                with self.assertRaises(AssetError) as failure:
                    apply_asset(scene,ident,bindings={'prop':'umbrella'},catalog=self.catalog)
                self.assertEqual(failure.exception.code,'asset_requirement')
                self.assertEqual(failure.exception.details['required_visible'],'umbrella')

    def test_cli_compose_and_compact_preserve_separate_layers(self):
        scene=base()
        scene['fields']['framing']['value']['visible'].append('wood-backdrop')
        choices={'selections':[
          {'id':'precision-light-window-bounce','subject':'a'},
          {'id':'precision-palette-wood-backdrop'},
          {'id':'precision-style-small-print'},
          {'id':'precision-post-shadow-chroma'},
        ]}
        with tempfile.TemporaryDirectory() as f:
            file=Path(f)/'choices.json';file.write_text(json.dumps(choices),encoding='utf-8')
            code, result=run('assets','compose','-','--selections',str(file),'--json',data=json.dumps(scene,ensure_ascii=False))
        self.assertEqual(code,0,result)
        code, out=run('compile','-','--prompt-style','compact','--json',data=json.dumps(result,ensure_ascii=False))
        self.assertEqual(code,0,out)
        self.assertIn('低位反射',out['prompt'])
        self.assertIn('#986C4D',out['prompt'])
        self.assertIn('哑光冲印质感',out['prompt'])
        self.assertIn('暗部仍区分',out['prompt'])
        self.assertEqual(out['scene']['production']['look'],scene['production']['look'])
