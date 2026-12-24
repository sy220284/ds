"""Declared actor requirements are enforced for every executable selection path."""
import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run
from ds.methods import method_schema, render_method

ROOT = Path(__file__).resolve().parents[1]
PAIR = ('atl-16-06aa60028f92', 'atl-16-d954318203f8', 'atl-16-732fbe8d8483')
SOLO_PARTNER = ('atl-26-090582cfb2a0', 'atl-26-e50531418113', 'atl-17-314529bdb61a')


def scene(name):
    return json.loads((ROOT / 'examples' / name).read_text())


class MethodApplicabilityTests(unittest.TestCase):
    def cli(self, scene, *args):
        return run(*args, '--json', data=json.dumps(scene, ensure_ascii=False))

    def test_required_roles_are_visible_in_schema_and_render(self):
        for identity in PAIR:
            with self.subTest(identity=identity):
                spec = method_schema(identity)
                self.assertIn('requirements', spec)
                self.assertEqual(spec['requirements']['min_actors'], 2)
                self.assertEqual(spec['requirements']['actor_parameters'], ['actor_a', 'actor_b'])
                self.assertEqual(render_method(identity)['requirements'], spec['requirements'])

    def test_pair_recipes_reject_actorless_and_single_subject_scenes(self):
        for identity in PAIR:
            for original in ('03-product.json', '00-portrait-single.json'):
                with self.subTest(identity=identity, original=original):
                    code, out = self.cli(scene(original), 'method', 'apply', '-', identity)
                    self.assertEqual(code, 2, out)
                    self.assertIn(out['error']['code'], ('method_actor_count', 'method_unknown_actor'))
                    self.assertNotIn('fields', out)

    def test_subject_rule_does_not_create_undeclared_partner(self):
        for identity in SOLO_PARTNER:
            with self.subTest(identity=identity):
                code, out = self.cli(scene('00-portrait-single.json'), 'method','apply','-',identity,'--subject','a')
                self.assertEqual(code, 2, out)
                self.assertIn(out['error']['code'], ('method_actor_count','method_unknown_actor'))

    def test_declared_pair_can_apply_and_retains_other_fields(self):
        original = scene('01-portrait.json')
        for identity in PAIR:
            with self.subTest(identity=identity):
                code, out = self.cli(original,'method','apply','-',identity)
                self.assertEqual(code, 0, out)
                value = out['fields']['interaction']['value']
                self.assertIsInstance(value, dict)
                self.assertEqual(value['participants'], ['a','b'])
                for key, value in original['fields'].items():
                    if key != 'interaction':
                        self.assertEqual(out['fields'][key], value, key)

    def test_pair_roles_must_resolve_to_distinct_existing_actors(self):
        original = scene('01-portrait.json')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'params.json'
            for values, expected in (({'actor_a':'a','actor_b':'a'}, 'method_duplicate_actor'),
                                     ({'actor_a':'a','actor_b':'ghost'}, 'method_unknown_actor')):
                p.write_text(json.dumps(values))
                code, out = self.cli(original, 'method','apply','-',PAIR[0],'--params',str(p))
                self.assertEqual((code,out['error']['code']), (2,expected),out)

    def test_compose_is_atomic_when_actor_requirement_fails(self):
        original = scene('03-product.json')
        before = deepcopy(original)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'choices.json'
            p.write_text(json.dumps({'selections':[{'id':'atl-04-82cdb3b49e65'},{'id':PAIR[0]}]}))
            code, out = self.cli(original,'method','compose','-','--selections',str(p))
            self.assertEqual(code, 2, out)
            self.assertNotIn('fields',out)
            self.assertEqual(original,before)

    def test_composition_plan_blocks_explicit_group_recipe_on_actorless_product(self):
        original = scene('03-product.json')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'plan.json'
            p.write_text(json.dumps({'layers':[{'id':'pair','role':'space','method':'atl-23-834fc89fa42a'}]}))
            code, out = self.cli(original,'composition-plan','preview','-','--plan',str(p))
            self.assertEqual(code,2,out)
            self.assertEqual(out['error']['code'],'method_actor_count')

    def test_nonhuman_generic_method_still_runs_on_product(self):
        code, out = self.cli(scene('03-product.json'),'method','apply','-','atl-04-82cdb3b49e65')
        self.assertEqual(code,0,out)
        self.assertFalse(any(k.startswith('subjects.') for k in out['fields']))
