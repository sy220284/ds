"""Explicit exclusions do not get inverted by the expanded retrieval index."""
import unittest

from test_retrieval_summary import cli
from ds.intent_search import discover_choices, _negative


class RetrievalNegationTests(unittest.TestCase):
    def test_new_english_negation_and_chinese_contrast_cli(self):
        for query in ('don’t use bokeh', "don't use bokeh", 'never use bokeh', '非背景虚化',
                      '轮廓光而非伦勃朗布光','exclude rim light','不想使用黄金比例'):
            with self.subTest(query=query):
                code,r,_=cli('discover',query,'--kind','method')
                self.assertEqual(code,0,r)
                self.assertEqual(r['results'],[],query)

    def test_lexical_non_concepts_and_precise_id_not_blocked(self):
        for query,mid in [('非对称重量配平','atl-23-725c9f8d4f6d'),
                          ('非对称平衡','atl-23-725c9f8d4f6d'),
                          ('非线性与轮廓光','atl-05-8da5252e6c84'),
                          ('不对称配重','atl-23-725c9f8d4f6d'),
                          ('warm room with bokeh','atl-09-c0cf259a2251')]:
            self.assertFalse(_negative(query),query)
            self.assertIn(mid,[x['id'] for x in discover_choices(query,kind='method')['results']])
        _,r,_=cli('discover','atl-09-c0cf259a2251','--kind','method')
        self.assertEqual(r['results'][0]['match']['kind'],'id')
        # An exact authored negative label is still literal retrieval, not
        # conversion of a negated state into a positive recommendation.
        _,r,_=cli('discover','抑制非叙事镜头鬼影','--kind','asset')
        self.assertEqual(r['results'][0]['match']['kind'],'exact_name')

    def test_exact_registered_ids_do_not_expand_to_nested_terms_or_prefixes(self):
        from ds.discovery import discover_methods
        from ds.methods import load_methods
        registry=load_methods()
        rows=[{k:v[k] for k in ('id','name','category')} for v in registry.values()]
        for mid in registry:
            with self.subTest(mid=mid):
                self.assertEqual([x['id'] for x in discover_methods(rows,mid)],[mid])
        for mid in ('ds-singleframe-warm-bokeh-dark-cloth','pattern-t'):
            code,r,_=cli('discover',mid)
            self.assertEqual(code,0,r)
            self.assertEqual([x['id'] for x in r['results']],[mid])
        # Hard filters still apply to exact IDs.
        _,r,_=cli('discover','pattern-t','--kind','method','--dimension','焦距')
        self.assertEqual(r['results'],[])
        _,r,_=cli('discover','pattern-t','--kind','asset')
        self.assertEqual(r['results'],[])
        _,r,_=cli('discover','gaze-camera','--kind','asset')
        self.assertEqual([x['id'] for x in r['results']],['gaze-camera'])

    def test_opposite_composition_phrase_does_not_retrieve_symmetry(self):
        for query in ('不对称构图','非对称构图','非对称构图加轮廓光'):
            ids={r['id'] for r in discover_choices(query,kind='method')['results']}
            self.assertIn('atl-23-725c9f8d4f6d',ids,query)
            self.assertNotIn('atl-04-82cdb3b49e65',ids,query)
        for query in ('非对称轴','不对称轴'):
            self.assertNotIn('atl-04-82cdb3b49e65',[r['id'] for r in discover_choices(query,kind='method')['results']])
        self.assertEqual(discover_choices('对称构图',kind='method')['results'][0]['id'],'atl-04-82cdb3b49e65')

    def test_emphatic_feichang_is_affirmative_unless_separate_negation(self):
        for query,mid in (
            ('非常柔光','atl-05-64180b8145da'),
            ('非常柔和光线','atl-05-64180b8145da'),
            ('非常喜欢背景虚化','atl-09-c0cf259a2251'),
            ('柔光而非常喜欢背景虚化','atl-09-c0cf259a2251'),
        ):
            with self.subTest(query=query):
                code,r,_=cli('discover',query,'--kind','method')
                self.assertEqual(code,0,r)
                self.assertIn(mid,[x['id'] for x in r['results']])
        for query in ('非常不想用柔光','非常不喜欢背景虚化','轮廓光而非非常柔和的光线'):
            code,r,_=cli('discover',query,'--kind','method')
            self.assertEqual(code,0,r)
            self.assertEqual(r['results'],[],query)
