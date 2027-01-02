"""Selected techniques describe actual scoped responsibilities, not default plans."""
import unittest

from ds.decision_catalog import AXES, BY_ID, FEATURES, Use, catalog, uses_for


class TechniqueResponsibilities(unittest.TestCase):
    def test_complete_registry_is_typed_and_discoverable(self):
        self.assertEqual(len(BY_ID), 210)
        self.assertEqual({t.axis for t in BY_ID.values()}, set(AXES))
        rows = {r['id']: r for r in catalog()}
        self.assertEqual(set(rows), set(BY_ID))
        for identity, technique in BY_ID.items():
            with self.subTest(identity=identity):
                uses = uses_for(identity)
                self.assertIsInstance(uses, tuple)
                self.assertTrue(uses)
                self.assertTrue(all(isinstance(u, Use) for u in uses))
                self.assertEqual(set(technique.requires), {r for u in uses for r in u.requires})
                self.assertTrue(set(technique.requires) <= FEATURES)
                for use in uses:
                    self.assertTrue(use.role)
                    self.assertIsInstance(use.targets, dict)
                    self.assertTrue(use.scope_kinds)
                    self.assertTrue(set(use.scope_kinds) <= {'frame', 'region', 'regions', 'light', 'link'})
                    self.assertIsInstance(use.requires, tuple)
                self.assertNotIn('defaults', rows[identity])
                self.assertEqual([u['role'] for u in rows[identity]['uses']], [u.role for u in uses])
                self.assertTrue(rows[identity]['aliases'])
                self.assertTrue(rows[identity]['observable'])
                self.assertTrue(rows[identity]['boundary'])

    def test_unrelated_legacy_values_are_not_targets(self):
        def targets(identity):
            return {key: value for use in uses_for(identity) for key, value in use.targets.items()}
        self.assertEqual(targets('low-key'), {'tonal_curve': 'low-key'})
        self.assertEqual(targets('high-key'), {'tonal_curve': 'high-key'})
        self.assertEqual(targets('film-grain'), {'grain': 'fine'})
        self.assertEqual(set(targets('oblique')), {'yaw_deg'})
        self.assertEqual(set(targets('dutch')), {'roll_deg'})
        self.assertEqual(targets('eye-level'), {'height': 'eye-level'})
        self.assertEqual(targets('low-angle'), {'height': 'low'})
        self.assertEqual(targets('high-angle'), {'height': 'high'})
        self.assertEqual(targets('orthographic'), {'projection': 'orthographic'})
        for identity in ('negative-fill', 'bounce'):
            self.assertFalse(set(targets(identity)) & {'key_azimuth_deg','key_elevation_deg','quality','contrast_ev'})
        self.assertFalse(set(targets('analogous')) & {'temperature','saturation'})
        self.assertFalse(set(targets('material-contrast')) & {'detail'})
        self.assertFalse(set(targets('specular-shape')) & {'detail'})

    def test_actual_independent_roles_are_not_axis_classes(self):
        def roles(identity):
            return {u.role for u in uses_for(identity)}
        for a,b in (
            ('low-key','film-grain'),
            ('centered','diagonal'),
            ('centered','asymmetric'),
            ('scale-depth','air-perspective'),
            ('negative-fill','side-light'),
            ('bounce','side-light'),
            ('specular-shape','material-contrast'),
            ('oblique','wide-perspective'),
            ('deep-focus','edge-focus'),
            ('analogous','value-bands'),
        ):
            with self.subTest(a=a,b=b):
                self.assertFalse(roles(a) & roles(b))
        self.assertEqual(roles('centered'),roles('thirds'))

    def test_local_carrier_techniques_require_specific_evidence(self):
        for identity, expected_kind in {
            'specular-shape':'region', 'material-contrast':'regions',
            'reflection-view':'link', 'raking-light':'light',
            'split-focus':'regions', 'leading-lines':'link',
            'overlap':'link', 'directional-grain':'region',
            'directional-blur':'region',
        }.items():
            with self.subTest(identity=identity):
                self.assertTrue(any(expected_kind in u.scope_kinds and u.evidence for u in uses_for(identity)))
        self.assertTrue(all(u.evidence for u in uses_for('triangular')))

    def test_public_catalog_is_a_detached_copy(self):
        original = catalog(identity='film-grain')[0]
        changed = catalog(identity='film-grain')[0]
        changed['uses'][0]['targets']['grain'] = 'none'
        self.assertEqual(catalog(identity='film-grain')[0], original)


if __name__ == '__main__':
    unittest.main()
