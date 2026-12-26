"""Actual garment payloads, not names, establish scoped exclusion witnesses."""
from copy import deepcopy
import unittest
from ds.assets import apply_asset, AssetError, load_asset_catalog, list_assets, show_asset
from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.wardrobe_items import preview_wardrobe, WardrobeError
from ds.flow_contract import confirm_intent, intent_review
from ds.render_service import prepare_render_prompt
from test_compiler import make_scene,add_subject,field


def scene(clause):
    return create_portraits('女生在海边，全身，'+clause,count=1)['options'][0]['scene']


BLOCKED=(
 ('不要外套','pw-silhouette-a-coat'),
 ('不要方领','pw-detail-square-neck'),
 ('不要插肩缝','pw-detail-raglan-seam'),
 ('不要刺绣','pw-pattern-cuff-border'),
 ('不要条纹','pw-pattern-vertical-pinstripe'),
 ('不要眼镜','pw-ornament-thin-brow-frame'),
 ('不要耳饰','pw-ornament-flat-silver-ear-clip'),
 ('不要配饰','pw-ornament-silver-pin'),
 ('不要磨毛','pw-finish-brushed-matte'),
 ('不要丝缎','pw-pair-gloss-matte'),
 ('不要雪纺','pw-pair-soft-structured'),
 ('不要薄纱','pw-pair-sheer-solid'),
 ('不要服装含蓝色','wardrobe-palette-cool-warm-dual'),
)
ALLOWED=(
 ('不要耳饰','pw-ornament-silver-pin'),
 ('不要天然皮革','pw-detail-leather-tab-buckle'),
 ('不要羊毛','pw-pair-cool-warm'),
 ('不要配饰','pw-pair-cool-warm'),
 ('不要配饰','pw-pattern-tiny-pearl-border'),
 ('不要服装含红色','wardrobe-palette-analogous'),
 ('背景不要条纹','pw-pattern-vertical-pinstripe'),
)


class WardrobePrecisionVocabulary(unittest.TestCase):
    def test_exclusions_reject_asset_atomically(self):
        for clause,identity in BLOCKED:
            with self.subTest(clause=clause,identity=identity):
                s=scene(clause);before=deepcopy(s)
                with self.assertRaises(AssetError):
                    apply_asset(s,identity,subject='a')
                self.assertEqual(s,before)
    def test_compatible_or_unrelated_facts_remain_available(self):
        for clause,identity in ALLOWED:
            with self.subTest(clause=clause,identity=identity):
                s=apply_asset(scene(clause),identity,subject='a')
                if (intent_review(s) or {}).get('state')=='pending':s=confirm_intent(s)
                self.assertTrue(compile_scene(s,delivery=True)['ok'])
    def test_reused_item_material_witness_has_same_exclusion_contract(self):
        s=scene('不要丝缎')
        p={'subject':'a','items':[{'id':'coat','kind':'garment','region':'上身',
                                  'options':['pw-material-silk-satin']}]}
        with self.assertRaises(WardrobeError):
            preview_wardrobe(s,p)
    def test_structured_same_location_and_free_text_accessory_cannot_double_write(self):
        s=scene('')
        p={'subject':'a','items':[{'id':'ear','kind':'accessory','location':'left_ear',
                                  'options':['ornament-ear-clip']}]}
        existing=preview_wardrobe(s,p)['scene']
        with self.assertRaises(AssetError):apply_asset(existing,'pw-ornament-flat-silver-ear-clip',subject='a')
        p['items'][0]['location']='right_ear'
        right=preview_wardrobe(s,p)['scene']
        self.assertNotEqual(right,apply_asset(right,'pw-ornament-flat-silver-ear-clip',subject='a'))
        left=apply_asset(s,'pw-ornament-flat-silver-ear-clip',subject='a')
        p['items'][0]['location']='left_ear'
        with self.assertRaises(WardrobeError):preview_wardrobe(left,p)
    def test_authored_item_material_finish_and_bound_color_are_same_owner_facts(self):
        for clause,values in (('不要丝缎',{'material':'丝缎'}),
                              ('不要磨毛',{'finish':'磨毛'}),
                              ('不要方领',{'construction':{'collar':'方领'}}),
                              ('不要服装含蓝色',{'colors':{'主衣身':'blue'}})):
            with self.subTest(clause=clause):
                s=scene(clause)
                s.setdefault('production',{}).setdefault('look',{})['palette']={'blue':{'color':'蓝色','role':'dominant'}}
                plan={'subject':'a','items':[{'id':'coat','kind':'garment','region':'上身','values':values}]}
                with self.assertRaises(WardrobeError):preview_wardrobe(s,plan)
    def test_explicit_scope_prevents_invisible_local_assets(self):
        s=make_scene('portrait');add_subject(s,'a')
        s['fields']['framing']=field({'shot':'面部特写','subject_visibility':{'a':{'mode':'partial','parts':['face']}}})
        with self.assertRaises(AssetError):apply_asset(s,'pw-pattern-cuff-border',subject='a')
        selected=apply_asset(s,'pw-ornament-thin-brow-frame',subject='a')
        from ds.frame_visibility import project_frame
        projected,_=project_frame(selected)
        self.assertIn('镜片',projected['fields']['subjects.a.ornament']['value'])
    def test_stock_palette_projects_professional_relations_not_numeric_clutter(self):
        s=apply_asset(scene(''),'wardrobe-palette-cool-warm-dual',subject='a')
        c=compile_scene(s,delivery=True);self.assertTrue(c['ok'],c['issues'])
        output=prepare_render_prompt(c,'compact',None)['prompt']
        self.assertIn('大致等量',output)
        self.assertIn('雾海蓝',output);self.assertIn('蜜杏褐',output)
        self.assertNotIn('#6588A0',output);self.assertNotIn('45%',output)
        self.assertEqual(s['fields']['subjects.a.garment_palette']['value']['colors'][0]['percent'],45)
        s['fields']['subjects.a.garment_palette']['locked']=True
        c=compile_scene(s,delivery=True);self.assertTrue(c['ok'],c['issues'])
        self.assertIn('#6588A0',prepare_render_prompt(c,'compact',None)['prompt'])
        s['fields']['subjects.a.garment_palette'].pop('locked')
        s['coherence']={'fixed':{'subjects.a.garment_palette':deepcopy(s['fields']['subjects.a.garment_palette']['value'])}}
        c=compile_scene(s,delivery=True);self.assertTrue(c['ok'],c['issues'])
        self.assertIn('#6588A0',prepare_render_prompt(c,'compact',None)['prompt'])
    def test_labels_and_owned_color_clauses_share_exclusive_rules(self):
        from ds.intent_planner import plan_intent
        for text in ('穿蓝裙，不要服装含蓝色','服装配色：蓝色，不要服装含蓝色'):
            with self.subTest(text=text):self.assertTrue(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
        for text in ('背景有蓝色，不要服装含蓝色','穿绿裙，不要蓝色服装'):
            with self.subTest(text=text):self.assertFalse(plan_intent({'text':'女生在海边，'+text},_include_choices=False)['conflicts'])
        plan=plan_intent({'text':'女生在海边，服装配色：蓝色'},_include_choices=False)
        self.assertTrue(any(r['text']=='服装配色：蓝色' and 'subjects.a.garment_palette' in r['paths']
                            and r['state']=='structured' for r in plan['fact_receipt']['spans']))
    def test_wardrobe_palette_never_requests_new_accessory_or_structural_element(self):
        for row in load_asset_catalog()['assets']:
            if row['target'].endswith('.garment_palette'):
                for c in row['value']['colors']:
                    self.assertNotRegex(c['region'],r'配件|配饰|绳结|版面')
    def test_discovery_exposes_shared_strategies_and_local_carrier(self):
        catalog=load_asset_catalog()
        groups={a['wardrobe_review']['family'] for a in list_assets(catalog,dimension='garment_palette')}
        self.assertEqual(len(groups),5)
        row=show_asset(catalog,'pw-pattern-cuff-border')
        self.assertEqual(row['wardrobe_review']['visible_parts_any'],[['left_cuff','right_cuff']])
        self.assertEqual(row['wardrobe_review']['evidence_scope'],'declared_payload_not_image_equivalence')
        modified=deepcopy(catalog)
        next(a for a in modified['assets'] if a['id']=='pw-pattern-cuff-border')['value']='不属于原审核载体的素材'
        self.assertNotIn('wardrobe_review',show_asset(modified,'pw-pattern-cuff-border'))
    def test_reviewed_precision_values_are_exact(self):
        from ds.semantic_vocabulary import _ASSET_FACTS,_REVIEWED_ASSET_DIGESTS,_reviewed_asset_digests
        from ds.wardrobe_precision_vocabulary import PRECISION_ASSET_FACTS
        ids={a['id'] for a in load_asset_catalog()['assets'] if a['target'].rsplit('.',1)[-1] in
             {'silhouette','clothing_detail','ornament','garment_palette','garment_pattern','garment_pairing','garment_finish'}}
        self.assertEqual(ids,set(PRECISION_ASSET_FACTS))
        self.assertTrue(ids<=set(_ASSET_FACTS))
        actual=_reviewed_asset_digests()
        self.assertEqual({k:_REVIEWED_ASSET_DIGESTS[k] for k in ids},{k:actual[k] for k in ids})
