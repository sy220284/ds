"""Explicit item-scoped wardrobe application, independent of scene/identity defaults."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from test_compiler import make_scene, add_subject, field
from test_method_cli import run


def scene():
    result = make_scene('portrait')
    add_subject(result, 'a')
    result['production'] = {'look': {'palette': {'blue': {'color': '雾蓝', 'role': 'dominant'}}}}
    return result


def request():
    return {'subject': 'a', 'items': [
        {'id': 'coat', 'kind': 'garment', 'region': '上身外层', 'options': ['fabric-denim', 'collar-stand'], 'values': {'colors': {'衣身': 'blue'}}},
        {'id': 'shoes', 'kind': 'footwear', 'region': '双脚', 'options': ['shoe-mary-jane', 'fabric-canvas']},
        {'id': 'socks', 'kind': 'hosiery', 'region': '双脚及小腿', 'options': ['sock-ankle']},
        {'id': 'ears', 'kind': 'accessory', 'location': 'both_ears', 'options': ['ornament-ear-clip']},
        {'id': 'watch', 'kind': 'accessory', 'location': 'left_wrist', 'options': ['ornament-watch']},
        {'id': 'hair', 'kind': 'accessory', 'location': 'hair_back', 'options': ['ornament-hair-bow']},
    ]}


class WardrobeItemTests(unittest.TestCase):
    def cli(self, command, datum, params=None, *extra):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'plan.json'
            p.write_text(json.dumps(params or request(), ensure_ascii=False), encoding='utf8')
            return run('wardrobe', command, '-', '--plan', str(p), *extra, '--json', data=json.dumps(datum, ensure_ascii=False))

    def test_list_and_schema_expose_real_selectable_options(self):
        code, data = run('wardrobe', 'list', '--query', '灯芯绒', '--json')
        self.assertEqual(code, 0, data)
        self.assertTrue(any(x['id'] == 'fabric-corduroy' for x in data))
        code, data = run('wardrobe', 'schema', '--json')
        self.assertEqual(code, 0, data)
        self.assertIn('example', data)
        self.assertIn('both_ears', data['locations'])

    def test_real_cli_independent_items_palette_and_compiler(self):
        base = scene()
        code, preview = self.cli('preview', base)
        self.assertEqual(code, 0, preview)
        code, applied = self.cli('apply', base)
        self.assertEqual(code, 0, applied)
        self.assertEqual(preview['scene'], applied)
        self.assertEqual(applied['fields'], base['fields'])
        self.assertEqual(applied['production']['look']['palette'], base['production']['look']['palette'])
        owner = applied['production']['look']['subjects']['a']
        self.assertEqual(len(owner['garments']), 3)
        self.assertEqual(len(owner['accessories']), 3)
        self.assertNotEqual(owner['garments'][0]['material'], owner['garments'][1]['material'])
        for style in ('full', 'compact', 'legacy'):
            code, output = run('compile', '-', '--prompt-style', style, '--json', data=json.dumps(applied))
            self.assertEqual(code, 0, output)
            for value in ('牛仔', '帆布', '玛丽珍', '耳夹', '手表', '蝴蝶结', '雾蓝'):
                self.assertIn(value, output['prompt'])

    def test_same_property_is_atomic_conflict_not_last_wins(self):
        p = request(); p['items'][0]['options'].append('fabric-corduroy')
        base = scene(); saved = deepcopy(base)
        code, result = self.cli('apply', base, p)
        self.assertEqual(code, 2)
        self.assertEqual(result['error']['code'], 'wardrobe_conflict')
        self.assertNotIn('scene', result)
        self.assertEqual(base, saved)

    def test_same_location_requires_using_existing_item(self):
        p = request(); p['items'].append({'id': 'other_ears', 'kind': 'accessory', 'location': 'left_ear', 'options': ['ornament-ear-clip']})
        code, result = self.cli('apply', scene(), p)
        self.assertEqual(code, 2)
        self.assertIn('LOOK_ACCESSORY_LOCATION_CONFLICT', str(result))

    def test_explicit_replacement_and_no_ear_accessories_keeps_watch(self):
        code, base = self.cli('apply', scene())
        self.assertEqual(code, 0, base)
        p = {'subject': 'a', 'items': [{'id':'ears', 'kind':'accessory', 'values': {'state':'absent'}}]}
        code, updated = self.cli('apply', base, p, '--replace', 'production.look.subjects.a.accessories.ears.state')
        self.assertEqual(code, 0, updated)
        items = updated['production']['look']['subjects']['a']['accessories']
        self.assertEqual(next(x for x in items if x['id']=='ears')['state'], 'absent')
        self.assertEqual(next(x for x in items if x['id']=='watch')['state'], 'present')
        code, output = run('compile', '-', '--json', data=json.dumps(updated))
        self.assertEqual(code, 0, output)
        self.assertIn('双耳不佩戴配饰', output['prompt'])
        self.assertIn('手表', output['prompt'])
        self.assertNotIn('耳夹', output['prompt'])

    def test_existing_material_replacement_required_but_lock_never_bypassed(self):
        code, base = self.cli('apply', scene())
        p = {'subject':'a','items':[{'id':'coat','kind':'garment','options':['fabric-corduroy']}]}
        code, result = self.cli('apply', base, p)
        self.assertEqual(code, 2)
        path = 'production.look.subjects.a.garments.coat.material'
        self.assertIn(path, str(result))
        code, result = self.cli('apply', base, p, '--replace', path)
        self.assertEqual(code, 0, result)
        base['fields']['subjects.a.clothing']['locked'] = True
        code, result = self.cli('apply', base, p, '--replace', path)
        self.assertEqual(code, 2)
        self.assertEqual(result['error']['code'], 'wardrobe_locked')

    def test_wrong_owner_kind_location_unknown_color_and_not_applicable(self):
        for mutation in ('owner','kind','location','color','na'):
            with self.subTest(mutation=mutation):
                base, p = scene(), request()
                if mutation=='owner': p['subject']='ghost'
                if mutation=='kind': p['items'][0]['options']=['shoe-mary-jane']
                if mutation=='location': p['items'][4]['location']='both_ears'
                if mutation=='color': p['items'][0]['values']['colors']['衣身']='missing'
                if mutation=='na': base['fields']['subjects.a.clothing']={'status':'not_applicable'}
                code, result = self.cli('apply', base, p)
                self.assertEqual(code, 2, result)
                self.assertNotIn('scene',result)

    def test_invalid_location_type_is_structured_error_not_traceback(self):
        from ds.wardrobe_items import plan_wardrobe, WardrobeError
        for location in ([], {}, 4, None):
            with self.subTest(location=location), self.assertRaises(WardrobeError):
                plan_wardrobe(scene(), {'subject':'a','items':[{'id':'x','kind':'accessory','location':location,'values':{'label':'手表'}}]})

    def test_common_dimension_words_find_options_without_guessing_id(self):
        from ds.wardrobe_items import wardrobe_options
        for query, property in (("鞋型","shoe_type"),("袜长","sock_length"),("袖型","sleeve")):
            rows=wardrobe_options(query)
            self.assertTrue(rows,query)
            self.assertTrue(all(property in r['values']['construction'] for r in rows))

    def test_schema_discovery_cannot_change_later_validation(self):
        from ds.wardrobe_items import wardrobe_schema, LOCATIONS
        schema=wardrobe_schema()
        schema['locations']['impossible']='虚构位置'
        self.assertNotIn('impossible',LOCATIONS)

    def test_reuses_existing_assets_not_duplicate_ribbed_knit_library(self):
        from ds.wardrobe_items import wardrobe_options
        options = wardrobe_options()
        self.assertTrue(any(x['id']=='pw-material-rib-knit-recovery' and x['provenance']=='existing_asset' for x in options))
        self.assertEqual(len({x['id'] for x in options}),len(options))

    def test_precise_palette_merge_and_absence_do_not_change_other_actor(self):
        from ds.wardrobe_items import plan_wardrobe
        base=scene(); add_subject(base, 'b')
        updated=plan_wardrobe(base,request())['scene']
        p={'subject':'a','items':[{'id':'coat','kind':'garment','values':{'construction':{'sleeve':'窄直袖'},'colors':{'袖口':'blue'}}}]}
        final=plan_wardrobe(updated,p)['scene']
        coat=final['production']['look']['subjects']['a']['garments'][0]
        self.assertIn('collar',coat['construction']); self.assertIn('sleeve',coat['construction'])
        self.assertEqual(coat['colors'],{'衣身':'blue','袖口':'blue'})
        self.assertNotIn('b',final['production']['look']['subjects'])
        self.assertEqual(final['fields'],base['fields'])

    def test_unscoped_material_lock_cannot_be_bypassed(self):
        from ds.wardrobe_items import plan_wardrobe, WardrobeError
        base=scene(); base['fields']['subjects.a.garment_material']=field('丝缎',locked=True)
        with self.assertRaises(WardrobeError) as caught: plan_wardrobe(base,request())
        self.assertEqual(caught.exception.path,'subjects.a.garment_material')

    def test_unknown_property_direct_contract_and_empty_item_rejected(self):
        from ds.wardrobe_items import plan_wardrobe, WardrobeError
        for values in ({'banana':'yellow'}, {'construction':{'sole':'rubber'}}):
            with self.subTest(values=values), self.assertRaises(WardrobeError):
                plan_wardrobe(scene(),{'subject':'a','items':[{'id':'coat','kind':'garment','region':'上身','values':values}]})

    def test_every_option_executes_with_applicable_item_and_no_global_defaults(self):
        code, options = run('wardrobe','list','--json')
        self.assertEqual(code, 0, options)
        self.assertGreater(len(options), 65)
        for option in options:
            with self.subTest(option=option['id']):
                kind = option['kinds'][0]
                item = {'id':'one','kind':kind,'options':[option['id']]}
                if kind=='accessory': item['location']=option.get('locations',['neck'])[0]
                else: item['region']='明确指定部位'
                code, result = self.cli('apply',scene(),{'subject':'a','items':[item]})
                self.assertEqual(code, 0, result)
                self.assertEqual(result['fields'],scene()['fields'])
                code, compiled = run('compile','-','--json',data=json.dumps(result))
                self.assertEqual(code, 0, compiled)


if __name__=='__main__': unittest.main()
