"""Broad discovery must spend verification budget on viable distinct choices."""
import unittest
from unittest.mock import patch

from test_adaptive_parameters import cli, fixture
from ds.adaptive_recommendations import recommend_methods
from ds.intent_search import discover_choices
from ds.methods import load_methods


class RecommendationCatalogBudgetTests(unittest.TestCase):
    def test_locked_candidates_do_not_consume_broad_query_budget(self):
        scene=fixture('00-portrait-single.json')
        scene['fields']['light']['locked']=True
        records=load_methods()
        matched=discover_choices('光',kind='method',limit=len(records))['results']
        late_focus='atl-25-12643494021f'
        self.assertGreater(next(i for i,x in enumerate(matched) if x['id']==late_focus),23)
        real_advisor=__import__('ds.adaptive_recommendations',fromlist=['recommend_parameters']).recommend_parameters
        with patch('ds.adaptive_recommendations.recommend_parameters',wraps=real_advisor) as advisor:
            report=recommend_methods(scene,query='光',limit=12)
        called={call.args[0] for call in advisor.call_args_list}
        self.assertIn(late_focus,called)
        self.assertFalse(any(records[mid]['target']=='light' for mid in called))
        self.assertTrue(any('locked_field' in {r['code'] for r in row['reasons']}
                            for row in report['disabled']))
        self.assertLessEqual(len(called),report['search']['max_candidates'])
        self.assertEqual(report['total_matches'],report['search']['evaluated']+
                         report['search']['static_disabled']+report['unexamined']+
                         report['reference_only_total'])

    def test_scope_reference_separate_in_broad_cli_and_exact_still_queryable(self):
        scene=fixture('03-product.json')
        ref='atl-20-06bff2374ae9'
        rc,report=cli('recommend','-','--dimension','post','--summary',data=scene)
        self.assertEqual(rc,0,report)
        self.assertIn(ref,{x['id'] for x in report['reference_only']})
        self.assertNotIn(ref,{x['id'] for x in report['results']+report['disabled']})
        rc,exact=cli('recommend','-','--query',ref,data=scene)
        self.assertEqual(rc,0,exact)
        row=next(x for x in exact['results']+exact['disabled'] if x['id']==ref)
        self.assertEqual(row['applicability']['scope'],'multi_capture_composite')

    def test_discovery_exposes_existing_scope_and_catalog_kind(self):
        result=discover_choices('atl-20-06bff2374ae9',details=False)['results'][0]
        self.assertEqual(result['catalog_kind'],'method')
        self.assertEqual(result['applicability']['scope'],'multi_capture_composite')
        self.assertFalse(result['applicability']['single_frame'])
        rc,listed=cli('method','list','--query',result['id'])
        self.assertEqual(rc,0,listed)
        self.assertEqual(listed[0]['applicability'],result['applicability'])

    def test_broad_query_budget_diversifies_actual_known_family_before_sibling(self):
        records=load_methods()
        ids=['pattern-wave','pattern-zigzag','ratio-root-rectangle','pattern-v']
        from ds.discovery import method_discovery_row
        rows=[{**method_discovery_row(records[mid]),'match':{'kind':'title'}} for mid in ids]
        scene=fixture('03-product.json')
        real_advisor=__import__('ds.adaptive_recommendations',fromlist=['recommend_parameters']).recommend_parameters
        with (patch('ds.intent_search.discover_choices',return_value={'results':rows,'total':len(rows),'suggestions':[]}),
              patch('ds.adaptive_recommendations.MAX_CANDIDATES',2),
              patch('ds.adaptive_recommendations.recommend_parameters',wraps=real_advisor) as advisor):
            report=recommend_methods(scene,query='宽泛标题')
        self.assertEqual([call.args[0] for call in advisor.call_args_list],[ids[0],ids[2]])
        self.assertEqual(report['unexamined'],2)
        self.assertEqual(report['search']['evaluated'],2)

    def test_diversification_does_not_promote_conditional_or_hide_exact(self):
        from ds.method_family_view import diverse_family_order
        records=load_methods()
        ids=['pattern-wave','pattern-v','ratio-root-rectangle','pattern-zigzag']
        rows=[{'id':mid,'status':status,'match':{'kind':kind}} for mid,status,kind in
              zip(ids,['ready','ready','conditional','ready'],['title','title','exact_name','exact_name'])]
        self.assertEqual([r['id'] for r in diverse_family_order(rows,records,preserve_status=True)],
                         [ids[3],ids[0],ids[1],ids[2]])
