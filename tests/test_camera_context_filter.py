"""Proven camera-look context conflicts are not bounded-search uncertainty."""
from copy import deepcopy
import unittest

from test_camera_look import BASE, CANON_PORTRAIT, NIKON_FLAT, PENTAX_BRIGHT, example
from test_goal_context_catalog import cli, field, with_file


class CameraContextFilterTests(unittest.TestCase):
    def report(self, source, identity, params=None):
        before=deepcopy(source)
        rc,result=with_file(('recommend','-','--method',identity),source,'--params',params or {})
        self.assertEqual(rc,0,result)
        self.assertEqual(source,before)
        return result

    def assert_disabled(self, source, mode, reason, params=None):
        result=self.report(source,mode,params)
        self.assertEqual(result['status'],'disabled',result)
        self.assertIsNone(result['recommended'])
        self.assertIn(reason,{r['code'] for r in result['reasons']})
        self.assertNotIn('NO_WITNESS',{r['code'] for r in result['reasons']})
        self.assertEqual(result['search']['complete_attempts'],0)
        self.assertTrue(all(row['status']=='disabled' for row in result['parameters'].values()))
        return result

    def test_explicit_nonphotographic_medium_is_definitely_disabled(self):
        for media in ('illustration','3d'):
            with self.subTest(media=media):
                source=example()
                source['fields']['style']=field({'scope':'whole_frame','render_medium':media})
                for mid,params in ((BASE,{}),(NIKON_FLAT,{}),(CANON_PORTRAIT,{})):
                    self.assert_disabled(source,mid,'CAMERA_LOOK_MEDIUM_CONFLICT',params)
                rc,error=with_file(('method','compose','-'),source,'--selections',{'selections':[{'id':BASE}]})
                self.assertEqual(rc,2,error)
                self.assertEqual(error['error']['code'],'CAMERA_LOOK_MEDIUM_CONFLICT')

    def test_monochrome_preserves_baseline_zero_but_blocks_definite_conflict(self):
        source=example()
        source['fields']['palette']=field({'scope':'whole_frame','color_mode':'black_and_white'})
        self.assert_disabled(source,PENTAX_BRIGHT,'CAMERA_LOOK_COLOR_CONFLICT')
        self.assert_disabled(source,BASE,'CAMERA_LOOK_COLOR_CONFLICT',{'saturation':1})
        result=self.report(source,BASE)
        self.assertEqual(result['status'],'ready',result)
        self.assertEqual(result['recommended']['parameters']['saturation'],0)
        rc,composed=with_file(('method','compose','-'),source,'--selections',{'selections':[{'id':BASE,'params':result['recommended']['parameters']}]})
        self.assertEqual(rc,0,composed)
        self.assertEqual(composed['fields']['palette'],source['fields']['palette'])
        self.assertEqual(cli('compile','-','--delivery','--require-coordination',data=composed)[0],0)

    def test_explicitly_excluded_region_vs_missing_binding(self):
        source=example()
        source['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}})
        self.assert_disabled(source,CANON_PORTRAIT,'CAMERA_LOOK_REGION_EXCLUDED',{'actor_a':'a','skin_region':'face'})
        result=self.report(source,CANON_PORTRAIT,{'actor_a':'a'})
        self.assertEqual(result['status'],'conditional',result)
        self.assertTrue(any(r['code']=='CATALOG_BINDING_REQUIRED' for r in result['reasons']))
        result=self.report(source,CANON_PORTRAIT,{'actor_a':'a','skin_region':'hands'})
        self.assertEqual(result['status'],'ready',result)

    def test_grading_review_still_conditional_and_partial_scope_not_whole_frame(self):
        source=example()
        source['fields']['grading']=field('作者已有高反差黑场安排')
        result=self.report(source,NIKON_FLAT)
        self.assertEqual(result['status'],'conditional',result)
        self.assertIn('camera_look_grading_review_required',{r['code'] for r in result['reasons']})
        source=example()
        # A local illustrative surface is not a declaration of overall medium.
        source['fields']['style']=field({'scope':'local','description':'局部纸面插画'})
        result=self.report(source,NIKON_FLAT)
        self.assertEqual(result['status'],'ready',result)


if __name__=='__main__':
    unittest.main()
