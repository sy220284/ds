"""Real CLI integration for registered relation recipes and non-destructive apply."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_red_relationship_templates import IDS, example, params, specified
from tests.test_scene_templates import _example

ROOT=Path(__file__).resolve().parents[1]


def complete_example():
    _,source,_,_=_example(0)
    source['fields']={key.replace('subjects.clover.','subjects.a.'):value for key,value in source['fields'].items()}
    source['production']=example()['production']
    return source


class RedRelationshipCliTests(unittest.TestCase):
    def command(self,*args,scene=None):
        result=subprocess.run([sys.executable,'-m','ds',*args,'--json'],cwd=ROOT,
            input=json.dumps(scene,ensure_ascii=False) if scene else None,capture_output=True,text=True)
        return result.returncode,json.loads(result.stdout)

    def apply(self,identity,source,options=None,operation='apply',extra=()):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'params.json';file.write_text(json.dumps({**params(identity),**(options or {})}))
            return self.command('template',operation,'-',identity,'--params',str(file),*extra,scene=source)

    def test_registry_is_visible_to_cli_without_extra_registration(self):
        code,rows=self.command('template','list')
        self.assertEqual(code,0,rows)
        self.assertTrue(set(IDS)<={r['id'] for r in rows})
        for identity in IDS:
            code,row=self.command('template','show',identity)
            self.assertEqual(code,0,row)
            self.assertEqual(row['framing_policy'],'partial')
            self.assertNotIn('builder',row)
            self.assertNotIn('check_scene',row)

    def test_eight_distinct_scene_cast_combinations_compile_map_and_reapply(self):
        for identity in IDS:
            for index,ratio in enumerate(('1:2','5:2')):
                with self.subTest(identity=identity,ratio=ratio):
                    source=complete_example();source['fields']['aspect_ratio']=specified(ratio)
                    source['fields']['scene']=specified('海边石台' if index else '室内陈列台')
                    actor='alder' if index else 'birch'
                    source['fields']={key.replace('subjects.a.',f'subjects.{actor}.'):value for key,value in source['fields'].items()}
                    source['fields'][f'subjects.{actor}.appearance']['value']='另一位成年艺术访客'+actor
                    source['production']['blocking']['objects']['target']['label']='窗内陶瓶' if index else '远端风车'
                    original=deepcopy(source)
                    code,preview=self.apply(identity,source,{'actor':actor,'side':'right' if index else 'left'},operation='preview')
                    self.assertEqual(code,0,preview)
                    code,applied=self.apply(identity,source,{'actor':actor,'side':'right' if index else 'left'})
                    self.assertEqual(code,0,applied);self.assertEqual(applied,preview['scene'])
                    self.assertEqual(source,original)
                    self.assertEqual(applied['production'],source['production'])
                    self.assertEqual({k:applied['fields'][k] for k in source['fields']},source['fields'])
                    for prompt_style in ('full','compact','legacy'):
                        code,out=self.command('compile','-','--delivery','--prompt-style',prompt_style,scene=applied)
                        self.assertEqual(code,0,out)
                        self.assertIn(source['fields']['scene']['value'],out['prompt'])
                        self.assertNotIn('subject:'+actor,out['prompt'])
                    code,mapped=self.command('layout-map','-',scene=applied)
                    self.assertEqual(code,0,mapped)
                    self.assertTrue(mapped)
                    code,repeated=self.apply(identity,applied,{'actor':actor,'side':'right' if index else 'left'},operation='preview')
                    self.assertEqual(code,0,repeated);self.assertEqual(repeated['changes'],[])

    def test_locks_na_and_authored_descriptions_remain_atomic(self):
        for identity in IDS:
            for value,expected in (({**specified('锁定原有构图'),'locked':True},'template_locked'),
                                   ({'status':'not_applicable','value':None},'template_not_applicable'),
                                   (specified('当前原构图'),'template_conflict')):
                with self.subTest(identity=identity,expected=expected):
                    source=complete_example();source['fields']['composition']=value
                    original=deepcopy(source)
                    code,error=self.apply(identity,source)
                    self.assertEqual(code,2,error);self.assertEqual(error['error']['code'],expected)
                    self.assertNotIn('scene',error);self.assertEqual(source,original)

    def test_explicit_replace_changes_description_not_sibling_controls(self):
        source=complete_example();source['fields']['framing']=specified({'description':'原说明','excluded':['画外标牌']})
        code,applied=self.apply(IDS[0],source,extra=('--replace','framing.description'))
        self.assertEqual(code,0,applied)
        self.assertEqual(applied['fields']['framing']['value']['excluded'],['画外标牌'])

    def test_unknown_objects_and_unrequested_second_person_are_rejected(self):
        for identity in IDS:
            source=complete_example()
            code,error=self.apply(identity,source,{'actor':'unknown'})
            self.assertEqual(code,2,error);self.assertNotIn('scene',error)
            source['fields']['subjects.b.appearance']=specified('明确另一位成年人')
            code,error=self.apply(identity,source)
            self.assertEqual(code,2,error);self.assertNotIn('scene',error)
