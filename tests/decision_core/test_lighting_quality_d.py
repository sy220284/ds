"""Authored lighting mechanisms must distinguish actual local effects from plans."""
import copy
import unittest
from ds.decision_engine import design, validate, validate_report


def region(rid='P', **kw):
    return {'id':rid,'role':'primary' if rid=='P' else 'support',**kw}


def effect(rid='P', **kw):
    return {'region':rid,'kind':'diffuse','direct':True,'strength':1,**kw}


def light(lid='K', **kw):
    return {'id':lid,'role':'key','strength':1,'azimuth_deg':0,'elevation_deg':0,**kw}


def shadow(blocker='A',receiver='P',source='K',**kw):
    return {'light':source,'blocker':blocker,'receiver':receiver,'coverage':.3,**kw}


def brief(name,regions=(),lights=(),shadows=(),links=(),scope=None,**kw):
    return {'techniques':[name if scope is None else {'id':name,'scope':scope}],
            'relations':{'regions':list(regions),'lights':list(lights),'shadows':list(shadows),'links':list(links)},**kw}


class LightingQualityD(unittest.TestCase):
    def check(self,b,status='bound'):
        out=design(b)
        self.assertNotEqual(out['status'],'invalid',out)
        p=out['options'][0]
        self.assertEqual(p['technique_receipts'][0]['status'],status,p['technique_receipts'])
        self.assertEqual(p['author_brief'],b)
        self.assertEqual(validate(p),p['validation'])
        self.assertEqual(validate_report(out)['status'],out['status'])
        return p

    def test_soft_frontal_requires_compatible_actual_soft_light(self):
        regs=[region(surface={'normal':[0,0,1]})]
        src=light(quality='soft',effects=[effect()])
        b=brief('soft-frontal',regs,[src],scope={'light':'K'})
        self.check(b)
        src['quality']='hard';self.check(b,'conditional')
        src['quality']='soft';src['azimuth_deg']=180;regs[0]['surface']['normal']=[0,0,-1]
        self.check(b,'conditional')
        src['azimuth_deg']=89.9;regs[0]['surface']['normal']=[1,0,0];self.check(b,'conditional')
        src['azimuth_deg']=0;regs[0]['surface']['normal']=[0,0,1];src['effects'][0]['strength']=0
        self.check(b,'conditional')
        self.check(brief('soft-frontal'),'conditional')

    def test_side_light_keeps_author_angle_but_requires_lateral_contribution(self):
        r=region(surface={'normal':[1,0,.3]})
        src=light(azimuth_deg=48,effects=[effect()])
        b=brief('side-light',[r],[src],scope={'light':'K'})
        p=self.check(b);self.assertEqual(p['relations']['lights'][0]['azimuth_deg'],48)
        src['azimuth_deg']=0;self.check(b,'conditional')
        src['azimuth_deg']=.001;r['surface']['normal']=[1,0,1];self.check(b,'conditional')
        src['azimuth_deg']=45;self.check(b)
        src['azimuth_deg']=-48;r['surface']['normal']=[-1,0,.3];self.check(b)
        r['surface']['normal']=[0,0,1];self.check(b,'conditional')
        r['surface']['normal']=[-1,0,.3]
        src['effects'][0]['strength']=0;self.check(b,'conditional')
        self.check(brief('side-light'),'conditional')

    def test_rim_requires_backside_edge_response(self):
        r=region(surface={'normal':[.8,0,-.6]})
        src=light(azimuth_deg=145,effects=[effect(kind='rim')])
        b=brief('rim-light',[r],[src],scope={'light':'K'})
        self.check(b)
        src['effects'][0]['kind']='diffuse';self.check(b,'conditional')
        src['effects'][0]['kind']='rim';src['azimuth_deg']=0;self.check(b,'conditional')
        self.check(brief('rim-light'),'conditional')

    def test_split_light_compares_same_authored_form(self):
        a=region('A',parent='P',surface={'normal':[1,0,0]})
        dark=region('B',parent='P',surface={'normal':[-1,0,0]})
        src=light(azimuth_deg=90,effects=[effect('A'),effect('B',strength=0)])
        b=brief('split-light',[region(),a,dark],[src],scope={'light':'K'})
        self.check(b)
        dark.pop('parent');self.check(b,'conditional')
        # Geometrically shared authored boundary can establish the form without parent metadata.
        a.pop('parent');a['contour']=[[.2,.2],[.5,.2],[.5,.6],[.2,.6],[.2,.2]]
        dark['contour']=[[.5,.2],[.8,.2],[.8,.6],[.5,.6],[.5,.2]]
        b['relations']['links']=[{'from':'A','to':'B','kind':'connects'}];self.check(b)
        b['relations']['links'][0]['coverage']=0;self.check(b,'conditional')

    def test_hard_shadow_preserves_soft_author_but_does_not_confirm_hard_edge(self):
        src=light(quality='hard');s=shadow(edge_softness=0)
        b=brief('hard-shadow',[region(),region('A')],[src],[s],scope={'light':'K'})
        self.check(b)
        src['quality']='soft';s['edge_softness']=1
        p=self.check(b,'conditional');self.assertEqual(p['relations']['lights'][0]['quality'],'soft')
        # Even an extended source may have an expressly sharp contact edge.
        s['edge_softness']=0;self.check(b)
        s['coverage']=0;self.check(b,'conditional')

    def test_negative_fill_is_local_actual_subtraction_not_absence_of_fill(self):
        regs=[region(),region('A',parent='P'),region('B',parent='P'),region('C')]
        k=light(effects=[effect('A'),effect('B')])
        f=light('F',role='ambient',quality='diffuse',effects=[effect('A',strength=0),effect('B')])
        s=shadow('C','A','F',coverage=1)
        b=brief('negative-fill',regs,[k,f],[s],scope={'region':'A'})
        self.check(b)
        b['techniques'][0]['scope']={'region':'B'};self.check(b,'conditional')
        b['techniques'][0]['scope']={'region':'A'};s['light']='K';self.check(b,'conditional')
        s['light']='F';s['coverage']=0;self.check(b,'conditional')
        s['coverage']=1;f['effects'][0]['strength']=1;self.check(b,'conditional')
        f['effects'][0]['strength']=0;k['strength']=0;self.check(b) # natural ambient can be shaped without a second key
        b['techniques'][0]['scope']={'regions':['A','C']};self.check(b,'conditional')
        b['techniques'][0]['scope']={'regions':['A','B']};self.check(b)
        b['techniques'][0]['scope']={'region':'A'};f['effects'][1]['strength']=0;self.check(b,'conditional')
        self.check(brief('negative-fill',constraints={'fill':'none'}),'conditional')

    def test_raking_uses_nonzero_texture_mechanism(self):
        surf={'normal':[0,0,1],'texture':True,'texture_contrast':.7,'relief_height_mm':.1}
        r=region(surface=surf);src=light(azimuth_deg=80,effects=[effect()])
        b=brief('raking-light',[r],[src],scope={'light':'K'})
        self.check(b)
        surf.update(texture_contrast=0,relief_height_mm=0);self.check(b,'conditional')
        surf['relief_height_mm']=.1;self.check(b)
        surf['relief_height_mm']=0;surf['texture_bands']=[{'period_mm':1,'contrast':.5}];self.check(b)
        surf.pop('texture_contrast');surf.pop('relief_height_mm');surf['texture_bands'][0]['contrast']=0
        self.check(b,'conditional');surf['texture_bands'][0]['contrast']=.5;self.check(b)
        src['azimuth_deg']=0;self.check(b,'conditional')

    def test_soft_ambient_needs_effective_receive_scope(self):
        src=light(role='ambient',quality='diffuse',effects=[effect()]);b=brief('soft-ambient',[region()],[src],scope={'light':'K'})
        self.check(b)
        src['effects'][0]['strength']=0;self.check(b,'conditional')
        src['effects'][0]['strength']=1;src['quality']='hard';self.check(b,'conditional')

    def test_gobo_not_full_unpatterned_occlusion(self):
        s=shadow();src=light();b=brief('gobo',[region(),region('A')],[src],[s],scope={'light':'K'})
        self.check(b)
        b['relations']['regions'].append(region('B'))
        whole=shadow('B',coverage=1);b['relations']['shadows'].append(whole)
        self.check(b,'conditional')
        whole['coverage']=0;self.check(b)
        b['relations']['shadows'].pop()
        s['coverage']=1;self.check(b,'conditional')
        # Real projected pattern or mixed reception retains a valid design.
        b['relations']['regions'][1]['contour']=[[.1,.1],[.2,.1],[.2,.2],[.1,.1]]
        src['effects']=[effect(direct=False,coverage=.5,pattern_source='A')];self.check(b)
        src['effects'][0]['coverage']=0;self.check(b,'conditional')

    def test_bounce_uses_reflected_contribution_not_source_role(self):
        rs=[region(),region('A',surface={'reflectance':'matte'})]
        reflected=effect(direct=False,path=[{'region':'A','interaction':'reflection','factor':.7}])
        src=light(effects=[effect(),reflected])
        b=brief('bounce',rs,[src],scope={'light':'K'})
        self.check(b)
        reflected['path'][0]['factor']=0;self.check(b,'conditional')
        reflected['path'][0]['factor']=.7;src['role']='fill';self.check(b)
        b['techniques'][0]['scope']={'region':'A'};self.check(b)
        b['relations']['regions'].append(region('X'));b['techniques'][0]['scope']={'region':'X'};self.check(b,'conditional')

    def test_frame_recipe_cannot_borrow_other_lights(self):
        r=region(surface={'normal':[1,0,.3]})
        main=light(azimuth_deg=0,effects=[effect()]);support=light('F',role='fill',azimuth_deg=65,effects=[effect()])
        b=brief('side-light',[r],[main,support],scope='frame',constraints={'key_azimuth_deg':0})
        p=self.check(b,'conditional');self.assertEqual(p['decisions']['lighting']['key_azimuth_deg'],0)
        b['techniques']=[{'id':'side-light','scope':{'light':'F'}}];self.check(b)

    def test_existing_advanced_lighting_not_reduced(self):
        # Representative coexistence of distinct ambient obstruction and subtractive shaping.
        b=brief('ambient-occlusion',[region(),region('A')],[light(role='ambient',quality='diffuse')],[shadow()],scope={'region':'P'})
        self.check(b)
        same=copy.deepcopy(b);same['techniques']=[{'id':'negative-fill','scope':{'region':'P'}}]
        self.check(same,'conditional')


def facial_regions():
    # Region IDs are arbitrary; only explicit landmark semantics participate.
    return [region(box=[.15,.15,.7,.7],landmark='face'),
            region('N',parent='P',anchor=[.5,.44],landmark='nose'),
            region('E1',parent='P',anchor=[.36,.35],landmark='eye'),
            region('E2',parent='P',anchor=[.64,.35],landmark='eye'),
            region('M',parent='P',anchor=[.5,.65],landmark='mouth'),
            region('CL',parent='P',box=[.24,.43,.24,.24],landmark='cheek'),
            region('CR',parent='P',box=[.52,.43,.24,.24],landmark='cheek')]


def rembrandt_brief():
    rs=facial_regions()+[
        region('T',parent='CR',contour=[[.57,.5],[.69,.5],[.63,.61],[.57,.5]]),
        region('NS',parent='CR',contour=[[.53,.48],[.57,.5],[.63,.61],[.55,.61],[.53,.48]]),
        region('CS',parent='CR',contour=[[.69,.5],[.75,.52],[.75,.66],[.55,.66],[.55,.61],[.63,.61],[.69,.5]])]
    k=light(azimuth_deg=-48,elevation_deg=40,effects=[effect('CL',coverage=1),effect('T',coverage=1),effect('CS',strength=0)])
    return brief('rembrandt',rs,[k],[shadow('N','NS',coverage=1)],scope={'light':'K'},aspect_ratio='1:1')


def butterfly_brief():
    rs=facial_regions()+[
        region('S',parent='P',contour=[[.5,.46],[.57,.50],[.55,.55],[.5,.53],[.45,.55],[.43,.5],[.5,.46]])]
    k=light(azimuth_deg=3,elevation_deg=42,effects=[effect('CL',coverage=1),effect('CR',coverage=1)])
    return brief('butterfly',rs,[k],[shadow('N','S',coverage=1)],scope={'light':'K'},aspect_ratio='1:1')


class FaceLightingD(unittest.TestCase):
    check=LightingQualityD.check
    def test_rembrandt_triangle_has_actual_joined_shadow_boundaries(self):
        b=rembrandt_brief()
        p=self.check(b);self.assertEqual(p['relations']['lights'][0]['azimuth_deg'],-48)
        rr={r['id']:r for r in b['relations']['regions']}
        # More collinear samples are the same triangular contour.
        rr['T']['contour'].insert(1,[.63,.5]);self.check(b)
        # Nose-cast and dark cheek edges must actually meet; a generic side light does not suffice.
        rr['CS']['contour']=[[.7,.5],[.75,.52],[.75,.66],[.7,.66],[.7,.5]]
        self.check(b,'conditional')

    def test_rembrandt_bright_triangle_is_smaller_than_adjacent_dark_shape(self):
        b=rembrandt_brief();rr={r['id']:r for r in b['relations']['regions']}
        rr['NS']['contour']=[[.57,.5],[.63,.61],[.625,.611],[.565,.5],[.57,.5]]
        rr['CS']['contour']=[[.69,.5],[.695,.5],[.635,.615],[.625,.615],[.625,.611],[.63,.61],[.69,.5]]
        self.check(b,'conditional')

    def test_rembrandt_requires_same_source_and_actual_nose_cast(self):
        b=rembrandt_brief();s=b['relations']['shadows'][0]
        s['coverage']=.5;self.check(b,'conditional')
        s['coverage']=1;s['blocker']='CR';self.check(b,'conditional')
        s['blocker']='N';src=b['relations']['lights'][0];src['effects'][0]['strength']=0
        self.check(b,'conditional')
        src['effects'][0]['strength']=1
        b['relations']['lights'].append(light('Other',role='fill'))
        s['light']='Other';self.check(b,'conditional')
        s['light']='K';src['effects'][2]['strength']=1;self.check(b,'conditional')

    def test_butterfly_is_centered_bilateral_nose_to_mouth_shadow(self):
        b=butterfly_brief();p=self.check(b);self.assertEqual(p['relations']['lights'][0]['azimuth_deg'],3)
        s=next(r for r in b['relations']['regions'] if r['id']=='S')
        original=copy.deepcopy(s['contour'])
        s['contour']=[[.51,.46],[.57,.5],[.55,.55],[.52,.53],[.51,.46]]
        self.check(b,'conditional')
        s['contour']=[[x,y+.18] for x,y in original];self.check(b,'conditional')
        s['contour']=original;b['relations']['lights'][0]['effects'][1]['strength']=0
        self.check(b,'conditional')

    def test_butterfly_respects_local_face_axis_in_rotated_image(self):
        from decimal import Decimal
        b=butterfly_brief();one=Decimal(1)
        def rotate(pt):return [float(one-Decimal(str(pt[1]))),pt[0]]
        for r in b['relations']['regions']:
            if 'box' in r:
                x,y,w,h=r['box'];r['box']=[float(one-Decimal(str(y))-Decimal(str(h))),x,h,w]
            if 'anchor' in r:r['anchor']=rotate(r['anchor'])
            if 'contour' in r:r['contour']=[rotate(p) for p in r['contour']]
        self.check(b)

    def test_two_faces_are_not_interchangeable_and_techniques_distinct(self):
        b=rembrandt_brief();b['techniques']=[{'id':'butterfly','scope':{'light':'K'}}];self.check(b,'conditional')
        b=butterfly_brief();b['techniques']=[{'id':'rembrandt','scope':{'light':'K'}}];self.check(b,'conditional')
        b=butterfly_brief();b['relations']['regions'].append(region('UnrelatedFace',landmark='face'))
        next(r for r in b['relations']['regions'] if r['id']=='CL')['parent']='UnrelatedFace'
        self.check(b,'conditional')

    def test_full_occlusion_of_facial_evidence_is_not_a_visible_light_pattern(self):
        for create,patch,ancestor in ((rembrandt_brief,'T','CR'),(butterfly_brief,'S','P')):
            with self.subTest(create=create.__name__):
                b=create();b['relations']['regions'].extend([region('O'),region('Unrelated')])
                link={'from':'O','to':patch,'kind':'occludes','coverage':1}
                b['relations']['links']=[link];self.check(b,'conditional')
                link['coverage']=0;self.check(b)
                link.update(to=ancestor,coverage=1);self.check(b,'conditional')
                link['to']='Unrelated';self.check(b)

    def test_anatomical_content_not_inferred_from_id_or_available(self):
        b=butterfly_brief();b['available']={'face_receiver':True}
        for r in b['relations']['regions']:r.pop('landmark',None)
        self.check(b,'conditional')
        b=butterfly_brief();b['relations']['regions'][0]['landmark']='unregistered'
        self.assertEqual(design(b)['status'],'invalid')
        from ds.visual_relations import relation_catalog
        schema=relation_catalog()
        self.assertIn('landmark',schema['region_fields']);self.assertIn('nose',schema['region_landmarks'])
