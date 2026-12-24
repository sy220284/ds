"""Actor counts for methods whose instructions intrinsically need human roles."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.cli import _apply_method
from ds.methods import MethodError, method_schema, render_method
from ds.actor_applicability import scene_actor_ids
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]
# Explicitly reviewed catalog recipes. Free-text/default-only subject examples
# in otherwise generic geometry or optical methods are not treated as roles.
PERSON_ONLY = (
    'atl-01-f2704a9ceb23',  # foreground enlargement, explicitly human in rear
    'atl-02-30a5ac89867c',  # all detail choices include a body part
    'atl-02-3daa593fc128',  # head to shoe framing
    'atl-02-48403ac293d7',  # all lower boundary / hand choices are body parts
    'atl-02-6c8fdaea6bfd',  # small human, landscape is contextual
    'atl-02-8f6244c27d1a',  # nose tip and gaze
    'atl-02-9f5579e35c8b',  # face, gesture
    'atl-02-d75a4d2a92ee',  # head/shoulder, face & eye choices only
    'atl-03-0ed64c1f4d1f',  # low angle explicitly protects limbs and face
    'atl-03-2797b6b61a18',  # look downward at person
    'atl-03-608b10a61e06',  # facial profile
    'atl-03-8690c920810d',  # outside actor leaning into aperture
    'atl-03-e12a8d997102',  # face frontal, eye height and gaze
    'atl-07-118e4d7e0c71',  # facial skin transillumination
    'atl-11-2509475749f0',  # human reaction and body feedback
    'atl-11-2efd18f84e4f',  # human back and gaze
    'atl-11-cdcc45ac0e4d',  # conscious protagonist and visibility difference
    'atl-13-3069fbf8e741',  # all walking-phase choices
    'atl-24-41addcea8244',  # eyes and iris catchlight
    'ds-singleframe-near-far-juxtaposition',  # all placement choices include far person
    'ds-singleframe-warm-bokeh-dark-cloth',  # person/clothing, not generic bokeh
)
PAIR_ONLY = ('atl-11-2ddbce49d54a',)
ANONYMOUS = 'atl-02-1da560802298'


def scene(name):
    return json.loads((ROOT/'examples'/name).read_text())


class FixedPersonRecipeTests(unittest.TestCase):
    def test_explicit_person_recipes_reject_actorless_product(self):
        original = scene('03-product.json')
        snapshot = deepcopy(original)
        for identity in (*PERSON_ONLY, *PAIR_ONLY, ANONYMOUS):
            with self.subTest(identity=identity):
                self.assertGreater(method_schema(identity)['requirements']['min_actors'],0)
                with self.assertRaises(MethodError) as caught:
                    _apply_method(original,render_method(identity),subject=None,append=False)
                self.assertEqual(caught.exception.code,'method_actor_count')
        self.assertEqual(original,snapshot)

    def test_two_person_over_shoulder_and_default_anonymous_require_two_roles(self):
        original = scene('00-portrait-single.json')
        for identity in (*PAIR_ONLY, ANONYMOUS):
            with self.subTest(identity=identity):
                self.assertEqual(method_schema(identity)['requirements']['min_actors'],2)
                with self.assertRaises(MethodError) as caught:
                    _apply_method(original,render_method(identity),subject=None,append=False)
                self.assertEqual(caught.exception.code,'method_actor_count')
        two=scene('01-portrait.json')
        for identity in (*PAIR_ONLY, ANONYMOUS):
            out=_apply_method(two,render_method(identity),subject=None,append=False)
            self.assertEqual(scene_actor_ids(out),{'a','b'})

    def test_all_faces_excluded_anonymous_variant_accepts_one_actor(self):
        result=render_method(ANONYMOUS,{'remaining_face':'所有脸部都不入画'})
        self.assertEqual(result['requirements']['min_actors'],1)
        original=scene('00-portrait-single.json')
        out=_apply_method(original,result,subject=None,append=False)
        self.assertEqual(scene_actor_ids(out),{'a'})

    def test_framing_and_viewpoint_dependencies_fail_at_real_cli_boundary(self):
        raw=json.dumps(scene('03-product.json'),ensure_ascii=False)
        for identity in ('atl-11-2ddbce49d54a',ANONYMOUS,'atl-03-e12a8d997102','atl-03-8690c920810d'):
            code,out=run('method','apply','-',identity,'--json',data=raw)
            self.assertEqual(code,2,out)
            self.assertEqual(out['error']['code'],'method_actor_count')
            self.assertNotIn('fields',out)

    def test_still_life_generic_methods_remain_applicable(self):
        original=scene('03-product.json')
        for identity,parameters in (
            ('atl-01-39129af7e1ef',{'decisive_detail':'陶杯的釉面'}),
            ('atl-25-12643494021f',{}),
            ('atl-04-82cdb3b49e65',{}), ('atl-03-948d90b1b3b0',{}),
            ('atl-05-64180b8145da',{}), ('atl-05-8da5252e6c84',{}),
            ('atl-05-4d25c7c404fb',{}), ('atl-03-2dffbd3d1a96',{}),
            ('atl-24-6198e19ed75a',{}), ('atl-11-50e36abc7cc1',{}),
        ):
            with self.subTest(identity=identity):
                rendered=render_method(identity,parameters)
                self.assertEqual(rendered['requirements']['min_actors'],0)
                out=_apply_method(original,rendered,subject=None,append=False)
                self.assertEqual(scene_actor_ids(out),set())
