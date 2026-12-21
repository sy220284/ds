"""Single-frame light transport intentions, not a rendering simulation."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from ds.global_scene_controls import validate_global_scene, format_global_scene, global_scene_controls_schema

ROOT = Path(__file__).resolve().parents[1]
def field(value, status='specified'):
    return {'status': status, 'value': value}
def shaft():
    return {'effect':'volumetric_shafts','source_light':'sun','medium':'mist',
            'medium_region':'树干之间的薄雾体积','receiver':'地面光斑与雾中光路',
            'visible_pattern':'倾斜光束逐渐退暗，间隔保留阴影','light_relation':'side_back',
            'density':'light'}
def fields(row):
    return {'scene':field({'controls':{'light_interactions':[row]}}),
            'light':field({'lights':[{'id':'sun','role':'key','target':{'kind':'scene'},
                                     'azimuth_deg':135,'elevation_deg':35}]})}
class StaticLightPathsTests(unittest.TestCase):
    def test_schema_and_opt_in(self):
        self.assertIn('light_interactions',global_scene_controls_schema()['paths']['scene'])
        self.assertEqual(validate_global_scene({}),[])
        self.assertEqual(format_global_scene('scene','原版场景'),[])
    def test_scattering_route_binds_source_medium_and_receiver(self):
        data=fields(shaft()); before=deepcopy(data)
        self.assertEqual(validate_global_scene(data),[])
        line='；'.join(format_global_scene('scene',data['scene']['value']))
        for expected in ['sun','树干之间','地面光斑','倾斜光束','侧逆光']:
            self.assertIn(expected,line)
        self.assertEqual(data,before)
    def test_steam_records_visible_condensate_emitter_and_dissipation(self):
        row=shaft(); row.update(effect='thermal_steam',medium='condensed_droplets',
            emitter='茶杯杯口',direction='up_left',density_falloff='dissipating',
            background='dark',medium_region='杯口上方',receiver='背光亮边',
            visible_pattern='细丝上升后散开')
        self.assertEqual(validate_global_scene(fields(row)),[])
        line='；'.join(format_global_scene('scene',fields(row)['scene']['value']))
        for expected in ['凝结小水滴','茶杯杯口','向左上','渐稀消散','暗背景']:
            self.assertIn(expected,line)
    def test_projected_caustic_has_separate_receiving_surface(self):
        row=shaft(); row.update(effect='projected_caustic',medium='glass',
            medium_region='波纹玻璃杯壁',receiver='桌面',visible_pattern='窄亮弧落在桌上')
        row.pop('density')
        self.assertEqual(validate_global_scene(fields(row)),[])
        row['receiver']=row['medium_region']
        self.assertTrue(validate_global_scene(fields(row)))
    def test_unknown_light_and_inactive_light_fail(self):
        for mutation in ('missing','inactive','other'):
            data=fields(shaft())
            if mutation=='missing': data.pop('light')
            elif mutation=='inactive': data['light']['status']='not_applicable'
            else: data['light']['value']['lights'][0]['id']='other'
            issues=validate_global_scene(data)
            self.assertTrue(any(x['code']=='SCENE_CONTROL_UNKNOWN_LIGHT' for x in issues),issues)
    def test_direction_guard_uses_source_angle_on_the_same_target_axis(self):
        for relation,azimuth,elevation,conflict in (
            ('side_back',0,35,True),('side_back',-135,35,False),
            ('front',180,0,True),('back',-180,0,False),
            ('side',0,0,True),('side',90,10,False),
            ('top',0,-70,True),('top',0,90,False),
        ):
            with self.subTest(relation=relation,azimuth=azimuth,elevation=elevation):
                row=shaft(); row['light_relation']=relation
                data=fields(row)
                data['light']['value']['lights'][0].update(azimuth_deg=azimuth,elevation_deg=elevation)
                issues=validate_global_scene(data)
                self.assertEqual([i['code'] for i in issues],
                                 ['SCENE_CONTROL_LIGHT_RELATION_CONFLICT'] if conflict else [])
        data=fields(shaft())
        data['light']['value']['lights'][0]={'id':'sun','role':'practical','target':{'kind':'scene'}}
        self.assertEqual(validate_global_scene(data),[])

    def test_cli_rejects_conflicting_same_source_before_render(self):
        scene=json.loads((ROOT/'examples/02-scene.json').read_text())
        scene['fields'].update(fields(shaft()))
        scene['fields']['light']['value']['lights'][0]['azimuth_deg']=0
        cp=subprocess.run([sys.executable,'-B','-m','ds','compile','-','--json'],
            input=json.dumps(scene,ensure_ascii=False),text=True,capture_output=True,cwd=ROOT)
        self.assertNotEqual(cp.returncode,0,cp.stdout)
        out=json.loads(cp.stdout)
        self.assertIsNone(out['prompt'])
        self.assertIn('SCENE_CONTROL_LIGHT_RELATION_CONFLICT',[i['code'] for i in out['issues']])

    def test_effect_specific_errors_and_malformed_values(self):
        rows=[]
        for key in ('source_light','medium_region','receiver','visible_pattern'):
            row=shaft(); row.pop(key); rows.append(row)
        for key,value in [('effect','video_pan'),('medium','glass'),('source_light',True),
                          ('density','infinite'),('unknown',1)]:
            row=shaft(); row[key]=value; rows.append(row)
        row=shaft(); row.update(effect='thermal_steam',medium='condensed_droplets'); rows.append(row)
        row=shaft(); row.update(effect='projected_caustic',medium='glass'); rows.append(row)
        for row in rows:
            with self.subTest(row=row):
                self.assertTrue(validate_global_scene(fields(row)))
                self.assertEqual(format_global_scene('scene',fields(row)['scene']['value']),[])
    def test_duplicate_route_rejected_but_other_receivers_allowed(self):
        data=fields(shaft()); data['scene']['value']['controls']['light_interactions'].append(shaft())
        self.assertTrue(validate_global_scene(data))
        data['scene']['value']['controls']['light_interactions'][1]['receiver']='后方路径'
        self.assertEqual(validate_global_scene(data),[])
    def test_compiles_all_prompt_styles_and_keeps_authored_fields(self):
        scene=json.loads((ROOT/'examples/02-scene.json').read_text())
        scene['fields'].update(fields(shaft()))
        for style in ['full','compact','legacy']:
            run=subprocess.run([sys.executable,'-B','-m','ds','compile','-','--json','--prompt-style',style],
                input=json.dumps(scene,ensure_ascii=False),text=True,capture_output=True,cwd=ROOT)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            out=json.loads(run.stdout)
            self.assertEqual(out['scene'],scene)
            self.assertIn('树干之间',out['prompt'])
            self.assertNotIn('light_interactions',out['prompt'])
