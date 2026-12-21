import copy
import math
import unittest
from ds.global_layout_controls import (global_layout_report, validate_global_layout,
    format_global_layout_controls, global_layout_controls_schema, reframe_global_layout)
from ds.layout import reframe_plan, LayoutError


def scene(kind='parallel_lines', **params):
    return {'schema_version':1,'profile':'scene','goal':'单图构图', 'fields': {
        'aspect_ratio': {'status':'specified','value':'3:2'},
        'layout': {'status':'specified','value': {'anchors':[
          {'id':'pair','label':'两位访客','role':'主体','box':[.4,.3,.2,.3]}],
          'controls': {'geometry':[{'id':'main','kind':kind,'box':[.05,.05,.9,.9], **params}]}}}}}


class LayoutGeometryTests(unittest.TestCase):
    def report(self, s): return global_layout_report(s)['geometry_guides']
    def test_six_selectable_shapes_and_projection(self):
        for kind in ('parallel_lines','nested_arches','golden_triangle','golden_spiral','root_two','asymmetric_cross'):
            with self.subTest(kind=kind):
                s=scene(kind)
                self.assertEqual(validate_global_layout(s), [])
                guides=self.report(s)
                self.assertEqual(guides[0]['kind'],kind)
                self.assertTrue(guides[0]['paths'])
                self.assertTrue(format_global_layout_controls(s))
                self.assertEqual(global_layout_report(s)['actual_image'],'not_inspected')
    def test_parallel_lines_have_physical_parallel_vectors(self):
        s=scene(count=5,angle_deg=35,spacing=.12)
        self.assertEqual(validate_global_layout(s),[])
        paths=self.report(s)[0]['paths']
        self.assertEqual(len(paths),5)
        vectors=[((p[-1][0]-p[0][0])*1.5,p[-1][1]-p[0][1]) for p in paths]
        for a,b in zip(vectors,vectors[1:]):
            self.assertAlmostEqual(a[0]*b[1]-a[1]*b[0],0,places=9)
    def test_golden_triangle_feet_are_perpendicular_in_frame_metric(self):
        paths=self.report(scene('golden_triangle'))[0]['paths']
        a,b=paths[0]
        d=[(b[0]-a[0])*1.5,b[1]-a[1]]
        for p,q in paths[1:]:
            v=[(q[0]-p[0])*1.5,q[1]-p[1]]
            self.assertAlmostEqual(d[0]*v[0]+d[1]*v[1],0,places=9)
    def test_spiral_quarter_turn_radii_follow_golden_decay(self):
        s=scene('golden_spiral',turns=2)
        r=self.report(s)[0]; p=r['paths'][0]; c=r['center']
        dist=lambda q: math.hypot((q[0]-c[0])*1.5,q[1]-c[1])
        self.assertAlmostEqual(dist(p[12])/dist(p[0]),(math.sqrt(5)-1)/2,places=8)
    def test_root_two_has_correct_physical_ratio_and_halves(self):
        r=self.report(scene('root_two',levels=3))[0]
        p=r['paths'][0]
        self.assertAlmostEqual((p[1][0]-p[0][0])*1.5/(p[2][1]-p[1][1]),math.sqrt(2),places=8)
        self.assertEqual(len(r['paths']),8)
    def test_no_mutation(self):
        s=scene(); old=copy.deepcopy(s)
        validate_global_layout(s); self.report(s); format_global_layout_controls(s)
        self.assertEqual(s,old)
    def test_invalid_bounds_numbers_unknown_keys_and_ids(self):
        cases=[{'box':[0,0,2,1]},{'angle_deg':float('nan')},{'count':True},{'count':99},
               {'unknown':1},{'id':'Bad ID'},{'spacing':-1},{'kind':'video-pan'}, {'box':[0,0,0,.5]}]
        for patch in cases:
            with self.subTest(patch=patch): self.assertTrue(validate_global_layout(scene(**patch)))
    def test_rejects_non_applicable_params_and_bad_structures(self):
        for k,p in [('root_two',{'turns':2}),('nested_arches',{'shrink':1}),('golden_spiral',{'turns':10}),
                    ('asymmetric_cross',{'weights':[1,1,1,1]}),('asymmetric_cross',{'at':[1.1,.5]})]:
            with self.subTest(k=k,p=p): self.assertTrue(validate_global_layout(scene(k,**p)))
        for v in (None,{},'triangle',[None]):
            s=scene();s['fields']['layout']['value']['controls']['geometry']=v
            self.assertTrue(validate_global_layout(s))
    def test_missing_ratio_and_duplicate_geometry_rejected(self):
        s=scene(); del s['fields']['aspect_ratio']; self.assertTrue(validate_global_layout(s))
        s=scene();s['fields']['layout']['value']['controls']['geometry']*=2
        self.assertTrue(validate_global_layout(s))
    def test_schema_exposes_geometry_options(self):
        self.assertIn('kinds',global_layout_controls_schema()['geometry_guides'])
    def test_reframe_does_not_silently_rewrite_authored_guides(self):
        with self.assertRaises(LayoutError): reframe_global_layout(scene(),'9:16',reframe_plan)

class LayoutGeometryBoundaryTests(unittest.TestCase):
    def test_tiny_boxes_are_rejected_before_geometric_math(self):
        s=scene('golden_triangle',box=[0,0,1e-200,1e-200])
        self.assertTrue(validate_global_layout(s))
    def test_all_guides_remain_in_authored_region(self):
        for ratio in ('1:1','9:16','16:9'):
            for kind in ('parallel_lines','nested_arches','golden_triangle','golden_spiral','root_two','asymmetric_cross'):
                with self.subTest(ratio=ratio,kind=kind):
                    s=scene(kind);s['fields']['aspect_ratio']['value']=ratio
                    self.assertEqual(validate_global_layout(s),[])
                    for path in global_layout_report(s)['geometry_guides'][0]['paths']:
                        for x,y in path:
                            self.assertTrue(.05-1e-9<=x<=.95+1e-9)
                            self.assertTrue(.05-1e-9<=y<=.95+1e-9)

class GeometryMalformedTests(unittest.TestCase):
    def test_huge_json_integer_is_error_not_overflow(self):
        for key in ('count','angle_deg','spacing'):
            self.assertTrue(validate_global_layout(scene(**{key:10**1000})))
