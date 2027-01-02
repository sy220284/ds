"""Only the author's supplied metadata and palette decisions are required."""
import unittest

from ds.decision_engine import design, validate_report, input_contract
from .test_decision import ROOT, cli


def brief(*colors, techniques=()):
    rows = [{'id': str(i), 'role': 'primary' if i == 0 else 'support', 'color': color}
            for i, color in enumerate(colors)]
    links = [{'kind':'separates','from':'0','to':'1'}] if len(rows) > 1 else []
    return {'techniques':list(techniques),'relations':{'regions':rows,'links':links}}


class SparseAuthorship(unittest.TestCase):
    def test_objective_text_is_author_metadata_not_free_techniques(self):
        body = {'techniques':['film-grain']}
        baseline = design(body)['options'][0]
        text = '  胶片之外：给聚光处留一口气 🎞  '
        code, result, _ = cli('design', '-', data={**body, 'objective':text})
        self.assertEqual(code, 0, result)
        updated = result['options'][0]
        self.assertEqual(updated['author_brief']['objective'], text)
        self.assertEqual(updated['decisions'], baseline['decisions'])
        self.assertEqual(updated['relations'], baseline['relations'])
        self.assertEqual(validate_report(result)['status'], 'conditional') # grain target without explicit nonzero strength
        self.assertEqual(updated['decisions']['finish']['grain'],'fine')
        self.assertIn('objective', input_contract())
        self.assertEqual(design({'objective':text})['issues'][0]['code'], 'EXPLICIT_SELECTION_REQUIRED')
        for bad in (None, 1, False, {}, [], ' \t '):
            self.assertEqual(design(dict(body, objective=bad))['issues'][0]['code'], 'INVALID_OBJECTIVE')

    def test_independent_sparse_color_facts_replay_without_guessing(self):
        for color in ({'role':'accent'}, {'area':0.22}, {'hex':'#D4B492'},
                      {'intrinsic_hex':'#334455'}, {'illumination_hex':'#BB8855'}):
            with self.subTest(color=color):
                result = design(brief(color))
                self.assertEqual(result['status'], 'valid', result.get('issues'))
                plan=result['options'][0]
                graph=plan['relations']
                self.assertEqual(plan['author_brief']['relations']['regions'][0]['color'], color)
                self.assertEqual('0' in graph['palette'], 'hex' in color)
                self.assertEqual(graph['color_areas'], {})
                self.assertEqual(validate_report(result)['status'], 'valid')

    def test_area_constrains_own_group_even_when_color_role_or_final_hex_unknown(self):
        good=brief({'area':.42}, {'area':.5,'role':'accent'})
        good['constraints']={'color_relationship':'accent'}
        result=design(good)
        self.assertEqual(result['status'],'valid',result.get('issues'))
        self.assertEqual(result['options'][0]['relations']['color_areas'], {'accent':.5})
        good['relations']['regions'][0]['color']['area']=.6
        self.assertIn('COLOR_AREA_CONFLICT',{i['code'] for i in design(good)['issues']})
        only=brief({'area':.25}); only['constraints']={'color_relationship':'accent'}
        self.assertEqual(design(only)['options'][0]['decisions']['color']['weight_targets'],{})

    def test_no_phantom_difference_from_unknown_or_casevariant_target_colors(self):
        for technique in ('value-bands','simultaneous-contrast'):
            for pair in (({'hex':'#ABCDEF'},{'role':'accent'}),({'hex':'#ABCDEF'},{'hex':'#abcdef'})):
                with self.subTest(technique=technique, pair=pair):
                    result=design(brief(*pair,techniques=(technique,)))
                    self.assertEqual(result['status'],'conditional',result.get('issues'))
        # A target luminance difference alone is not a spatial band.
        result=design(brief({'hex':'#DDDDDD'},{'hex':'#222222'},techniques=('value-bands',)))
        self.assertEqual(result['status'],'conditional',result.get('issues'))
        self.assertGreater(result['options'][0]['relations']['links'][0]['target_luminance_difference'],0)
        result=design(brief({'hex':'#DDDDDD','area':.6},{'hex':'#222222','area':.4},techniques=('value-bands',)))
        self.assertEqual(result['status'],'valid',result.get('issues'))

    def test_zero_visible_color_area_cannot_witness_a_color_difference(self):
        b=brief({'hex':'#333333','area':0},{'hex':'#888888'},techniques=('value-bands',))
        r=design(b)
        self.assertEqual(r['status'],'conditional')
        self.assertEqual(r['options'][0]['author_brief'],b)
        self.assertEqual(r['options'][0]['relations']['palette']['0']['hex'],'#333333')
        self.assertEqual(validate_report(r)['status'],'conditional')
        del b['relations']['regions'][0]['color']['area']
        self.assertEqual(design(b)['status'],'conditional') # no spatial area support
        for r in b['relations']['regions']:r['color']['area']=.5
        self.assertEqual(design(b)['status'],'valid')

    def test_zero_link_or_color_coverage_cannot_witness_induction(self):
        b=brief({'hex':'#939393'},{'hex':'#939393'},{'hex':'#FF0000'},{'hex':'#00FFFF'},techniques=('simultaneous-contrast',))
        # Two actual same-color patches on different backgrounds, not merely
        # a separates edge between two different target colors.
        b['relations']['links']=[{'from':'0','to':'2','kind':'color-context'},
                                {'from':'1','to':'3','kind':'color-context'}]
        self.assertEqual(design(b)['status'],'valid')
        b['relations']['links'][0]['coverage']=0
        self.assertEqual(design(b)['status'],'conditional')
        del b['relations']['links'][0]['coverage']
        b['relations']['regions'][0]['color']['area']=0
        self.assertEqual(design(b)['status'],'conditional')
        del b['relations']['regions'][0]['color']['area']
        self.assertEqual(design(b)['status'],'valid')

    def test_achromatic_applies_only_to_the_final_color_not_material_or_light(self):
        b=brief({'intrinsic_hex':'#EEAA00','illumination_hex':'#1212DD'})
        b['constraints']={'color_mode':'achromatic'}
        self.assertEqual(design(b)['status'],'valid')
        b['relations']['regions'][0]['color']['hex']='#EEAA00'
        self.assertIn('ACHROMATIC_TARGET_CONFLICT',{i['code'] for i in design(b)['issues']})

    def test_explicit_bad_color_values_remain_errors(self):
        for key, value in (('hex',None),('role',None),('hex','red'),('role','primary'),
                           ('area',1.2),('intrinsic_hex',None),('illumination_hex',8)):
            with self.subTest(key=key,value=value):
                self.assertEqual(design(brief({key:value}))['status'],'invalid')

    def test_documented_coordinated_cli_example_is_actually_bound(self):
        code,report,_=cli('design', ROOT/'examples/visual-relations.json')
        self.assertEqual((code,report['status']), (0,'valid'))
        code,result,_=cli('validate','-',data=report)
        self.assertEqual((code,result['status']), (0,'valid'))
