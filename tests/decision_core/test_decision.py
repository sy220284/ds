"""Public, decision-only release contract. No prompt/content compatibility."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def cli(*args, data=None):
    p=subprocess.run([sys.executable,'-m','ds',*map(str,args)],cwd=ROOT,
                      input=None if data is None else json.dumps(data,ensure_ascii=False),
                      text=True,capture_output=True,check=False)
    return p.returncode, json.loads(p.stdout) if p.stdout else None,p.stderr


class DecisionContract(unittest.TestCase):
    def test_manual_path_returns_one_complete_visual_decision(self):
        code,out,err=cli('design','-',data={'techniques':['thirds']})
        self.assertEqual(code,0,(out,err));self.assertEqual(out['kind'],'aesthetic_decisions')
        self.assertEqual(len(out['options']),1)
        x=out['options'][0]
        self.assertEqual(set(x['decisions']),{'hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion'})
        self.assertEqual(x['decisions']['composition']['aspect_ratio'],'9:16')
        self.assertIsNone(x['decisions']['composition'].get('framing'))
        self.assertIsNone(x['decisions']['composition'].get('visible_height'))
        self.assertTrue(x['decisions']['composition']['no_crop'])
        self.assertNotIn('prompt',x)
        self.assertEqual(x['validation']['status'],'conditional')
        self.assertEqual(out['image_quality'],'not_inspected')

    def test_camera_height_and_pitch_are_independent_and_author_controls_win(self):
        req={'objective':'dynamic','aspect_ratio':'3:2','framing':'full','constraints':{
            'camera_height':'low','pitch_deg':92,'visible_height':.73,'key_azimuth_deg':-65,'key_elevation_deg':24}}
        code,out,err=cli('design','-',data=req)
        self.assertEqual(code,0,(out,err))
        for r in out['options']:
            d=r['decisions']; self.assertEqual(d['composition']['aspect_ratio'],'3:2')
            self.assertEqual(d['composition']['visible_height'],.73)
            self.assertEqual(d['camera']['height'],'low');self.assertEqual(d['camera']['pitch_deg'],92)
            self.assertEqual(d['lighting']['key_azimuth_deg'],-65);self.assertEqual(d['lighting']['key_elevation_deg'],24)

    def test_existing_geometry_is_not_stretched_or_cropped(self):
        req={'objective':'subject-led','constraints':{'primary_box':[.25,.08,.48,.84]}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        for option in out['options']:
            comp=option['decisions']['composition'];self.assertEqual(comp['primary_box'],[.25,.08,.48,.84])
            self.assertEqual(comp['visible_height'],.84);self.assertEqual(comp['anchor'],[.49,.5])
        req['constraints']['primary_box']=[.25,.25,.5,.9]
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))
        self.assertIn('FRAME_OUT_OF_BOUNDS',{x['code'] for x in out['issues']})

    def test_silhouette_does_not_require_a_body_or_override_explicit_light(self):
        req={'objective':'dramatic','techniques':['silhouette']}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        for option in out['options']:
            light=option['decisions']['lighting'];self.assertIn('silhouette',light['techniques'])
            self.assertIsNone(light.get('key_azimuth_deg'))
            self.assertIsNone(light.get('fill'))
        req['constraints']={'key_azimuth_deg':0,'fill':'high'}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))
        self.assertIn('SILHOUETTE_LIGHT_CONFLICT',{x['code'] for x in out['issues']})

    def test_monochrome_conflict_is_detected_but_color_not_guessed(self):
        req={'techniques':['achromatic'],'constraints':{'saturation':.7}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))
        self.assertIn('ACHROMATIC_COLOR_CONFLICT',{x['code'] for x in out['issues']})
        code,out,err=cli('design','-',data={'techniques':['achromatic']})
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['color']['saturation'],0)

    def test_unknown_visual_carrier_is_conditional_not_invented(self):
        req={'techniques':['leading-lines']}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        for option in out['options']:
            self.assertEqual(option['decisions']['composition']['technique'],'leading-lines')
            self.assertEqual(option['validation']['status'],'conditional')
            self.assertIn('leading_line',str(option['validation']['issues']))
        req['available']={'leading_line':True}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        self.assertEqual(out['status'],'conditional')
        req['relations']={'regions':[{'id':'p','role':'primary','anchor':[.6,.5]},{'id':'a','role':'support','anchor':[.2,.6]}],
                          'links':[{'from':'a','to':'p','kind':'leads-to','points':[[.2,.6],[.6,.5]]}]}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        self.assertEqual(out['status'],'valid')
        del req['relations']
        req['available']['leading_line']=False
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))

    def test_validate_rechecks_actual_exported_decision(self):
        _,out,_=cli('design','-',data={'techniques':['silhouette']})
        opt=out['options'][0]
        code,validation,err=cli('validate','-',data=opt)
        self.assertEqual(code,0,(validation,err));self.assertEqual(validation['status'],out['status'])
        opt['decisions']['lighting']['key_azimuth_deg']=0
        code,validation,err=cli('validate','-',data=opt)
        self.assertEqual(code,2,(validation,err));self.assertEqual(validation['status'],'invalid')

    def test_catalog_is_unified_and_selection_has_real_effect(self):
        code,out,err=cli('catalog');self.assertEqual(code,0,(out,err));entries=out['techniques']
        self.assertGreaterEqual(len(entries),60);self.assertEqual(len({x['id'] for x in entries}),len(entries))
        for e in entries:
            self.assertNotIn('prompt',e);self.assertNotIn('template',e);self.assertNotIn('sample',e)
            self.assertTrue(e['effect']);self.assertTrue(e['axis'])
        code,out,err=cli('catalog','--axis','lighting');self.assertEqual(code,0,(out,err))
        self.assertTrue(all(x['axis']=='lighting' for x in out['techniques']))
        code,out,err=cli('design','-',data={'techniques':['diagonal','side-light','analogous']})
        self.assertEqual(code,0,(out,err));d=out['options'][0]['decisions']
        self.assertEqual(d['composition']['technique'],'diagonal');self.assertEqual(d['lighting']['technique'],'side-light');self.assertEqual(d['color']['technique'],'analogous')

    def test_no_content_parser_or_prompt_compiler(self):
        code,out,err=cli('design','-',data={'action':'跳舞','wardrobe':'未知衣装'})
        self.assertEqual(code,2,(out,err));self.assertIn('UNKNOWN_BRIEF_FIELD',{x['code'] for x in out['issues']})
        for old in ('compile','create','wardrobe','series-plan'):
            code,_,_=cli(old);self.assertEqual(code,2)

    def test_more_specific_constraints_are_not_silently_replaced(self):
        req={'techniques':['centered'],'constraints':{'anchor':[.75,.5]}}
        code,out,err=cli('design','-',data=req)
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['composition']['anchor'],[.75,.5])
        self.assertTrue(any(i['severity']=='warning' for i in out['options'][0]['validation']['issues']))


    def test_complementary_geometric_mechanisms_can_coexist(self):
        req={'techniques':['thirds','leading-lines','negative-space'], 'available':{'leading_line':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        for opt in out['options']:
            comp=opt['decisions']['composition']
            self.assertEqual(set(comp['techniques']),{'thirds','leading-lines','negative-space'})
            self.assertIn(opt['validation']['status'],{'valid','conditional'})
        code,out,err=cli('design','-',data={'techniques':['thirds','centered']})
        self.assertEqual(code,0,(out,err));self.assertEqual(set(out['options'][0]['decisions']['composition']['techniques']),{'thirds','centered'})

    def test_explicit_media_and_projection_never_claim_physical_capture(self):
        code,out,err=cli('design','-',data={'constraints':{'medium':'cg','projection':'isometric'}})
        self.assertEqual(code,0,(out,err))
        for opt in out['options']:
            d=opt['decisions'];self.assertEqual(d['finish']['medium'],'cg')
            self.assertEqual(d['finish']['techniques'],[])
            self.assertEqual(d['camera']['projection'],'isometric')
            self.assertNotIn('focal_mm',d['camera'])
        code,out,err=cli('design','-',data={'constraints':{'projection':'fisheye'}})
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['camera']['projection'],'fisheye')
        self.assertEqual(out['options'][0]['decisions']['camera']['techniques'],[])
        self.assertIsNone(out['options'][0]['decisions']['camera'].get('focal_mm'))

    def test_explicit_frame_and_aspect_are_revalidated_after_export(self):
        _,out,_=cli('design','-',data={'framing':'full','aspect_ratio':'4:5'})
        opt=out['options'][0];opt['decisions']['composition']['aspect_ratio']='16:9'
        code,val,err=cli('validate','-',data=opt);self.assertEqual(code,2,(val,err))
        self.assertIn('DECISION_RESULT_DRIFT',{x['code'] for x in val['issues']})

    def test_incompatible_explicit_camera_technique_is_not_relabelled(self):
        code,out,err=cli('design','-',data={'techniques':['orthographic'],'constraints':{'projection':'perspective'}})
        self.assertEqual(code,2,(out,err));self.assertIn('TECHNIQUE_CONFLICT',{r['code'] for r in out['issues']})
        code,out,err=cli('design','-',data={'techniques':['side-light'],'constraints':{'key_azimuth_deg':0}})
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['lighting']['key_azimuth_deg'],0)
        self.assertTrue(any(r['severity']=='warning' for r in out['options'][0]['validation']['issues']))

    def test_validate_does_not_trust_inserted_content_fields(self):
        _,out,_=cli('design','-',data={'techniques':['thirds']});opt=out['options'][0]
        opt['prompt']='不属于设计'
        code,val,err=cli('validate','-',data=opt);self.assertEqual(code,2,(val,err))
        self.assertIn('DECISION_RESULT_DRIFT',{r['code'] for r in val['issues']})

    def test_objective_does_not_invent_a_recommendation(self):
        for objective in ('balanced','subject-led','environment-led','intimate','dynamic','quiet','dramatic','graphic','monumental'):
            with self.subTest(objective=objective):
                code,out,err=cli('design','-',data={'objective':objective})
                self.assertEqual(code,2,(out,err))
                code,out,err=cli('design','-',data={'objective':objective,'techniques':['thirds']})
                self.assertEqual(code,0,(out,err));self.assertEqual(len(out['options']),1)
                self.assertEqual(out['options'][0]['decisions']['composition']['technique'],'thirds')
                self.assertNotIn('recommended_option',out)

    def test_declared_carrier_does_not_trigger_implicit_technique(self):
        req={'objective':'environment-led','techniques':['thirds'],'available':{'leading_line':True,'depth_layers':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        self.assertEqual(out['options'][0]['decisions']['composition']['technique'],'thirds')
        req['techniques']=['leading-lines'];code,out,err=cli('design','-',data=req)
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['composition']['technique'],'leading-lines')

    def test_priority_and_near_framing_preserve_manual_geometry(self):
        code,out,err=cli('design','-',data={'objective':'environment-led','constraints':{'priority':'dominant'}})
        self.assertEqual(code,0,(out,err));self.assertIsNone(out['options'][0]['decisions']['composition'].get('framing'))
        code,out,err=cli('design','-',data={'objective':'dynamic','framing':'close'})
        self.assertEqual(code,0,(out,err));self.assertIsNone(out['options'][0]['decisions']['camera'].get('focal_mm'))
        self.assertEqual(out['options'][0]['decisions']['composition']['framing'],'close')
        self.assertEqual(len(out['options']),1)

    def test_silhouette_and_explicit_front_surface_detail_conflict(self):
        req={'techniques':['silhouette'],'constraints':{'front_detail_required':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))
        self.assertIn('SILHOUETTE_DETAIL_CONFLICT',{i['code'] for i in out['issues']})
        # A different lighting design can preserve front details.
        req['techniques']=['side-light'];code,out,err=cli('design','-',data=req)
        self.assertEqual(code,0,(out,err))

    def test_explicit_volume_light_requires_actual_carrier(self):
        code,out,err=cli('design','-',data={'objective':'dramatic','techniques':['volume-light'],'available':{'scattering_medium':True}})
        self.assertEqual(code,0,(out,err));self.assertIn('volume-light',out['options'][0]['decisions']['lighting']['techniques'])
        self.assertEqual(out['status'],'conditional')

    def test_geometric_decisions_project_known_geometry_and_replay(self):
        req={'aspect_ratio':'1:1','techniques':['thirds','diagonal'],'framing':'full',
             'relations':{'regions':[{'id':'p','role':'primary','shape_ratio':.5}]}}
        rc,out,err=cli('design','-',data=req)
        self.assertEqual(rc,0,(out,err))
        option=out['options'][0];comp=option['decisions']['composition'];geo=option['relations']['geometry']
        self.assertEqual(set(comp['techniques']),{'thirds','diagonal'})
        self.assertEqual(comp['anchor'],geo['anchor'])
        self.assertEqual(comp['primary_box'],geo['primary_box'])
        self.assertIsNotNone(geo['primary_box'])
        self.assertAlmostEqual(geo['primary_box'][2]/geo['primary_box'][3],.5)
        guides={g['technique']:g for g in comp['geometry']}
        self.assertEqual(guides['thirds']['vertical_guides'],[1/3,2/3])
        self.assertEqual(len(guides['diagonal']['line_segments']),1)
        self.assertEqual(guides['thirds']['scope'],'design_guide_not_measured_scene')
        self.assertEqual(guides['diagonal']['main_anchor'],comp['anchor'])
        edited=json.loads(json.dumps(option));edited['decisions']['composition']['geometry'][0]['line_segments']=[]
        rc,val,err=cli('validate','-',data=edited);self.assertEqual(rc,2,(val,err))
        self.assertIn('DECISION_RESULT_DRIFT',{i['code'] for i in val['issues']})
        altered=json.loads(json.dumps(option));altered['relations']['geometry']['anchor']=[.5,.5]
        rc,val,err=cli('validate','-',data=altered);self.assertEqual(rc,2,(val,err))
        self.assertIn('RELATION_RESULT_DRIFT',{i['code'] for i in val['issues']})

    def test_light_and_color_decisions_share_explicit_relative_design_intent(self):
        rc,out,err=cli('design','-',data={'constraints':{'key_azimuth_deg':90,'key_elevation_deg':0}})
        self.assertEqual(rc,0,(out,err));d=out['options'][0]['decisions']
        self.assertAlmostEqual(d['lighting']['key_vector'][0],1)
        self.assertAlmostEqual(d['lighting']['key_vector'][2],0)
        self.assertFalse(d['hierarchy'].get('weight_targets'))
        self.assertFalse(d['color'].get('weight_targets'))

    def test_full_bounding_box_can_still_contain_negative_shape(self):
        rc,out,err=cli('design','-',data={'techniques':['negative-space'],'constraints':{'primary_box':[0,0,1,1]}})
        self.assertEqual(rc,0,(out,err));self.assertIn('NEGATIVE_SPACE_CONFLICT',{i['code'] for i in out['options'][0]['validation']['issues']})

if __name__=='__main__': unittest.main()
