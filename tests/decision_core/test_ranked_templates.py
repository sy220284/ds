"""User selects a rendered/observed aesthetic combination, never an algorithmic recommendation."""
import unittest
from .test_decision import cli
from ds.decision_catalog import AXES


class RankedTemplates(unittest.TestCase):
    def test_catalog_orders_reviewed_templates_by_observed_score(self):
        rc,report,err=cli('catalog','--templates')
        self.assertEqual(rc,0,(report,err))
        rows=report['templates']
        self.assertEqual([x['id'] for x in rows],['diagonal-sculpture','arc-shadow','frame-rhythm'])
        self.assertEqual([x['review']['score'] for x in rows],[91,89,86])
        for row in rows:
            self.assertEqual(sum(row['review']['criteria'].values()),row['review']['score'])
            self.assertGreater(row['review']['sample_count'],0)
            self.assertEqual(row['review']['scope'],'provisional_human_visual_review')
            self.assertEqual(row['review']['evidence_status'],'historical_observation_unlinked')
            self.assertEqual(row['review']['reviewer_verification'],'unconfirmed')
            self.assertEqual(row['review']['ranking_scope'],'exploratory_not_reproduced')
            self.assertTrue(row['required_carriers'])
            self.assertNotIn('scene',row)
        rc,detail,err=cli('catalog','--template','arc-shadow')
        self.assertEqual(rc,0,(detail,err))
        self.assertEqual(detail['templates'][0]['id'],'arc-shadow')

    def test_template_is_explicit_and_replays_reviewed_combination(self):
        rc,cat,err=cli('catalog','--templates')
        self.assertEqual(rc,0,(cat,err))
        for row in cat['templates']:
            with self.subTest(template=row['id']):
                req={'available':{k:True for k in row['required_carriers']}}
                rc,out,err=cli('design','--template',row['id'],'-',data=req)
                self.assertEqual(rc,0,(out,err));self.assertEqual(out['status'],'valid')
                self.assertEqual(out['template'],row['id']);self.assertFalse(out['template_modified'])
                self.assertEqual(len(out['options']),1)
                self.assertNotIn('recommended_option',out);self.assertNotIn('recommendation_basis',out)
                d=out['options'][0]['decisions']
                self.assertEqual(set(d),set(AXES))
                actual=[v['technique'] for v in d.values()]+[v['technique'] for v in d['composition']['supports']]
                self.assertEqual(set(actual),set(row['techniques']))
                self.assertEqual(d['composition']['visible_height'],row['constraints']['visible_height'])
                self.assertEqual(cli('validate','-',data=out)[1]['status'],'valid')

    def test_template_does_not_assert_visual_carriers_or_inherit_review_on_override(self):
        rc,out,err=cli('design','--template','arc-shadow')
        self.assertEqual(rc,0,(out,err));self.assertEqual(out['status'],'conditional')
        self.assertEqual(out['options'][0]['available'],{})
        rc,out,err=cli('design','--template','arc-shadow','-',data={'available':{'curved_path':False}})
        self.assertEqual(rc,2,(out,err));self.assertEqual(out['status'],'invalid')
        rc,out,err=cli('design','--template','arc-shadow','-',data={'aspect_ratio':'4:5','constraints':{'primary_box':[.4,.2,.35,.7]}})
        self.assertEqual(rc,0,(out,err));self.assertTrue(out['template_modified'])
        self.assertEqual(out['options'][0]['decisions']['composition']['primary_box'],[.4,.2,.35,.7])
        self.assertEqual(out['options'][0]['decisions']['composition']['aspect_ratio'],'4:5')

    def test_no_implicit_recommendation_or_multi_candidate(self):
        for args, data in [(('design',),None),(('design','-'),{'objective':'dramatic'}),(('design','-'),{'count':3}),(('design','--template','invalid'),None),(('design','--template','arc-shadow','-'),{'techniques':['centered']})]:
            rc,out,err=cli(*args,data=data)
            self.assertEqual(rc,2,(out,err))
        rc,out,err=cli('design','-',data={'techniques':['thirds','side-light']})
        self.assertEqual(rc,0,(out,err));self.assertEqual(len(out['options']),1)
        self.assertNotIn('recommended_option',out);self.assertIsNone(out['template'])
