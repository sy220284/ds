"""A compact omission path identifies the original SceneSpec, never a reindexed view."""
import json
from pathlib import Path
import unittest

from test_cli import run_cli

ROOT = Path(__file__).resolve().parents[1]


def f(value):
    return {'status': 'specified', 'value': value}


def compile_cli(scene, *, handoff=False):
    proc = run_cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', 'compact', '--json',
                   *(['--handoff'] if handoff else []), data=json.dumps(scene, ensure_ascii=False))
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    return json.loads(proc.stdout)


class CompactTraceSourcePaths(unittest.TestCase):
    def test_frame_projection_does_not_renumber_visible_anchor_or_relation_omissions(self):
        scene = json.loads((ROOT / 'examples' / '00-portrait-single.json').read_text(encoding='utf-8'))
        scene['goal'] = '窗边空镜，读出窗格与植物层次'
        scene['fields']['composition'] = f('窗框左、叶片右，保留上方留白')
        scene['fields']['framing'] = f({'shot':'空镜','subject_visibility':{'a':{'mode':'offscreen'}}})
        anchors = [
            {'id':'hidden-person','label':'本镜画外人物脸部','role':'主体','subject':'a','box':[.32,.35,.16,.25]},
            {'id':'window','label':'窗框','role':'环境','box':[.05,.22,.21,.35]},
            {'id':'leaves','label':'植物叶片','role':'环境','box':[.68,.25,.21,.35]},
        ]
        relations = [
            {'kind':'no_overlap','a':'hidden-person','b':'window','tolerance':.01},
            {'kind':'left_of','a':'window','b':'leaves','tolerance':.023},
        ]
        reserved = [{'id':'air','label':'上方空白','box':[.15,.03,.68,.10]}]
        scene['fields']['layout'] = f({'anchors':anchors,'relations':relations,'reserved':reserved})
        for receipt in (False, True):
            with self.subTest(handoff=receipt):
                out = compile_cli(scene, handoff=receipt)
                self.assertIn('窗框', out['prompt']); self.assertIn('植物叶片', out['prompt'])
                self.assertNotIn('本镜画外人物脸部', out['prompt'])
                semantic_trace = out['prompt_projection']['semantic_trace']
                trace = {r['path']:r['value'] for r in semantic_trace if r['precision']=='literal_required'}
                self.assertEqual(trace['fields.layout.value.anchors.1.box'], anchors[1]['box'])
                self.assertEqual(trace['fields.layout.value.anchors.2.box'], anchors[2]['box'])
                self.assertEqual(trace['fields.layout.value.relations.1.tolerance'], .023)
                self.assertEqual(trace['fields.layout.value.reserved.0.box'], reserved[0]['box'])
                self.assertNotIn('fields.layout.value.anchors.0.box', trace)
                self.assertNotIn('fields.layout.value.relations.0.tolerance', trace)
                for path,value in trace.items():
                    if path.startswith('fields.layout.value.'):
                        self.assertTrue(any(r['path']==path and r['value']==value and r['cue'] in out['prompt']
                                            for r in semantic_trace if r['precision']=='literal_required'),path)
                self.assertNotIn('fields.layout.value.anchors.0.box',{r['path'] for r in semantic_trace})
                self.assertNotIn('fields.layout.value.relations.0',{r['path'] for r in semantic_trace})
                hidden = next(row for row in out['frame_projection']['omitted'] if row['path']=='fields.layout.value.anchors')
                self.assertEqual(hidden['value'], [anchors[0]])
                if not receipt:
                    self.assertEqual(out['scene']['fields']['layout']['value'], scene['fields']['layout']['value'])

    def test_single_actor_frame_scope_is_named_naturally_without_rewriting_literal(self):
        for spec, generated in (({'mode':'offscreen'}, '人物本镜在画外，不入画'),
                                ({'mode':'partial','parts':['face']}, '人物本镜仅显示面部，其余部位在画外')):
            with self.subTest(spec=spec):
                scene = json.loads((ROOT / 'examples' / '00-portrait-single.json').read_text(encoding='utf-8'))
                literal = '画内书页印着“人物 a 本镜在画外，不入画”'
                scene['goal'] = '窗边阅读画面'
                scene['fields']['framing'] = f({'shot':'近景','description':literal,'subject_visibility':{'a':spec}})
                out = compile_cli(scene, handoff=True)
                self.assertIn(literal,out['prompt'])
                self.assertIn(generated,out['prompt'])
                self.assertEqual(out['prompt'].count('人物 a 本镜'),1)
                self.assertEqual(out['frame_projection']['subject_scopes']['a'],spec)

    def test_visible_unprojected_geometry_values_resolve_at_original_indices(self):
        scene = json.loads((ROOT / 'examples' / '02-scene.json').read_text(encoding='utf-8'))
        geometry = [{'id':'cross','kind':'asymmetric_cross','box':[.1,.1,.8,.8],'at':[.35,.6],'weights':[1,4,1,2]},
                    {'id':'lines','kind':'parallel_lines','box':[.05,.05,.9,.9],'count':3,'angle_deg':30,'spacing':.12}]
        anchors = [{'id':'window','label':'窗框','role':'环境','box':[.05,.22,.21,.35]},
                   {'id':'leaves','label':'植物叶片','role':'环境','box':[.68,.25,.21,.35]}]
        scene['fields']['layout'] = f({'anchors':anchors,'controls':{'geometry':geometry,
            'outline_clearance':[{'a':'window','b':'leaves','min_gap':.1}]}})
        out = compile_cli(scene)
        for row in out['prompt_projection']['omitted']:
            path = row['path']
            if not path.startswith('fields.layout.value.'):
                continue
            value = scene
            for key in path.split('.'):
                value = value[int(key)] if isinstance(value,list) else value[key]
            self.assertEqual(row['value'],value,path)
        trace = {r['path']:r['value'] for r in out['prompt_projection']['omitted']}
        self.assertEqual(trace['fields.layout.value.controls.geometry.1.angle_deg'],30)
        self.assertEqual(trace['fields.layout.value.controls.geometry.0.at'],[.35,.6])


if __name__ == '__main__':
    unittest.main()
