"""Eastern composition is opt-in, parameterized and single-frame."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from ds.methods import load_methods, render_method, MethodError
from ds.coherence import validate_coherence

ROOT = Path(__file__).resolve().parents[1]
IDS = ('high-distance', 'deep-distance', 'level-distance', 'three-distances',
       'scattered-viewpoints', 'wandering-view', 'two-banks', 'corner-scene',
       'cropped-scene', 'selected-branch', 'white-as-form', 'solid-and-void',
       'host-and-guest', 'opening-and-closing', 'conceal-and-reveal', 'lean-and-upright')
# Sixteen entries: the requested names are each represented once.

def call(*args, data=None):
    p = subprocess.run([sys.executable, '-m', 'ds', *args, '--json'], input=data,
                       cwd=ROOT, text=True, capture_output=True)
    return p.returncode, json.loads(p.stdout)

def field(value, **kw):
    return {'status':'specified', 'value':value, **kw}

class EasternCompositionTests(unittest.TestCase):
    def test_complete_named_set(self):
        reg = load_methods()
        self.assertTrue(all('east-'+i in reg for i in IDS))
        self.assertEqual(len([m for m in reg.values() if m['category']=='32']), 16)

    def test_cli_discovery_schema_render_and_apply(self):
        scene = json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        before = json.dumps(scene, ensure_ascii=False)
        for short in IDS:
            identity='east-'+short
            with self.subTest(id=identity):
                code, schema = call('method','schema',identity)
                self.assertEqual(code,0,schema)
                code, hits = call('method','list','--query',schema['name'])
                self.assertEqual(code,0,hits)
                self.assertIn(identity,{h['id'] for h in hits})
                code, rendered = call('method','render',identity)
                self.assertEqual(code,0,rendered)
                self.assertGreaterEqual(len(rendered['checks']),2)
                code, out = call('method','apply','-',identity,data=before)
                self.assertEqual(code,0,out)
                path=schema['target']
                self.assertEqual(out['fields'][path]['value'], rendered['instruction'])
                for k,v in scene['fields'].items():
                    if k!=path:self.assertEqual(out['fields'][k],v)
                code, prompt=call('compile','-',data=json.dumps(out,ensure_ascii=False))
                self.assertEqual(code,0,prompt)
                self.assertIn(rendered['instruction'],json.dumps(prompt,ensure_ascii=False))

    def test_bounds_constraints_and_effective_values(self):
        for short in IDS:
            identity='east-'+short
            method=load_methods()[identity]
            base=render_method(identity)['instruction']
            for key,p in method['params'].items():
                if p['type'] in ('integer','number'):
                    from ds.methods import numeric_parameter_domain
                    _, high, _, closed=numeric_parameter_domain(key,p,identity)
                    outside=p['max']+1
                    if high is not None and (outside>high or (outside==high and not closed)):
                        with self.assertRaises(MethodError):render_method(identity,{key:outside})
                    else:
                        from ds.methods import _validate_value
                        _validate_value(key,outside,p,identity)
                        # Other relational constraints are independently exercised below.
                    if high is not None:
                        with self.assertRaises(MethodError):render_method(identity,{key:high+1})
                    with self.assertRaises(MethodError):render_method(identity,{key:True})
                options=p['choices'] if p['type']=='enum' else (['已声明的测试对象'] if p['type']=='string' else [p.get('min'),p.get('max'),p['default']+1])
                for v in options:
                    if v==p['default']:continue
                    try:other=render_method(identity,{key:v})['instruction']
                    except MethodError:continue
                    self.assertNotEqual(base,other)
                    break
                else:self.fail(f'no effective override {identity}.{key}')
        with self.assertRaises(MethodError):render_method('east-host-and-guest', {'host':'树','guest':'树'})
        with self.assertRaises(MethodError):render_method('east-solid-and-void', {'solid_detail':30,'void_detail':80})

    def test_multiview_conflicts_only_with_explicit_single_projection(self):
        r=render_method('east-scattered-viewpoints')
        fields={'composition':field(r['instruction'],source='method:'+r['id']),
                'focus':field({'controls':{'projection':{'model':'rectilinear'}}})}
        self.assertIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['source']='user'
        self.assertNotIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['source']='method:'+r['id']
        fields['composition']['value']='普通单一视点'
        self.assertNotIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['value']='已有构图；'+r['instruction']
        fields['composition']['source']='user + method:'+r['id']
        self.assertIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['value']='引用：“'+r['instruction']+'”'
        self.assertNotIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['value']='引用：'+r['instruction']
        self.assertNotIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})
        fields['composition']['value']=r['instruction']
        fields['focus']['status']='unknown';fields['focus']['value']=None
        self.assertNotIn('EASTERN_PROJECTION_CONFLICT', {i['code'] for i in validate_coherence(fields)})

    def test_wandering_can_keep_single_viewpoint(self):
        r=render_method('east-wandering-view')
        f={'composition':field(r['instruction'],source='method:'+r['id']),
           'focus':field({'controls':{'projection':{'model':'rectilinear'}}})}
        self.assertFalse(any(i['code']=='EASTERN_PROJECTION_CONFLICT' for i in validate_coherence(f)))
        r=render_method('east-wandering-view',{'projection_mode':'多视点连续空间'})
        f['composition']['value']=r['instruction']
        self.assertTrue(any(i['code']=='EASTERN_PROJECTION_CONFLICT' for i in validate_coherence(f)))

    def test_applied_method_preserves_locks_and_does_not_force_style(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['composition']['locked']=True
        code,result=call('method','apply','-','east-high-distance',data=json.dumps(scene))
        self.assertEqual(code,2,result)
        self.assertEqual(result['error']['code'],'locked_field')
        self.assertNotIn('fields',result)
        for short in IDS:
            m=load_methods()['east-'+short]
            self.assertNotIn(m['target'], ('style','aesthetics'))
            self.assertFalse(m.get('writes'))

    def test_guard_accepts_malformed_fields_without_crashing(self):
        from ds.eastern_composition import validate_eastern_composition
        for status in (None, [], {}, 12, True):
            self.assertEqual(validate_eastern_composition({'composition':{'status':status},'focus':field({})}, lambda _: ()),[])

    def test_cli_rejects_projection_conflict_without_partial_scene(self):
        scene=json.loads((ROOT/'examples/00-portrait-single.json').read_text())
        scene['fields']['focus']=field({'controls':{'projection':{'model':'rectilinear'}}})
        code,result=call('method','apply','-','east-scattered-viewpoints',data=json.dumps(scene))
        self.assertEqual(code,2,result)
        self.assertNotIn('fields',result)
        self.assertIn('EASTERN_PROJECTION_CONFLICT',json.dumps(result))

if __name__=='__main__':unittest.main()
