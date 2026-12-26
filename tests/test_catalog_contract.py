"""Catalog query, eligibility, and structured-write contracts agree across entry points."""
import json
from pathlib import Path
import unittest

from ds.assets import apply_asset, AssetError, asset_coverage, load_asset_catalog, list_assets
from ds.compiler import scene_schema, validate_scene
from ds.intent_search import discover_choices
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


class CatalogContractTests(unittest.TestCase):
    def test_method_linked_write_search_is_consistent(self):
        code, methods = run('method','list','--dimension','镜头','--query','长焦','--json')
        self.assertEqual(code, 0)
        self.assertTrue(methods)
        for dimension in ('镜头','camera.equivalent_focal_mm','ＣＡＭＥＲＡ．ＥＱＵＩＶＡＬＥＮＴ＿ＦＯＣＡＬ＿ＭＭ'):
            with self.subTest(dimension=dimension):
                found = discover_choices('长焦',kind='method',dimension=dimension)
                self.assertEqual({r['id'] for r in found['results']}, {r['id'] for r in methods})
                self.assertTrue(all(r['matched_by']=='linked' and 'camera.equivalent_focal_mm' in r['matched_write_paths'] for r in found['results']))
        # Asset and method discovery interpret the same everyday lens label.
        self.assertEqual([r['id'] for r in list_assets(load_asset_catalog(),dimension='镜头')],
                         [r['id'] for r in list_assets(load_asset_catalog(),dimension='camera.equivalent_focal_mm')])
        self.assertEqual(discover_choices('长焦',kind='method',dimension='实际焦距')['total'],0)

    def test_subject_interaction_is_not_global_interaction(self):
        for axis in ('主体互动','subject.interaction'):
            result=discover_choices('单人接物与手部留空',kind='method',dimension=axis)
            self.assertEqual(result['total'],1,result)
            self.assertEqual(result['results'][0]['dimension'],'subject.interaction')
        self.assertEqual(discover_choices('单人接物与手部留空',kind='method',dimension='interaction')['total'],0)

    def test_actorless_profile_filters_presets_and_methods_but_not_exact_ids(self):
        for profile in ('product','scene'):
            for query in ('双人','portrait'):
                self.assertEqual(discover_choices(query,profile=profile,limit=100)['total'],0,query)
            exact=discover_choices('portrait-two-person-handoff',profile=profile)['results'][0]
            self.assertIn('context_note',exact)
            method=discover_choices('atl-16-06aa60028f92',profile=profile)['results'][0]
            self.assertIn('context_note',method)
            self.assertEqual(method['requirements']['min_actors'],2)
        self.assertGreater(discover_choices('双人',profile='portrait',limit=100)['total'],0)

    def test_registered_mood_is_not_a_negated_search(self):
        code, methods=run('method','list','--mood','不安','--json')
        self.assertEqual(code,0)
        result=discover_choices('不安',kind='method',limit=100)
        self.assertTrue({m['id'] for m in methods} <= {r['id'] for r in result['results']})
        self.assertEqual(discover_choices('不要不安',kind='method')['total'],0)
        self.assertEqual(discover_choices('不要微笑')['total'],0)

    def product(self):
        return json.loads((ROOT/'examples/03-product.json').read_text())

    def test_palette_asset_cannot_erase_authored_controls(self):
        base=self.product()
        base['fields']['palette']['value']={'description':'保留物色','controls':{
            'colors':[{'kind':'object','region':'陶杯','color':'松绿'}], 'white_balance':{'kelvin':4200}}}
        self.assertTrue(validate_scene(base,strict=True)['ok'])
        with self.assertRaises(AssetError) as e:
            apply_asset(base,'palette-dark-copper')
        self.assertEqual(e.exception.code,'asset_conflict')
        self.assertEqual(base['fields']['palette']['value']['controls']['white_balance']['kelvin'],4200)

    def test_light_asset_cannot_erase_controls_without_light_group(self):
        base=self.product()
        base['fields']['light']['value']={'description':'左上柔光','controls':{
            'shadows':[{'caster':'陶杯','receiver':'台面','direction':'向右下','edge':'soft'}]}}
        self.assertTrue(validate_scene(base,strict=True)['ok'])
        with self.assertRaises(AssetError) as e:
            apply_asset(base,'light-cloud-cut-shade')
        self.assertEqual(e.exception.code,'asset_conflict')

    def test_plain_palette_and_light_assets_still_replace_plain_fields(self):
        for identity,path in [('palette-dark-copper','palette'),('light-cloud-cut-shade','light')]:
            base=self.product()
            out=apply_asset(base,identity)
            self.assertEqual(out['fields'][path]['source'],'asset:'+identity)
            self.assertTrue(validate_scene(out,strict=True)['ok'])

    def test_coverage_reports_every_schema_global_control_route(self):
        schema=scene_schema()['global_controls']
        rows={r['dimension']:r for r in asset_coverage(load_asset_catalog())['dimensions']}
        for axis in set(schema['look']['fields']) | set(schema['scene']['paths']) | {'layout'}:
            with self.subTest(axis=axis):
                self.assertTrue(rows[axis]['structured_capability'],rows[axis])
                self.assertIn(f'fields.{axis}.value.controls',rows[axis]['structured_paths'])

    def test_close_portrait_filter_keeps_valid_product_detail_route(self):
        from ds.intent_search import discover_choices
        # This specifically facial recipe must not be recommended on actorless
        # product searches; the generic detail technique remains discoverable.
        near=discover_choices('近景',profile='product',limit=100)
        self.assertNotIn('atl-02-d75a4d2a92ee',{row['id'] for row in near['results']})
        detail=discover_choices('微距',profile='product',limit=100)
        self.assertIn('atl-01-39129af7e1ef',{row['id'] for row in detail['results']})
