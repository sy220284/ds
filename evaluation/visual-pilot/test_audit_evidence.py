import hashlib
import json
import pathlib
import struct
import tempfile
import unittest
from PIL import Image
from ds.decision_engine import design
from observe_image import region_color_observation, mask_observation
import observe_image
from pilot_review import inspect_manifest,blind_pairs,summarize_judgments,ratio_error


class AuditEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)

    def make_manifest(self,paths,ratio='9:16'):
        p=self.root/'manifest.json'
        p.write_text(json.dumps({'briefs':[{'id':'B','category':'portrait','brief':'same','aspect_ratio':ratio,
            'samples':[{'arm':arm,'rep':rep,'status':'generated','path':str(paths[i]),'prompt':'same'}
                        for i,(arm,rep) in enumerate((('baseline',1),('baseline',2),('ds',1),('ds',2)))]}]}))
        return p

    def test_header_only_not_a_generated_png(self):
        p=self.root/'bad.png'
        p.write_bytes(b'\x89PNG\r\n\x1a\n'+struct.pack('>I',13)+b'IHDR'+struct.pack('>II',941,1672)+b'\x08\x02\x00\x00\x00')
        with self.assertRaises(ValueError):inspect_manifest(self.make_manifest([p]*4))

    def test_one_file_cannot_occupy_multiple_experiment_slots(self):
        p=self.root/'same.png';Image.new('RGB',(9,16),(1,2,3)).save(p)
        rows=inspect_manifest(self.make_manifest([p]*4))
        with self.assertRaises(ValueError):blind_pairs(rows)

    def test_same_bytes_different_samples_reported_not_invented_independence(self):
        paths=[]
        for i in range(4):
            p=self.root/f'{i}.png';Image.new('RGB',(9,16),(1,2,3)).save(p);paths.append(p)
        rows=inspect_manifest(self.make_manifest(paths));pairs,key=blind_pairs(rows)
        self.assertEqual(len(pairs),2)
        self.assertEqual(hashlib.sha256(paths[0].read_bytes()).hexdigest(),rows[0]['image_sha256'])
        # Identical bytes across different briefs are not independent evidence.
        copies=[{**r,'brief_id':'C','path':str(self.root/f'other-{i}.png'),'file_identity':[0,i]} for i,r in enumerate(rows)]
        _,key=blind_pairs(rows+copies)
        summary=summarize_judgments(key,{k:'tie' for k in key['pairs']})
        self.assertEqual(summary['cross_brief_duplicate_groups'],1)
        self.assertIsNone(summary['brief_majority_wilson_95ci'])

    def test_nonfinite_ratio_and_wrong_review_direction(self):
        for ratio in ('nan:1','inf:1','1:0'):
            with self.assertRaises(ValueError):ratio_error(9,16,ratio)
        with self.assertRaises(ValueError):
            summarize_judgments({'P1':{'brief_id':'B','ds_side':'invalid'}},{'P1':'left'})

    def test_animated_input_rejects_ambiguous_first_frame(self):
        im=self.root/'image.png'
        Image.new('RGB',(4,4),(255,0,0)).save(im,save_all=True,append_images=[Image.new('RGB',(4,4),(0,0,255))],duration=100,loop=0)
        mask=self.root/'mask.png';Image.new('L',(4,4),255).save(mask)
        with self.assertRaises(ValueError):region_color_observation(im,mask)
        animated=self.root/'moving.png'
        Image.new('L',(4,4),255).save(animated,save_all=True,append_images=[Image.new('L',(4,4),0)],duration=100,loop=0)
        with self.assertRaises(ValueError):mask_observation(mask,animated)

    def fixture(self):
        from PIL import ImageDraw
        p=self.root
        report=design({'techniques':['figure-ground'],'relations':{'regions':[
            {'id':'P','role':'primary','box':[0,0,.5,1],'color':{'hex':'#FF0000','role':'dominant'}},
            {'id':'B','role':'quiet','box':[.5,0,.5,1],'color':{'hex':'#0000FF','role':'support'}}],
            'links':[{'from':'P','to':'B','kind':'separates'}]}})
        self.assertEqual(report['status'],'valid')
        decision=p/'decision.json';decision.write_text(json.dumps(report))
        im=Image.new('RGB',(8,8),(0,0,255));ImageDraw.Draw(im).rectangle((0,0,3,7),fill=(255,0,0))
        image=p/'image.png';im.save(image)
        for name,bounds in [('p-target',(0,0,3,7)),('p-observed',(0,0,2,7)),('b',(4,0,7,7))]:
            m=Image.new('L',(8,8));ImageDraw.Draw(m).rectangle(bounds,fill=255);m.save(p/f'{name}.png')
        annotations=p/'annotations.json';annotations.write_text(json.dumps({'P':{'target':'p-target.png','observed':'p-observed.png'},'B':{'observed':'b.png'}}))
        return decision,image,annotations

    def test_actual_image_evidence_is_bound_to_decision_and_region_ids(self):
        d,im,a=self.fixture()
        result=observe_image.decision_evidence(d,im,a)
        self.assertEqual(result['decision_sha256'],hashlib.sha256(d.read_bytes()).hexdigest())
        self.assertEqual(result['image_sha256'],hashlib.sha256(im.read_bytes()).hexdigest())
        self.assertEqual(result['regions']['P']['mask']['retained_fraction'],.75)
        self.assertEqual(result['regions']['P']['color']['target_delta_e76'],0)
        self.assertEqual(result['regions']['B']['color']['target_delta_e76'],0)
        self.assertGreater(result['separations'][0]['measured_delta_e76'],170)
        self.assertEqual(result['image_quality'],'not_inspected')

    def test_sparse_color_targets_remain_separate_from_observed_pixel_color(self):
        d,im,a=self.fixture()
        brief=json.loads(d.read_text())['options'][0]['author_brief']
        primary,back=brief['relations']['regions']
        primary['color']={'intrinsic_hex':'#009900'}
        back['color']={'hex':'#0000FF'}
        report=design(brief)
        # An actual observed color is usable even if design separation is
        # conditional: no final target was supplied for P.
        self.assertEqual(report['status'],'conditional')
        d.write_text(json.dumps(report))
        result=observe_image.decision_evidence(d,im,a)
        self.assertNotIn('target_delta_e76',result['regions']['P']['color'])
        self.assertEqual(result['regions']['B']['color']['target_delta_e76'],0)
        self.assertIsNone(result['separations'][0]['target_luminance_difference'])
        self.assertGreater(result['separations'][0]['measured_delta_e76'],170)

    def test_bad_decision_or_unknown_region_rejected(self):
        d,im,a=self.fixture()
        raw=json.loads(d.read_text());raw['options'][0]['decisions']['composition']['anchor']=[0,0];d.write_text(json.dumps(raw))
        with self.assertRaises(ValueError):observe_image.decision_evidence(d,im,a)
        d,im,a=self.fixture()
        a.write_text(json.dumps({'not-present':{'observed':'b.png'}}))
        with self.assertRaises(ValueError):observe_image.decision_evidence(d,im,a)


    def test_empty_observed_region_does_not_invent_color(self):
        d,im,a=self.fixture()
        Image.new('L',(8,8),0).save(self.root/'p-observed.png')
        r=observe_image.decision_evidence(d,im,a)
        self.assertEqual(r['regions']['P']['mask']['retained_fraction'],0)
        self.assertNotIn('color',r['regions']['P'])
        self.assertEqual(r['separations'],[])

    def test_manifest_requires_actual_slots_and_typed_metadata(self):
        p=self.root/'x.png';Image.new('RGB',(9,16)).save(p)
        m=self.make_manifest([p]*4)
        raw=json.loads(m.read_text());raw['briefs'][0]['samples'][0]['rep']=True;m.write_text(json.dumps(raw))
        with self.assertRaises(ValueError):inspect_manifest(m)
        raw=json.loads(m.read_text());raw['briefs'][0]['samples'][0]['rep']=1;raw['briefs'][0]['aspect_ratio']='nan:1';m.write_text(json.dumps(raw))
        with self.assertRaises(ValueError):inspect_manifest(m)

    def test_unreviewed_duplicates_suppress_independent_interval(self):
        key={
            'P1':{'brief_id':'A','ds_side':'left','image_sha256':['1'*64,'2'*64]},
            'P2':{'brief_id':'B','ds_side':'right','image_sha256':['3'*64,'4'*64]},
            'P3':{'brief_id':'C','ds_side':'left','image_sha256':['1'*64,'5'*64]},
        }
        result=summarize_judgments(key,{'P1':'left','P2':'right'})
        self.assertEqual(result['cross_brief_duplicate_groups'],1)
        self.assertIsNone(result['brief_majority_wilson_95ci'])

    def test_measured_bbox_and_native_ratio_compare_to_plan_not_target_mask_only(self):
        d,im,a=self.fixture()
        r=observe_image.decision_evidence(d,im,a)
        self.assertFalse(r['canvas']['native_exact'])
        self.assertEqual(r['regions']['P']['geometry']['observed_box'],[0,0,.375,1])
        self.assertEqual(r['regions']['P']['geometry']['design_box'],[0,0,.5,1])
        self.assertAlmostEqual(r['regions']['P']['geometry']['observed_vs_design']['width_error'],.125)
        self.assertAlmostEqual(r['regions']['P']['geometry']['target_vs_design']['iou'],1)

    def test_measures_separation_without_palette_target(self):
        d,im,a=self.fixture()
        report=design({'techniques':['figure-ground'],'relations':{'regions':[
            {'id':'P','role':'primary','box':[0,0,.5,1]},
            {'id':'B','role':'quiet','box':[.5,0,.5,1]}],
            'links':[{'from':'P','to':'B','kind':'separates'}]}})
        d.write_text(json.dumps(report))
        r=observe_image.decision_evidence(d,im,a)
        self.assertGreater(r['separations'][0]['measured_delta_e76'],170)
        self.assertIsNone(r['separations'][0]['target_luminance_difference'])

    def test_state_contradictions_are_rejected(self):
        p=self.root/'x.png';Image.new('RGB',(9,16)).save(p)
        m=self.make_manifest([p]*4)
        for patch in ({'attempted':False},{'error':'quota'},{'status':'failed','error':'quota'}):
            raw=json.loads(self.make_manifest([p]*4).read_text())
            raw['briefs'][0]['samples'][0].update(patch)
            m.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):inspect_manifest(m)

    def test_identical_pair_cannot_count_as_win(self):
        h='a'*64
        key={'A':{'brief_id':'A','ds_side':'left','image_sha256':[h,h]},
             'B':{'brief_id':'B','ds_side':'left','image_sha256':['b'*64,'c'*64]}}
        r=summarize_judgments(key,{'A':'left','B':'right'})
        self.assertEqual(r['wins'],0)
        self.assertEqual(r['losses'],1)
        self.assertEqual(r['identical_pairs'],1)
        self.assertIsNone(r['brief_majority_wilson_95ci'])

    def test_reused_replica_excludes_independence_claim(self):
        key={'A':{'brief_id':'A','ds_side':'left','image_sha256':['a'*64,'b'*64]},
             'B':{'brief_id':'A','ds_side':'left','image_sha256':['a'*64,'c'*64]},
             'C':{'brief_id':'B','ds_side':'left','image_sha256':['d'*64,'e'*64]}}
        r=summarize_judgments(key,{k:'left' for k in key})
        self.assertEqual(r['within_brief_duplicate_groups'],1)
        self.assertIsNone(r['brief_majority_wilson_95ci'])

    def test_unknown_width_preserves_measurable_height_and_center(self):
        d,im,a=self.fixture()
        report=design({'techniques':['centered'],'constraints':{'visible_height':.8},
                       'relations':{'regions':[{'id':'P','role':'primary'},{'id':'B','role':'quiet'}]}})
        d.write_text(json.dumps(report))
        r=observe_image.decision_evidence(d,im,a)
        g=r['regions']['P']['geometry']['observed_vs_design']
        self.assertIsNone(g['width_error'])
        self.assertIsNone(g['iou'])
        self.assertAlmostEqual(g['height_error'],.2)
        self.assertAlmostEqual(g['center_dx'],.3125)
        self.assertIn('color',r['regions']['P'])

    def test_review_previews_are_uncropped_and_native_image_is_unchanged(self):
        from pilot_review import review_views
        p=self.root/'native.png';Image.new('RGB',(90,160),(255,0,0)).save(p)
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        paths=review_views(p,self.root/'view',max_edge=80)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),digest)
        with Image.open(paths['color']) as im:self.assertEqual(im.size,(45,80))
        with Image.open(paths['gray']) as im:
            self.assertEqual(im.size,(45,80))
            self.assertEqual(im.mode,'L')

    def test_equivalent_decoded_pixels_and_anonymous_display(self):
        from PIL.PngImagePlugin import PngInfo
        from pilot_review import prepare_blind
        paths=[]
        for i in range(4):
            p=self.root/f'raw{i}.png'; paths.append(p)
            im=Image.new('RGB',(9,16),(10,20,30) if i<2 else (i,20,30))
            if i==1: im=im.convert('P',palette=Image.Palette.ADAPTIVE)
            info=PngInfo();info.add_text('Description',f'secret arm {i}')
            im.save(p,pnginfo=info,compress_level=i)
        manifest=self.make_manifest(paths);rows=inspect_manifest(manifest)
        self.assertNotEqual(rows[0]['image_sha256'],rows[1]['image_sha256'])
        self.assertEqual(rows[0]['pixel_sha256'],rows[1]['pixel_sha256'])
        prepare_blind([manifest],self.root/'review')
        for p in (self.root/'review'/'blind').glob('*.png'):
            with Image.open(p) as im:
                self.assertEqual(im.size,(9,16));self.assertNotIn('Description',im.info)
        key=json.loads((self.root/'review'/'private_key.json').read_text())
        result=summarize_judgments(key,{k:'left' for k in key['pairs']})
        self.assertEqual(result['wins']+result['losses'],0)
        self.assertEqual(result['duplicate_pairs'],2)

    def test_duplicate_in_incomplete_pair_excludes_reviewed_pair(self):
        paths=[]
        for i in range(4):
            p=self.root/f'raw{i}.png';paths.append(p)
            Image.new('RGB',(9,16),(0 if i==1 else i,20,30)).save(p)
        m=self.make_manifest(paths)
        raw=json.loads(m.read_text())
        raw['briefs'][0]['samples'][3].update(status='failed',path=None,error='quota',attempted=False)
        m.write_text(json.dumps(raw))
        _,key=blind_pairs(inspect_manifest(m),seed=2)
        self.assertEqual(len(key['pairs']),1)
        summary=summarize_judgments(key,{'P001':'left'})
        self.assertEqual(summary['duplicate_pairs'],1)
        self.assertEqual(summary['wins']+summary['losses'],0)
        self.assertEqual(summary['failed_slots'],1)
        self.assertEqual(summary['unattempted_slots'],1)

    def test_transparency_is_unavailable_and_raw_kept(self):
        from pilot_review import prepare_blind
        paths=[]
        for i in range(4):
            p=self.root/f'{i}.png';paths.append(p)
            Image.new('RGBA',(9,16),(i,20,30,0 if i==0 else 255)).save(p)
        m=self.make_manifest(paths)
        summary=prepare_blind([m],self.root/'review')
        self.assertEqual(summary['blind_pairs'],1)
        originals=self.root/'review'/'originals'
        self.assertEqual({p.read_bytes() for p in originals.glob('*.png')},{p.read_bytes() for p in paths})
        key=json.loads((self.root/'review'/'private_key.json').read_text())
        self.assertEqual(summarize_judgments(key,{})['unavailable_display_slots'],1)

    def test_frozen_matched_study_interval_and_unknown_receipts(self):
        from pilot_review import _frozen_projection
        all_briefs=[]
        for i in range(2):
            paths=[]
            for j in range(4):
                p=self.root/f'raw{i}-{j}.png';paths.append(p)
                Image.new('RGB',(9,16),(i,j,40)).save(p)
            m=json.loads(self.make_manifest(paths).read_text())
            brief=m['briefs'][0]
            brief.update(id=str(i),brief=f'distinct shared task {i}',content_equivalent=True,baseline_design='professional',
                         ds_design=design({'techniques':['centered'],'constraints':{'anchor':[.5,.5]}}))
            for s in brief['samples']:
                s['prompt']=f'{s["arm"]} visual treatment for brief {i}'
                requested={'model':'generator','version':'1','settings':{'quality':'high'}}
                s.update(requested=requested,actual={**requested,'receipt':'service-record',
                    'request_sha256':hashlib.sha256(s['prompt'].encode()).hexdigest()},
                    attempted=True,retries=[])
            all_briefs.append(brief)
        m={'briefs':all_briefs,'frozen':'frozen.json'}
        (self.root/'frozen.json').write_text(json.dumps(_frozen_projection(m)))
        path=self.root/'manifest.json';path.write_text(json.dumps(m))
        _,key=blind_pairs(inspect_manifest(path),seed=2)
        votes={pid:p['ds_side'] for pid,p in key['pairs'].items()}
        summary=summarize_judgments(key,votes)
        self.assertTrue(summary['confirmatory_eligible'])
        self.assertLess(summary['brief_majority_wilson_95ci'][0],.5)
        self.assertEqual(summary['brief_weighted_win_rate'],1)
        # Re-freezing a fake or tampered report does not make it replayable.
        original_design=m['briefs'][0]['ds_design']
        for bogus in ({'schema_version':3}, {**original_design,'kind':'tampered'}):
            m['briefs'][0]['ds_design']=bogus
            (self.root/'frozen.json').write_text(json.dumps(_frozen_projection(m)))
            path.write_text(json.dumps(m))
            rows=inspect_manifest(path)
            self.assertFalse(rows[0]['content_reviewed'])
            self.assertFalse(rows[0]['ds_replay_status'] in ('valid','conditional'))
            _,key=blind_pairs(rows,seed=2)
            self.assertFalse(summarize_judgments(key,votes)['confirmatory_eligible'])
        m['briefs'][0]['ds_design']=original_design
        # Matched unknown/empty settings are not matched evidence.
        for settings in ({},{'quality':'unknown'},{'advanced':{'seed':None}}):
            for b in m['briefs']:
                for sample in b['samples']:
                    sample['requested']['settings']=settings
                    sample['actual']['settings']=settings
            (self.root/'frozen.json').write_text(json.dumps(_frozen_projection(m)))
            path.write_text(json.dumps(m))
            _,key=blind_pairs(inspect_manifest(path),seed=2)
            self.assertFalse(summarize_judgments(key,votes)['confirmatory_eligible'])
        # Explicit provider unsupported settings is distinct from absent data.
        for b in m['briefs']:
            for sample in b['samples']:
                sample['requested'].update(settings={},settings_status='unsupported')
                sample['actual'].update(settings={},settings_status='unsupported')
        (self.root/'frozen.json').write_text(json.dumps(_frozen_projection(m)))
        path.write_text(json.dumps(m))
        _,key=blind_pairs(inspect_manifest(path),seed=2)
        self.assertTrue(summarize_judgments(key,votes)['confirmatory_eligible'])
        # Keys made before this provenance check cannot be promoted to confirmation.
        for row in key['slots']:row.pop('ds_replay_status')
        self.assertFalse(summarize_judgments(key,votes)['confirmatory_eligible'])
        m['briefs'][0]['samples'][0]['actual']['version']='unknown';path.write_text(json.dumps(m))
        _,key=blind_pairs(inspect_manifest(path),seed=2)
        self.assertFalse(summarize_judgments(key,votes)['confirmatory_eligible'])
        m['briefs'][0]['samples'][0]['actual']['version']='1'
        m['briefs'][0]['brief']='changed after freezing';path.write_text(json.dumps(m))
        _,key=blind_pairs(inspect_manifest(path),seed=2)
        self.assertFalse(summarize_judgments(key,votes)['confirmatory_eligible'])

    def test_replay_requires_current_available_ds_and_matching_frame(self):
        from pilot_review import _ds_replay_status
        from unittest.mock import patch
        report=design({'techniques':['centered'],'constraints':{'anchor':[.5,.5]}})
        self.assertIn(_ds_replay_status(report,'9:16'),('valid','conditional'))
        self.assertEqual(_ds_replay_status(report,'1:1'),'frame_mismatch')
        changed=json.loads(json.dumps(report))
        changed['options'][0]['decisions']['composition']['anchor']=[0,0]
        self.assertEqual(_ds_replay_status(changed,'9:16'),'invalid')
        with patch.dict('sys.modules',{'ds.decision_engine':None}):
            self.assertEqual(_ds_replay_status(report,'9:16'),'unavailable')

    def test_overlap_is_explicit_not_exclusive_region_contrast(self):
        d,im,a=self.fixture()
        Image.new('L',(8,8),255).save(self.root/'all.png')
        a.write_text(json.dumps({'P':{'observed':'p-target.png'},'B':{'observed':'all.png'}}))
        row=observe_image.decision_evidence(d,im,a)['separations'][0]
        self.assertEqual(row['overlap_pixels'],32)
        self.assertEqual(row['regional_contrast_scope'],'overlapping_annotations_contaminated')
        self.assertEqual(row['boundary']['sample_pairs'],0)
        self.assertIsNone(row['boundary']['mean_delta_e76'])

    def test_wilson_not_degenerate_for_two_successes(self):
        from pilot_review import _wilson
        low,high=_wilson(2,2)
        self.assertLess(low,.5);self.assertAlmostEqual(high,1)

    def test_boundary_contrast_detects_local_merge_not_global_color_difference(self):
        from PIL import ImageDraw
        d,im,a=self.fixture()
        with Image.open(im) as source:
            image=source.copy()
        draw=ImageDraw.Draw(image);draw.rectangle((3,0,4,7),fill=(128,128,128));image.save(im)
        a.write_text(json.dumps({'P':{'observed':'p-target.png'},'B':{'observed':'b.png'}}))
        row=observe_image.decision_evidence(d,im,a)['separations'][0]
        self.assertGreater(row['measured_delta_e76'],80)
        self.assertEqual(row['boundary']['sample_pairs'],8)
        self.assertEqual(row['boundary']['mean_lightness_difference'],0)

    def test_native_exact_is_not_exploratory_tolerance_and_views_keep_raw(self):
        from pilot_review import prepare_blind, canvas_observation
        for ratio in ('9:16','9/16','9：16'):
            self.assertTrue(canvas_observation(9,16,ratio)['native_exact'])
            near=canvas_observation(941,1672,ratio)
            self.assertFalse(near['native_exact'])
            self.assertTrue(near['within_initial_tolerance'])
        paths=[]
        for i in range(4):
            p=self.root/f'raw{i}.png'
            Image.new('RGB',(9,16),(i,20,30)).save(p);paths.append(p)
        r=prepare_blind([self.make_manifest(paths)],self.root/'review',previews=True)
        self.assertEqual(r['native_exact'],4)
        self.assertEqual(r['identical_pairs'],0)
        blind=self.root/'review'/'blind'
        self.assertEqual(len(list((blind/'views').glob('*.png'))),8)
        self.assertEqual({Image.open(p).convert('RGBA').tobytes() for p in blind.glob('*.png')},
                         {Image.open(p).convert('RGBA').tobytes() for p in paths})
