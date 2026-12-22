"""Global portrait assets must not introduce a person into a product brief."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.assets import AssetError, apply_assets, list_assets, load_asset_catalog, show_asset
from ds.compiler import compile_scene

ROOT = Path(__file__).resolve().parents[1]
# These descriptions explicitly require a visible body/face, unlike generic
# composition, window lighting, scenery or fabric-only product references.
PERSON_ASSETS = (
    'angle-oblique-eye-level', 'angle-front-selfie-elevated',
    'angle-low-near-ground', 'angle-step-side-elevated',
    'framing-waist-up', 'framing-chest-up-headroom', 'framing-environment-fullbody',
    'light-diffuse-window', 'light-side-back-strand', 'light-table-lamp-local',
    'light-screen-gentle-spill', 'palette-warm-grey-tone',
    'focus-near-eye-crisp', 'focus-prop-contact', 'focus-face-hand-separated',
    'depth-rim-near-interior', 'depth-blank-floor-distance',
    'depth-oblique-table-plane', 'depth-soft-rear-plants',
    'shot-back-view', 'shot-narrative-detail', 'shot-high-angle',
    'shot-low-angle', 'shot-over-shoulder-context',
)


def product():
    return json.loads((ROOT / 'examples/03-product.json').read_text())


class ProductAssetApplicabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_asset_catalog()

    def test_person_specific_global_assets_reject_actorless_product_atomically(self):
        scene = product()
        scene['fields']['framing']['value'] = {
            'description': '单只陶杯近景', 'visible': ['cup'], 'excluded': []}
        scene['production'] = {'blocking': {'actors': {}, 'objects': {
            'cup': {'kind': 'prop', 'label': '陶杯'}}}}
        saved = deepcopy(scene)
        for identifier in PERSON_ASSETS:
            with self.subTest(identifier=identifier):
                candidate = deepcopy(scene)
                if identifier == 'focus-near-eye-crisp':
                    candidate['fields']['framing']['value']['visible'].append('near-eye')
                selection = {'id': identifier}
                if identifier == 'focus-prop-contact':
                    selection['bindings'] = {'prop': 'cup'}
                with self.assertRaises(AssetError) as caught:
                    apply_assets(candidate, [selection], self.catalog)
                self.assertEqual(caught.exception.code, 'asset_requirement')
                self.assertEqual(caught.exception.details['actual_actors'], 0)
                self.assertEqual(scene, saved)

    def test_list_and_show_expose_person_requirement_before_selection(self):
        rows = list_assets(self.catalog, dimension='光线', query='窗')
        row = next(item for item in rows if item['id'] == 'light-diffuse-window')
        self.assertEqual(row.get('requirements', {}).get('min_actors'), 1)
        self.assertEqual(show_asset(self.catalog, row['id'])['requirements']['min_actors'], 1)

    def test_generic_product_look_choices_remain_available_without_people(self):
        for identifier in ('light-cloud-cut-shade', 'palette-mist-brown-muted',
                           'palette-dark-copper', 'palette-green-ivory-accent', 'focus-background-soft-context',
                           'visual-priority-local-contrast', 'precision-angle-workplane-grazing'):
            with self.subTest(identifier=identifier):
                scene = apply_assets(product(), [{'id': identifier}], self.catalog)
                self.assertFalse(any(path.startswith(('subjects.', 'character.'))
                                     for path in scene['fields']))
                self.assertTrue(compile_scene(scene)['ok'])

    def test_person_specific_lighting_and_palette_still_apply_to_declared_portrait(self):
        scene = json.loads((ROOT / 'examples/00-portrait-single.json').read_text())
        for identifier in ('light-diffuse-window', 'light-side-back-strand',
                           'palette-green-ivory-accent', 'palette-warm-grey-tone'):
            with self.subTest(identifier=identifier):
                changed = apply_assets(scene, [{'id': identifier}], self.catalog)
                self.assertTrue(compile_scene(changed)['ok'])
