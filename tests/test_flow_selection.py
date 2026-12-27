import json
import tempfile
import unittest
from pathlib import Path
from test_cli import run_cli


class FlowSelectionTests(unittest.TestCase):
    def test_report_summary_then_select_exact_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'candidates.json'
            target = Path(d) / 'selected.json'
            p = run_cli('create', '雨后的街角，一个女生回头微笑', '--count', '3', '--out', str(report), '--json')
            self.assertEqual(p.returncode, 0, p.stdout)
            summary = json.loads(p.stdout)
            self.assertEqual(summary['view'], 'summary')
            self.assertLess(len(p.stdout), 8000)
            raw = json.loads(report.read_text())
            p = run_cli('choose', str(report), '--number', '2', '--out', str(target), '--json')
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertEqual(json.loads(target.read_text()), raw['options'][1]['scene'])
            fail = run_cli('choose', str(report), '--number', '1', '--out', str(target), '--json')
            self.assertNotEqual(fail.returncode, 0)
            self.assertEqual(json.loads(target.read_text()), raw['options'][1]['scene'])
            raw['options'][1]['scene']['goal'] += '篡改'
            report.write_text(json.dumps(raw, ensure_ascii=False))
            fail = run_cli('choose', str(report), '--number', '2', '--json')
            self.assertNotEqual(fail.returncode, 0)

    def test_pending_choose_can_save_draft_but_not_history(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'candidates.json'
            target = Path(d) / 'draft.json'
            history = Path(d) / 'shots'
            p = run_cli('create', '女生在海边，嘴角凝住', '--out', str(report), '--json')
            self.assertEqual(p.returncode, 0, p.stdout)
            p = run_cli('choose', str(report), '--number', '1', '--out', str(target), '--json')
            self.assertEqual(p.returncode, 0, p.stdout)
            blocked = run_cli('compile', str(target), '--delivery', '--json')
            self.assertNotEqual(blocked.returncode, 0)
            fail = run_cli('choose', str(report), '--number', '1', '--project', str(history), '--json')
            self.assertNotEqual(fail.returncode, 0)
            ok = run_cli('choose', str(report), '--number', '1', '--accept-prose', '--project', str(history), '--json')
            self.assertEqual(ok.returncode, 0, ok.stdout)
            self.assertEqual(len(list(history.glob('ds-shot-*.json'))), 1)

    def test_recommendation_report_replays_only_exact_ready_witness(self):
        from test_adaptive_parameters import fixture
        from ds.method_application import compose_methods
        from ds.methods import render_method
        scene = fixture('00-portrait-single.json')
        scene['fields']['camera.lens_mm']['value'] = 55
        scene['fields']['layout'] = {'status':'specified','value':{'anchors':[
            {'id':'table','label':'浅木桌','role':'环境线索','layer':'background','box':[.1,.6,.4,.2]}]}}
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'scene.json'
            report=Path(d)/'recs.json'
            target=Path(d)/'revised.json'
            source.write_text(json.dumps(scene, ensure_ascii=False))
            p=run_cli('recommend',str(source),'--dimension','镜头','--out',str(report),'--json')
            self.assertEqual(p.returncode,0,p.stdout)
            raw=json.loads(report.read_text())
            ready=next(r for r in raw['results'] if r['id']==raw['preferred']['id'])
            p=run_cli('choose',str(report),'--id',ready['id'],'--scene',str(source),'--out',str(target),'--json')
            self.assertEqual(p.returncode,0,p.stdout)
            self.assertEqual(json.loads(target.read_text()),compose_methods(scene,ready['flow_replay']['selection'],render_method))
            scene['fields']['camera.lens_mm']['value']=56
            source.write_text(json.dumps(scene,ensure_ascii=False))
            p=run_cli('choose',str(report),'--id',ready['id'],'--scene',str(source),'--json')
            self.assertNotEqual(p.returncode,0)

    def test_conditional_recommendation_is_never_applied(self):
        from test_adaptive_parameters import fixture
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'scene.json'
            report=Path(d)/'recs.json'
            source.write_text(json.dumps(fixture('03-product.json'),ensure_ascii=False))
            p=run_cli('recommend',str(source),'--query','三角构图','--atlas','--out',str(report),'--json')
            self.assertEqual(p.returncode,0,p.stdout)
            raw=json.loads(report.read_text())
            entry=next(r for r in raw['results'] if r['status']=='conditional')
            self.assertEqual(entry['id'], 'atl-04-75612c4f7aa2')
            self.assertTrue({'CATALOG_BINDING_REQUIRED','ATLAS_VISIBLE_ACTOR_REQUIRED','ATLAS_VISIBLE_FACE_REQUIRED'}
                            <= {reason['code'] for reason in entry['reasons']})
            p=run_cli('choose',str(report),'--id',entry['id'],'--scene',str(source),'--json')
            self.assertNotEqual(p.returncode,0)
