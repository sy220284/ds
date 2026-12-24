import json
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from ds.frame_review import frame_review_plan,review_frame,FrameReviewError
from ds.scene_templates import plan_scene_template
from test_scene_templates import _example


def spiral():
    identity,scene,args,_=_example(0)
    return plan_scene_template(scene,identity,args)['scene']

CONFIG={'anchors':{'tpl-stair-person':{'height_fraction':0.02,'width_fraction':0.01}}}

def receipt(plan,value=.12):
    rows=[]
    for row in plan['requirements']:
        item={'id':row['id'],'state':'pass'}
        if row['kind']=='anchor_measurement':item['measured']=value if row['expected']['metric']=='height_fraction' else row['expected']['target']
        if row.get('evidence_required'):item['note']='合成测试观察记录'
        rows.append(item)
    return {'plan_id':plan['plan_id'],'items':rows}

class NumericReviewTests(unittest.TestCase):
    def test_opt_in_criteria_derive_exact_template_target(self):
        scene=spiral();plan=frame_review_plan(scene,measurements=CONFIG)
        row=next(r for r in plan['requirements'] if r['id']=='layout.measure:tpl-stair-person:height_fraction')
        self.assertAlmostEqual(row['expected']['target'],.12)
        self.assertEqual(row['expected']['tolerance'],.02)
        self.assertTrue(row['required']);self.assertFalse(plan['media_read'])

    def test_sixty_percent_fails_even_when_human_ticks_pass(self):
        scene=spiral();plan=frame_review_plan(scene,measurements=CONFIG)
        result=review_frame(scene,receipt(plan,.60),measurements=CONFIG)
        self.assertEqual(result['status'],'failed');self.assertFalse(result['ready'])
        row=next(r for r in result['results'] if r['id']=='layout.measure:tpl-stair-person:height_fraction')
        self.assertEqual(row['state'],'fail');self.assertAlmostEqual(row['measurement']['absolute_error'],.48)

    def test_boundary_tolerance_and_unknown(self):
        scene=spiral();plan=frame_review_plan(scene,measurements=CONFIG)
        self.assertTrue(review_frame(scene,receipt(plan,.14),measurements=CONFIG)['ok'])
        self.assertFalse(review_frame(scene,receipt(plan,.1401),measurements=CONFIG)['ok'])
        observed=receipt(plan)
        item=next(r for r in observed['items'] if r['id'].endswith(':height_fraction'))
        item['state']='unknown';item.pop('measured')
        result=review_frame(scene,observed,measurements=CONFIG)
        self.assertEqual(result['status'],'incomplete')
        item['state']='pass'
        with self.assertRaises(FrameReviewError):review_frame(scene,observed,measurements=CONFIG)

    def test_no_implicit_optin_and_old_plan_unchanged(self):
        scene=spiral();old=frame_review_plan(scene)
        self.assertEqual(old,frame_review_plan(scene,measurements=None))
        self.assertFalse(any(r['kind']=='anchor_measurement' for r in old['requirements']))
        self.assertTrue(review_frame(scene,receipt(old))['ok'])

    def test_stale_tolerance_rejects_receipt(self):
        scene=spiral();plan=frame_review_plan(scene,measurements=CONFIG)
        changed=deepcopy(CONFIG);changed['anchors']['tpl-stair-person']['height_fraction']=.03
        with self.assertRaises(FrameReviewError) as caught:review_frame(scene,receipt(plan),measurements=changed)
        self.assertEqual(caught.exception.code,'FRAME_REVIEW_STALE_PLAN')

    def test_malformed_policy_and_measurements_rejected(self):
        scene=spiral()
        for value in (True,float('nan'),-1,2,'2%'):
            c=deepcopy(CONFIG);c['anchors']['tpl-stair-person']['height_fraction']=value
            with self.assertRaises(FrameReviewError):frame_review_plan(scene,measurements=c)
        for c in ({},{'anchors':{}},{'anchors':{'missing':{'height_fraction':.02}}},{'anchors':{'tpl-stair-person':{'madeup':.02}}}):
            with self.assertRaises(FrameReviewError):frame_review_plan(scene,measurements=c)
        plan=frame_review_plan(scene,measurements=CONFIG)
        for value in (True,float('inf'),-0.1,1.1,'60%'):
            r=receipt(plan,value)
            with self.assertRaises(FrameReviewError):review_frame(scene,r,measurements=CONFIG)

    def test_all_metric_targets_are_box_derived_and_zero_tolerance(self):
        scene=spiral()
        config={'anchors':{'tpl-stair-person':dict.fromkeys(['height_fraction','width_fraction','center_x','center_y','area_fraction'],0)}}
        plan=frame_review_plan(scene,measurements=config)
        observed=receipt(plan)
        for item in observed['items']:
            row=next(r for r in plan['requirements'] if r['id']==item['id'])
            if row['kind']=='anchor_measurement':item['measured']=row['expected']['target']
        self.assertTrue(review_frame(scene,observed,measurements=config)['ok'])
        numeric=next(r for r in observed['items'] if r['id'].endswith(':height_fraction'))
        numeric['state']='fail'
        self.assertEqual(review_frame(scene,observed,measurements=config)['status'],'failed')

    def test_unknown_number_never_promotes_and_required_na_rejected(self):
        scene=spiral();plan=frame_review_plan(scene,measurements=CONFIG);observed=receipt(plan)
        item=next(r for r in observed['items'] if r['id'].endswith(':height_fraction'))
        item['state']='unknown'
        self.assertEqual(review_frame(scene,observed,measurements=CONFIG)['status'],'incomplete')
        item['state']='not_applicable';item['note']='不检查'
        with self.assertRaises(FrameReviewError):review_frame(scene,observed,measurements=CONFIG)

    def test_duplicate_stdin_is_rejected_before_reads(self):
        result=subprocess.run([sys.executable,'-m','ds','frame-review','-','--measure','-','--json'],input='{}',capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('stdin_conflict',result.stdout)

    def test_real_cli_spiral_target_and_failure_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/f'{n}.json' for n in ('scene','config','receipt')]
            paths[0].write_text(json.dumps(spiral()));paths[1].write_text(json.dumps(CONFIG))
            cmd=[sys.executable,'-m','ds','frame-review',str(paths[0]),'--measure',str(paths[1]),'--json']
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            paths[2].write_text(json.dumps(receipt(json.loads(result.stdout),.6)))
            result=subprocess.run(cmd+['--observed',str(paths[2])],capture_output=True,text=True)
            self.assertEqual(result.returncode,2,result.stdout+result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'],'failed')

if __name__=='__main__':unittest.main()
