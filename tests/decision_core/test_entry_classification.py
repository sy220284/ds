"""Catalog entry kinds distinguish mechanisms from scoped parameter shortcuts."""
import copy
import unittest
from ds.decision_catalog import catalog
from ds.decision_engine import design, validate
from .test_decision import cli

PARAMETERS = {'eye-level', 'low-angle', 'high-angle', 'overhead', 'oblique', 'side-view', 'dutch',
              'high-chroma', 'neutral', 'restrained', 'cg-render', 'static',
              'cinematic', 'flat-graphic', 'watercolor'}

class EntryClassification(unittest.TestCase):
    def test_catalog_counts_parameter_shortcuts_separately(self):
        rows = catalog()
        self.assertEqual({r['id'] for r in rows if r['entry_kind'] == 'parameter'}, PARAMETERS)
        self.assertEqual({r['entry_kind'] for r in rows}, {'mechanism', 'parameter'})
        rc, full, _ = cli('catalog')
        self.assertEqual(rc, 0)
        self.assertEqual(full['parameter_count'], len(PARAMETERS))
        self.assertEqual((full['count'], full['mechanism_count']), (210, 195))
        self.assertTrue({'tone-compression','flat-fill','pigment-bleed'} <= {r['id'] for r in rows if r['entry_kind']=='mechanism'})
        self.assertEqual(full['count'], full['mechanism_count'] + full['parameter_count'])
        rc, camera, _ = cli('catalog', '--axis', 'camera')
        self.assertEqual(rc, 0)
        self.assertEqual(camera['parameter_count'], 7)
        self.assertEqual(camera['count'], camera['mechanism_count'] + camera['parameter_count'])
        self.assertEqual(cli('catalog', '--id', 'dutch')[1]['mechanism_count'], 0)

    def test_local_parameter_selection_remains_soft_scoped_and_replayable(self):
        brief = {'techniques': [{'id':'cg-render','scope':{'region':'P'}},
                                {'id':'neutral','scope':{'region':'P'}},
                                {'id':'static','scope':{'region':'P'}}],
                 'relations': {'regions':[{'id':'P','role':'primary'},{'id':'S','role':'support'}]}}
        out = design(brief)
        self.assertIn(out['status'], {'valid', 'conditional'})
        plan = out['options'][0]
        self.assertEqual(plan['author_brief'], brief)
        receipts = plan['technique_receipts']
        self.assertEqual({r['entry_kind'] for r in receipts}, {'parameter'})
        self.assertTrue(all(r['scope'] == {'kind':'region','ids':['P']} for r in receipts))
        for axis, field, value in [('finish','medium','cg'),('color','saturation',.22),('motion','capture','static')]:
            row = plan['decisions'][axis]
            self.assertNotIn(field, row)
            self.assertTrue(any(x['scope']['ids']==['P'] and x['targets'].get(field)==value for x in row['local_targets']))
        self.assertEqual(validate(plan)['status'], out['status'])
        tampered = copy.deepcopy(plan)
        tampered['technique_receipts'][0]['entry_kind'] = 'mechanism'
        self.assertEqual(validate(tampered)['status'], 'invalid')

    def test_mechanism_receipt_is_not_parameter_shortcut(self):
        plan = design({'techniques':['leading-lines']})['options'][0]
        self.assertEqual(plan['technique_receipts'][0]['entry_kind'], 'mechanism')
        self.assertEqual(plan['technique_receipts'][0]['status'], 'conditional')
