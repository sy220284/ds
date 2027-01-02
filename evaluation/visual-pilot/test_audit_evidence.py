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
        copies=[{**r,'brief_id':'C','path':str(self.root/f'other-{i}.png')} for i,r in enumerate(rows)]
        _,key=blind_pairs(rows+copies)
        summary=summarize_judgments(key,{k:'tie' for k in key})
        self.assertEqual(summary['cross_brief_duplicate_groups'],1)
        self.assertIsNone(summary['exploratory_cluster_bootstrap_95ci'])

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

    def test_unreviewed_duplicates_do_not_suppress_reviewed_independent_interval(self):
        key={
            'P1':{'brief_id':'A','ds_side':'left','image_sha256':['1'*64,'2'*64]},
            'P2':{'brief_id':'B','ds_side':'right','image_sha256':['3'*64,'4'*64]},
            'P3':{'brief_id':'C','ds_side':'left','image_sha256':['1'*64,'5'*64]},
        }
        result=summarize_judgments(key,{'P1':'left','P2':'right'})
        self.assertEqual(result['cross_brief_duplicate_groups'],0)
        self.assertIsNotNone(result['exploratory_cluster_bootstrap_95ci'])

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
        self.assertIsNone(r['exploratory_cluster_bootstrap_95ci'])

    def test_reused_replica_excludes_independence_claim(self):
        key={'A':{'brief_id':'A','ds_side':'left','image_sha256':['a'*64,'b'*64]},
             'B':{'brief_id':'A','ds_side':'left','image_sha256':['a'*64,'c'*64]},
             'C':{'brief_id':'B','ds_side':'left','image_sha256':['d'*64,'e'*64]}}
        r=summarize_judgments(key,{k:'left' for k in key})
        self.assertEqual(r['within_brief_duplicate_groups'],1)
        self.assertIsNone(r['exploratory_cluster_bootstrap_95ci'])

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
        self.assertEqual({hashlib.sha256(p.read_bytes()).hexdigest() for p in blind.glob('*.png')},
                         {hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
