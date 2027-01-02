"""One actual design chain: roles, paths, geometry, lighting, color and materials."""
import copy
import unittest
from ds.decision_engine import design, validate
from .test_decision import cli


def full_brief():
    return {
        'aspect_ratio':'9:16','framing':'full',
        'techniques':['contrast-focus','leading-lines','figure-ground','layered','high-angle',
                      'layered-focus','rim-light','warm-cool',{'id':'material-contrast','scope':{'regions':['P','F']}},'cinematic','static'],
        'relations':{
            'regions':[
                {'id':'P','role':'primary','layer':'mid','box':[.39,.19,.42,.74],
                 'weight':6,'focus':'sharp','color':{'hex':'#e4b596','role':'accent','area':.23},
                 'surface':{'reflectance':'matte','transmission':'opaque','texture':True}},
                {'id':'F','role':'support','layer':'near','box':[0,.61,.25,.37],
                 'weight':2,'focus':'soft','color':{'hex':'#304c65','role':'support','area':.18},
                 'surface':{'reflectance':'glossy','transmission':'transparent'}},
                {'id':'B','role':'quiet','layer':'far','box':[0,0,1,.65],
                 'weight':2,'focus':'soft','color':{'hex':'#233d57','role':'dominant','area':.59},
                 'surface':{'reflectance':'matte','transmission':'opaque'}},
            ],
            'read_order':['P','F','B'],
            'links':[{'from':'F','to':'P','kind':'leads-to','shape':'curve','points':[[.12,.8],[.36,.7],[.60,.56]]},
                     {'from':'P','to':'B','kind':'separates'},
                     {'from':'F','to':'B','kind':'mirror'}],
            'lights':[
                {'id':'K','role':'key','azimuth_deg':145,'elevation_deg':20,'quality':'medium','temperature':'warm','strength':1,
                 'effects':[{'region':'P','kind':'rim'},{'region':'F','kind':'specular'}]},
                {'id':'A','role':'ambient','temperature':'cool','strength':.35,
                 'effects':[{'region':'P','kind':'diffuse'},{'region':'B','kind':'diffuse'}]},
                {'id':'L','role':'practical','azimuth_deg':-50,'elevation_deg':18,'temperature':'warm','strength':.25,
                 'effects':[{'region':'F','kind':'transmission'}]},
            ],
            'shadows':[{'light':'K','blocker':'P','receiver':'B'}]
        }
    }


class VisualRelations(unittest.TestCase):
    def test_complete_relations_drive_actual_ten_dimensional_design(self):
        req=full_brief();rc,out,err=cli('design','-',data=req)
        self.assertEqual(rc,0,(out,err));self.assertEqual(out['status'],'valid',out)
        plan=out['options'][0];d=plan['decisions'];r=plan['relations']
        self.assertEqual(d['composition']['primary_box'],[.39,.19,.42,.74])
        self.assertEqual(d['composition']['anchor'],[.6,.56])
        self.assertEqual(d['lighting']['key_azimuth_deg'],145)
        self.assertNotIn('available',plan['author_brief'])
        self.assertEqual(r['read_order'],['P','F','B'])
        self.assertEqual(r['geometry']['primary_box'],[.39,.19,.42,.74])
        self.assertEqual(r['attention_weights'],{'P':.6,'F':.2,'B':.2})
        self.assertEqual(r['color_areas'],{'accent':.23,'support':.18,'dominant':.59})
        self.assertEqual([l['role'] for l in r['lights']],['key','ambient','practical'])
        self.assertEqual(r['lights'][0]['vector'],d['lighting']['key_vector'])
        self.assertIsNone(r['lights'][1]['vector'])
        self.assertEqual(r['shadows'][0]['receiver'],'B')
        self.assertEqual(r['shadows'][0]['light_vector'],d['lighting']['key_vector'])
        self.assertEqual(plan['author_brief'],req)
        self.assertEqual(cli('validate','-',data=out)[1]['status'],'valid')
        self.assertEqual(out['image_quality'],'not_inspected')
        self.assertNotIn('recommended_option',out)

    def test_shape_fit_uses_canvas_and_preserves_explicit_locks(self):
        req={'techniques':['thirds'],'framing':'full','relations':{
            'regions':[{'id':'P','role':'primary','shape_ratio':1.2}]}}
        narrow=design({**req,'aspect_ratio':'9:16'})
        wide=design({**req,'aspect_ratio':'16:9'})
        self.assertEqual(narrow['status'],'valid',narrow);self.assertEqual(wide['status'],'valid',wide)
        n=narrow['options'][0];w=wide['options'][0]
        self.assertLess(n['decisions']['composition']['visible_height'],w['decisions']['composition']['visible_height'])
        for a in (n,w):
            p=a['relations']['geometry']['primary_box'];ratio=a['relations']['geometry']['canvas_aspect']
            self.assertAlmostEqual(p[2]*ratio/p[3],1.2,places=6)
            self.assertEqual(a['decisions']['composition']['primary_box'],p)
            self.assertGreaterEqual(p[0],0);self.assertLessEqual(p[0]+p[2],1.0000001)
        result=design({**req,'aspect_ratio':'9:16','constraints':{'visible_height':.85}})
        self.assertEqual(result['status'],'invalid')
        self.assertIn('SHAPE_OUT_OF_FRAME',{x['code'] for x in result['issues']})
        # Explicit existing boxes are never reshaped and preserve the author's actual geometry.
        req['relations']['regions'][0]={'id':'P','role':'primary','box':[.11,.12,.5,.7]}
        self.assertEqual(design(req)['options'][0]['decisions']['composition']['primary_box'],[.11,.12,.5,.7])

    def test_owned_facts_conflict_instead_of_being_silently_overwritten(self):
        for change,expected in [
            (lambda b:b.update(constraints={'key_azimuth_deg':0}),'RELATION_CONSTRAINT_CONFLICT'),
            (lambda b:b.update(available={'reflective_surface':False}),'RELATION_EVIDENCE_CONFLICT'),
            (lambda b:b['relations']['lights'][2]['effects'][0].update(region='P'),'OPAQUE_TRANSMISSION_CONFLICT'),
            (lambda b:b['relations']['regions'][2].update(role='primary'),'PRIMARY_REGION_CONFLICT'),
            (lambda b:b['relations']['links'][0].update(to='MISSING'),'UNKNOWN_REGION'),
            (lambda b:b['relations']['links'].append({'from':'B','to':'P','kind':'occludes'}),'OCCLUSION_DEPTH_CONFLICT'),
            (lambda b:b['relations']['regions'][1]['color'].update(area=.9),'COLOR_AREA_CONFLICT'),
        ]:
            with self.subTest(expected=expected):
                b=full_brief();change(b);r=design(b)
                self.assertEqual(r['status'],'invalid',r)
                self.assertIn(expected,{x['code'] for x in r['issues']})

    def test_independent_key_sources_keep_local_directions(self):
        req={'relations':{'regions':[{'id':'P','role':'primary'},{'id':'S','role':'support'}],
             'lights':[{'id':'K1','role':'key','azimuth_deg':-30,'elevation_deg':10,
                        'effects':[{'region':'P','kind':'diffuse'}]},
                       {'id':'K2','role':'key','azimuth_deg':60,'elevation_deg':25,
                        'effects':[{'region':'S','kind':'diffuse'}]}]}}
        out=design(req);self.assertIn(out['status'],{'valid','conditional'},out)
        p=out['options'][0]
        self.assertIsNone(p['decisions']['lighting'].get('key_azimuth_deg'))
        self.assertEqual([l['azimuth_deg'] for l in p['relations']['lights']],[-30,60])
        self.assertNotIn('MULTIPLE_KEY_LIGHTS',{i['code'] for i in p['validation']['issues']})
        req['relations']['lights'][1]['effects'][0]['region']='P'
        out=design(req);self.assertIn(out['status'],{'valid','conditional'},out)
        self.assertTrue(any(i['code']=='MULTIPLE_KEY_LIGHTS' and i['severity']=='warning'
                            for i in out['options'][0]['validation']['issues']))

    def test_open_visual_choices_and_warnings_do_not_block(self):
        req=full_brief()
        req['relations']['regions'][0]['weight']=1
        req['relations']['regions'][1]['weight']=5
        out=design(req)
        self.assertEqual(out['status'],'valid',out)
        self.assertIn('VISUAL_WEIGHT_COMPETITION',{x['code'] for x in out['options'][0]['validation']['issues']})
        req=full_brief();req['relations']['regions'][1]['box']=[.35,.35,.20,.20]
        req['relations']['links'].append({'from':'F','to':'P','kind':'occludes'})
        out=design(req);self.assertEqual(out['status'],'valid',out)
        req['relations']['regions'][0]['protected']=True
        out=design(req);self.assertEqual(out['status'],'invalid',out)
        self.assertIn('PROTECTED_REGION_OCCLUDED',{x['code'] for x in out['issues']})

    def test_validation_recomputes_visual_relation_derived_values(self):
        plan=design(full_brief())['options'][0]
        for mutate in (
            lambda p:p['relations']['lights'][0].update(vector=[0,0,1]),
            lambda p:p['relations']['attention_weights'].update(P=.99),
            lambda p:p['relations']['links'][0].update(to='B'),
            lambda p:p['author_brief']['relations']['lights'][0].update(azimuth_deg=90),
            lambda p:p['author_brief'].update(available={'leading_line':False}),
            lambda p:p.pop('author_brief'),
        ):
            with self.subTest(mutate=mutate):
                altered=copy.deepcopy(plan);mutate(altered)
                self.assertEqual(validate(altered)['status'],'invalid')

    def test_malformed_relations_and_json_never_traceback(self):
        for bad in ([],None,{'bogus':1},{'regions':[{}]},{'regions':[{'id':{},'role':'primary'}]},
                    {'regions':[{'id':'a','role':[]} ]},{'lights':[{'id':'K','role':'key','azimuth_deg':False}]},
                    {'regions': [{'id':'P','role':'primary','shape_ratio':10**1000}]},
                    {'regions':[{'id':'P','role':'primary','color':{'hex':'#123456','role':[]}}]},
                    {'links':[{'from':'P','to':'X','kind':[]}]},
                    {'regions':[{'id':'P','role':'primary','box':[0,0,2,1]}]}):
            r=design({'techniques':['thirds'],'relations':bad})
            self.assertEqual(r['status'],'invalid',r)

    def test_normal_manual_and_explicit_combinations_select_single_design(self):
        r=design({'techniques':['side-light']})
        self.assertEqual(len(r['options']),1,r)
        self.assertIn(r['status'],{'valid','conditional'})
        self.assertFalse(r['options'][0]['relations'].get('regions'))
        req={'techniques':['side-light','analogous'],'relations':{'regions':[{'id':'P','role':'primary','box':[.33,.13,.55,.75]}]}}
        r=design(req)
        self.assertIn(r['status'],{'valid','conditional'},r)
        self.assertEqual(len(r['options']),1)
        self.assertEqual(r['options'][0]['decisions']['composition']['primary_box'],[.33,.13,.55,.75])
        self.assertNotIn('recommended_option',r)

    def test_read_layout_light_targets_and_palette_are_joined_by_region(self):
        out=design(full_brief());p=out['options'][0];r=p['relations']
        self.assertEqual(r['layers'],{'near':['F'],'mid':['P'],'far':['B'],'unspecified':[]})
        self.assertEqual(r['focus_targets']['P'],{'value':'sharp','source':'author'})
        self.assertEqual(r['focus_targets']['F']['source'],'author')
        self.assertEqual([x['source'] for x in r['illumination']['P']],['K','A'])
        self.assertEqual([x['kind'] for x in r['illumination']['F']],['specular','transmission'])
        self.assertEqual(r['illumination']['P'][0]['temperature'],'warm')
        self.assertGreater(r['palette']['P']['target_relative_luminance'],r['palette']['B']['target_relative_luminance'])
        self.assertIn('target_hue_deg',r['palette']['P'])
        self.assertGreater(r['links'][1]['target_luminance_difference'],0)

    def test_multiple_composition_paths_cooperate_instead_of_hard_locking(self):
        req=full_brief()
        req['techniques'][1]={'id':'leading-lines','scope':{'link':0}}
        req['techniques'].insert(2,'diagonal')
        req['relations']['links'][0]['technique']='leading-lines'
        req['relations']['links'].append({'kind':'leads-to','from':'B','to':'P','shape':'straight','technique':'diagonal','points':[[.1,.2],[.6,.56]]})
        out=design(req);self.assertIn(out['status'],{'valid','conditional'},out)
        p=out['options'][0]
        self.assertEqual(set(p['decisions']['composition']['techniques']),{'leading-lines','diagonal','figure-ground'})
        self.assertEqual(validate(p)['status'],out['status'])
        self.assertEqual(next(r for r in p['technique_receipts'] if r['id']=='leading-lines')['status'],'bound')
        self.assertEqual(next(r for r in p['technique_receipts'] if r['id']=='leading-lines')['scope'],{'kind':'link','ids':[0]})
        self.assertEqual(len(p['relations']['links']),4)
        # Unbound selected paths remain conditional, not a fake physical constraint.
        req=full_brief();req['techniques'].insert(2,{'id':'s-curve','scope':{'link':0}})
        out=design(req);self.assertEqual(out['status'],'conditional',out)
        self.assertEqual(next(r for r in out['options'][0]['technique_receipts'] if r['id']=='s-curve')['status'],'conditional')

    def test_known_gray_target_and_light_roles_do_not_invent_hues(self):
        req=full_brief()
        req['techniques'][req['techniques'].index('warm-cool')]='achromatic'
        out=design(req); self.assertEqual(out['status'],'invalid')
        self.assertIn('ACHROMATIC_TARGET_CONFLICT',{x['code'] for x in out['issues']})
        for r in req['relations']['regions']:r['color']['hex']='#777777'
        out=design(req);self.assertEqual(out['status'],'valid')
        self.assertIsNone(out['options'][0]['relations']['palette']['P']['target_hue_deg'])

    def test_catalog_exposes_relation_contract_without_new_commands(self):
        rc,out,err=cli('catalog','--relations')
        self.assertEqual(rc,0,(out,err))
        self.assertEqual(out['kind'],'visual_relation_catalog')
        self.assertIn('ambient',out['light_roles'])
        self.assertIn('mirror',out['link_kinds'])
        self.assertIn('shape_ratio',out['region_fields'])
        rc,_,_=cli('catalog','--relations','--templates');self.assertEqual(rc,2)

    def test_planned_shape_retains_a_margin_without_constraining_existing_boxes(self):
        req={'techniques':['thirds'],'aspect_ratio':'9:16','relations':{'regions':[{'id':'P','role':'primary','shape_ratio':2.0}]}}
        r=design(req);self.assertEqual(r['status'],'valid',r)
        b=r['options'][0]['relations']['geometry']['primary_box']
        self.assertGreater(b[0],0)
        self.assertLess(b[0]+b[2],1)
        self.assertAlmostEqual(r['options'][0]['relations']['geometry']['visible_shape_ratio'],2)
        req['relations']['regions'][0]={'id':'P','role':'primary','box':[0,0,1,1]}
        r=design(req);self.assertEqual(r['options'][0]['relations']['geometry']['primary_box'],[0,0,1,1])

    def test_palette_area_and_region_geometry_are_checked_together(self):
        req=full_brief()
        req['relations']['regions'][0]['color']['area']=.40
        req['relations']['regions'][2]['color']['area']=.40
        out=design(req);self.assertEqual(out['status'],'valid')
        self.assertIn('REGION_COLOR_AREA_NOTE',{x['code'] for x in out['options'][0]['validation']['issues']})
        self.assertEqual(out['options'][0]['relations']['regions']['P']['role'],'primary')
        self.assertEqual(out['options'][0]['relations']['regions']['P']['surface']['transmission'],'opaque')

    def test_relative_light_pattern_is_advisory_not_false_certainty(self):
        r=design({'techniques':['rembrandt'],'available':{'face_receiver':True},'constraints':{'key_azimuth_deg':0,'key_elevation_deg':0}})
        self.assertEqual(r['status'],'conditional')
        self.assertEqual(r['options'][0]['decisions']['lighting']['key_azimuth_deg'],0)
        self.assertEqual(r['options'][0]['decisions']['lighting']['key_elevation_deg'],0)
        self.assertTrue(any(x['severity']=='conditional' for x in r['options'][0]['validation']['issues']))

    def test_reserved_space_and_light_quality_are_checked_without_overrestriction(self):
        req={'techniques':['negative-space'],'aspect_ratio':'1:1','constraints':{'visible_height':1,'anchor':[.5,.5]},
             'relations':{'regions':[{'id':'P','role':'primary','shape_ratio':1}]}}
        r=design(req);self.assertEqual(r['status'],'conditional')
        self.assertIn('NEGATIVE_SPACE_CONFLICT',{x['code'] for x in r['options'][0]['validation']['issues']})
        req=full_brief();req['constraints']={'negative_space':'right'}
        r=design(req);self.assertEqual(r['status'],'valid')
        self.assertIn('NEGATIVE_SPACE_DIRECTION_NOTE',{x['code'] for x in r['options'][0]['validation']['issues']})
        req=full_brief();req['techniques'][6]='hard-shadow'
        req['relations']['lights'][0].update(quality='diffuse')
        r=design(req);self.assertEqual(r['status'],'conditional')
        self.assertEqual(r['options'][0]['decisions']['lighting']['quality'],'diffuse')
        self.assertTrue(any(x['severity']=='warning' for x in r['options'][0]['validation']['issues']))

    def test_fine_receiver_normals_and_light_colors_are_not_simulated_brightness(self):
        req=full_brief()
        # Separate local surface from full shape; one directionally known receiver.
        req['relations']['regions'].append({'id':'D','role':'support','parent':'P','layer':'mid',
            'box':[.48,.2,.15,.17],'protected':True,
            'surface':{'reflectance':'glossy','transmission':'opaque','normal':[0,0,2],'roughness':.2}})
        req['relations']['lights'][1].update(azimuth_deg=0,elevation_deg=0,color_hex='#92c3ed')
        req['relations']['lights'][1]['effects'].append({'region':'D','kind':'diffuse','direct':True,'coverage':.8,'strength':.2})
        req['relations']['regions'][2]['surface']['normal']=[0,1,0]
        r=design(req);self.assertEqual(r['status'],'valid',r)
        x=r['options'][0]['relations']
        self.assertEqual(x['regions']['D']['surface']['normal'],[0,0,1])
        self.assertEqual(x['regions']['D']['parent'],'P')
        self.assertEqual(x['illumination']['D'][0]['incidence_cosine'],1)
        self.assertEqual(x['illumination']['D'][0]['coverage'],.8)
        self.assertEqual(x['illumination']['D'][0]['color_hex'],'#92c3ed')
        self.assertIn('plane_tangent_hint',x['shadows'][0])
        self.assertEqual(x['shadows'][0]['scope'],'light_direction_not_projected_shadow_pixels')
        self.assertEqual(r['image_quality'],'not_inspected')
        # Back-facing *explicit direct diffuse* is a geometrical conflict,
        # unlike indirect ambient or a transmitted/rim response.
        req['relations']['lights'][1]['azimuth_deg']=180
        r=design(req);self.assertEqual(r['status'],'invalid',r)
        self.assertIn('DIRECT_RECEIVER_BACKFACE',{x['code'] for x in r['issues']})
        req['relations']['lights'][1]['effects'][-1]['direct']=False
        r=design(req);self.assertEqual(r['status'],'valid',r)
        self.assertIsNone(r['options'][0]['relations']['illumination']['D'][0]['incidence_cosine'])

    def test_protected_subregions_and_tentative_occlusion_do_not_guess_pixels(self):
        req=full_brief();req['relations']['regions'].append({'id':'D','role':'support','parent':'P','layer':'mid',
            'box':[.42,.24,.14,.17],'protected':True})
        req['relations']['regions'][1]['box']=[.4,.2,.25,.25]
        req['relations']['links'].append({'from':'F','to':'P','kind':'occludes'})
        r=design(req);self.assertEqual(r['status'],'valid',r)
        self.assertIn('PROTECTED_SUBREGION_RISK',{x['code'] for x in r['options'][0]['validation']['issues']})
        req['relations']['regions'][-1]['box']=[.01,.02,.15,.17]
        r=design(req);self.assertEqual(r['status'],'invalid',r)
        self.assertIn('SUBREGION_OUTSIDE_PARENT',{x['code'] for x in r['issues']})

    def test_transmission_factor_and_local_strength_remain_authored(self):
        req=full_brief();req['relations']['regions'][1]['surface']['transmission_factor']=.65
        req['relations']['lights'][2]['effects'][0].update(coverage=.25,strength=.42,direct=False)
        out=design(req);self.assertEqual(out['status'],'valid')
        e=out['options'][0]['relations']['illumination']['F'][-1]
        self.assertEqual((e['coverage'],e['effect_strength'],e['direct']),(.25,.42,False))
        req['relations']['regions'][0]['surface']['transmission_factor']=.4
        out=design(req);self.assertEqual(out['status'],'invalid')
        self.assertIn('OPAQUE_TRANSMISSION_CONFLICT',{x['code'] for x in out['issues']})

    def test_local_area_and_weight_do_not_dilute_root_visual_order(self):
        req=full_brief()
        req['relations']['regions'].append({'id':'D','role':'support','parent':'P','layer':'mid','box':[.48,.2,.15,.17],
             'color':{'hex':'#e9c1ab','role':'accent','area':.05},'weight':4})
        req['relations']['regions'].append({'id':'H','role':'support','parent':'P','layer':'mid','box':[.5,.5,.12,.1],
             'color':{'hex':'#c8d4da','role':'support','area':.03},'weight':1})
        r=design(req);self.assertEqual(r['status'],'valid',r)
        x=r['options'][0]['relations']
        self.assertEqual(x['attention_weights'],{'P':.6,'F':.2,'B':.2})
        self.assertEqual(x['detail_weights']['P'],{'D':.8,'H':.2})
        self.assertEqual(x['color_areas'],{'accent':.23,'support':.18,'dominant':.59})
        self.assertEqual(x['detail_color_areas']['P'],{'accent':.05,'support':.03})
        self.assertEqual(x['palette']['D']['area_scope'],'within_parent')

    def test_planned_parent_geometry_adapts_to_known_protected_detail(self):
        req={'techniques':['thirds'],'aspect_ratio':'9:16','framing':'full','relations':{
            'regions':[{'id':'P','role':'primary','shape_ratio':1.2},
                       {'id':'D','role':'support','parent':'P','box':[.2,.08,.2,.15],'protected':True}]}}
        r=design(req);self.assertEqual(r['status'],'valid',r)
        b=r['options'][0]['relations']['geometry']['primary_box']
        self.assertLessEqual(b[1],.08+1e-8)
        self.assertGreaterEqual(b[0]+b[2],.4)
        self.assertAlmostEqual(b[2]*(9/16)/b[3],1.2,places=6)
        req['constraints']={'anchor':[.5,.9],'visible_height':.1}
        r=design(req);self.assertEqual(r['status'],'invalid')
        self.assertIn('SUBREGION_OUTSIDE_PARENT',{x['code'] for x in r['issues']})

    def test_potential_foreground_occlusion_is_advisory_not_pixel_fact(self):
        req=full_brief();req['relations']['regions'][0]['protected']=True
        req['relations']['regions'][1]['box']=[.35,.35,.3,.3]
        r=design(req);self.assertEqual(r['status'],'valid')
        self.assertIn('POTENTIAL_FOREGROUND_OCCLUSION',{x['code'] for x in r['options'][0]['validation']['issues']})

    def test_canvas_shape_matrix_has_no_cropping_or_false_recommendation(self):
        from itertools import product
        passed=conditional=refused=0
        for aspect,shape,framing,anchor in product(('9:16','4:5','1:1','3:2','16:9','21:9'),
                (.15,.4,.8,1.3,2.8,5),('close','medium','full','environment','wide'),
                (None,[.5,.5],[.75,.5],[.2,.8],[0,0])):
            req={'aspect_ratio':aspect,'framing':framing,'techniques':['thirds'],
                 'relations':{'regions':[{'id':'P','role':'primary','shape_ratio':shape}]}}
            if anchor is not None:req['constraints']={'anchor':anchor}
            r=design(req)
            self.assertNotIn('recommended_option',r)
            if r['status'] in ('valid','conditional'):
                p=r['options'][0];b=p['relations']['geometry']['primary_box']
                expected='valid' if anchor is None else 'conditional'
                self.assertEqual(r['status'],expected)
                self.assertEqual(validate(p)['status'],expected)
                if anchor is not None:self.assertEqual(p['relations']['geometry']['anchor'],anchor)
                self.assertGreaterEqual(b[0],0);self.assertGreaterEqual(b[1],0)
                self.assertLessEqual(b[0]+b[2],1+1e-8);self.assertLessEqual(b[1]+b[3],1+1e-8)
                self.assertAlmostEqual(p['relations']['geometry']['visible_shape_ratio'],shape,places=6)
                if expected=='valid':passed+=1
                else:conditional+=1
            else:
                self.assertEqual(r['status'],'invalid')
                self.assertEqual(anchor,[0,0])
                refused+=1
        self.assertEqual((passed,conditional,refused),(180,540,180))

    def test_malformed_relationship_cross_product_never_exits_via_traceback(self):
        from itertools import product
        base=full_brief()
        vals=[None,[],{},True,False,'x',0,-1,10**1000,[0,0,0,0],{'x':1}]
        paths=[('regions',0,'id'),('regions',0,'role'),('regions',0,'layer'),('regions',0,'box'),('regions',0,'anchor'),('regions',0,'shape_ratio'),('regions',0,'weight'),('regions',0,'parent'),('regions',0,'color'),('regions',0,'surface'),('regions',0,'surface','normal'),('regions',0,'surface','roughness'),('lights',0,'id'),('lights',0,'role'),('lights',0,'azimuth_deg'),('lights',0,'temperature'),('lights',0,'color_hex'),('lights',0,'strength'),('lights',0,'effects'),('lights',0,'effects',0,'region'),('lights',0,'effects',0,'coverage'),('links',0,'from'),('links',0,'kind'),('links',0,'points'),('shadows',0,'light'),('read_order',)]
        for path,val in product(paths,vals):
            b=copy.deepcopy(base);obj=b['relations']
            for k in path[:-1]:obj=obj[k]
            obj[path[-1]]=val
            r=design(b)
            self.assertIn(r['status'],('valid','conditional','invalid'))
            if r.get('options'):self.assertEqual(validate(r['options'][0])['status'],r['status'])
