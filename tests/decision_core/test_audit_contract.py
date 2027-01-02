import copy
import json
import unittest
from ds.decision_engine import design, validate
from .test_decision import cli


def sample():
    return design({'techniques':['centered']})


class AuditContract(unittest.TestCase):
    def test_version_kind_and_provenance_are_required(self):
        base=sample()['options'][0]
        for k in ('kind','schema_version','id','author_brief','decisions','technique_receipts','relations','image_quality'):
            with self.subTest(field=k):
                p=copy.deepcopy(base);p.pop(k)
                self.assertEqual(validate(p)['status'],'invalid')
        for k,v in [('kind','other'),('schema_version',999),('schema_version',True),
                    ('author_brief',[]),('technique_receipts',{})]:
            with self.subTest(field=k):
                p=copy.deepcopy(base);p[k]=v
                self.assertEqual(validate(p)['status'],'invalid')

    def test_derived_export_fields_revalidated(self):
        base=sample()['options'][0]
        for axis,k in [('hierarchy','relation'),('space','separation'),
                       ('camera','perspective_note'),('camera','focal_scope'),
                       ('focus','relation'),('lighting','receiver'),('lighting','shadow_relation'),
                       ('color','relation'),('color','accent_scope'),('texture','relation')]:
            with self.subTest(field=axis+'.'+k):
                p=copy.deepcopy(base);p['decisions'][axis][k]={'wrong':'data'}
                self.assertEqual(validate(p)['status'],'invalid')

    def test_report_contract_rejects_multiple_options_and_wrong_metadata(self):
        base=sample()
        for mutate in (lambda p:p['options'].append(copy.deepcopy(p['options'][0])),
                       lambda p:p.update(kind='unrelated'),lambda p:p.update(schema_version=9),
                       lambda p:p.update(template='bogus'),lambda p:p.update(template='arc-shadow'),
                       lambda p:p.update(unexpected='intimate'),lambda p:p.pop('image_quality'),
                       lambda p:p.update(image_quality='passed')):
            p=copy.deepcopy(base);mutate(p)
            code,out,_=cli('validate','-',data=p)
            self.assertEqual(code,2,out)
            self.assertEqual(out['status'],'invalid')
        self.assertEqual(cli('validate','-',data=base)[0],0)

    def test_old_validation_receipt_is_not_an_authority(self):
        base=sample()
        base['options'][0]['validation']={'status':'invalid','issues':[]}
        self.assertEqual(cli('validate','-',data=base)[0],0)

    def test_design_and_replay_each_coordinate_once(self):
        from unittest.mock import patch
        from ds import decision_engine as engine
        req={'techniques':['centered'],'relations':{'regions':[{'id':'P','role':'primary'}]}}
        with patch.object(engine,'bind_scene',wraps=engine.bind_scene) as bind, patch.object(engine,'resolve_scene',wraps=engine.resolve_scene) as resolve:
            p=design(req)['options'][0]
            self.assertEqual((bind.call_count,resolve.call_count),(1,1))
            self.assertNotEqual(validate(p)['status'],'invalid')
            self.assertEqual((bind.call_count,resolve.call_count),(2,2))

    def test_discovery_matches_actual_input_contract(self):
        from ds.decision_engine import CONSTRAINTS
        code,result,_=cli('catalog','--relations')
        self.assertEqual(code,0)
        self.assertEqual(set(result['decision_inputs']['constraints']),CONSTRAINTS)
        _,result,_=cli('catalog','--id','triangular')
        self.assertEqual(result['techniques'][0]['uses'][0]['evidence'],'triangle')

    def test_author_brief_replay(self):
        report=design({'techniques':['centered'],'constraints':{'anchor':[.52,.5]}})
        self.assertEqual(cli('validate','-',data=report)[0],0)
        for key,value in [('techniques',['thirds']),('constraints',{'anchor':[.5,.5]})]:
            altered=copy.deepcopy(report)
            altered['options'][0]['author_brief'][key]=value
            self.assertEqual(cli('validate','-',data=altered)[0],2)


def reg(i,role='support',**kw):
    return {'id':i,'role':role,**kw}


def req(tech,regions,links=None,**kw):
    r={'regions':regions}
    if links is not None:r['links']=links
    return {'techniques':[tech],'relations':r,**kw}


def codes(r):
    return {x['code'] for x in r.get('issues',r.get('options',[{}])[0].get('validation',{}).get('issues',[]) if r.get('options') else [])}


class AuditCoordination(unittest.TestCase):
    def test_triangle_radial_loop_need_descriptive_evidence(self):
        regs=[reg('P','primary',anchor=[.35,.5]),reg('B',anchor=[.65,.5])]
        self.assertEqual(design(req('triangular',regs))['status'],'conditional')
        self.assertEqual(design(req('triangular',regs+[reg('C',anchor=[.5,.2])]))['status'],'valid')
        self.assertEqual(design(req('triangular',regs+[reg('C',anchor=[.8,.5])]))['status'],'conditional')
        one=[{'from':'B','to':'P','kind':'leads-to','points':[[.65,.5],[.35,.5]]}]
        self.assertEqual(design(req('radial',regs,one))['status'],'conditional')
        two=one+[{'from':'C','to':'P','kind':'leads-to','points':[[.5,.2],[.35,.5]]}]
        self.assertEqual(design(req('radial',regs+[reg('C',anchor=[.5,.2])],two))['status'],'valid')
        self.assertEqual(design(req('closed-loop',regs))['status'],'conditional')
        loop=one+[{'from':'P','to':'B','kind':'leads-to','points':[[.35,.5],[.65,.5]]}]
        self.assertEqual(design(req('closed-loop',regs,loop))['status'],'valid')

    def test_global_anchor_is_one_known_structure_source(self):
        regs=[reg('P','primary'),reg('B',anchor=[.7,.5]),reg('C',anchor=[.5,.2])]
        self.assertEqual(design(req('triangular',regs,constraints={'anchor':[.3,.5]}))['status'],'valid')
        # No author coordinate: the internally planned default is not evidence.
        self.assertEqual(design(req('triangular',regs))['status'],'conditional')

    def test_no_silent_deep_space_substitute(self):
        result=design({'constraints':{'depth':'deep'}})
        self.assertNotEqual(result['status'],'invalid')
        self.assertEqual(result['options'][0]['decisions']['space']['depth'],'deep')
        self.assertEqual(result['options'][0]['decisions']['space']['techniques'],[])

    def test_s_curve_requires_actual_turn_evidence_not_two_points(self):
        regs=[reg('P','primary',anchor=[.7,.7]),reg('B',anchor=[.1,.1])]
        link={'from':'B','to':'P','kind':'leads-to','shape':'s-curve','points':[[.1,.1],[.7,.7]]}
        self.assertEqual(design(req('s-curve',regs,[link],constraints={'visible_height':.4}))['status'],'conditional')
        link['points']=[[.1,.1],[.4,.2],[.5,.5],[.7,.7]]
        self.assertEqual(design(req('s-curve',regs,[link],constraints={'visible_height':.4}))['status'],'valid')

    def test_primary_vertical_extent_and_global_anchor_are_known(self):
        regs=[reg('P','primary'),reg('D',parent='P',anchor=[.5,.9])]
        b=req('centered',regs,constraints={'anchor':[.5,.5],'visible_height':.2})
        self.assertIn('SUBREGION_OUTSIDE_PARENT',codes(design(b)))
        regs[1]['anchor']=[.5,.55]
        self.assertEqual(design(b)['status'],'valid')
        regs=[reg('P','primary'),reg('B',anchor=[.6,.5])]
        b=req('rhythm',regs,[{'from':'P','to':'B','kind':'repeats'}],constraints={'anchor':[.2,.5]})
        p=design(b)['options'][0]
        self.assertAlmostEqual(p['relations']['precision']['composition'][0]['geometry']['anchor_distance_frame_widths'],.4)

    def test_effect_strength_active_and_zero_and_actual_light_direction(self):
        r={'techniques':['silhouette'],'relations':{'regions':[reg('P','primary')],
            'lights':[{'id':'F','role':'fill','effects':[{'region':'P','kind':'diffuse','coverage':1,'strength':1}]}]}}
        active=design(r);self.assertNotEqual(active['status'],'invalid')
        self.assertIn('SILHOUETTE_LOCAL_FILL_NOTE',codes(active))
        l=r['relations']['lights'][0];l['strength']=1;l['effects'][0].update(coverage=0,strength=0)
        inactive=design(r);self.assertNotEqual(inactive['status'],'invalid')
        self.assertNotIn('SILHOUETTE_LOCAL_FILL_NOTE',codes(inactive))
        self.assertEqual(inactive['options'][0]['relations']['illumination']['P'][0]['effect_strength'],0)
        self.assertEqual(inactive['options'][0]['relations']['illumination']['P'][0]['coverage'],0)
        self.assertEqual(design({'techniques':['silhouette'],'constraints':{'fill':'high'}})['status'],'invalid')

    def test_explicit_axial_layer_inversion_and_artistic_mismatch(self):
        regs=[reg('P','primary',layer='near',space={'distance_m':20}),reg('B',layer='far',space={'distance_m':1})]
        self.assertIn('LAYER_DISTANCE_CONFLICT',codes(design(req('layered',regs))))
        for tech,constraint in [('watercolor',{'medium':'photography'}),('overhead',{'pitch_deg':0})]:
            r=design({'techniques':[tech],'constraints':constraint})
            self.assertIn(r['status'],{'valid','conditional'})
            self.assertIn('TECHNIQUE_EXPRESSION_NOTE',codes(r))
            axis='finish' if tech=='watercolor' else 'camera'
            self.assertEqual(r['options'][0]['decisions'][axis][next(iter(constraint))],next(iter(constraint.values())))

    def test_small_valid_area_ratio_does_not_crash(self):
        regs=[reg('P','primary',box=[.5,.5,1e-200,1e-200]),
              reg('B',parent='P',box=[.5,.5,1e-200,1e-200],color={'hex':'#F0A000','role':'accent','area':.1})]
        result=design(req('centered',regs))
        self.assertEqual(result['status'],'valid')
        self.assertNotIn('REGION_COLOR_AREA_NOTE',codes(result))
        json.dumps(result,allow_nan=False)

    def test_shape_ratio_uses_relative_geometry_not_absolute_tolerance(self):
        regs=[reg('P','primary',box=[.5,0,1e-9,1],shape_ratio=1e-8)]
        result=design(req('centered',regs,aspect_ratio='1:1'))
        self.assertIn('SHAPE_RATIO_CONFLICT',codes(result))
