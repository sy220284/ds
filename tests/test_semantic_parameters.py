import unittest
from copy import deepcopy
from ds.methods import load_methods, render_method
from ds.semantic_parameters import (
    audit_numeric_parameters, classify_numeric_parameter, project_registered_method,
    project_registered_field,
)


class SemanticParameterTests(unittest.TestCase):
    def test_exhaustive_exact_schema_and_future_fallback(self):
        methods = load_methods()
        expected = {(identity, name) for identity, method in methods.items()
                    for name, p in method['params'].items()
                    if p['type'] in ('integer', 'number')}
        report = audit_numeric_parameters()
        self.assertEqual(len(expected), 526)
        self.assertEqual({(x['method_id'], x['parameter']) for x in report['rows']}, expected)
        self.assertEqual(report['registered'], 526)
        self.assertEqual(report['unclassified'], 0)
        for row in report['rows']:
            self.assertEqual(row['status'], 'registered')
            self.assertIn(row['treatment'], ('internal_exact', 'qualified_term',
                                            'verbal_exact_count', 'minimal_numeric_fallback'))
            self.assertNotEqual(row['domain'], 'unknown')
        identity, name = 'atl-05-c808a8a8d8cf', 'azimuth_deg'
        spec = deepcopy(methods[identity]['params'][name])
        spec['max'] += 1
        self.assertEqual(classify_numeric_parameter(identity, name, spec)['status'], 'fallback')
        self.assertEqual(classify_numeric_parameter('future-method', 'foo', spec)['status'], 'fallback')

    def test_grounded_light_recipe_not_angle_only(self):
        r = render_method('atl-05-c808a8a8d8cf')
        p = project_registered_method(r, source_instruction=r['instruction'],
                                      soft_parameters={'azimuth_deg','elevation_deg','triangle_pct'})
        self.assertEqual(p['status'], 'qualified')
        self.assertIn('伦勃朗', p['instruction'])
        self.assertIn('亮三角', p['instruction'])
        self.assertIn('画面左侧', p['instruction'])
        self.assertNotIn('48°', p['instruction'])
        self.assertEqual(p['parameters'], r['parameters'])
        self.assertEqual(project_registered_method(r, source_instruction='45度侧光')['status'], 'literal_fallback')
        q = project_registered_method(r, source_instruction=r['instruction'], soft_parameters={'azimuth_deg'})
        self.assertEqual(q['instruction'], r['instruction'])

    def test_preserve_local_accent_and_regional_post(self):
        r = render_method('atl-06-d3ccce0b5d3d', {
            'scene_sat_limit_pct': 12, 'accent_area_pct': 4,
            'exception_hue':'高饱和鲜红'})
        p = project_registered_method(r, source_instruction=r['instruction'],
                                      soft_parameters={'scene_sat_limit_pct','accent_area_pct'})
        self.assertIn('高饱和鲜红', p['instruction'])
        self.assertIn('例外', p['instruction'])
        self.assertNotIn('将全画面', p['instruction'])
        self.assertEqual(p['parameters']['scene_sat_limit_pct'],12)
        r = render_method('ds-post-local-colour-mist', {'region':'背景空隙','tint':'低饱和暗红'})
        p = project_registered_method(r, source_instruction=r['instruction'],soft_parameters={'veil_pct'},parameter_sources={'region':'explicit'})
        self.assertEqual(p['status'],'qualified')
        self.assertIn('背景空隙',p['instruction'])
        self.assertIn('不新增物理烟雾',p['instruction'])
        r = render_method('ds-post-film-edge-leak') # generic region unbound
        self.assertEqual(project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'width_pct'})['status'],'literal_fallback')

    def test_exact_count_and_source_qualification(self):
        r=render_method('atl-07-51d9431de0bc', {'layer_count': 4})
        p=project_registered_method(r,source_instruction=r['instruction'],
                                    soft_parameters={'stagger_cm','one_layer_transmission_pct'})
        self.assertIn('四层',p['instruction'])
        self.assertEqual(p['parameters']['layer_count'],4)
        entry={'status':'specified','source':'method:'+r['id'],'value':r['instruction']}
        a=project_registered_field(entry, expected_target='material', soft_parameters={'stagger_cm','one_layer_transmission_pct'})
        self.assertEqual(a['instruction'],p['instruction'])
        self.assertEqual(project_registered_field({**entry, 'source':'author'},expected_target='material')['status'],'literal_fallback')
        self.assertEqual(project_registered_field({**entry,'value':r['instruction']+'作者另写'},expected_target='material')['status'],'literal_fallback')
        self.assertEqual(project_registered_field(entry,expected_target='palette')['status'],'literal_fallback')

    def test_no_fake_hdr_or_studio_claim_from_unknown_source(self):
        r=render_method('atl-20-0d8dc5c6e0fb')
        q=project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'highlight_ev','shadow_ev','feather'})
        self.assertNotIn('HDR文件',q['instruction'])
        self.assertEqual(q['parameters'],r['parameters'])
        self.assertEqual(project_registered_method(r,source_instruction=r['instruction'])['instruction'],r['instruction'])

    def test_actual_recipe_coverage_defaults_and_hard_overrides(self):
        from ds.semantic_parameters import _RECIPES
        from string import Formatter
        methods = load_methods()
        qualified = 0
        for mid, (fmt, functions) in _RECIPES.items():
            with self.subTest(method=mid):
                r = render_method(mid)
                specs = methods[mid]['params']
                self.assertEqual(set(specs), {x[1] for x in Formatter().parse(fmt) if x[1]})
                self.assertEqual(set(functions), {key for key,spec in specs.items() if spec['type'] in ('integer','number')})
                sources = {key: 'catalog_default' for key in r['parameters']}
                q = project_registered_method(r, source_instruction=r['instruction'], parameter_sources=sources)
                if mid in {'ds-post-film-edge-leak','ds-post-local-colour-mist'}:
                    self.assertEqual(q['reason'], 'unbound_region')
                else:
                    self.assertEqual(q['status'], 'qualified')
                    qualified += 1
                    self.assertEqual(q['parameters'],r['parameters'])
                    self.assertEqual(len(q['trace']), len(functions))
        self.assertEqual(qualified, 60)
        r=render_method('atl-05-c808a8a8d8cf')
        source={'status':'specified','source':'method:'+r['id'],'value':r['instruction']}
        params={key:'catalog_default' for key in r['parameters']}
        self.assertEqual(project_registered_field(source,expected_target='light',parameter_sources=params)['status'],'qualified')
        self.assertEqual(project_registered_field(source,expected_target='light')['status'],'literal_fallback')
        self.assertEqual(project_registered_field({**source,'locked':True},expected_target='light',parameter_sources=params)['status'],'literal_fallback')
        self.assertEqual(project_registered_field(source,expected_target='light',parameter_sources={**params,'azimuth_deg':'explicit'})['status'],'literal_fallback')
        r=render_method('atl-05-c808a8a8d8cf',{'azimuth_deg':65})
        self.assertEqual(project_registered_method(r,source_instruction=r['instruction'],parameter_sources=params)['status'],'literal_fallback')

    def test_direction_and_strength_are_not_interchangeable(self):
        mid='atl-20-9a2668c6bb56'
        r=render_method(mid,{'lift_ev':0.1,'shade_ev':1.1})
        q=project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'lift_ev','shade_ev','feather'})
        self.assertIn('轻微提亮',q['instruction'])
        self.assertIn('明显压暗',q['instruction'])
        self.assertNotIn('EV',q['instruction'])
        r=render_method('atl-06-5f3b9a77454d',{'warm_pct':80})
        q=project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'warm_pct'})
        self.assertIn('占主导的大范围暖色区',q['instruction'])
        r=render_method('atl-06-d3ccce0b5d3d',{'accent_area_pct':0})
        q=project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'scene_sat_limit_pct','accent_area_pct'})
        self.assertEqual(q['status'],'literal_fallback')
        self.assertEqual(q['trace'][0]['action'],'retain_exact')

    def test_changed_method_definition_never_reuses_old_prose(self):
        from unittest.mock import patch
        from ds.semantic_parameters import _methods
        mid='atl-05-c808a8a8d8cf'
        r=render_method(mid)
        amended=deepcopy(_methods())
        amended[mid]['template'] += ' 新配方'
        with patch('ds.semantic_parameters._methods',return_value=amended):
            q=project_registered_method(r,source_instruction=r['instruction'],soft_parameters={'azimuth_deg','elevation_deg','triangle_pct'})
        self.assertEqual(q['reason'],'changed_method_definition')

    def test_regional_post_requires_specific_explicit_binding(self):
        for mid, actual_region, key in (
            ('ds-post-film-edge-leak','画面左边缘','width_pct'),
            ('ds-post-local-colour-mist','背景空隙','veil_pct'),
        ):
            r = render_method(mid)
            self.assertEqual(project_registered_method(r,source_instruction=r['instruction'],
                              parameter_sources={k:'catalog_default' for k in r['parameters']})['reason'],'unbound_region')
            r = render_method(mid,{'region':actual_region})
            self.assertEqual(project_registered_method(r,source_instruction=r['instruction'],
                              soft_parameters={key})['reason'],'unbound_region')
            proof = {'region':'explicit',key:'catalog_default'}
            q = project_registered_method(r,source_instruction=r['instruction'],parameter_sources=proof)
            self.assertEqual(q['status'],'qualified')
            self.assertIn(actual_region,q['instruction'])
            entry={'source':'method:'+mid,'status':'specified','value':r['instruction']}
            self.assertEqual(project_registered_field(entry,expected_target='post',
                              parameter_sources=proof)['status'],'qualified')
        r=render_method('ds-post-film-edge-leak')
        self.assertEqual(project_registered_method(r,source_instruction=r['instruction'],
            parameter_sources={'region':'explicit','width_pct':'catalog_default'})['reason'],'unbound_region')

    def test_exact_zero_colour_treatment_is_not_affirmative_style(self):
        r=render_method('ds-aesthetic-colour-treatment',{'strength_pct':0})
        for kwargs in ({'soft_parameters':{'strength_pct'}},
                       {'parameter_sources':{'strength_pct':'explicit'}}):
            q=project_registered_method(r,source_instruction=r['instruction'], **kwargs)
            self.assertEqual(q['status'],'qualified')
            self.assertIn('不施加',q['instruction'])
            self.assertNotIn('采用',q['instruction'])
            self.assertEqual(q['parameters']['strength_pct'],0)
            self.assertEqual(q['trace'][0]['value'],0)
            self.assertEqual(q['trace'][0]['action'],'verbal_exact')

    def test_pose_numeric_policy_and_frozen_review_disposition_agree(self):
        from ds.method_observable_parts import POSE_RECIPES
        from ds.early_method_review import early_method_review_rows
        from ds.method_vocab_review_late import reviewed_method_vocabulary_rows
        early,late=early_method_review_rows(),reviewed_method_vocabulary_rows()
        for mid in POSE_RECIPES:
            for k,spec in load_methods()[mid]['params'].items():
                if spec['type'] not in ('integer','number'):
                    continue
                key=('method_param',mid+':'+k)
                current=classify_numeric_parameter(mid,k)
                self.assertEqual(current['treatment'],'qualified_term')
                if key in early:
                    self.assertEqual(early[key]['review_evidence']['numeric_policy'], current)
                else:
                    self.assertEqual(late[key]['review_basis'],'numeric:pose_action:qualified_term')
