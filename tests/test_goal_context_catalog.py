"""Canonical catalog changes cannot silently contradict exact authored goal literals."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.assets import AssetError, apply_assets, normalize_asset_catalog
from ds.domain_errors import OperationError
from ds.method_application import compose_methods, apply_method
from ds.methods import render_method
from ds.compiler import compile_scene

ROOT=Path(__file__).resolve().parents[1]
COAST='scene-coastal-steps'
FRONT='atl-05-64180b8145da'
THIRDS='atl-04-cf9e3946d821'
BALANCE='atl-23-725c9f8d4f6d'


def scene():
    return json.loads((ROOT/'examples/00-portrait-single.json').read_text())


def field(value,status='specified'):
    return {'status':status,'value':value}


def cli(*args,data):
    p=subprocess.run([sys.executable,'-m','ds',*map(str,args),'--json'],cwd=ROOT,
                     input=json.dumps(data,ensure_ascii=False),text=True,capture_output=True)
    return p.returncode,json.loads(p.stdout)


def with_file(command,source,flag,value):
    with tempfile.TemporaryDirectory() as folder:
        name=Path(folder)/'request.json'
        name.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        return cli(*command,flag,name,data=source)


class CatalogGoalTests(unittest.TestCase):
    def assert_goal_conflict(self,result,path):
        code,error=result
        self.assertEqual(code,2,error)
        self.assertEqual(error['error']['code'],'goal_context_review_required',error)
        self.assertEqual(error['error']['path'],'goal')
        detail=error['error'].get('details',error['error'])
        self.assertEqual(detail['related_path'],path)
        self.assertIn('revise',error['error']['message'])
        self.assertNotIn('fields',error)

    def test_actual_asset_and_method_replacement_conflicts(self):
        source=scene();source['goal']='在书房安静阅读。';source['fields']['scene']=field('在书房安静阅读')
        before=deepcopy(source)
        self.assert_goal_conflict(cli('assets','apply','-',COAST,data=source),'scene')
        with self.assertRaises(AssetError) as err:apply_assets(source,[{'id':COAST}])
        self.assertEqual(err.exception.code,'goal_context_review_required')
        self.assertEqual(source,before)
        source=scene();source['goal']='只用从画面左侧来的柔光拍摄阅读人像。';source['fields']['light']=field('从画面左侧来的柔光')
        before=deepcopy(source)
        self.assert_goal_conflict(cli('method','apply','-',FRONT,data=source),'light')
        with self.assertRaises(OperationError):apply_method(source,render_method(FRONT),subject=None,append=False)
        self.assertEqual(source,before)

    def test_atomic_compose_rejects_no_partial_writes_and_all_goal_paths(self):
        source=scene()
        source['fields']['light']=field('从画面左侧来的柔光')
        source['fields']['scene']=field('在书房安静阅读')
        source['goal']='在书房安静阅读，从画面左侧来的柔光。'
        before=deepcopy(source)
        selections={'selections':[{'id':'palette-dark-copper'},{'id':COAST}]}
        self.assert_goal_conflict(with_file(('assets','compose','-'),source,'--selections',selections),'scene')
        method={'selections':[{'id':THIRDS},{'id':FRONT}]}
        self.assert_goal_conflict(with_file(('method','compose','-'),source,'--selections',method),'light')
        # The engine also reports all conflicting descriptive paths, not just
        # the first, when two disjoint active fields are changed by a batch.
        source['fields']['palette']=field('书房浅木色')
        source['goal']+='书房浅木色。'
        code,error=with_file(('assets','compose','-'),source,'--selections',selections)
        self.assertEqual(code,2,error)
        self.assertEqual({r['path'] for r in error['error']['details']['conflicts']},{'scene','palette'})
        self.assertEqual(before['fields']['scene'],source['fields']['scene'])
        self.assertEqual(before['fields']['light'],source['fields']['light'])

    def test_same_value_append_unknown_and_quoted_text_are_not_stale(self):
        source=scene();old='原有柔和环境光';source['goal']='阅读人像，'+old+'。';source['fields']['light']=field(old)
        code,output=cli('method','apply','-',FRONT,'--append',data=source)
        self.assertEqual(code,0,output);self.assertIn(old,output['fields']['light']['value'])
        self.assertEqual(output['goal'],source['goal'])
        self.assertTrue(compile_scene(output,delivery=True)['ok'])
        source['fields']['light']=field(render_method(FRONT)['instruction'])
        source['goal']=source['fields']['light']['value']
        code,output=cli('method','apply','-',FRONT,data=source)
        self.assertEqual(code,0,output);self.assertEqual(output['goal'],source['goal'])
        source=scene();source['goal']='阅读人像，书页上有字“在书房安静阅读”';source['fields']['scene']=field('在书房安静阅读')
        code,output=cli('assets','apply','-',COAST,data=source)
        self.assertEqual(code,0,output);self.assertEqual(output['goal'],source['goal'])
        source['goal']='海边阅读人像';source['fields']['scene']=field(None,'unknown')
        code,output=cli('assets','apply','-',COAST,data=source)
        self.assertEqual(code,0,output);self.assertTrue(compile_scene(output,delivery=True)['ok'])
        source=output;source['goal']=source['fields']['scene']['value']
        code,output=cli('assets','apply','-',COAST,data=source)
        self.assertEqual(code,0,output);self.assertEqual(output['goal'],source['goal'])

    def test_disjoint_change_keeps_old_goal_field_and_inherited_list_literally(self):
        source=scene()
        source['fields']['scene']=field('在书房安静阅读','inherited')
        source['goal']='在书房安静阅读。'
        code,output=cli('assets','apply','-','palette-dark-copper',data=source)
        self.assertEqual(code,0,output)
        self.assertEqual(output['fields']['scene'],source['fields']['scene'])
        self.assertEqual(output['goal'],source['goal'])
        self.assert_goal_conflict(cli('assets','apply','-',COAST,data=source),'scene')
        source['fields']['palette']=field(['浅暖木色','低饱和蓝灰'],'variable')
        source['goal']='保留浅暖木色及自然阅读。'
        catalog=normalize_asset_catalog({'schema_version':1,'assets':[
            {'id':'local.keep-palette','name':'保留指定色','target':'palette','value':['浅暖木色','少量暖灰']},
            {'id':'local.no-palette','name':'换指定色','target':'palette','value':['冷灰','深蓝']}]})
        self.assertEqual(apply_assets(source,[{'id':'local.keep-palette'}],catalog)['goal'],source['goal'])
        with self.assertRaises(AssetError) as ctx:apply_assets(source,[{'id':'local.no-palette'}],catalog)
        self.assertEqual(ctx.exception.code,'goal_context_review_required')
        self.assertEqual(ctx.exception.details['related_path'],'palette')

    def test_final_method_batch_not_intermediate_removed_then_restored_literal(self):
        source=scene()
        params={'mass':'右侧阅读人物','counter':'左侧浅木桌'}
        prior=render_method(BALANCE,params)['instruction']
        source['fields']['composition']=field(prior)
        source['goal']='阅读人像。'+prior
        source_before=deepcopy(source)
        choose={'selections':[{'id':THIRDS,'params':{'subject_line':'右侧纵向三分线','minor_clue':'窗框'}},
                              {'id':BALANCE,'params':params,'append':True}]}
        code,after=with_file(('method','compose','-'),source,'--selections',choose)
        self.assertEqual(code,0,after);self.assertEqual(after['goal'],source['goal'])
        self.assertIn(prior,after['fields']['composition']['value'])
        self.assertEqual(after,compose_methods(source,choose,render_method))
        self.assertEqual(source,source_before)
        self.assertTrue(compile_scene(after,delivery=True)['ok'])

    def test_structured_descriptions_retained_but_removed_descriptive_leaves_block(self):
        source=scene();source['goal']='阅读人像，保留原有淡暖影调。'
        source['fields']['grading']=field({'description':'保留原有淡暖影调','grain':'低颗粒'})
        catalog=normalize_asset_catalog({'schema_version':1,'assets':[
            {'id':'local.keep','name':'补充颗粒','target':'grading','value':{'description':'保留原有淡暖影调，同时保留微纹理','grain':'自然低颗粒'}},
            {'id':'local.remove','name':'替换影调','target':'grading','value':{'description':'浓重冷暗影调','grain':'低颗粒'}}]})
        before=deepcopy(source)
        valid=apply_assets(source,[{'id':'local.keep'}],catalog)
        self.assertEqual(valid['goal'],source['goal'])
        with self.assertRaises(AssetError) as ctx:apply_assets(source,[{'id':'local.remove'}],catalog)
        self.assertEqual(ctx.exception.code,'goal_context_review_required')
        self.assertEqual(ctx.exception.details['related_path'],'grading')
        self.assertEqual(source,before)

    def test_explicit_new_goal_then_catalog_apply_and_series_purpose_are_valid(self):
        source=scene();source['goal']='在书房安静阅读。';source['fields']['scene']=field('在书房安静阅读')
        new_goal='海边安静阅读。'
        code,revised=with_file(('revise','-'),source,'--changes',{'goal':new_goal})
        self.assertEqual(code,0,revised)
        code,output=cli('assets','apply','-',COAST,data=revised)
        self.assertEqual(code,0,output);self.assertEqual(output['goal'],new_goal)
        self.assertTrue(compile_scene(output,delivery=True)['ok'])
        beats={'beats':[{'id':'coast','purpose':new_goal,'assets':[{'id':COAST}]}]}
        code,series=with_file(('series-plan','-'),source,'--beats',beats)
        self.assertEqual(code,0,series);self.assertEqual(series['scenes'][0]['goal'],new_goal)
        self.assertTrue(compile_scene(series['scenes'][0],delivery=True)['ok'])

    def test_advisor_canonical_apply_cannot_recommend_stale_goal(self):
        source=scene();source['goal']='只用从画面左侧来的柔光拍摄阅读人像。';source['fields']['light']=field('从画面左侧来的柔光')
        params=render_method(FRONT)['parameters']
        code,report=with_file(('recommend','-','--method',FRONT),source,'--params',params)
        self.assertEqual(code,0,report)
        self.assertNotEqual(report['status'],'ready',report)
        self.assertIsNone(report['recommended'])
        self.assertIn('goal_context_review_required',{r['code'] for r in report['reasons']})

    def test_frame_recipe_replace_does_not_authorize_replacing_goal(self):
        from test_frame_recipes import example, FOCUS
        source,params=example(FOCUS)
        old='后景人物清晰，前景道具虚化'
        source['fields']['focus']=field(old)
        source['goal']=old
        before=deepcopy(source)
        for operation in ('preview','apply'):
            with self.subTest(operation=operation):
                self.assert_goal_conflict(with_file(('frame-recipe',operation,'-',FOCUS,'--replace','focus.description'),
                                                   source,'--params',params),'focus')
        self.assertEqual(source,before)
        code,revised=with_file(('revise','-'),source,'--changes',{'goal':'既有前景道具清晰，后景人物柔化'})
        self.assertEqual(code,0,revised)
        code,report=with_file(('frame-recipe','preview','-',FOCUS,'--replace','focus.description'),revised,'--params',params)
        self.assertEqual(code,0,report)
        self.assertEqual(report['scene']['goal'],revised['goal'])
        self.assertTrue(compile_scene(report['scene'],delivery=True)['ok'])
