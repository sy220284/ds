"""Registry and physical/geometry decision matrices; no actual image assertions."""
import copy
import unittest
from ds.decision_catalog import TECHNIQUES, FEATURES, AXES
from ds.decision_engine import design, validate, FRAMINGS


class CatalogMatrix(unittest.TestCase):
    def test_every_technique_can_be_selected_and_generic_evidence_is_not_specific_geometry(self):
        for t in TECHNIQUES:
            with self.subTest(technique=t.id):
                report=design({'techniques':[t.id],'available':{key:True for key in t.requires}})
                self.assertIn(report['status'],{'valid','conditional'},report)
                expected=report['status']
                self.assertGreater(len(report['options']),0)
                for opt in report['options']:
                    self.assertIn(t.id,opt['decisions'][t.axis]['techniques'])
                    self.assertEqual(validate(opt)['status'],expected,opt)

    def test_no_technique_with_missing_physical_evidence_can_be_unconditional(self):
        for t in TECHNIQUES:
            if not t.requires:continue
            with self.subTest(technique=t.id):
                report=design({'techniques':[t.id]})
                self.assertEqual(report['status'],'conditional',report)
                self.assertTrue(all(opt['validation']['status']=='conditional' for opt in report['options']))
                refused=design({'techniques':[t.id],'available':{t.requires[0]:False}})
                self.assertEqual(refused['status'],'invalid',refused)
                self.assertIn('MISSING_VISUAL_CARRIER',{x['code'] for x in refused['issues']})

    def test_objective_frame_aspect_cross_product(self):
        cases=0
        # Known historical labels remain accepted as plain author text.
        goals=('balanced','subject-led','environment-led','intimate','dynamic','graphic','quiet','dramatic','monumental')
        for goal in goals:
            for framing in FRAMINGS:
                for aspect in ('9:16','4:5','1:1','3:2','16:9','7:3'):
                    with self.subTest(goal=goal,framing=framing,aspect=aspect):
                        result=design({'objective':goal,'framing':framing,'aspect_ratio':aspect,'available':{k:False for k in FEATURES}})
                        self.assertEqual(result['status'],'valid',result)
                        self.assertEqual(len(result['options']),1)
                        for option in result['options']:
                            self.assertEqual(set(option['decisions']),set(AXES))
                            self.assertEqual(option['decisions']['composition']['aspect_ratio'],aspect)
                            self.assertEqual(option['decisions']['composition']['framing'],framing)
                            self.assertEqual(validate(option)['status'],'valid')
                            cases+=1
        self.assertEqual(cases,len(goals)*len(FRAMINGS)*6)

    def test_normalized_geometry_and_scale_preserve_specific_author_control(self):
        boxes=([.01,.01,.28,.98],[.60,.15,.3,.7],[.20,.08,.3,.84],[0,0,1,1])
        for b in boxes:
            with self.subTest(box=b):
                result=design({'constraints':{'primary_box':list(b)}})
                self.assertEqual(result['status'],'valid',result)
                self.assertEqual(result['options'][0]['decisions']['composition']['primary_box'],list(b))
                self.assertEqual(result['options'][0]['decisions']['composition']['visible_height'],b[3])
        for b in ([.01,-.01,.3,.8],[.2,.1,.9,.5],[.1,.2,0,.3],[.1,.2,.5,-.1]):
            self.assertEqual(design({'constraints':{'primary_box':list(b)}})['status'],'invalid')

    def test_camera_axes_cross_product_with_arbitrary_valid_pitch(self):
        for h in ('low','high','eye-level',.8):
            for pitch in (-90,-30,0,18,92,180):
                result=design({'constraints':{'camera_height':h,'pitch_deg':pitch,'roll_deg':-7,'yaw_deg':65}})
                self.assertEqual(result['status'],'valid',result)
                for opt in result['options']:
                    camera=opt['decisions']['camera']
                    self.assertEqual((camera['height'],camera['pitch_deg'],camera['roll_deg'],camera['yaw_deg']),(h,pitch,-7,65))

    def test_validation_rejects_tampering_but_never_claims_observed_image(self):
        opt=design({'techniques':['leading-lines'],'available':{'leading_line':True}})['options'][0]
        for mutate in (
            lambda x:x['decisions']['composition'].update(no_crop=False),
            lambda x:x['decisions']['composition'].update(anchor=[0,-1]),
            lambda x:x['decisions']['lighting'].update(key_azimuth_deg='left'),
            lambda x:x['decisions']['camera'].update(focal_mm=-1),
            lambda x:x['decisions']['color'].update(saturation=2),
            lambda x:x['author_brief'].update(available={'leading_line':False}),
            lambda x:x['decisions'].update(wardrobe={}),
            lambda x:x['decisions']['lighting'].update(effect='unverified content'),
            lambda x:x['decisions'].pop('focus'),
        ):
            changed=copy.deepcopy(opt);mutate(changed)
            changed['validation']={'status':'valid','image_quality':'passed'}
            out=validate(changed);self.assertEqual(out['status'],'invalid',out);self.assertEqual(out['image_quality'],'not_inspected')

    def test_malformed_design_inputs_return_structured_invalid_results(self):
        for req in ([],{'objective':{}},{'framing':[]},{'constraints':'wrong'},
                    {'constraints':{'camera_height':False}}, {'constraints':{'pitch_deg':float('inf')}},
                    {'constraints':{'saturation':-1}}, {'constraints':{'visible_height':True}},
                    {'techniques':[{}]}, {'available':{'leading_line':'yes'}},{'count':True},
                    {'aspect_ratio':'0:4'}, {'aspect_ratio':'nan:1'}):
            with self.subTest(req=req):self.assertEqual(design(req)['status'],'invalid')


    def test_nonfinite_large_numbers_are_rejected_without_traceback(self):
        self.assertEqual(design({'constraints':{'pitch_deg':10**1000}})['status'],'invalid')
        self.assertEqual(design(None)['status'],'invalid')

    def test_advanced_visual_geometry_and_east_asian_spatial_mechanisms(self):
        result=design({'techniques':['five-grid','high-distance'], 'available':{'depth_layers':True}})
        self.assertEqual(result['status'],'conditional',result)
        comp=result['options'][0]['decisions']['composition']
        self.assertIn('five-grid',comp['techniques'])
        self.assertIsNone(comp.get('primary_box'))
        bound=design({'techniques':['five-grid'],'constraints':{'anchor':[.4,.4]}})
        self.assertEqual(bound['status'],'valid',bound)
        self.assertEqual(bound['options'][0]['decisions']['composition']['geometry'][0]['vertical_guides'],[.2,.4,.6,.8])
        self.assertIn('high-distance',result['options'][0]['decisions']['space']['techniques'])
        result=design({'techniques':['reflection-view'],'available':{'reflective_surface':True}})
        self.assertEqual(result['status'],'conditional',result)
        self.assertIn('reflection-view',result['options'][0]['decisions']['camera']['techniques'])
        req={'techniques':[{'id':'reflection-view','scope':{'link':0}}],
             'relations':{'regions':[{'id':'mirror','role':'primary','surface':{'reflectance':'mirror'}},{'id':'target','role':'support'}],
                          'links':[{'from':'mirror','to':'target','kind':'mirror'}]}}
        result=design(req);self.assertEqual(result['status'],'valid',result)
        self.assertEqual(result['options'][0]['technique_receipts'][0]['status'],'bound')

if __name__=='__main__':unittest.main()

class CatalogSearch(unittest.TestCase):
    def test_search_is_discovery_not_selection(self):
        from ds.decision_catalog import catalog
        from .test_decision import cli
        for query, expected in {
            '框景':'frame-within','前景遮挡':'overlap','冷暖':'warm-cool',
            '逆光':'rim-light','侧逆光':'rim-light','浅景深':'selective-focus',
            '三分法':'thirds','s形构图':'s-curve','伦勃朗':'rembrandt',
            'Dutch Angle':'dutch','长曝光':'long-exposure',
        }.items():
            with self.subTest(query=query):
                rc,data,err=cli('catalog','--query',query)
                self.assertEqual(rc,0,(data,err))
                self.assertIn(expected,[r['id'] for r in data['techniques']])
        self.assertEqual(catalog(query='回眸'),[])
        self.assertEqual(catalog(query='系鞋带'),[])
        self.assertEqual(catalog(axis='camera',query='冷暖'),[])
        self.assertEqual(cli('catalog','--query','不存在的技法')[1]['count'],0)
        self.assertEqual(cli('design','-',data={'techniques':['框景']})[0],2)
        self.assertEqual(cli('catalog','--id','框景')[0],2)
        self.assertEqual(cli('catalog','--templates','--query','框景')[0],2)

    def test_catalog_has_concrete_mechanism_and_distinguishing_note(self):
        from ds.decision_catalog import catalog
        rows=catalog()
        self.assertEqual(len(rows),len(TECHNIQUES))
        for row in rows:
            self.assertTrue(row['effect'])
            self.assertTrue(row['aliases'])
            self.assertTrue(row['observable'])
            self.assertTrue(row['boundary'])
        self.assertEqual(len({r['observable'] for r in rows}),len(rows))
        self.assertEqual(len({r['boundary'] for r in rows}),len(rows))
