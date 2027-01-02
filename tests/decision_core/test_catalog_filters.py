"""Catalog identity and further filtering are separate operations."""
import unittest

from .test_decision import cli


class CatalogFilters(unittest.TestCase):
    def test_known_identity_can_be_filtered_out(self):
        for args in (('--axis','focus'), ('--query','无关口语')):
            with self.subTest(args=args):
                rc, out, stderr = cli('catalog', '--id', 'centered', *args)
                self.assertEqual(rc, 0, (out, stderr))
                self.assertEqual(out['techniques'], [])
                self.assertEqual(out['count'], 0)

    def test_unknown_identity_is_still_an_error(self):
        rc, out, stderr = cli('catalog', '--id', 'not-a-technique', '--axis', 'focus')
        self.assertEqual(rc, 2, (out, stderr))
        self.assertEqual(out['issues'][0]['code'], 'UNKNOWN_TECHNIQUE')

    def test_matching_identity_remains_visible(self):
        rc, out, stderr = cli('catalog', '--id', 'centered', '--axis', 'composition')
        self.assertEqual(rc, 0, (out, stderr))
        self.assertEqual([t['id'] for t in out['techniques']], ['centered'])
