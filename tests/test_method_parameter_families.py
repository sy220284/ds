import json
import unittest
from pathlib import Path
from importlib import resources
from ds.methods import load_methods, render_method, MethodError, _expand_catalog_payload

class MethodParameterFamilies(unittest.TestCase):
    def test_bundled_families_store_common_definitions_once(self):
        d=resources.files('ds').joinpath('method_data')
        skeleton=json.loads(d.joinpath('c30_shapes_rhythm.json').read_text())
        camera=json.loads(d.joinpath('c33_camera_look.json').read_text())
        self.assertEqual(skeleton['schema_version'],2);self.assertEqual(camera['schema_version'],2)
        self.assertEqual(set(skeleton['shared_params']),{'elements','center_x','center_y','width','height'})
        self.assertEqual(set(camera['shared_params']),{'contrast','midtone','saturation','highlight','shadow','sharpness'})
        self.assertEqual(len(skeleton['methods']),21);self.assertEqual(len(camera['methods']),7)
        for f in (skeleton,camera):
            for row in f['methods']:
                self.assertFalse(set(f['shared_params'])&set(row['params']))
        catalog=load_methods();self.assertEqual(len(catalog),365)
        for f in (skeleton,camera):
            for row in f['methods']:
                actual=catalog[row['id']]['params']
                self.assertTrue(set(f['shared_params'])<=set(actual))
                for k,v in row.get('parameter_defaults',{}).items():self.assertEqual(actual[k]['default'],v)
        self.assertEqual(render_method('pattern-t')['parameters']['center_x'],0.5)

    def test_family_cannot_override_shared_field_schema_or_unknown_default(self):
        good={'schema_version':2,'family_id':'sample','shared_params':{'x':{'type':'integer','default':1}},'methods':[{'params':{},'parameter_defaults':{'x':2}}]}
        self.assertEqual(_expand_catalog_payload(good,'test.json')[0]['params']['x']['default'],2)
        for row in ({'params':{'x':{'type':'string'}}},{'params':{},'parameter_defaults':{'missing':3}}):
            data={**good,'methods':[row]}
            with self.assertRaises(MethodError):_expand_catalog_payload(data,'test.json')
