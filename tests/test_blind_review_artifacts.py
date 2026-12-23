"""Keep the six-task real-image review complete and arithmetically auditable."""
from collections import Counter
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'evaluation' / 'blind-review'


class BlindReviewArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = json.loads((DATA / 'tasks.json').read_text())['tasks']
        cls.compiled = json.loads((DATA / 'prompts.json').read_text())['images']
        cls.reveal = json.loads((DATA / 'reveal.json').read_text())['records']
        cls.review = json.loads((DATA / 'review.json').read_text())['blind_observations']

    def test_six_tasks_have_two_compiled_conditions_and_two_real_image_urls(self):
        self.assertEqual([(t['id'], t['category']) for t in self.tasks], [
            ('P1', 'portrait'), ('P2', 'portrait'), ('S1', 'scene'),
            ('S2', 'scene'), ('R1', 'product'), ('R2', 'product')])
        self.assertEqual(Counter(row['task_id'] for row in self.compiled), {key: 2 for key in ('P1', 'P2', 'S1', 'S2', 'R1', 'R2')})
        self.assertEqual(Counter(row['task_id'] for row in self.reveal), {key: 2 for key in ('P1', 'P2', 'S1', 'S2', 'R1', 'R2')})
        self.assertEqual(len({row['url'] for row in self.reveal}), 12)
        for row in self.reveal:
            self.assertTrue(row['url'].startswith('https://aka.doubaocdn.com/s/'))
            self.assertEqual(len(row['actual_size']), 2)
            self.assertTrue(all(type(value) is int and value > 0 for value in row['actual_size']))
        for task_id in ('P1', 'P2', 'S1', 'S2', 'R1', 'R2'):
            variants = {row['variant'] for row in self.reveal if row['task_id'] == task_id}
            self.assertEqual(variants, {'baseline', 'coordinated'})

    def test_scores_cover_every_anonymous_image_once_and_totals_are_reproducible(self):
        self.assertEqual({row['id'] for row in self.review}, {row['anonymous_id'] for row in self.reveal})
        for row in self.review:
            self.assertEqual(len(row['scores']), 5)
            self.assertTrue(all(type(score) is int and 1 <= score <= 5 for score in row['scores']))
            self.assertEqual(row['total'], sum(row['scores']))
        variants = {row['anonymous_id']: row['variant'] for row in self.reveal}
        totals = Counter()
        for row in self.review:
            totals[variants[row['id']]] += row['total']
        self.assertEqual(dict(totals), {'coordinated': 138, 'baseline': 137})

    def test_report_does_not_overclaim_a_single_unseeded_round(self):
        report = (DATA / 'README.md').read_text()
        for phrase in ('138∶137', '差距不足以证明稳定提升', '没有提供固定种子', 'S2 藏书中庭'):
            self.assertIn(phrase, report)
        self.assertNotIn('统计显著提升', report)


if __name__ == '__main__':
    unittest.main()
