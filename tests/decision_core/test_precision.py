import copy
import unittest
from ds.decision_engine import design, validate
from ds.visual_relations import relation_catalog


def brief():
    return {'aspect_ratio':'3:2','techniques':['centered','soft-frontal','analogous'],
            'relations':{
                'attention_mix':{'area':1,'luminance':2,'contrast':1,'color':1,'sharpness':1,'motion':1},
                'optics':{'sensor_mm':[36,24],'focal_mm':50,'distance_m':3,'focus_m':3,'f_number':2.8,'circle_mm':.03},
                'tone':{'curve':[[0,0],[.5,.4],[1,1]],'highlight_rolloff':.6},
                'exposure':{'duration_s':.01,'camera_path':[[0,0],[.02,0]],'interval_s':.1},
                'regions':[
                    {'id':'P','role':'primary','box':[.25,.2,.5,.6],'layer':'mid',
                     'attention':{'area':.3,'luminance':.8,'contrast':.7,'color':.3,'sharpness':1,'motion':.2},
                     'space':{'distance_m':3,'haze':.05,'contrast_retention':.9},
                     'focus_detail':{'sharpness':.9,'bokeh':'round'},
                     'color':{'hex':'#80a0c0','role':'dominant','intrinsic_hex':'#6080a0','area':.3},
                     'surface':{'reflectance':'glossy','normal':[0,0,1],'roughness':.2,'texture_period_mm':4,'texture_angle_deg':35,'texture_contrast':.6},
                     'finish':{'input_value':.5,'grain':.1,'glow':.2,'edge_softness':.1,'shadow_detail':.7,'stroke':'none'},
                     'motion':{'path':[[.4,.5],[.5,.54]],'interval_s':.1}},
                    {'id':'B','role':'quiet','box':[0,0,1,.18],'layer':'far',
                     'attention':{'area':.18,'luminance':.3,'contrast':.2,'color':.1,'sharpness':.2,'motion':0},
                     'space':{'distance_m':12,'haze':.4,'contrast_retention':.4},
                     'color':{'hex':'#293c49','role':'support','intrinsic_hex':'#283848'},
                     'focus_detail':{'sharpness':.3},
                     'surface':{'reflectance':'matte'}},
                ],
                'links':[{'from':'B','to':'P','kind':'leads-to','shape':'curve','points':[[.2,.1],[.33,.3],[.5,.5]]},
                         {'from':'P','to':'B','kind':'separates'}],
                'lights':[{'id':'K','role':'key','azimuth_deg':0,'elevation_deg':30,'angular_size_deg':30,'strength':1,
                           'effects':[{'region':'P','kind':'specular','direct':False,
                                       'path':[{'region':'B','interaction':'reflection','factor':.6}], 'strength':.5},
                                      {'region':'P','kind':'diffuse','direct':True,'strength':.7}]}]
            }}


class TenAxisPrecision(unittest.TestCase):
    def get(self,b=None,expected='valid'):
        r=design(brief() if b is None else b)
        self.assertEqual(r['status'],expected,r)
        p=r['options'][0]; self.assertEqual(validate(p)['status'],expected)
        return p,p['relations']['precision']

    def test_joint_ten_axes(self):
        p,x=self.get()
        self.assertEqual(set(x),{'hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion','layout'})
        self.assertGreater(x['hierarchy']['P']['weighted_target'],x['hierarchy']['B']['weighted_target'])
        self.assertGreater(x['composition'][0]['length_frame_widths'],0)
        self.assertEqual(x['space']['B']['distance_relative_to_primary'],4)
        self.assertAlmostEqual(x['camera']['horizontal_fov_deg'],39.59775,places=3)
        self.assertEqual(x['focus']['P']['defocus_mm'],0)
        self.assertGreater(x['focus']['B']['defocus_mm'],0)
        self.assertEqual(x['lighting']['K'][0]['path_factor'],.6)
        self.assertIsNotNone(x['color']['P']['intrinsic_target_delta'])
        self.assertGreater(x['texture']['P']['projected_period_mm'],0)
        self.assertEqual(x['finish']['global']['curve'],[[0,0],[.5,.4],[1,1]])
        self.assertAlmostEqual(x['motion']['P']['relative_blur_vector'][0],.008)
        self.assertEqual(p['validation']['image_quality'],'not_inspected')

    def test_local_parameter_effect_and_replay(self):
        p,x=self.get(); b=brief()
        b['relations']['regions'][0]['finish']['glow']=.5
        q,y=self.get(b)
        self.assertEqual({k for k in x if x[k]!=y[k]},{'finish'})
        self.assertEqual(x['finish']['regions']['B'],y['finish']['regions']['B'])
        q['relations']['precision']['finish']['regions']['P']['glow']=.8
        self.assertEqual(validate(q)['status'],'invalid')

    def test_missing_optics_does_not_simulate(self):
        b=brief(); del b['relations']['optics']; _,x=self.get(b)
        self.assertIsNone(x['camera']['horizontal_fov_deg'])
        self.assertIsNone(x['focus']['P']['defocus_mm'])
        self.assertIsNone(x['texture']['P']['projected_period_mm'])

    def test_unknowns_and_explicit_conflicts(self):
        cases=[
            (('optics','focus_m'),0),
            (('regions',0,'attention','motion'),2),
            (('regions',0,'space','distance_m'),-1),
            (('regions',0,'finish','glow'),[]),
            (('regions',0,'color','intrinsic_hex'),'bad'),
            (('lights',0,'effects',0,'path',0,'region'),'unknown'),
            (('tone','curve'),[[.5,.5],[.2,.8]]),
            (('exposure','interval_s'),0),
        ]
        for path,v in cases:
            with self.subTest(path=path):
                b=brief(); r=b['relations']
                for k in path[:-1]:r=r[k]
                r[path[-1]]=v
                self.assertEqual(design(b)['status'],'invalid')
        b=brief();b['relations']['regions'][1]['space']['distance_m']=1
        b['relations']['links'].append({'from':'P','to':'B','kind':'occludes'})
        self.assertEqual(design(b)['status'],'invalid')

    def test_tilted_plane_and_actual_camera_geometry(self):
        b=brief()
        b['techniques'].append('tilted-plane')
        b['relations']['optics']['focus_plane_normal']=[1,0,1]
        b['relations']['regions'][0]['space']['position_m']=[.5,0,3]
        b['relations']['regions'][0]['space']['extent_m']=.6
        b['available']={'visual_plane':True}
        _,x=self.get(b)
        self.assertAlmostEqual(x['focus']['P']['focus_distance_m'],2.5)
        self.assertGreater(x['focus']['P']['defocus_mm'],0)
        self.assertAlmostEqual(x['space']['P']['projected_extent_mm'],600*50/2950,places=6)
        self.assertEqual(x['finish']['regions']['P']['tone_curve_sample'],.4)
        b['relations']['regions'][0]['space']['position_m']=[.5,0,4]
        self.assertEqual(design(b)['status'],'invalid')

    def test_independent_channels_and_missing_values(self):
        b=brief()
        b['relations']['attention_mix']['motion']=0
        del b['relations']['regions'][1]['attention']['motion']
        _,x=self.get(b)
        self.assertIsNotNone(x['hierarchy']['B']['weighted_target'])
        self.assertIsNone(x['finish']['regions']['B'].get('tone_curve_sample'))
        self.assertEqual(x['camera']['exposure']['duration_s'],.01)

    def test_each_dimension_changes_only_intended_derived_channels(self):
        b=brief();_,before=self.get(b)
        cases=[
            (('regions',0,'attention','contrast'),.3,{'hierarchy'}),
            (('links',0,'points'),[[.2,.1],[.45,.2],[.5,.5]],{'composition'}),
            (('regions',1,'space','haze'),.7,{'space'}),
            (('optics','sensor_mm'),[48,32],{'camera'}),
            (('optics','f_number'),5.6,{'camera','focus'}),
            (('lights',0,'angular_size_deg'),45,{'lighting'}),
            (('regions',0,'color','intrinsic_hex'),'#ff0000',{'color'}),
            (('regions',0,'surface','texture_period_mm'),8,{'texture'}),
            (('tone','highlight_rolloff'),.8,{'finish'}),
            (('regions',0,'motion','path'),[[.4,.5],[.5,.6]],{'motion'}),
        ]
        for path,v,expected in cases:
            with self.subTest(path=path):
                req=copy.deepcopy(b);r=req['relations']
                for k in path[:-1]:r=r[k]
                r[path[-1]]=v
                _,after=self.get(req)
                self.assertEqual({k for k in before if before[k]!=after[k]},expected)

    def test_precision_malformed_values_and_extreme_finite_inputs(self):
        import json
        paths=[
            ('attention_mix','area'),('regions',0,'attention','contrast'),('regions',0,'space','distance_m'),
            ('regions',0,'space','position_m'),('regions',0,'focus_detail','sharpness'),
            ('regions',0,'color','intrinsic_hex'),('regions',0,'surface','texture_period_mm'),
            ('regions',0,'finish','grain'),('regions',0,'motion','path'),('optics','sensor_mm'),
            ('optics','focus_m'),('optics','f_number'),('tone','curve'),('exposure','camera_path'),
            ('lights',0,'angular_size_deg'),('lights',0,'effects',0,'path'),('links',0,'coverage'),
        ]
        for path in paths:
            for val in (None,[],{},True,False,'x',-1,0,10**1000,1e300,1e-300,[0,0,0],{'x':1}):
                req=brief();r=req['relations']
                for k in path[:-1]:r=r[k]
                r[path[-1]]=val
                output=design(req)
                json.dumps(output,allow_nan=False)
                if output.get('options'):self.assertEqual(validate(output['options'][0])['status'],output['status'])

    def test_physical_optics_bind_unlocked_equivalent_and_preserve_lock(self):
        b=brief();b['relations']['optics']['sensor_mm']=[24,16]
        p,x=self.get(b)
        self.assertAlmostEqual(p['decisions']['camera']['focal_mm'],75)
        self.assertAlmostEqual(x['camera']['diagonal_equivalent_mm'],75)
        b['constraints']={'focal_mm':85}
        p,x=self.get(b)
        self.assertEqual(p['decisions']['camera']['focal_mm'],85)
        self.assertIn('OPTICAL_VIEW_ANGLE_NOTE',{i['code'] for i in p['validation']['issues']})

    def test_distinct_mediated_style_and_aspect_combinations(self):
        from itertools import product
        n=0
        for aspect,medium,focus,focal in product(
            ('9:16','4:5','1:1','3:2','16:9','21:9'),
            ('cinematic','cg-render','watercolor','linework','flat-graphic'),
            ('selective-focus','deep-focus','layered-focus'),
            (28,50,85)):
            b=brief();b['aspect_ratio']=aspect
            b['techniques'] += [medium,focus]
            b['relations']['optics']['focal_mm']=focal
            p,x=self.get(b,'conditional' if focus=='deep-focus' or medium=='linework' else 'valid')
            if focus=='deep-focus':
                self.assertFalse(x['focus']['B']['within_circle_target'])
                self.assertEqual(next(r['status'] for r in p['technique_receipts'] if r['id']==focus),'conditional')
            self.assertEqual(p['author_brief'],b)
            self.assertEqual(len(x),11)
            self.assertEqual(p['decisions']['composition']['aspect_ratio'],aspect)
            self.assertTrue(p['decisions']['composition']['no_crop'])
            self.assertIn(medium,p['decisions']['finish']['techniques'])
            self.assertEqual(p['decisions']['finish'].get('medium'),{'cg-render':'cg','watercolor':'painting','flat-graphic':'graphic'}.get(medium))
            n+=1
        self.assertEqual(n,270)

    def test_schema_discoverability(self):
        c=relation_catalog()
        self.assertIn('precision_schema',c)
        self.assertIn('optics',c['root_fields'])
        self.assertIn('attention',c['region_fields'])
        self.assertEqual(len(c['precision_schema']['axis_controls']),10)
