"""Retired templates cannot select designs; explicit composition is replayable."""
import unittest
from .test_decision import cli


class ExplicitTechniqueCombinations(unittest.TestCase):
    def test_template_routes_are_retired(self):
        for args in (('catalog','--templates'), ('catalog','--template','arc-shadow'),
                     ('design','--template','arc-shadow')):
            self.assertEqual(cli(*args)[0],2)
        self.assertEqual(cli('design','-',data={'template':'arc-shadow'})[0],2)
        rc,report,err=cli('catalog')
        self.assertEqual(rc,0,(report,err))
        self.assertNotIn('templates',report)
        for row in report['techniques']:
            self.assertNotIn('review',row)
            self.assertNotIn('score',row)

    def test_explicit_combination_replays_without_review_or_recommendation(self):
        req={'techniques':['thirds','side-light','analogous','cg-render'],
             'aspect_ratio':'4:5','constraints':{'primary_box':[.4,.2,.35,.7]}}
        rc,out,err=cli('design','-',data=req)
        self.assertEqual(rc,0,(out,err))
        self.assertEqual(len(out['options']),1)
        p=out['options'][0]
        self.assertEqual(p['author_brief'],req)
        self.assertEqual({t for d in p['decisions'].values() for t in d['techniques']},set(req['techniques']))
        self.assertEqual(p['decisions']['composition']['primary_box'],req['constraints']['primary_box'])
        self.assertEqual(p['decisions']['composition']['aspect_ratio'],'4:5')
        self.assertNotIn('recommended_option',out)
        self.assertNotIn('template',out)
        self.assertEqual(cli('validate','-',data=out)[0],0)

    def test_no_implicit_recommendation_or_multi_candidate(self):
        for args,data in [(('design',),None),(('design','-'),{'objective':'dramatic'}),
                          (('design','-'),{'count':3})]:
            rc,out,err=cli(*args,data=data)
            self.assertEqual(rc,2,(out,err))
        rc,out,err=cli('design','-',data={'techniques':['thirds','side-light']})
        self.assertEqual(rc,0,(out,err));self.assertEqual(len(out['options']),1)
        self.assertNotIn('recommended_option',out)
        self.assertNotIn('template',out)
