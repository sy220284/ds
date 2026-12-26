"""The colour relationship choices refine a base palette, never replace its material colours."""
from copy import deepcopy
import unittest
from ds.assets import apply_asset,apply_assets,AssetError
from ds.compiler import compile_scene
from test_compiler import field
from test_camera_look import example

RELATIONS=('precision-palette-unequal-area','precision-palette-luma-separation',
           'precision-palette-warm-cool-zones','precision-palette-color-edge-buffer')

class PaletteRelations(unittest.TestCase):
    def test_structured_and_literal_palette_preserve_exact_base(self):
        for identity in ('precision-palette-analogous-tide','palette-green-ivory-accent'):
            initial=apply_asset(example(),identity)
            original=initial['fields']['palette']['value']
            for rid in RELATIONS:
                with self.subTest(palette=identity,relation=rid):
                    selected=apply_asset(initial,rid)
                    value=selected['fields']['palette']['value']
                    base={key:data for key,data in value.items() if key!='palette_relations'}
                    self.assertEqual(base,original if isinstance(original,dict) else {'description':original})
                    self.assertEqual(apply_asset(selected,rid),selected)
                    prompt=compile_scene(selected,delivery=True)['prompt']
                    self.assertNotIn('palette_relations',prompt)
                    self.assertNotIn('luma_separation',prompt)

    def test_relation_batch_is_order_independent_and_preserves_independent_color_controls(self):
        source=example()
        before=deepcopy(source)
        choices=[{'id':'precision-palette-analogous-tide'},
                 *[{'id':rid} for rid in RELATIONS]]
        a=apply_assets(source,choices);b=apply_assets(source,list(reversed(choices)))
        self.assertEqual(a,b)
        self.assertEqual(compile_scene(a,delivery=True)['prompt'],compile_scene(b,delivery=True)['prompt'])
        self.assertEqual(source,before)
        self.assertEqual(len(a['fields']['palette']['value']['palette_relations']),len(RELATIONS))

    def test_grayscale_preserves_luma_and_never_adds_coloured_accents(self):
        s=apply_asset(example(),'precision-palette-graded-achromatic')
        self.assertTrue(compile_scene(apply_asset(s,'precision-palette-luma-separation'),delivery=True)['ok'])
        for identity in ('precision-palette-warm-cool-zones','precision-palette-color-edge-buffer'):
            with self.subTest(identity=identity),self.assertRaises(AssetError):apply_asset(s,identity)

    def test_bound_accent_is_replayed_by_object_id_and_requires_visible_real_carrier(self):
        s=example();s['production']={'blocking':{'actors':{},'objects':{'cup':{'kind':'prop','label':'陶杯'}}}}
        s['fields']['framing']=field({'shot':'中景','visible':['cup']})
        s['fields']['palette']=field('主色低饱和蓝灰，辅色浅棕，点色深青')
        r=apply_asset(s,'precision-palette-bound-accent',bindings={'prop':'cup'})
        self.assertEqual(r['fields']['palette']['value']['palette_relations']['accent'],{'prop_id':'cup'})
        self.assertIn('陶杯',compile_scene(r,delivery=True)['prompt'])
        r['fields']['framing']['value']['visible']=[]
        self.assertFalse(compile_scene(r,delivery=True)['ok'])
        s['fields']['palette']=field('单一蓝灰底色')
        with self.assertRaises(AssetError):apply_asset(s,'precision-palette-bound-accent',bindings={'prop':'cup'})

    def test_malformed_relations_fail_with_structured_issue_and_preserve_stock_color_fact(self):
        for raw in (None, [], {"luma_separation":False}, {"accent":{"prop_id":[]}},
                    {"unexpected":True}):
            s=example();s['fields']['palette']=field({'description':'蓝灰与暖棕', 'palette_relations':raw})
            with self.subTest(raw=raw):
                result=compile_scene(s,delivery=True)
                self.assertFalse(result['ok'])
                self.assertIn('PALETTE_RELATION_INVALID',{row['code'] for row in result['issues']})
        from ds.semantic_vocabulary import vocabulary_scene_issues
        colored=apply_asset(example(),'palette-green-ivory-accent')
        selected=apply_asset(colored,'precision-palette-luma-separation')
        selected['goal']='不要彩色'
        self.assertTrue(vocabulary_scene_issues(selected))

    def test_discovery_exposes_base_palette_vs_additive_relation_and_real_distinction(self):
        from ds.assets import list_assets,load_asset_catalog
        from ds.intent_search import discover_choices
        rows={a['id']:a for a in list_assets(load_asset_catalog(),dimension='palette')}
        self.assertEqual(rows['precision-palette-luma-separation']['look_review']['variant_role'],'additive_relation')
        self.assertEqual(rows['precision-palette-analogous-tide']['look_review']['variant_role'],'distinct_authored_candidate')
        result=discover_choices('precision-palette-luma-separation',kind='asset',details=False)['results'][0]
        self.assertEqual(result['look_review']['actual_image'],'not_inspected')

    def test_missing_base_and_palette_lock_prevent_refinement(self):
        s=example();s['fields'].pop('palette')
        with self.assertRaises(AssetError):apply_asset(s,RELATIONS[0])
        s=example();s['fields']['palette']['locked']=True
        with self.assertRaises(AssetError):apply_asset(s,RELATIONS[0])
