"""Regression: declared detail geometry obeys every known enclosing region."""
import random
import unittest
from ds.decision_engine import design
from .test_decision import cli


def brief(detail, middle=None):
    return {
        'aspect_ratio': '1:1', 'techniques': ['centered'],
        'relations': {'regions': [
            {'id': 'main', 'role': 'primary', 'box': [.2, .2, .6, .6]},
            {'id': 'group', 'role': 'support', 'parent': 'main', **(middle or {})},
            {'id': 'detail', 'role': 'support', 'parent': 'group', **detail},
        ]}
    }


class NestedRegionGeometry(unittest.TestCase):
    def test_box_outside_known_ancestor_with_unknown_intermediate(self):
        r = design(brief({'box': [.75, .3, .15, .15]}))
        self.assertEqual(r['status'], 'invalid')
        self.assertIn('SUBREGION_OUTSIDE_PARENT', {i['code'] for i in r['issues']})

    def test_anchor_outside_known_ancestor_with_unknown_width(self):
        r = design(brief({'anchor': [.9, .4]}))
        self.assertEqual(r['status'], 'invalid')
        self.assertIn('SUBREGION_OUTSIDE_PARENT', {i['code'] for i in r['issues']})

    def test_anchor_outside_immediate_parent(self):
        r = design(brief({'anchor': [.6, .6]}, {'box': [.25, .25, .2, .2]}))
        self.assertEqual(r['status'], 'invalid')
        self.assertIn('SUBREGION_OUTSIDE_PARENT', {i['code'] for i in r['issues']})

    def test_known_contained_and_unknown_geometry_remain_valid(self):
        for geometry in ({'box': [.3, .3, .1, .1]}, {'anchor': [.4, .4]}, {}):
            with self.subTest(geometry=geometry):
                r = design(brief(geometry))
                self.assertEqual(r['status'], 'valid', r)
                self.assertEqual(cli('validate', '-', data=r)[1]['status'], 'valid')
                self.assertEqual(r['options'][0]['author_relations'], brief(geometry)['relations'])

    def test_unlocked_primary_shape_fits_known_detail_anchor(self):
        req = brief({'anchor': [.93, .5]})
        req['relations']['regions'][0].pop('box')
        req['relations']['regions'][0]['shape_ratio'] = 1
        r = design(req)
        self.assertEqual(r['status'], 'valid', r)
        b = r['options'][0]['relations']['geometry']['primary_box']
        self.assertLessEqual(b[0], .93)
        self.assertGreaterEqual(b[0]+b[2]+1e-9, .93)
        self.assertEqual(cli('validate', '-', data=r)[1]['status'], 'valid')

    def test_collapsed_route_is_not_a_visual_line(self):
        req=brief({'anchor':[.4,.4]})
        req['techniques']=['centered','leading-lines']
        req['relations']['links']=[
            {'from':'detail','to':'main','kind':'leads-to',
             'points':[[.4,.4],[.4,.4],[.4,.4]]}
        ]
        r=design(req)
        self.assertEqual(r['status'],'invalid',r)
        self.assertIn('DEGENERATE_PATH',{i['code'] for i in r['issues']})
        req['relations']['links'][0]['points']=[[.4,.4],[.4,.4],[.5,.5]]
        self.assertEqual(design(req)['status'],'valid')

    def test_seeded_nested_geometry_and_path_matrix(self):
        rng=random.Random(20270101)
        for _ in range(80):
            origin=rng.uniform(.15,.25);width=rng.uniform(.4,.55)
            y=rng.uniform(.3,.6);bad=origin+width+rng.uniform(.01,.08)
            good=rng.uniform(origin+.01,origin+width-.12)
            for geometry,middle,valid in (
                ({'box':[bad-.01,y,.06,.06]}, {}, False),
                ({'anchor':[bad,y]}, {}, False),
                ({'anchor':[bad,y]}, {'box':[origin,.1,width,.8]}, False),
                ({'box':[good,y,.06,.06]}, {}, True),
                ({'anchor':[good,y]}, {}, True),
                ({}, {}, True),
            ):
                req=brief(geometry,middle)
                req['techniques']=['thirds']
                req['relations']['regions'][0]['box']=[origin,.1,width,.8]
                self.assertEqual(design(req)['status']=='valid',valid)
            point=[rng.uniform(.1,.9),rng.uniform(.1,.9)]
            for points,valid in (([point]*3,False),([point,[.5,.5]],True)):
                req={'techniques':['thirds','leading-lines'],'relations':{
                    'regions':[{'id':'p','role':'primary'},{'id':'a','role':'support'}],
                    'links':[{'from':'a','to':'p','kind':'leads-to','points':points}]}}
                self.assertEqual(design(req)['status']=='valid',valid)
