"""The R26 companion must never turn absent evidence into a good image."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.quality_blind_visual import (
    AXES, HARD, digest, hard_state, make_slots, review_template, summarize, total,
)

ROOT = Path(__file__).resolve().parents[1]


class BlindVisualTests(unittest.TestCase):
    def setUp(self):
        self.task = {'id':'R01', 'brief':'新场景人物'}

    def test_frozen_queue_contains_at_least_twenty_new_unique_tasks(self):
        data = json.loads((ROOT/'evaluation/blind-review/r26-tasks.json').read_text())
        tasks = data['tasks']
        self.assertEqual(len(tasks),24)
        self.assertEqual(len({r['id'] for r in tasks}),24)
        self.assertEqual(len({r['brief'] for r in tasks}),24)
        self.assertEqual(len({r['category'] for r in tasks}),4)
        self.assertTrue(any(r['brief_kind']=='短简报' for r in tasks))

    def test_pair_seed_and_reviewer_payload_are_blind(self):
        rows = make_slots([self.task],3,801,100)
        self.assertEqual(rows, make_slots([self.task],3,801,100))
        self.assertEqual(len({r['id'] for r in rows}),6)
        for n in range(1,4):
            group = [r for r in rows if r['attempt']==n]
            self.assertEqual({r['variant'] for r in group},{'baseline','candidate'})
            self.assertEqual(len({r['backend_seed'] for r in group}),1)
        public = review_template(rows,[self.task])
        for row in public['items']:
            self.assertNotIn('variant',row)
            self.assertNotIn('backend_seed',row)
            self.assertEqual(hard_state(row),'incomplete')
            self.assertIsNone(total(row))
        self.assertTrue(all(row['backend_seed'] is None for row in make_slots([self.task],1,801)))

    def _manifest_and_review(self, directory):
        rows = make_slots([self.task],1,1)
        review = review_template(rows,[self.task])
        review.update(reviewer='synthetic fixture',blind_confirmed=True)
        for row in rows:
            path=Path(directory)/row['id']
            path.write_bytes(row['id'].encode())  # synthetic non-image fixture; never generates an image
            row.update(status='generated',artifact_sha256=digest(path),artifact_path=str(path),actual_prompt_matches_handoff=True,actual_aspect_pass=True,artifact_delivery_issues=[])
            item=next(r for r in review['items'] if r['id']==row['id'])
            item.update(artifact_sha256=digest(path), visible_note='synthetic proof')
            item['hard']={k:{'state':'pass','note':'synthetic test'} for k in HARD}
            item['scores']={a:3 if row['variant']=='baseline' else 5 for a in AXES}
        return {'slots':rows},review

    def test_hard_failure_never_canceled_by_high_rating(self):
        with TemporaryDirectory() as d:
            manifest,review=self._manifest_and_review(d)
            candidate=next(s for s in manifest['slots'] if s['variant']=='candidate')
            bad=next(i for i in review['items'] if i['id']==candidate['id'])
            bad['hard'][HARD[0]]['state']='fail'
            report=summarize(manifest,review)
            self.assertEqual(report['pair_outcomes'],{'baseline_hard_only':1})
            bad['hard'][HARD[0]]['state']='unknown'
            self.assertEqual(summarize(manifest,review)['pair_outcomes'],{'not_comparable':1})
            bad['hard'][HARD[0]]['state']='pass'
            candidate['actual_aspect_pass']=False
            self.assertEqual(summarize(manifest,review)['pair_outcomes'],{'baseline_hard_only':1})
            candidate['actual_aspect_pass']=True
            candidate['actual_prompt_matches_handoff']=False
            self.assertEqual(summarize(manifest,review)['pair_outcomes'],{'not_comparable':1})

    def test_missing_image_or_unbound_review_not_scoreable(self):
        with TemporaryDirectory() as d:
            manifest,review=self._manifest_and_review(d)
            manifest['slots'][0]['status']='awaiting_generation'
            with self.assertRaises(ValueError): summarize(manifest,review)
            manifest['slots'][0]['status']='generation_failed'
            with self.assertRaises(ValueError): summarize(manifest,review)
            manifest['slots'][0]['status']='generated'
            Path(manifest['slots'][0]['artifact_path']).write_bytes(b'changed')
            with self.assertRaises(ValueError): summarize(manifest,review)

    def test_missing_visible_note_or_unknown_cannot_pass(self):
        item=review_template(make_slots([self.task],1,2),[self.task])['items'][0]
        item['hard'][HARD[0]]['state']='pass'
        with self.assertRaises(ValueError):hard_state(item)
        item['hard'][HARD[0]]['note']='visible'
        self.assertEqual(hard_state(item),'incomplete')
        item['scores'][AXES[0]]=5
        with self.assertRaises(ValueError):total(item)
