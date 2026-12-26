"""Global exact value witnesses, scoped exclusions and catalogue consolidation."""
from copy import deepcopy
import unittest
from ds.assets import load_asset_catalog, apply_asset, AssetError
from ds.semantic_vocabulary import vocabulary_scene_issues
from test_compiler import make_scene, add_subject, field

def scene(goal='旧车站人像', n=1):
    s=make_scene('portrait');s['goal']=goal
    for a in ('a','b')[:n]:add_subject(s,a)
    return s

class GlobalVocabularyTests(unittest.TestCase):
    def test_eight_real_author_exclusion_leaks_are_rejected_atomically(self):
        for goal,identity,subject_n in (
            ('不要俯拍','shot-high-angle',1),('不要仰拍','precision-angle-vertical-up',1),
            ('不要阴天','light-cloud-cut-shade',1),('不要窗光','light-diffuse-window',1),
            ('不要黑白','precision-palette-graded-achromatic',1),('不要彩色','precision-palette-vivid-on-deep',1),
            ('不要过肩','angle-over-shoulder-slight',2),('不要全身','framing-environment-fullbody',1)):
            with self.subTest(goal=goal,asset=identity):
                s=scene(goal,subject_n);before=deepcopy(s)
                with self.assertRaises(AssetError):apply_asset(s,identity)
                self.assertEqual(s,before)

    def test_scoped_distinctions_keep_related_but_compatible_controls(self):
        for goal,identity in (
            ('不要仰拍','angle-low-near-ground'),('不要垂直俯拍','shot-high-angle'),
            ('不要逆光','light-side-back-strand'),('不要桌灯','light-diffuse-window'),
            ('不要全身','framing-chest-up-headroom'),('不要窗光','light-screen-gentle-spill'),
            ('不要阴天','light-diffuse-window'),('不要远景','framing-environment-fullbody')):
            with self.subTest(goal=goal,asset=identity):
                self.assertFalse(vocabulary_scene_issues(apply_asset(scene(goal),identity)))

    def test_typed_global_values_and_merged_frame_do_not_need_asset_origin(self):
        s=scene('不要俯拍',2);s['fields']['camera.orientation']=field({'pitch_deg':-12})
        self.assertTrue(vocabulary_scene_issues(s))
        s=scene('不要窗光');s['fields']['light']=field({'reference_light':'key','lights':[{
            'id':'key','role':'key','target':{'kind':'subject','id':'a'},'azimuth_deg':-38,
            'elevation_deg':23,'modifier':'window','quality':'diffuse'}]})
        self.assertTrue(vocabulary_scene_issues(s))
        s=scene('不要全身');s['fields']['framing']=field({'shot':'环境全身','visible':['umbrella']})
        self.assertTrue(vocabulary_scene_issues(s))

    def test_monochrome_single_canonical_typed_choice(self):
        ids={a['id']:a for a in load_asset_catalog()['assets']}
        self.assertFalse('palette-neutral-monochrome' in ids)
        new=ids['precision-palette-graded-achromatic'];self.assertEqual(new['value']['color_mode'],'grayscale')
        self.assertEqual(new['value']['scope'],'whole_frame')
        self.assertIn('暗部',new['value']['description'])

    def test_positive_global_author_facts_are_not_silently_replaced(self):
        for goal,identity in (('俯拍','shot-low-angle'),('黑白','precision-palette-vivid-on-deep'),
                              ('黑白','palette-cobalt-red-yellow'),('全身','framing-chest-up-headroom')):
            with self.subTest(goal=goal,asset=identity):
                with self.assertRaises(AssetError):apply_asset(scene(goal),identity)

    def test_palette_material_carrier_is_conditional_not_invented(self):
        for identity,anchor in (('precision-palette-wood-backdrop','wood-backdrop'),
                                 ('precision-palette-metal-backdrop','metal-backdrop')):
            s=scene()
            with self.subTest(asset=identity):
                with self.assertRaises(AssetError):apply_asset(s,identity)
                s['fields']['framing']=field({'shot':'中景','visible':[anchor]})
                result=apply_asset(s,identity)
                self.assertEqual(result['fields']['scene'],s['fields']['scene'])

    def test_all_global_catalog_rows_have_frozen_review_and_applicability(self):
        from ds.global_vocabulary import (GLOBAL_REVIEW,GLOBAL_RECORD_DIGESTS,GLOBAL_ASSET_DIGESTS,
                                          GLOBAL_FIELD_AXES,global_record_digest)
        from ds.semantic_vocabulary import _asset_digest
        rows={a['id']:a for a in load_asset_catalog()['assets'] if a['target'] in GLOBAL_FIELD_AXES}
        self.assertEqual(set(rows),set(GLOBAL_REVIEW))
        self.assertEqual({key:_asset_digest(row) for key,row in rows.items()},GLOBAL_ASSET_DIGESTS)
        self.assertEqual({key:global_record_digest(row) for key,row in rows.items()},GLOBAL_RECORD_DIGESTS)
        for key,(family,reason,_) in GLOBAL_REVIEW.items():
            self.assertTrue(family and reason,key)

    def test_focus_conflict_is_independent_from_visibility_or_source_id(self):
        rows={a['id']:a for a in load_asset_catalog()['assets']}
        for goal,identity in (('不要眼部对焦','focus-near-eye-crisp'),
                              ('不要镜中对焦','precision-focus-mirror-virtual-image'),
                              ('不要透过玻璃对焦','precision-focus-through-clear-glass')):
            s=scene(goal);s['fields']['focus']=field(rows[identity]['value'])
            self.assertTrue(vocabulary_scene_issues(s))
        s=scene('不要镜中对焦');s['fields']['focus']=field(rows['focus-near-eye-crisp']['value'])
        self.assertFalse(vocabulary_scene_issues(s))

    def test_discover_returns_canonical_grayscale_and_carrier_requirement(self):
        from ds.intent_search import discover_choices
        self.assertEqual([x['id'] for x in discover_choices('纯黑白灰阶',kind='asset',dimension='palette')['results']],
                         ['precision-palette-graded-achromatic'])
        self.assertFalse(discover_choices('palette-neutral-monochrome',kind='asset')['results'])
        row=discover_choices('precision-palette-wood-backdrop',kind='asset',details=False)['results'][0]
        self.assertEqual(row['requirements']['visible'],['wood-backdrop'])

    def test_quoted_background_does_not_become_frame_intent(self):
        s=scene('海报文字“不要俯拍”');out=apply_asset(s,'shot-high-angle')
        self.assertFalse(vocabulary_scene_issues(out))
