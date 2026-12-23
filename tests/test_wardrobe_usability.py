from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from test_compiler import field
from test_wardrobe_items import scene, request
from test_method_cli import run
from ds.wardrobe_items import plan_wardrobe, WardrobeError


class WardrobeUsabilityTests(unittest.TestCase):
    def dressed(self):
        return plan_wardrobe(scene(), request())['scene']

    def changes(self):
        return {'subject':'a','items':[
            {'id':'coat','kind':'garment','options':['fabric-corduroy','collar-petal']},
            {'id':'shoes','kind':'footwear','options':['shoe-sport']},
            {'id':'socks','kind':'hosiery','options':['sock-crew']},
            {'id':'watch','kind':'accessory','location':'right_wrist'},
        ]}

    def test_existing_watch_can_move_with_location_only(self):
        base=self.dressed(); before=deepcopy(base)
        path='production.look.subjects.a.accessories.watch.location'
        result=plan_wardrobe(base, {'subject':'a','items':[{'id':'watch','kind':'accessory','location':'right_wrist'}]}, replace=[path])
        watch=next(x for x in result['scene']['production']['look']['subjects']['a']['accessories'] if x['id']=='watch')
        self.assertEqual(watch['location'],'right_wrist')
        self.assertIn('手表',watch['label'])
        self.assertEqual(result['scene']['fields'],base['fields'])
        self.assertEqual(base,before)

    def test_all_cross_item_conflicts_are_reported_together(self):
        base=self.dressed(); before=deepcopy(base)
        with self.assertRaises(WardrobeError) as caught:
            plan_wardrobe(base,self.changes())
        conflicts=caught.exception.details.get('conflicts', [])
        self.assertGreaterEqual(len(conflicts),5, caught.exception.details)
        self.assertEqual({row['path'] for row in conflicts}, {
            'production.look.subjects.a.garments.coat.material',
            'production.look.subjects.a.garments.coat.construction.collar',
            'production.look.subjects.a.garments.shoes.construction.shoe_type',
            'production.look.subjects.a.garments.socks.construction.sock_length',
            'production.look.subjects.a.accessories.watch.location',
        })
        self.assertTrue(all('before' in x and 'after' in x for x in conflicts))
        self.assertEqual(base,before)

    def test_one_preview_one_explicit_confirmation_covers_exact_changes(self):
        from ds.wardrobe_items import preview_wardrobe, confirm_wardrobe
        base=self.dressed(); change=self.changes()
        preview=preview_wardrobe(base,change)
        self.assertTrue(preview['needs_confirmation'])
        self.assertEqual(len(preview['conflicts']),5)
        result=confirm_wardrobe(base,change,preview)
        self.assertEqual(result['scene'],preview['scene'])
        self.assertEqual(result['scene']['fields'],base['fields'])
        changed=deepcopy(base); changed['goal']='新任务'
        with self.assertRaises(WardrobeError): confirm_wardrobe(changed,change,preview)
        altered=deepcopy(change); altered['items'][3]['location']='neck'
        with self.assertRaises(WardrobeError): confirm_wardrobe(base,altered,preview)
        tampered=deepcopy(preview); tampered['confirmation']['replace_paths'].append('fields.style')
        with self.assertRaises(WardrobeError): confirm_wardrobe(base,change,tampered)
        locked=deepcopy(base); locked['fields']['subjects.a.clothing']['locked']=True
        with self.assertRaises(WardrobeError): confirm_wardrobe(locked,change,preview)

    def test_cli_preview_then_confirm_without_copying_five_paths(self):
        with tempfile.TemporaryDirectory() as d:
            scene_file=Path(d)/'scene.json'; request_file=Path(d)/'change.json'; review=Path(d)/'review.json'
            scene_file.write_text(json.dumps(self.dressed(),ensure_ascii=False))
            request_file.write_text(json.dumps(self.changes(),ensure_ascii=False))
            code,preview=run('wardrobe','preview',str(scene_file),'--plan',str(request_file),'--json')
            self.assertEqual(code,0,preview)
            self.assertTrue(preview['needs_confirmation'])
            review.write_text(json.dumps(preview,ensure_ascii=False))
            code,result=run('wardrobe','apply',str(scene_file),'--plan',str(request_file),'--confirm',str(review),'--json')
            self.assertEqual(code,0,result)
            self.assertEqual(result,preview['scene'])

    def test_new_items_still_need_real_content_and_location_compatibility(self):
        for item in (
            {'id':'new','kind':'accessory','location':'right_wrist'},
            {'id':'watch','kind':'accessory','location':'neck'},
        ):
            with self.subTest(item=item),self.assertRaises(WardrobeError):
                plan_wardrobe(self.dressed(),{'subject':'a','items':[item]},replace=['production.look.subjects.a.accessories.watch.location'])

    def test_explicit_items_summary_policy_reconciles_only_reviewed_unlocked_summary(self):
        from ds.wardrobe_items import preview_wardrobe,confirm_wardrobe
        base=scene(); req=request(); req['summary_policy']={'clothing':'items'}
        preview=preview_wardrobe(base,req)
        self.assertTrue(preview['needs_confirmation'])
        self.assertIn('fields.subjects.a.clothing',preview['confirmation']['replace_paths'])
        self.assertEqual(preview['scene']['fields']['subjects.a.clothing']['status'],'unknown')
        self.assertEqual(preview['summary_resolution'][0]['before'],base['fields']['subjects.a.clothing'])
        confirmed=confirm_wardrobe(base,req,preview)['scene']
        self.assertEqual(confirmed['fields']['subjects.a.appearance'],base['fields']['subjects.a.appearance'])
        locked=deepcopy(base); locked['fields']['subjects.a.clothing']['locked']=True
        with self.assertRaises(WardrobeError):preview_wardrobe(locked,req)
        empty=scene(); only_watch={'subject':'a','items':[{'id':'watch','kind':'accessory','location':'left_wrist','options':['ornament-watch']}], 'summary_policy':{'clothing':'items'}}
        with self.assertRaises(WardrobeError):preview_wardrobe(empty,only_watch)

    def test_existing_wardrobe_and_summary_are_reviewed_without_silent_overwrite(self):
        from ds.wardrobe_items import preview_wardrobe
        base=scene(); preview=preview_wardrobe(base,request())
        warnings=preview.get('warnings',[])
        self.assertTrue(any(x['code']=='WARDROBE_SUMMARY_REVIEW' and x['path']=='subjects.a.clothing' for x in warnings))
        self.assertEqual(preview['scene']['fields'],base['fields'])


class WardrobeFactsTests(unittest.TestCase):
    def test_item_facts_cover_only_known_visible_values_without_mutation(self):
        from ds.wardrobe_facts import wardrobe_coverage
        base=plan_wardrobe(scene(),request())['scene']; before=deepcopy(base)
        coverage=wardrobe_coverage(base)
        self.assertIn('subjects.a.clothing',coverage)
        self.assertIn('material',coverage)
        self.assertIn('texture',coverage)
        self.assertTrue(all(p.startswith('production.look.subjects.a.') for paths in coverage.values() for p in paths))
        self.assertEqual(base,before)
        sparse=scene(); sparse['production']['look']['subjects']={'a':{'garments':[{'id':'coat','region':'上身','cut':'圆领外套'}]}}
        coverage=wardrobe_coverage(sparse)
        self.assertIn('subjects.a.clothing',coverage)
        self.assertNotIn('material',coverage)
        self.assertNotIn('texture',coverage)

    def test_shoes_alone_do_not_stand_in_for_the_persons_outfit(self):
        from ds.wardrobe_facts import wardrobe_coverage
        base=scene()
        shoe={'subject':'a','items':[{'id':'shoes','kind':'footwear','region':'双脚','options':['shoe-sport','fabric-canvas']}]}
        dressed=plan_wardrobe(base,shoe)['scene']
        covered=wardrobe_coverage(dressed)
        self.assertNotIn('subjects.a.clothing',covered)
        self.assertIn('material',covered)
        shoe['summary_policy']={'clothing':'items'}
        from ds.wardrobe_items import preview_wardrobe
        with self.assertRaises(WardrobeError):preview_wardrobe(base,shoe)

    def test_halfbody_hides_shoes_and_socks_but_preserves_known_visible_earrings(self):
        from ds.wardrobe_facts import visible_wardrobe
        base=plan_wardrobe(scene(),request())['scene']; before=deepcopy(base)
        base['fields']['framing']=field({'shot':'half_body','description':'上半身'})
        visible,trace=visible_wardrobe(base)
        self.assertEqual([x['id'] for x in visible['subjects']['a']['garments']],['coat'])
        self.assertEqual(len(visible['subjects']['a']['accessories']),3)
        self.assertEqual(len(trace),2)
        self.assertEqual(base['production'],before['production'])

    def test_held_shoes_or_unrecognized_regions_are_not_assumed_to_be_on_feet(self):
        from ds.wardrobe_facts import visible_wardrobe
        base=plan_wardrobe(scene(),request())['scene']
        base['fields']['framing']=field({'shot':'half_body'})
        shoes=next(x for x in base['production']['look']['subjects']['a']['garments'] if x['id']=='shoes')
        for region in ('双手','手中托着','画面左上展示区'):
            shoes['region']=region
            with self.subTest(region=region):
                projected,_=visible_wardrobe(base)
                self.assertTrue(any(x['id']=='shoes' for x in projected['subjects']['a']['garments']))

    def test_item_visibility_is_owner_scoped(self):
        from ds.wardrobe_facts import visible_wardrobe
        base=plan_wardrobe(scene(),request())['scene']
        base['production']['look']['subjects']['b']=deepcopy(base['production']['look']['subjects']['a'])
        base['fields']['subjects.b.appearance']=field('另一位成年人物')
        base['fields']['framing']=field({'shot':'half_body','visible':['shoes']})
        projected,_=visible_wardrobe(base)
        self.assertTrue(all(not any(x['id']=='shoes' for x in owner['garments']) for owner in projected['subjects'].values()))
        base['fields']['framing']['value']['visible']=['item:a:shoes']
        projected,_=visible_wardrobe(base)
        self.assertTrue(any(x['id']=='shoes' for x in projected['subjects']['a']['garments']))
        self.assertFalse(any(x['id']=='shoes' for x in projected['subjects']['b']['garments']))

    def test_explicit_visibility_has_priority_over_shot_hint(self):
        from ds.wardrobe_facts import visible_wardrobe
        base=plan_wardrobe(scene(),request())['scene']
        base['fields']['framing']=field({'shot':'half_body','visible':['a.feet']})
        visible,_=visible_wardrobe(base)
        self.assertTrue(any(x['id']=='shoes' for x in visible['subjects']['a']['garments']))
        base['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['face','hair']}}})
        visible,_=visible_wardrobe(base)
        self.assertNotIn('garments',visible['subjects']['a'])
        self.assertEqual([x['id'] for x in visible['subjects']['a']['accessories']],['ears','hair'])

    def test_partial_frame_compiler_keeps_visible_accessories(self):
        from ds.compiler import compile_scene
        base=plan_wardrobe(scene(),request())['scene']
        base['fields']['framing']=field({'description':'面部与发丝', 'subject_visibility':{'a':{'mode':'partial','parts':['face','hair']}}})
        compiled=compile_scene(base)
        self.assertTrue(compiled['ok'],compiled['issues'])
        self.assertIn('耳夹',compiled['prompt'])
        self.assertIn('蝴蝶结',compiled['prompt'])
        self.assertNotIn('手表',compiled['prompt'])
        self.assertNotIn('玛丽珍',compiled['prompt'])

    def test_compile_halfbody_omits_shoes_but_keeps_complete_stored_wardrobe(self):
        from ds.compiler import compile_scene
        base=plan_wardrobe(scene(),request())['scene']
        base['fields']['framing']=field({'description':'上半身人像','shot':'half_body'})
        compiled=compile_scene(base)
        self.assertTrue(compiled['ok'],compiled['issues'])
        self.assertNotIn('玛丽珍',compiled['prompt'])
        self.assertIn('耳夹',compiled['prompt'])
        self.assertEqual(len(compiled['scene']['production']['look']['subjects']['a']['garments']),3)

if __name__=='__main__':unittest.main()
