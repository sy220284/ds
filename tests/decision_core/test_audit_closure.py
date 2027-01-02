"""Independent repros of audited design and CLI boundary defects."""
import json
import subprocess
import sys
import unittest
from ds.decision_engine import design, validate


class AuditClosure(unittest.TestCase):
    def option(self, req):
        report = design(req)
        self.assertNotEqual(report['status'], 'invalid', report)
        plan = report['options'][0]
        self.assertEqual(validate(plan)['status'], report['status'])
        return plan

    def test_region_ownership_does_not_inherit_incompatible_depth(self):
        req = {'techniques':['near-focus'], 'relations':{'regions':[
            {'id':'F','role':'support','layer':'far','space':{'distance_m':20},'box':[0,0,1,1]},
            {'id':'P','role':'primary','parent':'F','space':{'distance_m':1},'box':[.2,.2,.6,.6]},
            {'id':'D','role':'support','parent':'P'},
            {'id':'N','role':'support','layer':'near','space':{'distance_m':2}}]}}
        rel = self.option(req)['relations']
        self.assertIsNone(rel['regions']['P']['layer'])
        self.assertIsNone(rel['regions']['D']['layer'])
        self.assertNotEqual(rel['focus_targets']['P']['value'], 'soft')

    def test_read_order_includes_primary_peers_not_microdetails(self):
        req = {'techniques':['ranked-focus'],'relations':{'regions':[
            {'id':'G','role':'support','weight':.5},
            {'id':'P','role':'primary','parent':'G','weight':2},
            {'id':'S','role':'support','parent':'G','weight':1},
            {'id':'D','role':'support','parent':'P','weight':8},
            {'id':'Q','role':'quiet'}]}}
        order=self.option(req)['relations']['read_order']
        self.assertEqual(order,['P','S','G','Q'])
        self.assertNotIn('D',order)
        req['relations']['read_order']=['P','G','Q']
        self.assertEqual(self.option(req)['relations']['read_order'],['P','G','Q'])

    def test_subtractive_fill_cooperates_with_primary_light(self):
        for ids in (['rembrandt','negative-fill'],['negative-fill','rembrandt']):
            p=self.option({'techniques':ids,'available':{'face_receiver':True}})
            l=p['decisions']['lighting']
            self.assertEqual(set(l['techniques']),{'rembrandt','negative-fill'})
            self.assertEqual(l['key_azimuth_deg'],-45)
            self.assertEqual(l['key_elevation_deg'],45)
            self.assertEqual({role for receipt in p['technique_receipts'] for role in receipt['roles']},{'face_pattern','subtractive_fill','key_direction'})
        self.assertEqual(design({'techniques':['rembrandt','butterfly','negative-fill']})['status'],'invalid')

    def test_duplicate_waypoints_do_not_change_geometric_turns(self):
        req={'techniques':['s-curve'],'relations':{'regions':[
            {'id':'p','role':'primary','anchor':[.8,.7]},
            {'id':'a','role':'support','anchor':[.1,.1]}],
            'links':[{'from':'a','to':'p','kind':'leads-to','shape':'s-curve','points':[[.1,.1],[.3,.3],[.5,.2],[.8,.7]]}]}}
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['links'][0]['points'].insert(2,[.3,.3])
        self.assertEqual(design(req)['status'],'valid')

    def test_zero_effect_does_not_create_opaque_transmission(self):
        req={'relations':{'regions':[
            {'id':'p','role':'primary','surface':{'transmission':'opaque'}}],
            'lights':[{'id':'L','role':'practical','effects':[{'region':'p','kind':'transmission','strength':0,'coverage':0}]}]}}
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['lights'][0]['effects'][0].update(strength=1,coverage=1)
        self.assertEqual(design(req)['status'],'invalid')

    def test_zero_light_path_is_not_a_positive_transmission(self):
        req={'relations':{'regions':[
            {'id':'p','role':'primary'},{'id':'g','role':'support','surface':{'transmission':'opaque'}}],
            'lights':[{'id':'L','role':'practical','effects':[{'region':'p','kind':'diffuse','strength':0,
                'path':[{'region':'g','interaction':'transmission','factor':0}]}]}]}}
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['lights'][0]['effects'][0].update(strength=1)
        req['relations']['lights'][0]['effects'][0]['path'][0]['factor']=1
        self.assertEqual(design(req)['status'],'invalid')

    def test_sensor_canvas_mismatch_is_advisory_not_a_crop(self):
        req={'aspect_ratio':'9:16','relations':{'optics':{'sensor_mm':[36,24],'focal_mm':50}}}
        p=self.option(req)
        self.assertIn('SENSOR_CANVAS_NOTE',{i['code'] for i in p['validation']['issues']})
        self.assertTrue(p['decisions']['composition']['no_crop'])
        req['relations']['optics']['sensor_mm']=[18,32]
        self.assertNotIn('SENSOR_CANVAS_NOTE',{i['code'] for i in self.option(req)['validation']['issues']})

    def test_deep_json_is_structured_input_error(self):
        proc=subprocess.run([sys.executable,'-m','ds','design','-'],input='['*10000+'0'+']'*10000,
                            text=True,capture_output=True)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(json.loads(proc.stdout)['status'],'invalid')
        self.assertNotIn('Traceback',proc.stderr)

    def test_reflected_fill_does_not_replace_key_geometry(self):
        req={'techniques':['bounce','rembrandt'],'available':{'reflective_surface':True,'face_receiver':True}}
        light=self.option(req)['decisions']['lighting']
        self.assertEqual(set(light['techniques']),{'rembrandt','bounce'})
        self.assertEqual(light['key_azimuth_deg'],-45)
        self.assertEqual(light['key_elevation_deg'],45)
        req['available']['reflective_surface']=False
        self.assertEqual(design(req)['status'],'invalid')

    def test_focus_detail_disagreement_is_advisory(self):
        p=self.option({'relations':{'regions':[{'id':'p','role':'primary','focus':'soft','focus_detail':{'sharpness':.95}}]}})
        notes={i['code']:i['severity'] for i in p['validation']['issues']}
        self.assertEqual(notes['FOCUS_DETAIL_NOTE'],'warning')

    def test_spatial_techniques_resolve_distinct_related_evidence(self):
        from copy import deepcopy
        base={'aspect_ratio':'1:1','relations':{'regions':[
            {'id':'N','role':'support','layer':'near','box':[.1,.7,.3,.2],
             'space':{'distance_m':1,'extent_m':.2,'contrast_retention':.9,'haze':.1},'surface':{'texture_period_mm':1}},
            {'id':'F','role':'primary','layer':'far','box':[.6,.1,.15,.1],
             'space':{'distance_m':4,'extent_m':.2,'contrast_retention':.4,'haze':.6},'surface':{'texture_period_mm':1}}],
             'links':[{'from':'N','to':'F','kind':'leads-to'}],
             'optics':{'sensor_mm':[36,24],'focal_mm':50}}}
        out={}
        for technique in ['scale-depth','air-perspective','texture-depth','high-distance','deep-distance','level-distance','near-far']:
            req=deepcopy(base);req['techniques']=[technique]
            data=self.option(req)['relations']['space_evidence']
            out[technique]=data
            self.assertEqual(data['technique'],technique)
            self.assertTrue(data['observations'])
        self.assertIn('projected_extent_mm',out['scale-depth']['observations']['N'])
        self.assertIn('contrast_retention',out['air-perspective']['observations']['F'])
        self.assertIn('projected_period_mm',out['texture-depth']['observations']['F'])
        self.assertEqual(out['high-distance']['direction_target'],'vertical')
        self.assertEqual(out['level-distance']['direction_target'],'horizontal')
        self.assertEqual(out['deep-distance']['relations'][0]['kind'],'leads-to')
        self.assertIn('anchor',out['near-far']['observations']['N'])

    def test_deep_graph_resolves_inheritance_and_ancestral_geometry(self):
        rows=[{'id':'P','role':'primary','layer':'mid','box':[.2,.2,.6,.6]}]
        rows.extend({'id':f'A{i}','parent':'P' if i==0 else f'A{i-1}','role':'support'} for i in range(1800))
        req={'relations':{'regions':list(reversed(rows))}}
        rel=self.option(req)['relations']
        self.assertEqual(rel['regions']['A1799']['layer'],'mid')
        req['relations']['regions'][0]['anchor']=[.95,.95]
        self.assertEqual(design(req)['status'],'invalid')

    def test_zero_source_preserves_structure_without_active_transmission(self):
        req={'relations':{'regions':[{'id':'P','role':'primary','surface':{'transmission':'opaque'}}],
            'lights':[{'id':'L','role':'practical','strength':0,
                       'effects':[{'region':'P','kind':'transmission','strength':1}]}]}}
        self.assertEqual(design(req)['status'],'valid')
        req['relations']['lights'][0]['effects'][0]['path']=[{'region':'not-present','interaction':'reflection','factor':0}]
        self.assertEqual(design(req)['status'],'invalid')

    def test_local_bounce_and_subtraction_do_not_change_explicit_fill_or_camera(self):
        req={'techniques':['rembrandt','negative-fill','bounce'],
             'available':{'face_receiver':True,'reflective_surface':True},
             'constraints':{'fill':'low','key_azimuth_deg':-60},
             'relations':{'regions':[{'id':'P','role':'primary'}]}}
        p=self.option(req);light=p['decisions']['lighting']
        self.assertEqual(light['fill'],'low')
        self.assertEqual(light['key_azimuth_deg'],-60)
        self.assertEqual(set(light['techniques']),{'rembrandt','negative-fill','bounce'})
        self.assertEqual(next(r for r in p['technique_receipts'] if r['id']=='bounce')['status'],'conditional')
        self.assertEqual(next(r for r in p['technique_receipts'] if r['id']=='negative-fill')['roles'],['subtractive_fill'])
