"""Compatible local edits retain only exact, previously verified selection origins."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from ds.catchlight_contract import CATCHLIGHT
from ds.methods import render_method
from test_overhaul_local_light_refinement import REFLECT
import test_overhaul_local_light_refinement as helpers
from test_adaptive_parameters import cli


class LayeredLightReceipts(unittest.TestCase):
    def setUp(self):
        helper=helpers.LocalLightRefinement()
        self.scene=helper.source('女生在窗边，头肩近景，左侧竖向窄窗的自然光照亮面部')
        self.scene['fields']['scene']['value']='窗边浅木台面'
        self.scene['fields']['light']['value']+='；浅木台面的微暖漫反射落在下颌和靠近台面的袖底，眼白和远离台面的额头保留原本色相'

    def apply(self,scene,identity):
        rc,out=cli('method','apply','-',identity,data=scene)
        self.assertEqual(rc,0,out)
        return out

    def prompt(self,scene):
        rc,out=cli('compile','-','--delivery','--require-coordination',data=scene)
        self.assertEqual(rc,0,out)
        return out['prompt']

    def test_append_then_reapply_preserves_prior_default_and_explicit_origins(self):
        first=self.apply(self.scene,CATCHLIGHT)
        self.assertNotIn('15%',self.prompt(first))
        row,combined=helpers.LocalLightRefinement().row(first,REFLECT)
        self.assertEqual(row['status'],'ready')
        prompt=self.prompt(combined)
        self.assertNotIn('15%',prompt)
        self.assertNotIn('0个',prompt)
        self.assertIn(self.scene['fields']['light']['value'],prompt)
        self.assertIn(render_method(REFLECT)['instruction'],prompt)
        self.assertIn('0.35 EV',prompt)
        reapplied=self.apply(combined,CATCHLIGHT)
        self.assertNotIn('15%',self.prompt(reapplied))
        only_defaults=self.apply(first,REFLECT)
        self.assertNotIn('0.35 EV',self.prompt(only_defaults))
        self.assertIn('暗部轻微提亮',self.prompt(only_defaults))
        self.assertEqual(only_defaults['fields']['light']['value'],combined['fields']['light']['value'])
        # Explicit same-value selection cannot be softened on the next edit.
        _,explicit=helpers.LocalLightRefinement().row(self.scene,CATCHLIGHT)
        after=self.apply(explicit,REFLECT)
        self.assertIn('15%',self.prompt(after))
        after=self.apply(after,CATCHLIGHT)
        self.assertIn('15%',self.prompt(after))
        self.assertNotIn('0个',self.prompt(after))

    def test_missing_or_stale_receipt_not_reconstructed_on_local_append(self):
        first=self.apply(self.scene,CATCHLIGHT)
        for mode in ('missing','stale'):
            changed=deepcopy(first)
            if mode=='missing':
                changed['provenance'].pop('method_parameter_receipts')
            else:
                changed['provenance']['method_parameter_receipts']['light']['entry_digest']='0'*64
            after=self.apply(changed,REFLECT)
            self.assertIn('15%',self.prompt(after))

    def test_locked_and_tampered_combined_field_remains_exact(self):
        combined=self.apply(self.apply(self.scene,CATCHLIGHT),REFLECT)
        changed=deepcopy(combined)
        changed['fields']['light']['locked']=True
        self.assertIn('15%',self.prompt(changed))
        # Change only the existing primary text, leaving valid exact layers.
        changed=deepcopy(combined)
        changed['fields']['light']['value']=changed['fields']['light']['value'].replace('自然光','柔和自然光',1)
        self.assertIn('15%',self.prompt(changed))

    def test_merge_rebinds_all_unchanged_layers_and_rejects_malformed_list(self):
        from ds.method_parameter_receipts import KEY,trusted_method_renders,valid_method_parameter_receipts
        combined=self.apply(self.apply(self.scene,CATCHLIGHT),REFLECT)
        rows=combined['provenance'][KEY]['light']
        self.assertEqual([r['method_id'] for r in rows],[CATCHLIGHT,REFLECT])
        self.assertEqual(len({r['entry_digest'] for r in rows}),1)
        for malformed in ([rows[0],rows[0]], [rows[0],{**rows[1],"entry_digest":'0'*64}]):
            self.assertFalse(valid_method_parameter_receipts({'light':malformed}))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/'scene.json'; src.write_text(json.dumps(combined,ensure_ascii=False))
            overlay=root/'overlay.json'; overlay.write_text('{"fields":{}}')
            rc,merged=cli('merge',src,overlay)
        self.assertEqual(rc,0,merged)
        self.assertEqual(merged['fields']['light']['status'],'inherited')
        self.assertEqual(trusted_method_renders(combined,'light'),trusted_method_renders(merged,'light'))
        self.assertNotIn('15%',self.prompt(merged))

    def test_replay_append_updates_only_matching_layer_authorship(self):
        from ds.method_parameter_receipts import trusted_method_renders
        combined=self.apply(self.apply(self.scene,CATCHLIGHT),REFLECT)
        with TemporaryDirectory() as tmp:
            params=Path(tmp)/'params.json';params.write_text('{"footprint":15}')
            rc,after=cli('method','apply','-',CATCHLIGHT,'--append','--params',params,data=combined)
        self.assertEqual(rc,0,after)
        self.assertEqual(after['fields']['light'],combined['fields']['light'])
        by_method={r['id']:origins for r,origins in trusted_method_renders(after,'light')}
        self.assertEqual(by_method[CATCHLIGHT]['footprint'],'explicit')
        self.assertEqual(by_method[REFLECT]['surface'],'catalog_default')
        self.assertIn('15%',self.prompt(after))

    def test_existing_primary_receipt_survives_a_source_qualified_local_layer(self):
        from ds.method_parameter_receipts import trusted_method_renders
        # The underlying light is an actual selected primary method; an
        # independent author description establishes the reflected light.
        scene=helpers.LocalLightRefinement().source('女生在室内，头肩近景')
        scene['fields']['scene']['value']='在室内摄影棚，浅木台面'
        scene['goal']+='；浅木台面的微暖漫反射落在下颌和靠近台面的袖底，眼白和远离台面的额头保留原本色相'
        primary='atl-05-c808a8a8d8cf'
        first=self.apply(scene,primary)
        after=self.apply(first,REFLECT)
        self.assertEqual([r['id'] for r,_ in trusted_method_renders(after,'light')],[primary,REFLECT])
        self.assertEqual(trusted_method_renders(first,'light')[0],trusted_method_renders(after,'light')[0])

    def test_local_light_numeric_terms_preserve_the_direction_and_explicit_exactness(self):
        from ds.semantic_parameters import project_registered_method
        from ds.method_vocab_review_late import reviewed_method_vocabulary_rows
        from test_overhaul_local_light_refinement import FILL,SHADOW,HOTSPOT
        for identity,term,number,param in (
            (FILL,'主光侧比暗侧明显更亮','1.5 EV','separation'),
            (REFLECT,'暗部轻微提亮','0.35 EV','lift'),
            (SHADOW,'由狭窄过渡逐渐扩大为宽幅过渡','5%','contact_softness'),
            (HOTSPOT,'明显压低该背景亮点','1.1 EV','reduce_ev'),
        ):
            with self.subTest(identity=identity):
                r=render_method(identity)
                q=project_registered_method(r,source_instruction=r['instruction'],parameter_sources=r['parameter_sources'])
                self.assertEqual(q['status'],'qualified')
                self.assertIn(term,q['instruction'])
                self.assertNotIn(number,q['instruction'])
                self.assertEqual(q['parameters'],r['parameters'])
                for item in q['trace']:
                    self.assertEqual(reviewed_method_vocabulary_rows()['method_param',identity+':'+item['parameter']]['review_basis'],'numeric:lighting:qualified_term')
                explicit=render_method(identity,{param:r['parameters'][param]})
                q=project_registered_method(explicit,source_instruction=explicit['instruction'],parameter_sources=explicit['parameter_sources'])
                self.assertEqual(q['status'],'literal_fallback')
                self.assertEqual(q['instruction'],explicit['instruction'])

    def test_shadow_softness_must_increase_with_actual_gap(self):
        from test_overhaul_local_light_refinement import SHADOW
        s=helpers.LocalLightRefinement().source('女生在室内，半身')
        s['fields']['light']={'status':'specified','source':'author','value':'主光照亮人物；纸板小窗向浅灰墙投下的影；从画面下方向上方，投影物离受影面越来越远'}
        s['fields']['scene']['value']='室内纸板小窗与浅灰墙'
        params={**render_method(SHADOW)['parameters'],'contact_softness':22,'distant_softness':8}
        row,_=helpers.LocalLightRefinement().row(s,SHADOW,params)
        self.assertNotEqual(row['status'],'ready')
        self.assertIn('CONSTRAINT_FAILED',{r['code'] for r in row['reasons']})
