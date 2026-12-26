"""Narrow source-qualified semantic contradictions in the actual user entry path."""
from copy import deepcopy
import unittest

from test_goal_context_catalog import cli, with_file, field, scene as portrait
from test_adaptive_parameters import fixture
from ds.assets import apply_asset, AssetError
from ds.domain_errors import OperationError
from ds.method_application import apply_method, compose_methods
from ds.methods import render_method
from ds.adaptive_parameters import recommend_parameters
from ds.adaptive_recommendations import recommend_scheme

COLOR = 'ds-aesthetic-colour-treatment'
FULL = 'atl-02-3daa593fc128'
HEAD = 'atl-02-d75a4d2a92ee'
EMPTY = 'atl-11-50e36abc7cc1'
SMILE = 'mouth-motion-teeth-broad'
HAIR = 'hair-style-soft-high-ponytail'


def scene():
    spec = portrait()
    spec['goal'] = '本镜独立画面'
    return spec


def mono():
    spec = scene()
    spec['fields']['palette'] = field('全画面使用中性黑白灰阶，没有局部彩色，主体通过明度与纹理从背景分离，高光与暗部均保留层次。')
    spec['fields']['style'] = field('纯黑白摄影')
    return spec


def rendered(spec, identity, append=False, params=None):
    """Construct an old persisted SceneSpec with genuine registered instruction."""
    item = render_method(identity, params)
    result = deepcopy(spec)
    path = item['target']
    old = result['fields'].get(path, {})
    value = (old['value'] + '；' if append else '') + item['instruction']
    source = ((old.get('source') + ' + ') if append and old.get('source') else '') + 'method:' + identity
    result['fields'][path] = {'status': 'specified', 'value': value, 'source': source}
    return result


class PromptSemanticGuards(unittest.TestCase):
    def assert_blocked(self, result, code, paths):
        rc, payload = result
        self.assertEqual(rc, 2, payload)
        issues = payload.get('issues', payload.get('error', {}).get('details', {}).get('issues', []))
        matches = [i for i in issues if i['code'] == code]
        self.assertTrue(matches, payload)
        self.assertEqual(matches[0]['severity'], 'error')
        self.assertTrue(set(paths) <= {matches[0]['path'], *matches[0].get('related_paths', [])}, matches)
        self.assertNotIn('fields', payload)

    def assert_strict_blocked(self, spec, code, paths):
        for command in ('validate', 'compile'):
            with self.subTest(command=command):
                result = cli(command, '-', '--delivery', '--require-coordination', data=spec)
                self.assert_blocked(result, code, paths)
                if command == 'compile':
                    self.assertIsNone(result[1]['prompt'])
                else:
                    self.assertEqual(result[1]['coordination_status'], 'blocked')

    def assert_strict_ready(self, spec):
        rc, response = cli('compile', '-', '--delivery', '--require-coordination', '--prompt-style', 'compact', data=spec)
        self.assertEqual(rc, 0, response)
        self.assertTrue(response['prompt'])

    def test_monochrome_coloured_grading_and_canonical_recommendation(self):
        src = mono()
        old = deepcopy(src)
        params = render_method(COLOR)['parameters']
        paths = {'palette', 'grading'}
        self.assert_blocked(cli('method','apply','-',COLOR,data=src), 'COHERENCE_COLOR_CONFLICT', paths)
        self.assert_strict_blocked(rendered(src, COLOR), 'COHERENCE_COLOR_CONFLICT', paths)
        with self.assertRaises(OperationError):
            apply_method(src, render_method(COLOR), subject=None, append=False)
        report = recommend_parameters(COLOR, params, scene=src)
        self.assertEqual(report['status'], 'disabled', report)
        self.assertIsNone(report['recommended'])
        self.assertIn('COHERENCE_COLOR_CONFLICT', {i['code'] for i in report['reasons']})
        # Scope must also be recognized without the short style alias.
        self.assertEqual(src, old)
        src['fields']['style'] = field('保留材质细节')
        self.assert_blocked(cli('method','apply','-',COLOR,data=src), 'COHERENCE_COLOR_CONFLICT', paths)

    def test_monochrome_zero_and_local_color_controls_are_not_conflicts(self):
        src = mono()
        zero = {**render_method(COLOR)['parameters'], 'strength_pct': 0}
        rc, result = with_file(('method','apply','-',COLOR),src,'--params',zero)
        self.assertEqual(rc, 0, result)
        self.assert_strict_ready(result)
        local = scene()
        local['fields']['palette'] = field('黑白基底，仅领口留一点珊瑚红')
        local['fields']['style'] = field('局部点色')
        self.assert_strict_ready(rendered(local, COLOR))
        stale = mono()
        stale['fields']['grading'] = {**field('只做明度对比'), 'source': 'method:'+COLOR}
        self.assert_strict_ready(stale)
        self.assert_strict_ready(mono())

    def test_same_actor_typed_hidden_teeth_and_registered_open_smile(self):
        smile = apply_asset(scene(), SMILE, subject='a')['fields']['subjects.a.mouth_expression']
        for identity, axis, typed_key in [
            ('emotion-satisfied','expression','mouth'),
            ('emotion-tearful-smile','expression','mouth'),
        ]:
            with self.subTest(asset=identity):
                src = apply_asset(scene(), identity, subject='a')
                path = 'subjects.a.'+axis
                self.assertFalse(src['fields'][path]['value']['teeth_visible'])
                rc, error = cli('assets','apply','-',SMILE,'--subject','a',data=src)
                self.assertEqual(rc, 2, error)
                issues = error['error']['details']['issues']
                codes = {i['code'] for i in issues}
                self.assertIn('FACE_TEETH_VISIBILITY_CONFLICT', codes)
                issue = next(i for i in issues if i['code']=='FACE_TEETH_VISIBILITY_CONFLICT')
                self.assertTrue({path+'.teeth_visible','subjects.a.mouth_expression.teeth_visible'} <= {issue['path'], *issue['related_paths']})
                with self.assertRaises(AssetError):
                    apply_asset(src, SMILE, subject='a')
                persisted = deepcopy(src)
                persisted['fields']['subjects.a.mouth_expression'] = smile
                self.assert_strict_blocked(persisted, 'FACE_TEETH_VISIBILITY_CONFLICT', {path+'.teeth_visible','subjects.a.mouth_expression.teeth_visible'})
                # The same source-qualified smile also contradicts typed closure when teeth flag omitted.
                del persisted['fields'][path]['value']['teeth_visible']
                self.assert_strict_blocked(persisted, 'FACE_MOUTH_EXPRESSION_CONFLICT', {path+'.'+typed_key,'subjects.a.mouth_expression.teeth_visible'})

    def test_same_actor_open_smile_stale_source_and_other_actor_are_legal(self):
        src = scene()
        src['fields']['subjects.a.mouth_expression'] = field({'state':'parted','teeth_visible':True})
        self.assert_strict_ready(apply_asset(src, SMILE, subject='a'))
        src = scene()
        src['fields']['subjects.a.expression'] = field({'mouth':'closed','teeth_visible':False})
        src['fields']['subjects.a.mouth_expression'] = {**field('浅笑'), 'source':'asset:'+SMILE}
        self.assert_strict_ready(src)
        two = fixture('01-portrait.json')
        two['goal'] = '本镜独立画面'
        two['fields']['subjects.a.expression'] = field({'description':'闭唇', 'mouth':'closed','teeth_visible':False})
        two['fields']['subjects.b.expression'] = field({'description':'微张唇','mouth':'parted','teeth_visible':True})
        self.assert_strict_ready(apply_asset(two, SMILE, subject='b'))

    def test_registered_ponytail_contradicts_explicit_wholly_loose_same_hair(self):
        src = scene()
        src['fields']['subjects.a.hair'] = field('黑色长发完全披肩散发，未扎起。')
        old = deepcopy(src)
        self.assert_blocked(cli('assets','apply','-',HAIR,'--subject','a',data=src), 'COHERENCE_HAIR_TIE_CONFLICT', {'subjects.a.hair','subjects.a.hair_style'})
        with self.assertRaises(AssetError):
            apply_asset(src, HAIR, subject='a')
        self.assertEqual(src, old)
        persisted = deepcopy(src)
        persisted['fields']['subjects.a.hair_style'] = apply_asset(scene(), HAIR, subject='a')['fields']['subjects.a.hair_style']
        self.assert_strict_blocked(persisted, 'COHERENCE_HAIR_TIE_CONFLICT', {'subjects.a.hair','subjects.a.hair_style'})

    def test_hair_unspecified_default_partial_style_and_stale_source_legal(self):
        src = scene()
        src['fields']['subjects.a.hair'] = {**field('披肩散发'), 'source':'default:person'}
        self.assert_strict_ready(apply_asset(src, HAIR, subject='a'))
        src['fields']['subjects.a.hair'] = field('黑色长发，额前保留披肩碎发')
        self.assert_strict_ready(apply_asset(src, HAIR, subject='a'))
        src['fields']['subjects.a.hair'] = field('黑色长发完全披肩散发，未扎起。')
        src['fields']['subjects.a.hair_style'] = {**field('侧分散发'),'source':'asset:'+HAIR}
        self.assert_strict_ready(src)

    def test_single_actor_half_full_and_full_head_cannot_be_appended(self):
        src = scene()
        self.assert_blocked(cli('method','apply','-',FULL,'--append',data=src), 'FRAME_SHOT_SCALE_CONFLICT', {'framing'})
        self.assert_strict_blocked(rendered(src,FULL,append=True), 'FRAME_SHOT_SCALE_CONFLICT', {'framing'})
        # Replacement (not append) is an explicit change of crop and is valid.
        full = rendered(src,FULL)
        self.assert_strict_ready(full)
        self.assert_blocked(cli('method','apply','-',HEAD,'--append',data=full), 'FRAME_SHOT_SCALE_CONFLICT', {'framing'})
        self.assert_strict_blocked(rendered(full,HEAD,append=True), 'FRAME_SHOT_SCALE_CONFLICT', {'framing'})
        self.assert_strict_ready(rendered(full,HEAD))
        params = render_method(FULL)['parameters']
        blocked = recommend_parameters(FULL, params, scene=src, append=True)
        self.assertEqual(blocked['status'], 'disabled', blocked)
        self.assertIsNone(blocked['recommended'])
        self.assertIn('FRAME_SHOT_SCALE_CONFLICT', {i['code'] for i in blocked['reasons']})
        ready = recommend_parameters(FULL, params, scene=src)
        self.assertEqual(ready['status'], 'ready', ready)
        self.assert_strict_ready(apply_method(src,render_method(FULL,ready['recommended']['parameters']),subject=None,append=False))
        selections = {'selections':[{'id':FULL},{'id':HEAD,'append':True}]}
        self.assert_blocked(with_file(('method','compose','-'),src,'--selections',selections), 'FRAME_SHOT_SCALE_CONFLICT', {'framing'})
        with self.assertRaises(OperationError):
            compose_methods(src,selections,render_method)
        recommendation=recommend_scheme(src,selections)
        self.assertNotEqual(recommendation['status'],'ready',recommendation)
        self.assertIsNone(recommendation['recommended'])

    def test_typed_shot_and_stale_or_unowned_method_words_do_not_guess(self):
        from ds.compiler import validate_scene
        src = scene()
        full = rendered(src,FULL)
        text = full['fields']['framing']['value']
        full['fields']['framing']['value'] = {'shot':'half_body','description':text}
        self.assert_strict_blocked(full,'FRAME_SHOT_SCALE_CONFLICT',{'framing','framing.value.shot'})
        # Removing the active recipe leaves mere historical provenance.
        full['fields']['framing']['value']['description'] = '半身'
        self.assert_strict_ready(full)
        quoted=scene()
        quoted['fields']['framing'] = {**field('半身；招牌写着「'+text+'」'),'source':'method:'+FULL}
        self.assertTrue(validate_scene(quoted)['ok'])
        # Unqualified scales do not specify different actors' respective sizes.
        two=fixture('01-portrait.json')
        two['goal']='本镜独立画面'
        both=rendered(rendered(two,FULL),HEAD,append=True)
        self.assertTrue(validate_scene(both)['ok'])
        # Current-frame actor projection matters: no hair conflict when head is excluded.
        hidden=scene()
        hidden['fields']['framing']=field({'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}})
        hidden['fields']['subjects.a.hair']=field('黑色长发完全披肩散发，未扎起。')
        hidden['fields']['subjects.a.hair_style']=apply_asset(scene(),HAIR,subject='a')['fields']['subjects.a.hair_style']
        self.assertTrue(validate_scene(hidden)['ok'])

    def test_empty_shot_with_explicit_visible_single_main_actor_rejected(self):
        src=scene()
        self.assert_blocked(cli('method','apply','-',EMPTY,'--append',data=src), 'FRAME_EMPTY_SHOT_ACTOR_CONFLICT', {'composition','framing'})
        self.assert_strict_blocked(rendered(src,EMPTY,append=True), 'FRAME_EMPTY_SHOT_ACTOR_CONFLICT', {'composition','framing'})
        # Typed visibility is affirmative, not inference from the cast alone.
        src['fields']['framing'] = field({'description':'场景空镜前留出通道','subject_visibility':{'a':{'mode':'full'}}})
        self.assert_blocked(cli('method','apply','-',EMPTY,'--append',data=src), 'FRAME_EMPTY_SHOT_ACTOR_CONFLICT', {'composition','framing.value.subject_visibility.a'})
        # Actorless scene and a retained, explicitly offscreen cast are both legitimate.
        landscape=fixture('02-scene.json')
        landscape['goal']='本镜独立画面'
        self.assert_strict_ready(rendered(landscape,EMPTY,append=True))
        src['fields']['framing'] = field({'description':'场景空镜','subject_visibility':{'a':{'mode':'offscreen'}}})
        self.assert_strict_ready(rendered(src,EMPTY))


if __name__ == '__main__':
    unittest.main()
