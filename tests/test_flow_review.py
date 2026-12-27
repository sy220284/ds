import unittest
from ds.create import create_portraits
from ds.frame_review import frame_review_plan, review_frame


class FlowReviewTests(unittest.TestCase):
    def test_generated_review_covers_visible_basic_fields(self):
        scene = create_portraits('雨后的街角，一个女生回头微笑')['options'][0]['scene']
        plan = frame_review_plan(scene)
        checked = {row['source'] for row in plan['requirements']}
        for path in ('fields.scene', 'fields.aspect_ratio', 'fields.framing', 'fields.style',
                     'fields.subjects.a.appearance', 'fields.subjects.a.hair', 'fields.palette'):
            self.assertIn(path, checked)

    def test_full_production_ready_not_claimed_when_uncovered(self):
        scene = create_portraits('女生在天台，全身，50mm')['options'][0]['scene']
        plan = frame_review_plan(scene)
        receipt = {'plan_id': plan['plan_id'], 'items': [
            {'id': r['id'], 'state': 'pass', 'note': 'synthetic test observation only'} for r in plan['requirements']
        ]}
        review = review_frame(scene, receipt)
        self.assertEqual(review['status'], 'passed')
        self.assertIn('fields.camera.lens_mm', review['coverage']['uncovered_authored_paths'])
        self.assertFalse(review['production_ready'])
        self.assertFalse(review['media_read'])

    def test_missing_material_appearance_is_unknown_and_correction_is_scoped(self):
        scene = create_portraits('女生在海边，服装：蓝色连衣裙')['options'][0]['scene']
        plan = frame_review_plan(scene)
        clothing = next(r for r in plan['requirements'] if r['source'] == 'fields.subjects.a.clothing')
        receipt = {'plan_id':plan['plan_id'], 'items':[{'id':clothing['id'], 'state':'fail','note':'synthetic example: red dress instead'}]}
        review = review_frame(scene, receipt)
        self.assertEqual(review['status'],'failed')
        self.assertIn('蓝色连衣裙',review['portrait_correction']['prompt'])

    def test_qualitative_review_tracks_regression_without_measurements(self):
        from test_cli import run_cli
        import tempfile,json
        from pathlib import Path
        scene=create_portraits('雨后的街角，一个女生回头微笑')['options'][0]['scene']
        plan=frame_review_plan(scene)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            (base/'scene.json').write_text(json.dumps(scene,ensure_ascii=False))
            for name,state in (('before','pass'),('after','fail')):
                (base/(name+'.json')).write_text(json.dumps({'plan_id':plan['plan_id'],'frame_id':name,'items':[
                    {'id':'portrait.lighting','state':state,'note':'synthetic test only'}]},ensure_ascii=False))
            p=run_cli('frame-review',str(base/'scene.json'),'--observed',str(base/'after.json'),'--previous',str(base/'before.json'),'--json')
            self.assertEqual(p.returncode,2)
            result=json.loads(p.stdout)
            self.assertEqual(result['qualitative_comparison']['regressed'],['portrait.lighting'])
            self.assertEqual(result['qualitative_comparison']['previous_frame_id'],'before')

    def test_qualitative_anchor_failure_without_numeric_measurement_produces_repair(self):
        for suffix,expected in (('', '以开敞环境光分出街景层次；若地面仍有环境反射，让人物轮廓避开地面亮形'),
                                ('，半身，4:5', '雨后环境的开敞天光从侧面塑形')):
            with self.subTest(suffix=suffix):
                scene=create_portraits('雨后的街角，一个女生回头微笑'+suffix)['options'][0]['scene']
                plan=frame_review_plan(scene)
                r=review_frame(scene,{'plan_id':plan['plan_id'],'items':[
                    {'id':'layout.anchor:figure','state':'fail','note':'左侧头发和肩膀裁掉'},
                    {'id':'portrait.lighting','state':'pass','note':'侧光与地面反射明确'}]})
                correction=r['portrait_correction']
                self.assertIn('左侧头发和肩膀裁掉',correction['prompt'])
                self.assertIn('完整入画',correction['prompt'])
                self.assertIn('portrait.lighting',[x['id'] for x in correction['preserve']])
                self.assertIn(expected,correction['prompt'])
                self.assertNotIn('指出实际亮暗区域',correction['prompt'])
                self.assertNotIn('correction_prompt',r)
                self.assertFalse(r['production_ready'])
