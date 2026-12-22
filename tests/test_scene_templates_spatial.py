"""Additional single-frame spatial recipes: executable CLI and authored geometry."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import validate_scene

ROOT = Path(__file__).resolve().parents[1]
NEW_IDS = ('inside-container-viewpoint', 'off-center-corridor', 'open-curve-stair-close')

def specified(value):
    return {'status': 'specified', 'value': value}

def sample(identity, alternate=False):
    actor = 'oak' if alternate else 'reed'
    slot, label = {
        NEW_IDS[0]: ('container', '旧木箱' if alternate else '旅行匣'),
        NEW_IDS[1]: ('corridor', '石拱长廊' if alternate else '木质回廊'),
        NEW_IDS[2]: ('stair', '室内弧形阶道' if alternate else '花园开口曲梯'),
    }[identity]
    fields = {'scene': '档案室' if alternate else '庭院', 'aspect_ratio': '3:2' if alternate else '4:5',
              'style': '干净铅笔水彩' if alternate else '自然胶片摄影', 'aesthetics': '轮廓清楚，轻盈',
              'light': '已有柔和侧光', 'palette': {'description':'灰绿和暖石色'}, 'material':'原有织物材质',
              'texture':'原有细纹', 'camera.lens_mm': 42, 'camera.angle': '已有取景方向，由空间关系展开',
              f'subjects.{actor}.appearance':'同一位虚构成年人', f'subjects.{actor}.hair':'保持长发',
              f'subjects.{actor}.clothing':'已有不透明长衣', f'subjects.{actor}.expression':'自然欣赏',
              f'subjects.{actor}.gaze':'看向既有目标', f'subjects.{actor}.pose':'保留已设身体动作'}
    scene = {'schema_version':1, 'goal':'用当前场景测试明确的空间关系', 'profile':'portrait',
             'fields':{k:specified(v) for k,v in fields.items()},
             'production':{'cast':{actor:{'id':actor, 'revision':1}}, 'blocking':{'objects':{
                 'location': {'kind':'prop' if slot=='container' else 'support','label':label}}, 'actors':{}}}}
    scene['fields'][f'subjects.{actor}.appearance']['locked'] = True
    params = {'actor':actor,slot:'location'}
    if alternate and identity != NEW_IDS[0]: params['actor_side']='right'
    return scene, params, label

class SpatialTemplateTests(unittest.TestCase):
    def command(self,*args, data=None):
        process = subprocess.run([sys.executable,'-m','ds',*args,'--json'],cwd=ROOT,
                                 input=json.dumps(data) if data is not None else None,
                                 capture_output=True,text=True)
        return process.returncode,json.loads(process.stdout)

    def operation(self,op,identity,scene,params,*flags):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'scene.json',Path(tmp)/'params.json'
            a.write_text(json.dumps(scene));b.write_text(json.dumps(params))
            return self.command('template',op,str(a),identity,'--params',str(b),*flags)

    def test_three_new_recipes_are_explicit_and_expose_scope(self):
        code, rows=self.command('template','list')
        self.assertEqual(code,0,rows)
        self.assertTrue(set(NEW_IDS)<={r['id'] for r in rows})
        for identity in NEW_IDS:
            code,row=self.command('template','show',identity)
            self.assertEqual(code,0,row)
            self.assertEqual(row['actual_image'],'not_inspected')
            self.assertEqual(row['actor_count'],1)
            self.assertEqual(set(row['write_fields']),{'composition','framing','layout'})
            self.assertTrue(row['checks'])

    def test_two_distinct_casts_per_recipe_complete_real_cli_chain(self):
        for identity in NEW_IDS:
            for alternate in (False,True):
                with self.subTest(identity=identity,alternate=alternate):
                    scene,params,label=sample(identity,alternate)
                    source=deepcopy(scene)
                    code,preview=self.operation('preview',identity,scene,params)
                    self.assertEqual(code,0,preview)
                    code,result=self.operation('apply',identity,scene,params)
                    self.assertEqual(code,0,result)
                    self.assertEqual(preview['scene'],result)
                    self.assertEqual(source,scene)
                    self.assertEqual(result['production'],source['production'])
                    for key,value in source['fields'].items(): self.assertEqual(result['fields'][key],value)
                    self.assertTrue(validate_scene(result,strict=True)['ok'])
                    for style in ('full','compact','legacy'):
                        code,compiled=self.command('compile','-','--delivery','--prompt-style',style,data=result)
                        self.assertEqual(code,0,compiled)
                        self.assertIn(label,compiled['prompt'])
                        self.assertNotIn('红衣',compiled['prompt'])
                    code,mapped=self.command('layout-map','-',data=result)
                    self.assertEqual(code,0,mapped)
                    code,again=self.operation('preview',identity,result,params)
                    self.assertEqual(code,0,again)
                    self.assertEqual(again['changes'],[])

    def test_container_is_an_opening_with_occluded_torso_and_unoccluded_face(self):
        scene,params,_=sample(NEW_IDS[0])
        scene['fields']['framing']=specified({'shot':'medium close up','excluded':['feet']})
        code,result=self.operation('apply',NEW_IDS[0],scene,params)
        self.assertEqual(code,0,result)
        layout=result['fields']['layout']['value']; anchors={r['id']:r for r in layout['anchors']}
        opening=anchors['tpl-container-opening']['box'];face=anchors['tpl-container-face']['box']
        self.assertTrue(opening[0]<face[0] and face[0]+face[2]<opening[0]+opening[2])
        self.assertTrue(opening[1]<face[1] and face[1]+face[3]<opening[1]+opening[3])
        self.assertIn({'kind':'occludes','a':'tpl-container-rim','b':'tpl-container-torso'},layout['relations'])
        for edge in ('lid','left-wall','right-wall','rim'):
            self.assertIn({'kind':'no_overlap','a':f'tpl-container-{edge}','b':'tpl-container-face'},layout['relations'])

    def test_explicit_excluded_face_or_actor_rejects_container(self):
        scene,params,_=sample(NEW_IDS[0])
        for excluded in ('face','head','脸部','subjects.reed.face','subjects.reed'):
            with self.subTest(excluded=excluded):
                scene['fields']['framing']=specified({'excluded':[excluded]})
                code,error=self.operation('apply',NEW_IDS[0],scene,params)
                self.assertEqual(code,2,error)
                self.assertEqual(error['error']['code'],'template_framing_conflict')
                self.assertNotIn('scene',error)

    def test_explicit_external_container_camera_and_hidden_bound_object_are_rejected(self):
        for angle in ({'viewpoint':'outside'}, {'position':'容器外部'}, {'horizontal':'rear_view'}):
            scene,params,_=sample(NEW_IDS[0])
            scene['fields']['camera.angle']=specified(angle)
            scene['fields']['camera.angle']['locked']=True
            code,error=self.operation('apply',NEW_IDS[0],scene,params)
            self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_framing_conflict')
            self.assertNotIn('scene',error)
        for identity in NEW_IDS:
            scene,params,_=sample(identity)
            scene['fields']['framing']=specified({'excluded':['object:location']})
            code,error=self.operation('apply',identity,scene,params)
            self.assertEqual(code,2,error);self.assertNotIn('scene',error)

    def test_corridor_route_stays_clear_and_rain_remains_authored_only(self):
        scene,params,_=sample(NEW_IDS[1])
        code,result=self.operation('apply',NEW_IDS[1],scene,params)
        self.assertEqual(code,0,result)
        self.assertNotIn('weather',result['fields'])
        self.assertNotIn('雨',json.dumps(result,ensure_ascii=False))
        layout=result['fields']['layout']['value']; anchors={r['id']:r for r in layout['anchors']}
        self.assertIn({'kind':'no_overlap','a':'tpl-corridor-person','b':'tpl-corridor-route'},layout['relations'])
        self.assertLess(anchors['tpl-corridor-person']['box'][0],.5)
        self.assertGreater(anchors['tpl-corridor-vanishing']['box'][0],.5)
        scene['fields']['weather']=specified('小雨；檐下保持干燥')
        scene['fields']['weather']['locked']=True
        code,wet=self.operation('apply',NEW_IDS[1],scene,params)
        self.assertEqual(code,0,wet)
        self.assertEqual(wet['fields']['weather'],scene['fields']['weather'])
        code,mapped=self.command('layout-map','-',data=result)
        self.assertEqual(code,0,mapped)
        guides=mapped['authored_controls']['geometry_guides']
        self.assertEqual(len(guides),2)
        points=[point for g in guides for path in g['paths'] for point in path]
        self.assertEqual(sum(abs(p[0]-.73)<1e-6 and abs(p[1]-.43)<1e-6 for p in points),2)

    def test_close_stair_is_not_small_spiral_and_keeps_feet_contact(self):
        scene,params,_=sample(NEW_IDS[2])
        code,result=self.operation('apply',NEW_IDS[2],scene,params)
        self.assertEqual(code,0,result)
        layout=result['fields']['layout']['value']; anchors={r['id']:r for r in layout['anchors']}
        self.assertGreater(anchors['tpl-open-stair-person']['box'][3],.3)
        self.assertEqual(layout['controls']['geometry'][0]['turns'],.5)
        code,mapped=self.command('layout-map','-',data=result)
        self.assertEqual(code,0,mapped)
        self.assertAlmostEqual(mapped['authored_controls']['geometry_guides'][0]['paths'][0][0][1],.84)
        self.assertIn({'kind':'touch','a':'tpl-open-stair-person','b':'tpl-open-stair-landing'},layout['relations'])
        code,old=self.command('template','show','spiral-stair-scale')
        self.assertEqual(code,0,old)
        self.assertEqual(old['parameters']['actor_height']['max'],.20)
        self.assertEqual(old['parameters']['actor_height']['min'],.08)

    def test_full_figure_templates_fail_closed_for_crop_support_bounds_and_missing_object(self):
        for identity in NEW_IDS[1:]:
            scene,params,_=sample(identity)
            for framing in ({'excluded':['feet']},{'shot':'close_up'},{'excluded':['subjects.reed']},{'excluded':['head']}):
                copy=deepcopy(scene);copy['fields']['framing']=specified(framing)
                code,error=self.operation('apply',identity,copy,params)
                self.assertEqual(code,2,error);self.assertNotIn('scene',error)
            for override in ({'actor_height':.99},{'actor_height':True}):
                code,error=self.operation('apply',identity,scene,{**params,**override})
                self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_parameter')
            copy=deepcopy(scene);copy['production']['blocking']['objects']['location']['kind']='prop'
            code,error=self.operation('apply',identity,copy,params)
            self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_binding')

    def test_named_string_crop_and_camera_conflicts_are_not_hidden_by_replace(self):
        for identity in NEW_IDS:
            scene,params,_=sample(identity)
            scene['fields']['framing']=specified('全身' if identity==NEW_IDS[0] else '半身')
            code,error=self.operation('apply',identity,scene,params,'--replace','framing.description')
            self.assertEqual(code,2,error)
            self.assertEqual(error['error']['code'],'template_framing_conflict')
        scene,params,_=sample(NEW_IDS[0])
        scene['fields']['camera.angle']=specified('容器外部')
        code,error=self.operation('apply',NEW_IDS[0],scene,params)
        self.assertEqual(code,2,error)
        self.assertEqual(error['error']['code'],'template_framing_conflict')

    def test_explicit_frame_scope_cannot_contradict_template_required_anatomy(self):
        for identity in NEW_IDS:
            scene,params,_=sample(identity)
            for scope in ({'mode':'offscreen'}, {'mode':'partial','parts':['hands']}):
                scene['fields']['framing']=specified({'subject_visibility':{params['actor']:scope}})
                code,error=self.operation('apply',identity,scene,params)
                self.assertEqual(code,2,error)
                self.assertEqual(error['error']['code'],'template_framing_conflict')
                self.assertNotIn('scene',error)
        scene,params,_=sample(NEW_IDS[0])
        scene['fields']['framing']=specified({'subject_visibility':{params['actor']:{'mode':'partial','parts':['face','torso']}}})
        code,result=self.operation('apply',NEW_IDS[0],scene,params)
        self.assertEqual(code,0,result)
        for identity in NEW_IDS:
            scene,params,_=sample(identity)
            scene['fields']['framing']=specified({'subject_visibility':{params['actor']:{'mode':'full'}}})
            code,result=self.operation('apply',identity,scene,params)
            self.assertEqual(code,0,result)

    def test_partial_waterline_requires_both_sided_arm_and_hand(self):
        from tests.test_scene_templates import _example
        identity,scene,params,_=_example(4)
        for parts in (['left_arm'],['left_hand'],['right_arm','right_hand']):
            scene['fields']['framing']=specified({'subject_visibility':{params['actor']:{'mode':'partial','parts':parts}}})
            code,error=self.operation('apply',identity,scene,params)
            self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_framing_conflict')
        scene['fields']['framing']=specified({'subject_visibility':{params['actor']:{'mode':'partial','parts':['arms','hands']}}})
        code,result=self.operation('apply',identity,scene,params)
        self.assertEqual(code,0,result)

    def test_new_template_conflicts_are_atomic_and_locks_preserved(self):
        for identity in NEW_IDS:
            scene,params,_=sample(identity)
            scene['fields']['composition']=specified('已定构图');source=deepcopy(scene)
            code,error=self.operation('apply',identity,scene,params)
            self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_conflict')
            self.assertEqual(scene,source);self.assertNotIn('scene',error)
            scene['fields']['composition']['locked']=True
            code,error=self.operation('apply',identity,scene,params,'--replace','composition.description')
            self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],'template_locked')

    def test_wind_and_reflection_variants_reuse_existing_axes_without_new_template(self):
        cases = {
            'motion': ['风从左侧吹来；薄外层向右扬起，厚内层仅向右轻偏，发梢也向右。',
                       '风从左侧吹来；薄外层向右舒展，厚内层重垂向右轻偏，发梢向右稍扬。'],
            'focus': ['玻璃后当前人物脸部清楚；玻璃反射的窄亮带在画边，避开双眼鼻口。',
                      '玻璃后当前人物脸部清楚；玻璃反射的两条层叠亮带停在画边，避开双眼鼻口。'],
        }
        for axis,values in cases.items():
            scene,_,_=sample(NEW_IDS[0])
            if axis=='focus':
                scene['production']['blocking']['objects']['glass']={'kind':'prop','label':'当前窗玻璃'}
            scene['fields'][axis]={'status':'variable','value':'本轮指定可变的局部表现'}
            with tempfile.TemporaryDirectory() as tmp:
                a,b=Path(tmp)/'scene.json',Path(tmp)/'options.json'
                a.write_text(json.dumps(scene));b.write_text(json.dumps({axis:values}))
                code,result=self.command('variants',str(a),'--options',str(b),'--count','2','--seed','7')
            self.assertEqual(code,0,result)
            self.assertEqual(len(result),2)
            for variant in result:
                self.assertIn(variant['fields'][axis]['value'],values)
                self.assertEqual(variant['production'],scene['production'])
                self.assertEqual({k:v for k,v in variant['fields'].items() if k!=axis},
                                 {k:v for k,v in scene['fields'].items() if k!=axis})

    def test_extreme_valid_parameters_stay_in_frame(self):
        for identity in NEW_IDS:
            code,row=self.command('template','show',identity)
            self.assertEqual(code,0,row)
            for edge in ('min','max'):
                scene,params,_=sample(identity)
                scene['fields']['aspect_ratio']=specified('1:2' if edge=='max' else '5:2')
                params.update({k:v[edge] for k,v in row['parameters'].items() if v['type']=='number'})
                code,result=self.operation('apply',identity,scene,params)
                self.assertEqual(code,0,result)

if __name__=='__main__':unittest.main()
