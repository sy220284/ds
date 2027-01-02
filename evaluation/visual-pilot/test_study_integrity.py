"""Evidence checks use actual frozen requests, independent tasks and displayed pixels."""
import copy
import hashlib
import json
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
from PIL import Image, ImageCms, PngImagePlugin
from ds.decision_engine import design
from observe_image import region_color_observation
from pilot_review import (
    _frozen_projection, _safe_display, blind_pairs, canvas_observation,
    geometry_observation, inspect_manifest, prepare_blind, summarize_judgments,
)


class StudyIntegrity(unittest.TestCase):
    def setUp(self):
        self.root=pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manifest={'frozen':'freeze.json','briefs':[]}
        for i in range(2):
            brief={'id':str(i),'category':'portrait','brief':f'distinct task {i}',
                   'aspect_ratio':'9:16','content_equivalent':True,'baseline_design':'professional',
                   'ds_design':design({'techniques':['centered'],'constraints':{'anchor':[.5,.5]}}),
                   'samples':[]}
            for j,(arm,rep) in enumerate((('baseline',1),('ds',1),('baseline',2),('ds',2))):
                name=f'{i}-{j}.png';Image.new('RGB',(9,16),(i,j,40)).save(self.root/name)
                requested={'model':'generator','version':'1','settings':{'seed':1}}
                prompt=f'{arm} request for task {i}'
                brief['samples'].append({'arm':arm,'rep':rep,'prompt':prompt,'requested':requested,
                    'status':'generated','path':name,'attempted':True,'error':None,'retries':[],
                    'actual':{**requested,'request_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                              'receipt':f'service-record-{i}-{j}'}})
            self.manifest['briefs'].append(brief)

    def write(self,freeze=None):
        path=self.root/'manifest.json'
        path.write_text(json.dumps(self.manifest))
        (self.root/'freeze.json').write_text(json.dumps(_frozen_projection(self.manifest) if freeze is None else freeze))
        return path

    def summary(self,path):
        pairs,key=blind_pairs(inspect_manifest(path),seed=5)
        self.assertEqual(len(pairs),4)
        return summarize_judgments(key,{pid:p['ds_side'] for pid,p in key['pairs'].items()})

    def test_distinct_briefs_and_treatments_qualify(self):
        summary=self.summary(self.write())
        self.assertTrue(summary['confirmatory_eligible'])
        self.assertIsNotNone(summary['brief_majority_wilson_95ci'])

    def test_identical_brief_under_new_id_is_not_an_independent_task(self):
        first,second=self.manifest['briefs']
        duplicate=copy.deepcopy(first)
        duplicate['id']=second['id']
        for s,other in zip(duplicate['samples'],second['samples']):
            s['path']=other['path']
            s['actual']['receipt']=other['actual']['receipt']
        self.manifest['briefs'][1]=duplicate
        summary=self.summary(self.write())
        self.assertEqual(summary['wins'],4)
        self.assertFalse(summary['confirmatory_eligible'])
        self.assertIsNone(summary['brief_majority_wilson_95ci'])

    def test_complete_actual_request_group_reused_across_briefs(self):
        first,second=self.manifest['briefs']
        # Distinct text, IDs, receipts and pixels do not turn the very same
        # requested contrast into another independently executed task.
        for source,sample in zip(first['samples'],second['samples']):
            sample['prompt']=source['prompt']
            sample['actual']['request_sha256']=source['actual']['request_sha256']
        summary=self.summary(self.write())
        self.assertEqual(summary['wins'],4)
        self.assertEqual(summary['identical_pairs']+summary['duplicate_pairs'],0)
        self.assertFalse(summary['confirmatory_eligible'])
        self.assertIsNone(summary['brief_majority_wilson_95ci'])

    def test_request_group_identity_ignores_arm_and_replicate_order(self):
        first,second=self.manifest['briefs']
        for i,sample in enumerate(first['samples']):
            sample['prompt']=f'actual design request {i}'
            sample['actual']['request_sha256']=hashlib.sha256(sample['prompt'].encode()).hexdigest()
        # Reverse replicate and arm assignment, then reorder frozen slots.
        for source,sample in zip(reversed(first['samples']),second['samples']):
            sample['prompt']=source['prompt']
            sample['actual']['request_sha256']=source['actual']['request_sha256']
        second['samples'].reverse()
        summary=self.summary(self.write())
        self.assertEqual(summary['wins'],4)
        self.assertFalse(summary['confirmatory_eligible'])

    def test_same_prompts_under_distinct_actual_conditions_are_distinct_groups(self):
        first,second=self.manifest['briefs']
        for source,sample in zip(first['samples'],second['samples']):
            sample['prompt']=source['prompt']
            sample['actual']['request_sha256']=source['actual']['request_sha256']
            sample['requested']['settings']={'seed':2}
            sample['actual']['settings']={'seed':2}
        self.assertTrue(self.summary(self.write())['confirmatory_eligible'])

    def test_identical_cross_arm_requests_are_not_a_treatment(self):
        for b in self.manifest['briefs']:
            for s in b['samples']:
                s['prompt']=b['brief']
                s['actual']['request_sha256']=hashlib.sha256(s['prompt'].encode()).hexdigest()
        summary=self.summary(self.write())
        self.assertEqual(summary['wins'],4)
        self.assertFalse(summary['confirmatory_eligible'])
        self.assertIsNone(summary['brief_majority_wilson_95ci'])

    def test_swapped_requests_across_replicates_do_not_establish_treatment(self):
        for b in self.manifest['briefs']:
            for s in b['samples']:
                s['prompt']=str(s['rep'] if s['arm']=='baseline' else 3-s['rep'])
                s['actual']['request_sha256']=hashlib.sha256(s['prompt'].encode()).hexdigest()
        self.assertFalse(self.summary(self.write())['confirmatory_eligible'])

    def test_receipt_and_freeze_json_type_match(self):
        self.manifest['briefs'][0]['samples'][0]['actual']['settings']={'seed':True}
        self.assertFalse(self.summary(self.write())['confirmatory_eligible'])
        self.manifest['briefs'][0]['samples'][0]['actual']['settings']={'seed':1}
        freeze=json.loads(json.dumps(_frozen_projection(self.manifest)))
        freeze['briefs'][0]['samples'][0]['requested']['settings']['seed']=True
        rows=inspect_manifest(self.write(freeze))
        self.assertTrue(all(r['receipt_matches'] for r in rows))
        self.assertFalse(any(r['frozen_matches'] for r in rows))
        sample=self.manifest['briefs'][0]['samples'][0]
        sample['requested']['settings']=sample['actual']['settings']={'seed':True}
        self.assertTrue(all(r['receipt_matches'] for r in inspect_manifest(self.write())))
        self.assertFalse(self.summary(self.write())['confirmatory_eligible'])

    def test_duplicate_json_members_are_rejected_at_both_documents(self):
        path=self.write()
        raw=path.read_text().replace('"seed": 1','"seed": 2, "seed": 1',1)
        path.write_text(raw)
        with self.assertRaises(ValueError):inspect_manifest(path)
        path=self.write()
        freeze=self.root/'freeze.json'
        freeze.write_text(freeze.read_text().replace('"seed": 1','"seed": 2, "seed": 1',1))
        with self.assertRaises(ValueError):inspect_manifest(path)
        command=[sys.executable,str(pathlib.Path(__file__).with_name('pilot_review.py')),'--check-targets',str(freeze)]
        run=subprocess.run(command,capture_output=True,text=True)
        self.assertEqual(run.returncode,2)
        self.assertIn('duplicate JSON member',run.stderr)
        self.assertNotIn('Traceback',run.stderr)

    def test_different_icc_pixels_but_same_review_display_are_duplicates(self):
        # A built-in sRGB profile provides a portable test: two distinct raw
        # pixels mapped by a color profile need not stay distinct after transform.
        # A grayscale LAB profile cannot be used as an RGB source; construct a
        # portable RGB profile with Pillow's synthetic profile and tweak its TRC.
        profile=bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
        count=struct.unpack_from('>I',profile,128)[0]
        # Modify the parametric sRGB transfer curve's gamma (s15Fixed16).
        for index in range(count):
            tag,offset,size=struct.unpack_from('>4sII',profile,132+12*index)
            if tag==b'rTRC':
                self.assertEqual(profile[offset:offset+4],b'para')
                struct.pack_into('>i',profile,offset+12,round(1.8*65536))
                break
        else:self.fail('expected sRGB parametric transfer curve')
        source=self.root/'0-0.png'
        Image.new('RGB',(9,16),(80,120,150)).save(source,icc_profile=bytes(profile))
        display,_=_safe_display(source.read_bytes())
        target=self.root/'0-1.png';display.save(target)
        self.assertNotEqual(Image.open(source).getpixel((0,0)),Image.open(target).getpixel((0,0)))
        summary=self.summary(self.write())
        self.assertEqual(summary['identical_pairs'],1)
        self.assertEqual(summary['wins'],3)
        self.assertFalse(summary['confirmatory_eligible'])

    def test_corrupt_png_crc_cannot_supply_evidence_or_blind_slot(self):
        path=self.root/'0-0.png';original=path.read_bytes();raw=bytearray(original)
        at=8
        while at<len(raw):
            n=struct.unpack_from('>I',raw,at)[0]
            if raw[at+4:at+8]==b'IDAT':
                raw[at+8+n+3]^=1
                break
            at+=n+12
        mask=self.root/'mask.png';Image.new('L',(9,16),255).save(mask)
        for corruption in (raw,original[:-1],original[:-1]+bytes([original[-1]^1]),original+b'trailing'):
            with self.subTest(length=len(corruption)):
                path.write_bytes(corruption)
                with self.assertRaises(ValueError):inspect_manifest(self.write())
                with self.assertRaises(ValueError):region_color_observation(path,mask)

    def test_explicit_non_srgb_cicp_cannot_be_reported_as_assumed_srgb(self):
        path=self.root/'0-0.png'
        metadata=PngImagePlugin.PngInfo();metadata.add(b'cICP',bytes([9,16,0,1]))
        Image.new('RGB',(9,16),(128,128,128)).save(path,pnginfo=metadata)
        rows=inspect_manifest(self.write())
        self.assertIsNotNone(rows[0]['display_error'])
        mask=self.root/'mask.png';Image.new('L',(9,16),255).save(mask)
        with self.assertRaisesRegex(ValueError,'cICP'):region_color_observation(path,mask)
        result=prepare_blind([self.root/'manifest.json'],self.root/'review')
        self.assertEqual(result['blind_pairs'],3)
        metadata=PngImagePlugin.PngInfo();metadata.add(b'cICP',bytes([1,13,0,1]))
        Image.new('RGB',(9,16),(128,128,128)).save(path,pnginfo=metadata)
        self.assertEqual(inspect_manifest(self.write())[0]['display_encoding'],'declared_srgb')
        self.assertEqual(region_color_observation(path,mask)['color_encoding'],'declared_srgb')

    def test_exact_study_tolerances_are_inclusive(self):
        self.assertTrue(canvas_observation(101,100,'1:1')['within_initial_tolerance'])
        self.assertFalse(canvas_observation(1011,1000,'1:1')['within_initial_tolerance'])
        self.assertTrue(geometry_observation([.2,.2,.3,.6],[.15,.2,.4,.6])['within_initial_tolerance'])
        self.assertFalse(geometry_observation([.2,.2,.3,.6],[.149,.2,.402,.6])['within_initial_tolerance'])
        for invalid in ('1:1e400','1e-400:1','1e300:1e-300','1e-309:1'):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):canvas_observation(1,1,invalid)
