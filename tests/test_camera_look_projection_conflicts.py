"""Camera-look label ownership and explicit scoped post conflicts."""
from copy import deepcopy
import unittest

from test_camera_look import BASE, CANON_PORTRAIT, NIKON_FLAT, PENTAX_BRIGHT, example, apply
from test_goal_context_catalog import cli, field, with_file
from test_people_single_frame_journey import two_person_scene


class CameraProjectionConflicts(unittest.TestCase):
    def test_duplicate_names_use_same_stable_binding_in_three_prompt_styles(self):
        source,_=two_person_scene()
        for record in source['production']['cast'].values():
            record['label']='同名人物'
        params={'actor_a':'b','skin_region':'face'}
        rc,result=with_file(('method','apply','-',CANON_PORTRAIT),source,'--params',params)
        self.assertEqual(rc,0,result)
        for mode in ('full','compact','legacy'):
            rc,out=cli('compile','-','--delivery','--require-coordination','--prompt-style',mode,data=result)
            self.assertEqual(rc,0,out)
            self.assertIn('「同名人物（主体 b）」的既有面部肤质',out['prompt'])
            self.assertNotIn('「同名人物（主体 a）」的既有面部肤质',out['prompt'])
            self.assertNotIn('「同名人物」的既有面部肤质',out['prompt'])

    def test_unique_and_unlabelled_single_actor_unchanged(self):
        for label,expected in ((None,'人物'),('独自旅人','独自旅人')):
            with self.subTest(label=label):
                source=example()
                if label is not None:
                    source.setdefault('production',{}).setdefault('cast',{})['a']={'id':'person-a','revision':1,'label':label}
                else:
                    source.get('production',{}).get('cast',{}).get('a',{}).pop('label',None)
                result=apply(source,CANON_PORTRAIT,{'actor_a':'a','skin_region':'face'})
                rc,out=cli('compile','-','--delivery','--require-coordination',data=result)
                self.assertEqual(rc,0,out)
                self.assertIn(f'「{expected}」的既有面部肤质',out['prompt'])

    def test_whole_frame_post_literal_prohibition_requests_review(self):
        source=example()
        source['fields']['post']=field('极强全画面反差和浓重暗部，严禁收敛反差')
        before=deepcopy(source)
        params={'contrast':-2}
        rc,report=with_file(('recommend','-','--method',NIKON_FLAT),source,'--params',params)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional',report)
        self.assertIn('camera_look_grading_review_required',{r['code'] for r in report['reasons']})
        rc,error=with_file(('method','compose','-'),source,'--selections',{'selections':[{'id':NIKON_FLAT,'params':params}]})
        self.assertEqual(rc,2,error)
        self.assertEqual(error['error']['code'],'camera_look_grading_review_required',error)
        self.assertEqual(source,before)
        # A direct author marker and later mutation run the same guard.
        existing=apply(example(),NIKON_FLAT,params)
        existing['fields']['post']=source['fields']['post']
        rc,blocked=cli('compile','-','--delivery','--require-coordination',data=existing)
        self.assertEqual(rc,2,blocked)
        self.assertIn('CAMERA_LOOK_POST_REVIEW_REQUIRED',{r['code'] for r in blocked['issues']})

    def test_typed_scope_opposite_direction_and_safe_independent_local_post(self):
        source=example()
        source['fields']['post']=field({'scope':'whole_frame','description':'降低饱和度'})
        rc,report=with_file(('recommend','-','--method',PENTAX_BRIGHT),source,'--params',{'saturation':1})
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional',report)
        self.assertIn('camera_look_grading_review_required',{r['code'] for r in report['reasons']})
        # A compound question is not a declared adjustment, even before a comma.
        source['fields']['post']=field('全画面降低饱和度，还是保留？')
        result=apply(source,PENTAX_BRIGHT,{'saturation':1})
        self.assertEqual(cli('compile','-','--delivery','--require-coordination',data=result)[0],0)
        # Zero adjustment, grain or local treatment remain valid; don't generalize arbitrary words.
        for post in (
            {'scope':'whole_frame','description':'降低饱和度'},
            {'description':'只保留细颗粒','controls':{'regions':[{'region':'背景墙','adjustments':[{'kind':'contrast','strength':'strong'}]}]}},
            '墙上文字“全画面严禁收敛反差”不能修改',
            '脸部严禁收敛反差；背景原粒度',
        ):
            with self.subTest(post=post):
                source['fields']['post']=field(post)
                method,params=(BASE, {}) if isinstance(post,dict) and post.get('scope')=='whole_frame' else (NIKON_FLAT,{'contrast':-2})
                result=apply(source,method,params)
                rc,out=cli('compile','-','--delivery','--require-coordination',data=result)
                self.assertEqual(rc,0,out)
                self.assertEqual(result['fields']['post'],source['fields']['post'])


if __name__=='__main__':
    unittest.main()
