"""CLI empty asset lists explain absence without changing JSON stdout."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.run([sys.executable,'-m','ds',*args],cwd=ROOT,capture_output=True)


class EmptyAssetNoticeTests(unittest.TestCase):
    def test_known_empty_dimension_explained_both_json_and_plain(self):
        # This dimension remains identity-only even after new C content lands.
        for args in (
            ('assets','list','--dimension','product','--json'),
            ('assets','list','--dimension','物品'),
            ('assets','--dimension','product','--json'),
        ):
            with self.subTest(args=args):
                result=cli(*args)
                self.assertEqual(result.returncode,0,result.stdout)
                self.assertEqual(result.stdout,b'[]\n')
                notice=result.stderr.decode()
                self.assertEqual(len(notice.splitlines()),1,notice)
                self.assertIn('known_dimension_no_primary_assets',notice)
                self.assertIn('--summary',notice)
                self.assertIn('ds assets coverage --dimension product --json',notice)
                self.assertIn('ds method list --dimension product --json',notice)

    def test_filtered_empty_is_not_an_empty_dimension(self):
        for args in (('--query','impossibly-unmatched-z99'),('--tag','no-tag-exists-z99')):
            for flags in ((),('--json',)):
                with self.subTest(args=args,flags=flags):
                    result=cli('assets','list','--dimension','hair',*args,*flags)
                    self.assertEqual((result.returncode,result.stdout),(0,b'[]\n'))
                    notice=result.stderr.decode()
                    self.assertEqual(len(notice.splitlines()),1,notice)
                    self.assertIn('no_matching_assets',notice)
                    self.assertNotIn('known_dimension_no_primary_assets',notice)
                    self.assertIn('未自动放宽筛选',notice)
                    self.assertIn('--summary',notice)

    def test_other_success_and_unknown_dimension_are_unchanged(self):
        result=cli('assets','list','--dimension','hair','--json')
        self.assertEqual(result.returncode,0)
        self.assertTrue(json.loads(result.stdout))
        self.assertEqual(result.stderr,b'')
        result=cli('assets','list','--dimension','not-a-real-axis','--json')
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stdout)['error']['code'],'asset_unknown_dimension')
        self.assertEqual(result.stderr,b'')
        result=cli('assets','list','--dimension','product','--summary','--json')
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)['status'],'known_dimension_no_primary_assets')
        self.assertEqual(result.stderr,b'')

    def test_explicit_local_catalog_not_confused_with_builtin(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'custom catalog.json'
            path.write_text(json.dumps({'schema_version':1,'assets':[{
                'id':'local.note','name':'本地情绪','target':'mood','value':'安静'}]}),encoding='utf-8')
            result=cli('assets','list','--catalog',str(path),'--dimension','hair','--json')
            self.assertEqual((result.returncode,result.stdout),(0,b'[]\n'))
            notice=result.stderr.decode()
            self.assertIn('known_dimension_no_primary_assets',notice)
            self.assertIn(f"ds assets coverage --catalog '{path}' --dimension hair --json",notice)

    def test_start_guide_promotes_compact_existing_views(self):
        for args in (('start',),('start','--json')):
            result=cli(*args)
            self.assertEqual(result.returncode,0)
            output=result.stdout.decode()
            for command in ('ds schema --summary --json','ds method coverage --summary --json',
                            'ds assets coverage --summary --json'):
                self.assertIn(command,output)
            self.assertIn('--section',output)
            self.assertIn('--dimension',output)

    def test_bare_human_large_views_hint_without_changing_full_stdout(self):
        for command,section in ((('schema',),('--section','global_controls.scene')),
                                (('method','coverage'),('--dimension','camera.lens_mm')),
                                (('assets','coverage'),('--dimension','grading'))):
            with self.subTest(command=command):
                bare=cli(*command)
                full=cli(*command,'--json')
                self.assertEqual((bare.returncode,bare.stdout),(full.returncode,full.stdout))
                self.assertEqual(full.stderr,b'')
                self.assertEqual(len(bare.stderr.decode().splitlines()),1)
                self.assertIn('--summary',bare.stderr.decode())
                self.assertIn(section[0],bare.stderr.decode())
                for view in (('--summary',),section):
                    scoped=cli(*command,*view)
                    self.assertEqual(scoped.returncode,0,scoped.stdout)
                    self.assertEqual(scoped.stderr,b'')
