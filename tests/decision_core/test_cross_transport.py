"""One actual contribution witness shared by illumination, material and exposure."""
import json
import unittest
from ds.decision_engine import design,validate_report


def region(rid='P',**kw):return {'id':rid,'role':'primary' if rid=='P' else 'support',**kw}
def technique(name,scope):return {'id':name,'scope':scope}
def actual(out):return {r['id']:r['status'] for r in out['options'][0]['technique_receipts']}


def transport_brief(motion='stroboscopic'):
    p=region(motion={'path':[[.2,.3],[.6,.3]],'interval_s':1})
    a=region('A',surface={'transmission':'transparent','normal':[0,0,-1],
                          'surrounding_refractive_index':1,'dispersion':[
                              {'wavelength_nm':450,'refractive_index':2},
                              {'wavelength_nm':650,'refractive_index':2}]})
    e={'region':'P','kind':'diffuse','direct':False,'strength':1,'path':[{'region':'A','interaction':'transmission'}],
       'ray_points_m':[[0,0,1],[1,0,2],[1,0,3]]}
    exp={'duration_s':1,'sampling':{'continuous_weight':0,'pulses':[{'time_s':.25,'weight':1,'light':'K'},
                                                                  {'time_s':.75,'weight':1,'light':'K'}]}}
    return {'techniques':[technique('transmitted-light',{'light':'K'}),technique(motion,{'region':'P'})],
            'relations':{'regions':[p,a],'lights':[{'id':'K','role':'key','strength':1,'azimuth_deg':0,'elevation_deg':0,'effects':[e]}],
                         'exposure':exp}}


def rim_brief():
    return {'techniques':[technique('rim-light',{'light':'K'}),technique('contrast-focus',{'region':'P'}),
                          technique('figure-ground','frame')],
            'relations':{'regions':[region(surface={'normal':[.8,0,-.6]},color={'hex':'#202020'}),
                                    region('Q',color={'hex':'#202020'})],
                         'links':[{'from':'P','to':'Q','kind':'separates'}],
                         'lights':[{'id':'K','role':'key','azimuth_deg':145,'elevation_deg':0,'strength':1,
                                    'effects':[{'region':'P','kind':'rim','direct':True,'strength':1}]}]}}


class CrossTransport(unittest.TestCase):
    def result(self,b,expect):
        out=design(b);self.assertIn(out['status'],('valid','conditional'),out)
        p=out['options'][0];self.assertEqual(actual(out),expect,p['technique_receipts'])
        self.assertEqual(p['author_brief'],b);json.dumps(out,allow_nan=False)
        self.assertEqual(validate_report(out)['status'],out['status'])
        return p['relations']

    def test_sampled_tir_cannot_certify_physical_pulses(self):
        for identity in ('stroboscopic','freeze','flash-drag'):
            with self.subTest(identity=identity):
                b=transport_brief(identity)
                if identity=='flash-drag':b['relations']['exposure']['sampling']['continuous_weight']=.4
                if identity=='freeze': # one actual frozen phase, not a multi-phase strobe
                    del b['relations']['exposure']['sampling']['pulses'][1:]
                expect={'transmitted-light':'conditional',identity:'conditional'}
                g=self.result(b,expect)
                e=g['illumination']['P'][0]
                self.assertTrue(e['active']) # known samples do not prove all-spectrum extinction
                self.assertTrue(all(w['total_internal_reflection'] for w in e['transport'][0]['refraction_angles']))
                self.assertEqual(g['precision']['motion']['P']['exposure_samples'],[])
                b['relations']['regions'][1]['surface']['normal']=[0,0,1]
                expect={name:'bound' for name in expect};g=self.result(b,expect)
                self.assertGreater(len(g['precision']['motion']['P']['exposure_samples']),0)
                # An unknown spectrum remains usable as an authored path;
                # a zero declared transfer does not.
                b['relations']['regions'][1]['surface'].pop('dispersion')
                self.result(b,expect)
                b['relations']['lights'][0]['effects'][0]['path'][0]['factor']=0
                self.result(b,{name:'conditional' for name in expect})

    def test_same_sampled_transport_gate_reaches_existing_other_mechanisms(self):
        b=transport_brief();rel=b['relations'];src=rel['lights'][0];e=src['effects'][0]
        rel['regions'].append(region('E',anchor=[.1,.1]));src['emitter']='E'
        b['techniques']=[technique('motivated-light',{'light':'K'}),technique('transmitted-light',{'light':'K'})]
        self.result(b,{'motivated-light':'conditional','transmitted-light':'conditional'})
        rel['regions'][1]['surface']['normal']=[0,0,1]
        self.result(b,{'motivated-light':'bound','transmitted-light':'bound'})
        rel['regions'].append(region('M',surface={'scattering_per_mm':.2}));b['available']={'scattering_medium':True}
        e['path'].append({'region':'M','interaction':'scattering'});e['ray_points_m'].insert(2,[1,0,2.5])
        b['techniques']=[technique('volume-light',{'light':'K'})]
        self.result(b,{'volume-light':'bound'})
        rel['regions'][1]['surface']['normal']=[0,0,-1]
        self.result(b,{'volume-light':'conditional'})

    def test_rim_appearance_reuses_actual_source_geometry(self):
        b=rim_brief();names=[t['id'] for t in b['techniques']]
        self.result(b,dict.fromkeys(names,'bound'))
        src=b['relations']['lights'][0];p=b['relations']['regions'][0]
        for az,normal in ((0,[.8,0,-.6]),(45,[1,0,0])):
            src['azimuth_deg']=az;p['surface']['normal']=normal
            g=self.result(b,dict.fromkeys(names,'conditional'))
            self.assertEqual(g['links'][0]['separation_cues']['differential_rim_sources'],{})
        src['azimuth_deg']=145;src['effects'][0]['strength']=0
        self.result(b,dict.fromkeys(names,'conditional'))
        src['effects'][0]['strength']=1;src.pop('elevation_deg');src.pop('azimuth_deg')
        self.result(b,dict.fromkeys(names,'conditional'))

    def test_rim_already_declared_actual_indirect_final_segment_can_be_known(self):
        b=rim_brief();names=[t['id'] for t in b['techniques']];src=b['relations']['lights'][0];e=src['effects'][0]
        b['relations']['regions'].append(region('R',surface={'reflectance':'mirror'}))
        src['azimuth_deg']=0;e.update(direct=False,path=[{'region':'R','interaction':'reflection','factor':.8}],
                                    ray_points_m=[[0,0,1],[1,0,4],[0,0,3]])
        # A reflective path is not the same as a direct front lamp: the
        # actual final segment approaches the receiver from behind.
        self.result(b,dict.fromkeys(names,'bound'))
        e.pop('ray_points_m');self.result(b,dict.fromkeys(names,'conditional'))
        e['path'][0]['factor']=0;e['ray_points_m']=[[0,0,1],[1,0,4],[0,0,3]]
        self.result(b,dict.fromkeys(names,'conditional'))
