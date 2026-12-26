"""Stable object gaze binding through actual CLI and checked receipts."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_gaze_methods import BLINK, GAZE, cli, scene, apply
from ds.method_parameter_receipts import trusted_method_parameter_sources


def props(target=None):
    raw=scene(target)
    raw['production']={'blocking':{'objects':{
        'left-cup':{'kind':'prop','label':'陶杯'},
        'right-cup':{'kind':'prop','label':'陶杯'}},'actors':{}}}
    return raw


def distinguish(raw):
    raw['fields']['layout']={'status':'specified','value':{
        'anchors':[{'id':'cup-l','label':'左侧陶杯','role':'注视目标','box':[.12,.3,.1,.1]},
                   {'id':'cup-r','label':'右侧陶杯','role':'注视目标','box':[.75,.3,.1,.1]}],
        'controls':{'bindings':{'cup-l':'object:left-cup','cup-r':'object:right-cup'}}}}
    return raw


class GazeIdentityTests(unittest.TestCase):
    def with_params(self, raw, token):
        with TemporaryDirectory() as d:
            p=Path(d)/'params.json'
            p.write_text(json.dumps({'target':token},ensure_ascii=False))
            return apply(raw,BLINK,'--params',str(p))

    def test_ambiguous_literal_and_undistinguished_exact_rejected(self):
        for token in ('陶杯','object:left-cup'):
            with self.subTest(token=token):
                rc,out=cli('compile','-',data=props(token))
                self.assertEqual(rc,2,out)
                rc,out=self.with_params(props(),token)
                self.assertEqual(rc,2,out)

    def test_exact_object_id_visible_distinction_and_receipt(self):
        raw=distinguish(props())
        rc,out=self.with_params(raw,'object:left-cup')
        self.assertEqual(rc,0,out)
        gaze=out['fields'][GAZE]['value']
        self.assertEqual(gaze['target'],'object:left-cup')
        self.assertIn('左侧陶杯',gaze['description'])
        self.assertNotIn('object:left-cup',gaze['description'])
        self.assertEqual(out['provenance']['method_parameter_receipts'][GAZE]['parameters']['target'],'object:left-cup')
        self.assertIsNotNone(trusted_method_parameter_sources(out,GAZE))
        rc,compiled=cli('compile','-',data=out)
        self.assertEqual(rc,0,compiled)
        self.assertIn('左侧陶杯',compiled['prompt'])
        self.assertNotIn('object:left-cup',compiled['prompt'])
        changed=deepcopy(out)
        changed['fields'][GAZE]['value']['target']='object:right-cup'
        self.assertIsNone(trusted_method_parameter_sources(changed,GAZE))
        rc,compiled=cli('compile','-',data=changed)
        self.assertEqual(rc,2,compiled)

    def test_existing_target_hint_and_unique_literal(self):
        raw=distinguish(props('object:left-cup'))
        rc,report=cli('recommend','-','--method',BLINK,'--subject','a',data=raw)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['recommended']['parameters']['target'],'object:left-cup')
        with TemporaryDirectory() as d:
            source=Path(d)/'scene.json'
            source.write_text(json.dumps(raw,ensure_ascii=False))
            rc,chosen=cli('choose','-','--id',BLINK,'--scene',str(source),data=report)
            self.assertEqual(rc,0,chosen)
            result=chosen.get('scene',chosen)
            self.assertEqual(result['fields'][GAZE]['value']['target'],'object:left-cup')
            self.assertIsNotNone(trusted_method_parameter_sources(result,GAZE))
            changed=deepcopy(report)
            changed['recommended']['parameters']['target']='object:right-cup'
            changed['results'][0]['recommended']['parameters']['target']='object:right-cup'
            rc,_=cli('choose','-','--id',BLINK,'--scene',str(source),data=changed)
            self.assertEqual(rc,2)
        one=props()
        del one['production']['blocking']['objects']['right-cup']
        rc,out=self.with_params(one,'陶杯')
        self.assertEqual(rc,0,out)
        self.assertEqual(out['fields'][GAZE]['value']['target'],'object:left-cup')

    def test_anchor_alias_is_stable_and_unbound_duplicate_is_not(self):
        raw=distinguish(props('左侧陶杯'))
        raw['production']['blocking']['actors']['a']={'gaze':{'target':'object:left-cup'}}
        self.assertEqual(cli('validate','-',data=raw)[0],0)
        rc,out=self.with_params(raw,'object:left-cup')
        self.assertEqual(rc,0,out)
        self.assertEqual(out['fields'][GAZE]['value']['target'],'object:left-cup')
        rc,out=self.with_params(distinguish(props()),'左侧陶杯')
        self.assertEqual(rc,0,out)
        self.assertEqual(out['fields'][GAZE]['value']['target'],'object:left-cup')
        ambiguous=distinguish(props())
        ambiguous['fields']['layout']['value']['anchors'].append(
            {'id':'unbound','label':'左侧陶杯','role':'另一物','box':[.4,.5,.1,.1]})
        self.assertEqual(cli('validate','-',data=ambiguous)[0],0)
        for target in ('object:left-cup','左侧陶杯'):
            rc,out=self.with_params(ambiguous,target)
            self.assertEqual(rc,2,out)
            with TemporaryDirectory() as d:
                params=Path(d)/'params.json'
                params.write_text(json.dumps({'target':target},ensure_ascii=False))
                rc,report=cli('recommend','-','--method',BLINK,'--subject','a','--params',str(params),data=ambiguous)
                self.assertEqual(rc,0,report)
                self.assertNotEqual(report['status'],'ready',report)

    def test_lock_keeps_exact_object_binding_while_changed_target_rejected(self):
        rc,out=self.with_params(distinguish(props()),'object:left-cup')
        self.assertEqual(rc,0,out)
        out['fields'][GAZE]['locked']=True
        rc,compiled=cli('compile','-',data=out)
        self.assertEqual(rc,0,compiled)
        self.assertIn('左侧陶杯',compiled['prompt'])
        out['fields'][GAZE]['value']['target']='object:right-cup'
        rc,compiled=cli('compile','-',data=out)
        self.assertEqual(rc,2,compiled)

    def test_explicit_subject_and_camera_are_readable(self):
        for target, label in (('subject:b','主体 b'),('camera:lens','镜头')):
            rc,out=self.with_params(distinguish(props()),target)
            self.assertEqual(rc,0,out)
            gaze=out['fields'][GAZE]['value']
            self.assertEqual(gaze['target'],target)
            self.assertIn(label,gaze['description'])
            self.assertNotIn(target,gaze['description'])

    def test_missing_and_hidden_exact_do_not_bind_an_unrelated_anchor(self):
        raw=distinguish(props())
        raw['fields']['layout']['value']['anchors'][0]['keep']=False
        raw['fields']['framing']['value']={'excluded':['object:left-cup']}
        rc,valid=cli('validate','-',data=raw)
        self.assertEqual(rc,0,valid)
        for token in ('object:no-such-cup','object:left-cup'):
            rc,out=self.with_params(raw,token)
            self.assertEqual(rc,2,out)
            self.assertEqual(out['error']['code'],'method_gaze_target_unresolved')
