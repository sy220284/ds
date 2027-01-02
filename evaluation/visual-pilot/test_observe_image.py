import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from PIL import Image

import observe_image


class ImageObservation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)

    def mask(self,name,points,size=(8,8),value=255):
        image=Image.new('L',size)
        for point in points:image.putpixel(point,value)
        path=self.root/name
        image.save(path)
        return path

    def rgb(self,name,values,size=(8,8)):
        im=Image.new('RGB',size)
        for p,c in values.items():im.putpixel(p,c)
        path=self.root/name
        im.save(path)
        return path

    def test_same_box_but_missing_subject_and_protected_detail(self):
        whole={(x,y) for x in range(1,7) for y in range(1,7)}
        missing={(x,y) for x in range(2,6) for y in range(3,5)}
        t=self.mask('target.png',whole)
        o=self.mask('observed.png',whole-missing)
        protected=self.mask('detail.png',missing)
        a=observe_image.mask_observation(t,o,protected)
        self.assertAlmostEqual(a['retained_fraction'],28/36)
        self.assertAlmostEqual(a['iou'],28/36)
        self.assertAlmostEqual(a['boundary_iou'],20/28)
        self.assertEqual(a['protected_visible_fraction'],0)
        self.assertEqual(a['centroid_dx'],0)
        self.assertEqual(a['centroid_dy'],0)
        self.assertEqual(a['added_fraction'],0)

    def test_mask_shift_and_extra_pixels(self):
        t=self.mask('t.png',{(1,2),(2,2)})
        o=self.mask('o.png',{(2,2),(3,2)})
        a=observe_image.mask_observation(t,o)
        self.assertAlmostEqual(a['retained_fraction'],.5)
        self.assertAlmostEqual(a['iou'],1/3)
        self.assertEqual(a['centroid_dx'],.125)
        self.assertEqual(a['centroid_dy'],0)
        self.assertEqual(a['added_fraction'],.5)
        self.assertNotIn('protected_visible_fraction',a)

    def test_exact_and_empty_observation(self):
        t=self.mask('t.png',{(0,0),(3,4)})
        o=self.mask('empty.png',set())
        a=observe_image.mask_observation(t,t,t)
        self.assertEqual(a['iou'],1)
        self.assertEqual(a['boundary_iou'],1)
        self.assertEqual(a['protected_visible_fraction'],1)
        a=observe_image.mask_observation(t,o)
        self.assertEqual(a['retained_fraction'],0)
        self.assertEqual(a['iou'],0)
        self.assertEqual(a['boundary_iou'],0)
        self.assertIsNone(a['centroid_dx'])
        self.assertIsNone(a['added_fraction'])
        with self.assertRaises(ValueError):observe_image.mask_observation(o,t)

    def test_invalid_mask_must_not_be_resized_inferred_or_thresholded(self):
        t=self.mask('t.png',{(1,1)})
        for o in (self.mask('small.png',{(0,0)},(4,4)),
                  self.mask('soft.png',{(1,1)},value=127)):
            with self.assertRaises(ValueError):observe_image.mask_observation(t,o)
        outside=self.mask('outside.png',{(2,2)})
        with self.assertRaises(ValueError):observe_image.mask_observation(t,t,outside)

    def test_measured_color_on_actual_rgb_pixels_and_region_control(self):
        left={(x,y) for x in range(4) for y in range(8)}
        right={(x,y) for x in range(4,8) for y in range(8)}
        image=self.rgb('color.png',{**{p:(255,0,0) for p in left},
                                    **{p:(0,0,255) for p in right}})
        a=self.mask('a.png',left)
        b=self.mask('b.png',right)
        orig=hashlib.sha256(image.read_bytes()).digest()
        r=observe_image.region_color_observation(image,a,'#FF0000',b)
        self.assertAlmostEqual(r['mean_relative_luminance'],.2126,places=5)
        self.assertAlmostEqual(r['mean_lab'][0],53.24,places=1)
        self.assertAlmostEqual(r['target_delta_e76'],0,places=5)
        self.assertGreater(r['reference_delta_e76'],170)
        self.assertGreater(r['reference_lightness_difference'],20)
        self.assertEqual(r['lightness_p90_minus_p10'],0)
        self.assertEqual(hashlib.sha256(image.read_bytes()).digest(),orig)

    def test_region_shadow_and_contrast_changes_not_confounded_by_outside(self):
        left={(x,y) for x in range(4) for y in range(8)}
        region=self.mask('m.png',left)
        a=self.rgb('a.png',{p:(128,128,128) for p in left})
        outside=self.rgb('b.png',{(x,y):(128,128,128) if x<4 else (255,0,0)
                                  for x in range(8) for y in range(8)})
        c=self.rgb('c.png',{p:(0,0,0) if p[1]<4 else (255,255,255) for p in left})
        x=observe_image.region_color_observation(a,region)
        self.assertEqual(x,observe_image.region_color_observation(outside,region))
        self.assertIsNone(x['mean_hue_deg'])
        self.assertAlmostEqual(x['mean_relative_luminance'],.21586,places=5)
        y=observe_image.region_color_observation(c,region)
        self.assertEqual(y['lightness_p90_minus_p10'],100)
        self.assertEqual(y['mean_relative_luminance'],.5)

    def test_invalid_image_alpha_alignment_or_color_target(self):
        m=self.mask('m.png',{(0,0)})
        image=self.rgb('a.png',{(0,0):(1,2,3)})
        wrong=self.mask('wrong.png',{(0,0)},(3,3))
        for mask,target in ((wrong,None),(m,'red')):
            with self.assertRaises(ValueError):observe_image.region_color_observation(image,mask,target)
        alpha=self.root/'alpha.png';Image.new('RGBA',(8,8)).save(alpha)
        with self.assertRaises(ValueError):observe_image.region_color_observation(alpha,m)
        oriented=self.root/'turned.jpg';exif=Image.Exif();exif[274]=6
        Image.new('RGB',(8,8)).save(oriented,exif=exif)
        with self.assertRaises(ValueError):observe_image.region_color_observation(oriented,m)

    def test_external_cli_reads_actual_image(self):
        m=self.mask('all.png',{(0,0)})
        im=self.rgb('image.png',{(0,0):(255,255,255)})
        r=subprocess.run([sys.executable,str(pathlib.Path(observe_image.__file__)),'color',str(im),str(m),'--target','#FFFFFF'],capture_output=True,text=True,check=True)
        self.assertAlmostEqual(json.loads(r.stdout)['target_delta_e76'],0,places=5)

    def test_icc_profile_and_nonstandard_gamma(self):
        from PIL import ImageCms, PngImagePlugin
        m=self.mask('m.png',{(0,0)})
        p=self.root/'profile.png'
        im=Image.new('RGB',(8,8),(255,0,0))
        profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        im.save(p,icc_profile=profile)
        v=observe_image.region_color_observation(p,m,'#FF0000')
        self.assertEqual(v['color_encoding'],'icc_converted_to_srgb')
        self.assertLess(v['target_delta_e76'],1)
        g=self.root/'gamma.png';info=PngImagePlugin.PngInfo()
        info.add(b'gAMA',(100000).to_bytes(4,'big'))
        im.save(g,pnginfo=info)
        with self.assertRaisesRegex(ValueError,'gamma'):
            observe_image.region_color_observation(g,m)

    def test_binary_masks_same_extent_matrix(self):
        import random
        rng=random.Random(20270102)
        for i in range(40):
            whole={(x,y) for x in range(1,7) for y in range(1,7)}
            inner=sorted((x,y) for x,y in whole if 1<x<6 and 1<y<6)
            missing=set(rng.sample(inner,1+i%16))
            t=self.mask('target.png',whole)
            o=self.mask('observed.png',whole-missing)
            protected=self.mask('detail.png',missing)
            r=observe_image.mask_observation(t,o,protected)
            self.assertAlmostEqual(r['retained_fraction'],(36-len(missing))/36)
            self.assertEqual(r['protected_visible_fraction'],0)
            self.assertEqual(observe_image.mask_observation(t,t,protected)['protected_visible_fraction'],1)


    def test_sixteen_bit_png_is_not_silently_reduced(self):
        import struct,zlib
        def chunk(kind,data):
            return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
        f=self.root/'rgb16.png'
        header=struct.pack('>IIBBBBB',1,1,16,2,0,0,0)
        f.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(b'\0'+struct.pack('>HHH',65535,32000,0)))+chunk(b'IEND',b''))
        m=self.mask('m.png',{(0,0)},(1,1))
        with self.assertRaisesRegex(ValueError,'8-bit'):
            observe_image.region_color_observation(f,m)
