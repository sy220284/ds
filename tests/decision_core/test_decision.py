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
    def test_default_path_returns_three_distinct_complete_visual_decisions(self):
        code,out,err=cli('design')
        self.assertEqual(code,0,(out,err));self.assertEqual(out['kind'],'aesthetic_decisions')
        self.assertEqual(len(out['options']),3)
        self.assertEqual(len({x['decisions']['composition']['technique'] for x in out['options']}),3)
        for x in out['options']:
            self.assertEqual(set(x['decisions']),{'hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion'})
            self.assertEqual(x['decisions']['composition']['aspect_ratio'],'9:16')
            self.assertEqual(x['decisions']['composition']['framing'],'full')
            self.assertGreaterEqual(x['decisions']['composition']['visible_height'], .66)
            self.assertTrue(x['decisions']['composition']['no_crop'])
            self.assertNotIn('prompt',x)
            self.assertEqual(x['validation']['status'],'valid')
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
            light=option['decisions']['lighting'];self.assertEqual(light['technique'],'silhouette')
            self.assertGreater(abs(light['key_azimuth_deg']),90)
            self.assertIn(light['fill'],('none','low'))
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
        self.assertTrue(all(x['validation']['status']=='valid' for x in out['options']))
        req['available']['leading_line']=False
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))

    def test_validate_rechecks_actual_exported_decision(self):
        _,out,_=cli('design','-',data={'techniques':['silhouette']})
        opt=out['options'][0]
        code,validation,err=cli('validate','-',data=opt)
        self.assertEqual(code,0,(validation,err));self.assertEqual(validation['status'],'valid')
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
        self.assertEqual(code,2,(out,err));self.assertIn('COMPOSITION_ANCHOR_CONFLICT',{x['code'] for x in out['issues']})


    def test_complementary_geometric_mechanisms_can_coexist(self):
        req={'techniques':['thirds','leading-lines','negative-space'], 'available':{'leading_line':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        for opt in out['options']:
            comp=opt['decisions']['composition']; self.assertEqual(comp['technique'],'thirds')
            self.assertEqual({x['technique'] for x in comp['supports']},{'leading-lines','negative-space'})
            self.assertEqual(opt['validation']['status'],'valid')
        code,out,err=cli('design','-',data={'techniques':['thirds','centered']})
        self.assertEqual(code,2,(out,err)); self.assertIn('COMPETING_DECISIONS',{i['code'] for i in out['issues']})

    def test_explicit_media_and_projection_never_claim_physical_capture(self):
        code,out,err=cli('design','-',data={'constraints':{'medium':'cg','projection':'isometric'}})
        self.assertEqual(code,0,(out,err))
        for opt in out['options']:
            d=opt['decisions'];self.assertEqual(d['finish']['medium'],'cg')
            self.assertEqual(d['finish']['technique'],'cg-render')
            self.assertEqual(d['camera']['projection'],'isometric')
            self.assertNotIn('focal_mm',d['camera'])
        code,out,err=cli('design','-',data={'constraints':{'projection':'fisheye'}})
        self.assertEqual(code,0,(out,err));self.assertEqual(out['options'][0]['decisions']['camera']['technique'],'fisheye')
        self.assertEqual(out['options'][0]['decisions']['camera']['focal_scope'],'equivalent_view_angle_design')

    def test_explicit_frame_and_aspect_are_revalidated_after_export(self):
        _,out,_=cli('design','-',data={'framing':'full','aspect_ratio':'4:5'})
        opt=out['options'][0];opt['decisions']['composition']['aspect_ratio']='16:9'
        code,val,err=cli('validate','-',data=opt);self.assertEqual(code,2,(val,err))
        self.assertIn('AUTHOR_CONSTRAINT_CHANGED',{x['code'] for x in val['issues']})

    def test_incompatible_explicit_camera_technique_is_not_relabelled(self):
        code,out,err=cli('design','-',data={'techniques':['orthographic'],'constraints':{'projection':'perspective'}})
        self.assertEqual(code,2,(out,err));self.assertIn('TECHNIQUE_CONFLICT',{r['code'] for r in out['issues']})
        code,out,err=cli('design','-',data={'techniques':['side-light'],'constraints':{'key_azimuth_deg':0}})
        self.assertEqual(code,2,(out,err));self.assertIn('LIGHT_DIRECTION_CONFLICT',{r['code'] for r in out['issues']})

    def test_validate_does_not_trust_inserted_content_fields(self):
        _,out,_=cli('design');opt=out['options'][0]
        opt['prompt']='不属于设计'
        code,val,err=cli('validate','-',data=opt);self.assertEqual(code,2,(val,err))
        self.assertIn('UNKNOWN_DECISION_FIELD',{r['code'] for r in val['issues']})

    def test_all_objectives_have_multiple_coherent_distinct_options(self):
        for objective in ('balanced','subject-led','environment-led','intimate','dynamic','quiet','dramatic','graphic','monumental'):
            with self.subTest(objective=objective):
                code,out,err=cli('design','-',data={'objective':objective})
                self.assertEqual(code,0,(out,err));self.assertEqual(len(out['options']),3)
                self.assertTrue(all(x['validation']['status']=='valid' for x in out['options']))
                self.assertEqual(len({x['decisions']['composition']['technique'] for x in out['options']}),3)


    def test_aesthetic_candidates_use_only_declared_visual_carriers(self):
        req={'objective':'environment-led','available':{'leading_line':True,'depth_layers':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,0,(out,err))
        self.assertTrue(any(o['decisions']['composition']['technique']=='leading-lines' for o in out['options']))
        self.assertTrue(all(o['validation']['status']=='valid' for o in out['options']))
        code,without,err=cli('design','-',data={'objective':'environment-led'})
        self.assertEqual(code,0,(without,err))
        self.assertFalse(any(o['decisions']['composition']['technique']=='leading-lines' for o in without['options']))
        self.assertTrue(out['recommended_option'] in {o['id'] for o in out['options']})

    def test_priority_and_near_framing_coordinate_automatic_choices(self):
        code,out,err=cli('design','-',data={'objective':'environment-led','constraints':{'priority':'dominant'}})
        self.assertEqual(code,0,(out,err));self.assertTrue(all(o['decisions']['composition']['framing']=='full' for o in out['options']))
        code,out,err=cli('design','-',data={'objective':'dynamic','framing':'close'})
        self.assertEqual(code,0,(out,err));self.assertTrue(all(o['decisions']['camera'].get('focal_mm',50)>=40 for o in out['options']))
        self.assertEqual(len(out['options']),3)

    def test_silhouette_and_explicit_front_surface_detail_conflict(self):
        req={'techniques':['silhouette'],'constraints':{'front_detail_required':True}}
        code,out,err=cli('design','-',data=req);self.assertEqual(code,2,(out,err))
        self.assertIn('SILHOUETTE_DETAIL_CONFLICT',{i['code'] for i in out['issues']})
        # A different lighting design can preserve front details.
        req['techniques']=['side-light'];code,out,err=cli('design','-',data=req)
        self.assertEqual(code,0,(out,err))

    def test_visual_context_can_select_supported_light_without_new_physical_sources(self):
        code,out,err=cli('design','-',data={'objective':'dramatic','available':{'scattering_medium':True}})
        self.assertEqual(code,0,(out,err));self.assertTrue(any(o['decisions']['lighting']['technique']=='volume-light' for o in out['options']))
        self.assertTrue(all(o['validation']['status']=='valid' for o in out['options']))


    def test_geometric_decisions_are_actionable_coordinates_not_just_names(self):
        rc,out,err=cli('design','-',data={'techniques':['thirds','diagonal']})
        self.assertEqual(rc,0,(out,err))
        option=out['options'][0];comp=option['decisions']['composition']
        guides={g['technique']:g for g in comp['geometry']}
        self.assertEqual(guides['thirds']['vertical_guides'],[1/3,2/3])
        self.assertEqual(len(guides['diagonal']['line_segments']),1)
        self.assertEqual(guides['thirds']['scope'],'design_guide_not_measured_scene')
        self.assertEqual(guides['diagonal']['main_anchor'],comp['anchor'])
        altered=json.loads(json.dumps(option));altered['decisions']['composition']['geometry'][0]['vertical_guides']=[.5]
        rc,val,err=cli('validate','-',data=altered);self.assertEqual(rc,2,(val,err))
        self.assertIn('GEOMETRY_GUIDE_DRIFT',{i['code'] for i in val['issues']})

    def test_light_and_color_decisions_share_explicit_relative_design_intent(self):
        rc,out,err=cli('design','-',data={'constraints':{'key_azimuth_deg':90,'key_elevation_deg':0}})
        self.assertEqual(rc,0,(out,err));d=out['options'][0]['decisions']
        self.assertAlmostEqual(d['lighting']['key_vector'][0],1)
        self.assertAlmostEqual(d['lighting']['key_vector'][2],0)
        self.assertAlmostEqual(sum(d['hierarchy']['weight_targets'].values()),1)
        self.assertAlmostEqual(sum(d['color']['weight_targets'].values()),1)
        self.assertEqual(d['color']['weight_scope'],'design_distribution_not_measured_area')

    def test_explicit_negative_space_cannot_be_asserted_when_existing_frame_is_full(self):
        rc,out,err=cli('design','-',data={'techniques':['negative-space'],'constraints':{'primary_box':[0,0,1,1]}})
        self.assertEqual(rc,2,(out,err));self.assertIn('NEGATIVE_SPACE_CONFLICT',{i['code'] for i in out['issues']})

if __name__=='__main__': unittest.main()
