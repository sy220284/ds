"""Regression: declared detail geometry obeys every known enclosing region."""
import random
import unittest
from ds.decision_engine import design, validate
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
                self.assertEqual(r['options'][0]['author_brief'], brief(geometry))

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
                self.assertEqual(design(req)['status'],'conditional' if valid else 'invalid')
            point=[rng.uniform(.1,.9),rng.uniform(.1,.9)]
            for points,valid in (([point]*3,False),([point,[.5,.5]],True)):
                req={'techniques':['leading-lines'],'relations':{
                    'regions':[{'id':'p','role':'primary'},{'id':'a','role':'support'}],
                    'links':[{'from':'a','to':'p','kind':'leads-to','points':points}]}}
                self.assertEqual(design(req)['status']=='valid',valid)

    def test_primary_fits_all_known_ancestors_and_children(self):
        req={'aspect_ratio':'1:1','techniques':['centered'],'relations':{'regions':[
            {'id':'outer','role':'support','box':[.25,.25,.5,.5]},
            {'id':'middle','role':'support','parent':'outer'},
            {'id':'p','role':'primary','parent':'middle','shape_ratio':1},
            {'id':'detail','role':'support','parent':'p','anchor':[.27,.4]}]}}
        r=design(req)
        self.assertEqual(r['status'],'valid',r)
        opt=r['options'][0];box=opt['relations']['geometry']['primary_box']
        self.assertLessEqual(box[3],.5+1e-9)
        self.assertGreaterEqual(box[0],.25-1e-9)
        self.assertLessEqual(box[0]+box[2],.75+1e-9)
        self.assertLessEqual(box[0],.27+1e-9)
        self.assertEqual(opt['decisions']['composition']['anchor'][0],.5)
        self.assertEqual(cli('validate','-',data=r)[1]['status'],'valid')
        # Technique preferences may move to fit known detail. An exact author
        # center is different and cannot be moved.
        req['constraints']={'anchor':[.5,.5]}
        locked=design(req);self.assertEqual(locked['status'],'valid',locked)
        q=locked['options'][0]
        self.assertEqual(q['decisions']['composition']['anchor'],[.5,.5])
        self.assertLessEqual(q['relations']['geometry']['primary_box'][0],.27+1e-9)
        req['constraints']={'visible_height':.6}
        self.assertEqual(design(req)['status'],'invalid')

    def test_unbound_anchor_inside_ancestor_without_invented_width(self):
        req={'techniques':['thirds'],'relations':{'regions':[
            {'id':'outer','role':'support','box':[.1,.1,.3,.3]},
            {'id':'p','role':'primary','parent':'outer'}]}}
        r=design(req)
        self.assertEqual(r['status'],'valid',r)
        opt=r['options'][0];comp=opt['decisions']['composition']
        self.assertTrue(all(.1<=v<=.4 for v in comp['anchor']))
        self.assertIsNone(opt['relations']['geometry']['primary_box'])
        self.assertLessEqual(comp['visible_height'],.3+1e-9)
        self.assertEqual(cli('validate','-',data=r)[1]['status'],'valid')
        req['constraints']={'anchor':[.8,.8]}
        self.assertEqual(design(req)['status'],'invalid')

    def test_closed_route_with_only_coincident_endpoints_is_not_a_zero_line(self):
        req=brief({'anchor':[.4,.4]})
        req['techniques']=['centered','closed-loop']
        req['relations']['links']=[{'from':'detail','to':'main','kind':'leads-to',
             'shape':'loop','points':[[.4,.4],[.4,.4]]}]
        r=design(req)
        self.assertNotEqual(r['status'],'invalid',r)
        self.assertIn('PATH_GEOMETRY_UNSPECIFIED',{i['code'] for i in r['options'][0]['validation']['issues']})
        req['relations']['links'][0]['points']=[[.4,.4],[.6,.6],[.4,.4]]
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['links'][0]['points']=[[.4,.4],[.6,.6],[.7,.3],[.4,.4]]
        self.assertEqual(design(req)['status'],'valid')

    def test_precision_of_explicit_anchor_is_not_rounded(self):
        anchor=[.4147711205822041,.3506799101316198]
        req={'aspect_ratio':'2:1','techniques':['thirds'],'constraints':{'anchor':anchor},
             'relations':{'regions':[
             {'id':'outer','role':'support','box':[.17,.16,.39,.27]},
             {'id':'p','role':'primary','parent':'outer','shape_ratio':6.65}]}}
        r=design(req)
        self.assertEqual(r['status'],'conditional',r)
        self.assertEqual(r['options'][0]['decisions']['composition']['anchor'],anchor)

    def test_feasible_nested_shape_matrix(self):
        rng=random.Random(20270102)
        for i in range(500):
            aspect,ratio=rng.choice([(9/16,'9:16'),(1,'1:1'),(1.5,'3:2'),(2,'2:1')])
            left,top=rng.uniform(.01,.35),rng.uniform(.01,.35)
            width,height=rng.uniform(.2,.6),rng.uniform(.2,.6)
            ph,pw=rng.uniform(.1,.8)*height,rng.uniform(.1,.8)*width
            x,y=rng.uniform(left+pw/2,left+width-pw/2),rng.uniform(top+ph/2,top+height-ph/2)
            request={'aspect_ratio':ratio,'techniques':['thirds'],'relations':{'regions':[
                {'id':'outer','role':'support','box':[left,top,width,height]},
                {'id':'middle','role':'support','parent':'outer'},
                {'id':'main','role':'primary','parent':'middle','shape_ratio':pw*aspect/ph},
                {'id':'detail','role':'support','parent':'main','box':[x-pw/4,y-ph/4,pw/2,ph/2]}]}}
            if i%2:request['constraints']={'anchor':[x,y]}
            result=design(request)
            expected='conditional' if i%2 else 'valid'
            self.assertEqual(result['status'],expected,(request,result))
            self.assertEqual(validate(result['options'][0])['status'],expected)
