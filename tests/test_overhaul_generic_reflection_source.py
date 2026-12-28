"""A generic soft key must not invent a specific reflector's shape."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from ds.methods import render_method
from test_adaptive_parameters import cli

FRONT='atl-05-64180b8145da'
NATURAL='自然反光随已有光源和材质变化'
HORIZONTAL='上缘横向软亮块'
ROUND='上缘圆形柔亮斑'


class GenericReflectionSource(unittest.TestCase):
    def source(self,brief):
        rc,s=cli('create',brief,'--scene-only')
        self.assertEqual(rc,0,s)
        return s

    def test_unspecified_shape_default_does_not_impose_reflector(self):
        self.assertEqual(render_method(FRONT)['parameters']['catchlight'],NATURAL)
        scene=self.source('花店里女生半身人像')
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'source.json';src.write_text(json.dumps(scene,ensure_ascii=False))
            report=Path(tmp)/'report.json'
            rc,out=cli('recommend',src,'--dimension','light','--atlas','--out',report)
            self.assertEqual(rc,0,out)
            row=next(r for r in json.loads(report.read_text())['results'] if r['id']==FRONT)
            self.assertEqual(row['status'],'ready',row['reasons'])
            self.assertEqual(row['recommended']['parameters']['catchlight'],NATURAL)
            rc,new=cli('choose',report,'--id',FRONT,'--scene',src)
            self.assertEqual(rc,0,new)
            rc,prompt=cli('compile','-','--delivery','--require-coordination',data=new)
            self.assertEqual(rc,0,prompt.get('issues'))
            self.assertIn(NATURAL,prompt['prompt'])
            self.assertNotIn(HORIZONTAL,prompt['prompt'])
            self.assertNotIn(ROUND,prompt['prompt'])

    def test_explicit_shape_and_persisted_recipe_need_independent_source(self):
        scene=self.source('女生在海边，半身')
        for shape in (HORIZONTAL,ROUND):
            with self.subTest(shape=shape),TemporaryDirectory() as tmp:
                params=Path(tmp)/'params.json';params.write_text(json.dumps({'catchlight':shape},ensure_ascii=False))
                rc,out=cli('method','apply','-',FRONT,'--params',params,data=scene)
                self.assertNotEqual(rc,0,out.get('fields',{}).get('light'))
                self.assertEqual(out['error']['code'],'method_front_reflection_source_required')
                import copy
                persisted=copy.deepcopy(scene)
                persisted['fields']['light']={'status':'specified','source':'method:'+FRONT,
                    'value':render_method(FRONT,{'catchlight':shape})['instruction']}
                rc,compiled=cli('compile','-','--delivery','--require-coordination',data=persisted)
                self.assertNotEqual(rc,0)
                self.assertIn('method_front_reflection_source_required',{r['code'] for r in compiled['issues']})

    def test_actual_round_source_allows_exact_shaped_reflection_but_not_wrong_shape(self):
        scene=self.source('女生在摄影棚，半身，圆形柔光源照亮面部，正面柔光')
        with TemporaryDirectory() as tmp:
            for shape,expected in ((ROUND,0),(HORIZONTAL,2)):
                params=Path(tmp)/'params.json';params.write_text(json.dumps({'catchlight':shape},ensure_ascii=False))
                rc,out=cli('method','apply','-',FRONT,'--append','--params',params,data=scene)
                self.assertEqual(rc,expected,out.get('error'))
                if rc==0:
                    self.assertTrue(out['fields']['light']['value'].startswith(scene['fields']['light']['value']+'；'))
                    rc,checked=cli('compile','-','--delivery','--require-coordination',data=out)
                    self.assertEqual(rc,0,checked.get('issues'))
