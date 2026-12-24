"""Registered instruction language, typed label projection, and source-safe compact traces."""
from copy import deepcopy
import json
import unittest
from pathlib import Path
from ds.methods import render_method, method_schema
from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt
from ds.method_application import apply_method
from ds.composition_plan import plan_composition
from test_compiler import field
from test_method_cli import run
from test_composition_plan import scene as plan_scene

ROOT=Path(__file__).resolve().parents[1]

def scene(name='02-scene.json'):
    result=json.loads((ROOT/'examples'/name).read_text())
    result['goal']='本镜独立画面'
    return result

def compiled(s):
    report=compile_scene(s,delivery=True)
    assert report['ok'],report['issues']
    return compact_prompt(report)


class RegisteredInstructions(unittest.TestCase):
    def test_duplicate_connector_only_in_catalog_is_fixed(self):
        patterns=(('ratio-golden-grid','slot','靠近靠近'),('ratio-fifths','slot','靠近靠近'),
                  ('atl-12-a13fcf090379','rolloff','过渡过渡'))
        for mid,param,duplicate in patterns:
            original=method_schema(mid)['params'][param]
            for choice in original['choices']:
                with self.subTest(mid=mid,choice=choice):
                    rendered=render_method(mid,{param:choice})
                    self.assertNotIn(duplicate,rendered['instruction'])
                    self.assertIn(choice,rendered['instruction'])
                    self.assertEqual(rendered['parameters'][param],choice)

    def test_registered_enum_display_is_chinese_without_changing_geometry_or_parameters(self):
        labels={
            ('pattern-radial','direction'):{'inward':'向心','outward':'离心'},
            ('pattern-triangle','apex'):{'down':'向下','up':'向上','left':'向左','right':'向右'},
            ('pattern-quadrants','primary'):{'top-left':'左上象限','top-right':'右上象限','bottom-left':'左下象限','bottom-right':'右下象限'},
        }
        for (mid,k),options in labels.items():
            for raw,label in options.items():
                with self.subTest(mid=mid,raw=raw):
                    rendered=render_method(mid,{k:raw})
                    self.assertEqual(rendered['parameters'][k],raw)
                    self.assertTrue(rendered['scaffold']['points'])
                    self.assertIn(label,rendered['instruction'])
                    self.assertNotIn('='+raw+'。',rendered['instruction'])
                    self.assertNotIn('='+raw+'；',rendered['instruction'])

    def test_disabled_grain_and_halation_do_not_require_reappearance(self):
        rendered=render_method('ds-aesthetic-grain-halation',{'grain':'不加颗粒','halation':'不加晕光','edge':'已有衣料边缘'})
        self.assertIn('不加颗粒',rendered['instruction'])
        self.assertIn('不加晕光',rendered['instruction'])
        self.assertNotIn('颗粒与晕光只在对应亮暗区域出现',rendered['instruction'])
        self.assertIn('已有衣料边缘',rendered['instruction'])


class TypedLanguage(unittest.TestCase):
    def test_offscreen_exact_structured_target_is_readable(self):
        s=scene('00-portrait-single.json')
        for direction,word in [('left','左'),('right','右'),('up','上'),('down','下')]:
            with self.subTest(direction=direction):
                target='offscreen:'+direction
                s['fields']['subjects.a.gaze']=field({'target':target})
                orig=deepcopy(s)
                c,r=run('compile','-','--delivery','--prompt-style','compact','--json',data=json.dumps(s,ensure_ascii=False))
                self.assertEqual(c,0,r)
                self.assertIn('画外'+word+'侧' if word in ('左','右') else '画外'+word+'方',r['prompt'])
                self.assertNotIn(target,r['prompt'])
                self.assertEqual(r['scene'],orig)

    def test_user_literal_offscreen_spelling_is_not_rewritten(self):
        s=scene('00-portrait-single.json')
        raw='看向牌子上写着“offscreen:right”的文字'
        s['fields']['subjects.a.gaze']=field(raw)
        self.assertIn(raw,compiled(s)['prompt'])

    def test_legacy_catalog_visibility_fallback_is_readable_but_declared_owner_wins(self):
        s=scene('00-portrait-single.json')
        source=run('assets','apply','-','precision-frame-ground-contact','--json',data=json.dumps(s,ensure_ascii=False))
        self.assertEqual(source[0],0,source[1])
        applied=source[1]
        result=compiled(applied)
        self.assertNotIn('（foot-ground-contact）',result['prompt'])
        self.assertIn('需入画：（脚底与地面接触处）',result['prompt'])
        self.assertEqual(applied['fields']['framing']['value']['visible'],['foot-ground-contact'])
        applied['fields']['layout']=field({'anchors':[{'id':'foot-ground-contact','label':'已声明的鞋底承托边','role':'主体','box':[.4,.6,.3,.2]}]})
        self.assertIn('需入画：（已声明的鞋底承托边）',compiled(applied)['prompt'])

    def test_glass_alias_does_not_invent_a_window(self):
        s=scene('00-portrait-single.json')
        s['fields']['framing']=field({'description':'保留本镜既定可见区域','visible':['glass-pane','long_coat_hem']})
        r=compiled(s)
        self.assertIn('玻璃面',r['prompt'])
        self.assertIn('长外套下摆',r['prompt'])
        self.assertNotIn('玻璃窗面',r['prompt'])


class SourceOwnedMetadata(unittest.TestCase):
    def test_applied_stochastic_scaffold_seed_is_only_compact_metadata(self):
        for mid in ('pattern-random','pattern-scatter'):
            with self.subTest(mid=mid):
                s=scene()
                previous='画中牌写着“随机种子=31”；已有走线'
                s['fields']['composition']=field(previous)
                recipe=render_method(mid,{'seed':3,'elements':'已声明路径'})
                after=apply_method(s,recipe,subject=None,append=True,overrides={'seed':3,'elements':'已声明路径'})
                source=deepcopy(after);r=compiled(after)
                self.assertIn('随机种子=3',after['fields']['composition']['value'])
                self.assertIn('随机种子=31',r['prompt'])
                self.assertNotIn('随机种子=3；',r['prompt'])
                self.assertIn('归一化骨架',r['prompt'])
                self.assertTrue(any(x['path']=='fields.composition.value' and x['value']=={'method':mid,'parameter':'seed','value':3} and x['reason']=='registered_scaffold_metadata' for x in r['prompt_projection']['omitted']))
                self.assertEqual(after,source)
                self.assertIn('随机种子=3',layered_prompt(compile_scene(after))['prompt'])

    def test_unowned_or_edited_source_seed_is_preserved(self):
        s=scene()
        instruction=render_method('pattern-random',{'seed':3})['instruction']
        s['fields']['composition']=field(instruction)
        self.assertIn('随机种子=3',compiled(s)['prompt'])
        s['fields']['composition']=field(instruction.replace('随机种子=3','随机种子=5'),source='method:pattern-random')
        self.assertIn('随机种子=5',compiled(s)['prompt'])

    def test_seed_inside_author_slot_is_not_removed(self):
        s=scene()
        selected={'seed':7,'elements':'标牌原文字“随机种子=7；”与既有路径'}
        recipe=render_method('pattern-random',selected)
        out=apply_method(s,recipe,subject=None,append=False,overrides=selected)
        r=compiled(out)
        self.assertEqual(r['prompt'].count('随机种子=7'),1)
        self.assertIn('“随机种子=7；”',r['prompt'])

    def test_distinct_registered_scaffolds_and_large_scaffold_samples_keep_geometry(self):
        s=scene()
        for mid, params in (
            ('pattern-random', {'seed':0,'count':64,'elements':'已声明轮廓'}),
            ('pattern-scatter', {'seed':31,'count':10,'min_gap':.02}),
        ):
            s=apply_method(s,render_method(mid,params),subject=None,append=True,overrides=params)
        source=deepcopy(s)
        r=compiled(s)
        self.assertNotIn('随机种子=0',r['prompt'])
        self.assertNotIn('随机种子=31',r['prompt'])
        self.assertIn('归一化骨架共64个采样节点',r['prompt'])
        self.assertIn('归一化骨架节点：',r['prompt'])
        values=[item['value'] for item in r['prompt_projection']['omitted']
                if item['reason']=='registered_scaffold_metadata']
        self.assertEqual(values,[{'method':'pattern-random','parameter':'seed','value':0},
                                 {'method':'pattern-scatter','parameter':'seed','value':31}])
        self.assertEqual(s,source)

    def test_ambiguous_exact_instruction_keeps_metadata_instead_of_guessing_ownership(self):
        s=scene()
        instruction=render_method('pattern-random',{'seed':5})['instruction']
        s['fields']['composition']=field(instruction+'；'+instruction,source='method:pattern-random',locked=True)
        r=compiled(s)
        self.assertEqual(r['prompt'].count('随机种子=5'),2)
        self.assertFalse(any(item['reason']=='registered_scaffold_metadata'
                             for item in r['prompt_projection']['omitted']))

    def test_explicit_plan_seed_trace_keeps_exact_layer_path(self):
        original=plan_scene()
        original['goal']='本镜独立画面'
        p=plan_composition(original,{'layers':[{'id':'seeded','method':'pattern-random','role':'path','params':{'seed':9},'scope':'frame'}]})
        s=p['scene']
        r=compiled(s)
        self.assertNotIn('随机种子=9',r['prompt'])
        self.assertIn('归一化骨架',r['prompt'])
        self.assertEqual(s['fields']['composition']['value']['plan']['layers'][0]['params']['seed'],9)
        self.assertTrue(any(x['path']=='fields.composition.value.plan.layers.0.params.seed' and x['value']==9 for x in r['prompt_projection']['omitted']))
