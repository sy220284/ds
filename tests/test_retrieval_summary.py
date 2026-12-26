"""Actual CLI retrieval and opt-in inspection views preserve full contracts."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]


def cli(*args):
    p=subprocess.run([sys.executable,'-m','ds',*args,'--json'],cwd=ROOT,capture_output=True)
    return p.returncode,json.loads(p.stdout),len(p.stdout)


class RetrievalSummaryTests(unittest.TestCase):
    def test_real_camera_composition_aliases(self):
        expected={
            '背景虚化':'atl-09-c0cf259a2251','背景虚掉':'atl-09-c0cf259a2251',
            '压缩透视':'atl-01-61d1e85d673f','焦点堆叠':'atl-09-f7da3ca3119d',
            '伦勃朗布光':'atl-05-c808a8a8d8cf','轮廓光':'atl-05-8da5252e6c84',
            '黄金比例':'ratio-golden-grid','对称轴':'atl-04-82cdb3b49e65',
            '一点透视':'atl-23-f01769fca063','二维平面化':'ds-spatial-flat-space',
            '利用负空间':'atl-04-25b87dc425d3','曝中变焦':'atl-10-9e6897e37d8e',
            '拉焦':'atl-13-f4209da30ba7','英文 BOKEH 背景':'atl-09-c0cf259a2251',
            '引导视线':'atl-04-05aa77ec19ba',
        }
        for query,identity in expected.items():
            with self.subTest(query=query):
                code,r,_=cli('discover',query,'--kind','method')
                self.assertEqual(code,0,r)
                self.assertIn(identity,[x['id'] for x in r['results']])
                self.assertTrue(all(x['match']['candidate_only'] or x['match']['kind'] in ('id','exact_name','alias') for x in r['results']))
                self.assertFalse(r['applied'])

    def test_mixed_methods_have_individual_evidence_and_real_dimension_filter(self):
        query='三分构图和柔光背景虚化，再用轮廓光与焦点堆叠'
        code,r,_=cli('discover',query,'--kind','method','--limit','12')
        self.assertEqual(code,0,r)
        byid={x['id']:x for x in r['results']}
        for mid in ('atl-04-cf9e3946d821','atl-05-64180b8145da','atl-09-c0cf259a2251','atl-05-8da5252e6c84','atl-09-f7da3ca3119d'):
            self.assertIn(mid,byid)
            self.assertTrue(byid[mid]['match']['candidate_only'])
            self.assertIn(byid[mid]['match']['term'].casefold(),query.casefold())
        _,filtered,_=cli('discover',query,'--kind','method','--dimension','光影','--limit','12')
        self.assertEqual({x['id'] for x in filtered['results']},{'atl-05-64180b8145da','atl-05-8da5252e6c84'})
        # Named methods work in prose, without arbitrary title substrings.
        _,r,_=cli('discover','保留浅景深与散景并使用黑白场与过渡定位','--kind','method')
        self.assertEqual({x['id'] for x in r['results']},{'atl-09-c0cf259a2251','ds-aesthetic-black-white-points'})

    def test_assets_state_aliases_do_not_invent_emotion_or_direction(self):
        for word,axis,identity in (
            ('抿嘴','mouth_expression','mouth-motion-press-light'),
            ('嘴角微扬','mouth_expression','mouth-motion-subtle-closed-smile'),
            ('眼睛看向远方','gaze','natural-gaze-distant-scene'),
            ('视线落在手中物件','gaze','gaze-track-named-prop')):
            with self.subTest(word=word):
                code,r,_=cli('discover',word,'--kind','asset','--dimension',axis)
                self.assertEqual(code,0,r);self.assertIn(identity,[x['id'] for x in r['results']])
                self.assertTrue(all(x['dimension']==axis for x in r['results']))
        _,r,_=cli('discover','微抿嘴，嘴角微扬，同时眼睛看向远方','--kind','asset','--limit','12')
        self.assertTrue({'mouth-motion-press-light','mouth-motion-subtle-closed-smile','natural-gaze-distant-scene'} <= {x['id'] for x in r['results']})
        self.assertFalse(any(x['dimension']=='expression' for x in r['results']))

    def test_negative_and_precise_id_and_profile_still_safe(self):
        for q in ('不要背景虚化和轮廓光','不要抿嘴','无意抬下巴','不想用焦点堆叠','假BOKEHfoo'):
            _,r,_=cli('discover',q,'--kind','method')
            self.assertEqual(r['results'],[],q)
        _,r,_=cli('discover','伦勃朗布光','--profile','product','--kind','method')
        self.assertEqual(r['results'],[])
        _,r,_=cli('discover','atl-05-c808a8a8d8cf','--profile','product','--kind','method')
        self.assertEqual(r['results'][0]['match']['kind'],'id')
        self.assertIn('context_note',r['results'][0])
        _,r,_=cli('discover','双手托住物件','--kind','template')
        self.assertIn('two-hand-prop-support',[x['id'] for x in r['results']])
        _,r,_=cli('discover','单手托住物件','--kind','template')
        self.assertNotIn('two-hand-prop-support',[x['id'] for x in r['results']])

    def test_scene_aware_recommend_uses_retrieved_methods_but_not_aesthetic_claim(self):
        code,r,_=cli('recommend','examples/03-product.json','--query','商品背景虚化与轮廓光')
        self.assertEqual(code,0,r)
        found={x['id']:x for x in r['results']+r['disabled']}
        self.assertIn('atl-09-c0cf259a2251',found);self.assertIn('atl-05-8da5252e6c84',found)
        self.assertEqual(r['actual_image'],'not_inspected')
        self.assertFalse(r['applied'])

    def test_schema_summary_and_section_replay_exact_full_contract(self):
        code,full,full_bytes=cli('schema');self.assertEqual(code,0)
        code,short,size=cli('schema','--summary')
        self.assertEqual(code,0,short);self.assertEqual(short['view'],'summary')
        self.assertLess(size,full_bytes/3)
        self.assertEqual(short['person_defaults'],full['person_defaults'])
        self.assertEqual(short['dimensions'],full['dimensions'])
        self.assertEqual(short['full_command'],['ds','schema','--json'])
        for path,expected in [('global_controls.scene',full['global_controls']['scene']),
                              ('dimensions.camera.lens_mm',full['dimensions']['camera.lens_mm']),
                              ('production.blocking',full['production']['blocking'])]:
            code,r,_=cli('schema','--section',path)
            self.assertEqual(code,0,r);self.assertEqual(r['data'],expected)
            self.assertEqual(r['section'],path)
        code,r,_=cli('schema','--section','no.such.field')
        self.assertEqual(code,2,r);self.assertEqual(r['error']['code'],'unknown_schema_section')
        self.assertEqual(cli('schema')[1],full)

    def test_method_coverage_summary_and_scope_keep_numbers_replay(self):
        code,full,full_bytes=cli('method','coverage')
        self.assertEqual(code,0);self.assertIsInstance(full,list)
        code,summary,size=cli('method','coverage','--summary')
        self.assertEqual(code,0,summary);self.assertLess(size,full_bytes/2)
        self.assertEqual(summary['total_dimensions'],len(full))
        self.assertEqual(sum(r['primary_rules'] for r in summary['dimensions']),365)
        expected=next(x for x in full if x['dimension']=='camera.equivalent_focal_mm')
        code,scoped,_=cli('method','coverage','--dimension','镜头')
        self.assertEqual(code,0,scoped);self.assertEqual(scoped,[expected])
        row=next(x for x in summary['dimensions'] if x['dimension']=='camera.equivalent_focal_mm')
        self.assertEqual(row['linked_rules'],expected['linked_rules'])
        self.assertEqual(row['primary_rules_by_scope'],expected['primary_rules_by_scope'])
        self.assertEqual(cli('method','coverage')[1],full)

    def test_asset_coverage_summary_and_known_empty_product(self):
        code,full,full_bytes=cli('assets','coverage')
        self.assertEqual(code,0)
        code,summary,size=cli('assets','coverage','--summary')
        self.assertEqual(code,0,summary);self.assertLess(size,full_bytes/4)
        self.assertEqual(summary['catalog_assets'],full['catalog_assets'])
        self.assertEqual(summary['method_scope_summary'],full['method_scope_summary'])
        expected=next(x for x in full['dimensions'] if x['dimension']=='grading')
        code,details,_=cli('assets','coverage','--dimension','影调')
        self.assertEqual(code,0,details);self.assertEqual(details['coverage'],expected)
        code,r,_=cli('assets','list','--dimension','grading','--summary')
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'matches')
        self.assertEqual([row['id'] for row in r['results']],['grading-neutral-material-fidelity'])
        code,r,_=cli('assets','list','--dimension','product','--summary')
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'known_dimension_no_primary_assets')
        self.assertEqual(r['total'],0);self.assertEqual(r['results'],[])
        self.assertTrue(r['coverage']['capability_routes'])
        self.assertGreater(r['coverage']['primary_methods'],0)
        self.assertEqual(cli('assets','list','--dimension','product')[1],[])
        code,r,_=cli('assets','list','--dimension','fake-dimension','--summary')
        self.assertEqual(code,2,r);self.assertEqual(r['error']['code'],'asset_unknown_dimension')
        code,r,_=cli('assets','list','--dimension','hair_style','--query','xyznotmatching','--summary')
        self.assertEqual(code,0,r);self.assertEqual(r['status'],'no_matching_assets')

    def test_known_method_zero_and_legacy_asset_browse_summary(self):
        code,r,_=cli('method','coverage','--summary','--dimension','physiology')
        self.assertEqual(code,0,r)
        if not r['dimensions']:
            self.assertEqual(r['status'],'known_dimension_no_method_coverage')
            self.assertIn('assets',r['next_command'])
        code,r,_=cli('assets','--dimension','物品','--summary')
        self.assertEqual(code,0,r)
        self.assertEqual(r['status'],'known_dimension_no_primary_assets')

    def test_precise_mixed_qualifiers_and_new_state_synonyms(self):
        _,r,_=cli('discover','一点透视的消失点','--kind','method')
        self.assertEqual([x['id'] for x in r['results']],['atl-23-f01769fca063'])
        _,r,_=cli('discover','压背景亮度','--kind','method')
        self.assertNotIn('atl-01-61d1e85d673f',[x['id'] for x in r['results']])
        self.assertIn('atl-23-805cfd83f42f',[x['id'] for x in r['results']])
        _,r,_=cli('discover','眯眼微笑','--kind','asset')
        self.assertTrue({'eyelid-motion-light-squint','mouth-motion-subtle-closed-smile'} <= {x['id'] for x in r['results']})
        self.assertFalse(any(x['dimension']=='expression' for x in r['results']))
