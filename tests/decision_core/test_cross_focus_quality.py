"""Independent focal evidence and material-detail integration."""
import json
import unittest

from ds.decision_engine import design, validate_report


def r(rid, **kw):
    return {'id':rid,'role':'primary' if rid=='P' else 'support',**kw}


def s(identity,rid):
    return {'id':identity,'scope':{'region':rid}}


def g(identity,*ids):
    return {'id':identity,'scope':{'regions':list(ids)}}


def b(techniques,regions=(),optics=None,**relations):
    return {'techniques':techniques,'aspect_ratio':'3:2',
            'relations':{'regions':list(regions),'optics':optics or {},**relations}}


class CrossFocusQuality(unittest.TestCase):
    def states(self,q,expected):
        out=design(q)
        json.dumps(out,allow_nan=False)
        self.assertNotEqual(out['status'],'invalid',out)
        p=out['options'][0]
        self.assertEqual(p['author_brief'],q)
        self.assertEqual(validate_report(out)['status'],out['status'])
        self.assertEqual({x['id']:x['status'] for x in p['technique_receipts']},expected)
        return p

    def test_active_base_texture_is_not_negated_by_dormant_band(self):
        p=r('P',surface={'texture':True,'texture_angle_deg':45,'texture_contrast':.8,
                         'texture_bands':[{'period_mm':1,'contrast':0}]})
        ts=[s('macro-detail','P'),s('directional-grain','P')]
        self.states(b(ts,[p]),dict.fromkeys(('macro-detail','directional-grain'),'bound'))
        p['surface']['texture_contrast']=0
        self.states(b(ts,[p]),dict.fromkeys(('macro-detail','directional-grain'),'conditional'))

    def test_only_known_unreadable_material_scale_loses_detail_witness(self):
        p=r('P',space={'distance_m':2},surface={'texture_period_mm':1,'texture_contrast':.8})
        peer=r('B',space={'distance_m':3},surface={'texture_period_mm':1,'texture_contrast':.2})
        ts=[s('macro-detail','P'),'selective-detail']
        opt={'focal_mm':50,'focus_m':10,'f_number':2,'circle_mm':2}
        self.states(b(ts,[p,peer],opt),dict.fromkeys(('macro-detail','selective-detail'),'conditional'))
        p['surface']['texture_bands']=[{'period_mm':100,'contrast':.8}]
        peer['surface']['texture_bands']=[{'period_mm':100,'contrast':.2}]
        self.states(b(ts,[p,peer],opt),{'macro-detail':'conditional','selective-detail':'bound'})
        for region in (p,peer):region['surface'].pop('texture_bands')
        opt['focus_m']=2
        self.states(b(ts,[p,peer],opt),dict.fromkeys(('macro-detail','selective-detail'),'bound'))
        self.states(b(ts,[p,peer]),dict.fromkeys(('macro-detail','selective-detail'),'bound'))

    def test_author_core_and_minimum_blur_axis_share_period_resolution(self):
        p=r('P',space={'distance_m':2},surface={'texture_period_mm':.5,'texture_contrast':.7})
        peer=r('B',surface={'texture_period_mm':.5,'texture_contrast':.2})
        ts=[s('macro-detail','P'),'selective-detail']
        opt={'focal_mm':50,'focus_m':2,'f_number':2,'circle_mm':1}
        for f,expected in (
            ({'blur_axes_mm':[.1,.1]},'conditional'),
            ({'blur_axes_mm':[.001,.001]},'bound'),
            ({'blur_axes_mm':[.001,.1]},'bound'),
            ({'blur_core_halo_mm':[.1,.2]},'conditional'),
            ({'blur_core_halo_mm':[.001,.2]},'bound'),
        ):
            with self.subTest(f=f):
                p['focus_detail']=f
                self.states(b(ts,[p,peer],opt),dict.fromkeys(('macro-detail','selective-detail'),expected))

    def test_explicit_image_plane_scale_needs_matching_sensor_and_frame(self):
        rows=[r('P',surface={'texture_period_frame':.0005,'texture_contrast':.7},focus_detail={'blur_axes_mm':[.1,.1]})]
        t=[s('macro-detail','P')]
        for opt in ({'sensor_mm':[36,24],'focal_mm':50,'circle_mm':1},{'sensor_mm':[36,24]}):
            with self.subTest(opt=opt):
                self.states(b(t,rows,opt),{'macro-detail':'conditional'})
        self.states(b(t,rows,{'sensor_mm':[24,36]}),{'macro-detail':'bound'})
        rows[0]['focus_detail']['blur_axes_mm']=[.001,.1]
        self.states(b(t,rows,{'sensor_mm':[36,24]}),{'macro-detail':'bound'})

    def test_relative_authored_axis_diameters_and_cores_are_not_unknown(self):
        for field,wide,narrow in (('blur_axes_mm',[.08,.08],[.01,.01]),
                                  ('blur_core_halo_mm',[.08,.2],[.01,.2])):
            with self.subTest(field=field):
                rows=[r('P',focus_detail={field:wide}),r('B',focus_detail={field:narrow})]
                self.states(b(['selective-focus'],rows),{'selective-focus':'conditional'})
                rows[1]['focus_detail'][field]=wide
                self.states(b(['selective-focus'],rows),{'selective-focus':'conditional'})
                rows[0]['focus_detail'][field]=narrow
                self.states(b(['selective-focus'],rows),{'selective-focus':'bound'})
        # Crossed principal blur extents are not comparable scalar blur.
        rows=[r('P',focus_detail={'blur_axes_mm':[.01,.1]}),r('B',focus_detail={'blur_axes_mm':[.03,.05]})]
        self.states(b(['selective-focus'],rows),{'selective-focus':'bound'})

    def test_relative_blur_compares_actual_orientation_and_same_view(self):
        rows=[r('P',focus_detail={'blur_axes_mm':[.04,.09],'blur_angle_deg':0}),
              r('B',focus_detail={'blur_axes_mm':[.01,.08],'blur_angle_deg':0})]
        self.states(b(['selective-focus'],rows),{'selective-focus':'conditional'})
        rows[0]['focus_detail']['blur_angle_deg']=90
        self.states(b(['selective-focus'],rows),{'selective-focus':'bound'}) # crossed directions
        rows[0]['focus_detail']={'blur_axes_mm':[.1,.2],'blur_angle_deg':45}
        self.states(b(['selective-focus'],rows),{'selective-focus':'conditional'})
        view={'origin_m':[0,0,0],'forward':[0,0,1],'up':[0,1,0],'projection':'perspective'}
        rows[0]['space']={'view_id':'L'};rows[1]['space']={'view_id':'R'}
        self.states(b(['selective-focus'],rows,{'views':{'L':view,'R':view}}),{'selective-focus':'bound'})

    def test_unknown_generic_and_different_optical_distance_are_not_known_complete_loss(self):
        p=r('P',space={'distance_m':2,'detail_retention':.8},
              surface={'texture':True,'texture_contrast':.8,'texture_bands':[{'period_mm':1,'contrast':.8}]})
        peer=r('B',space={'detail_retention':.2},surface={'texture':True,'texture_contrast':.2})
        opt={'focal_mm':50,'focus_m':10,'f_number':2,'circle_mm':2}
        t=[s('macro-detail','P'),'selective-detail']
        self.states(b(t,[p,peer],opt),{'macro-detail':'conditional','selective-detail':'bound'})
        p['focus_detail']={'optical_distance_m':8}
        self.states(b(t,[p,peer],opt),{'macro-detail':'bound','selective-detail':'bound'})

    def test_global_scope_cannot_be_bound_when_local_targets_cover_it(self):
        rows=[r('P',focus='soft'),r('B',focus='sharp')]
        self.states(b(['selective-focus',g('deep-focus','P')],rows),
                    {'selective-focus':'conditional','deep-focus':'conditional'})
        self.states(b(['deep-focus',g('selective-focus','P','B')],rows),
                    {'selective-focus':'conditional','deep-focus':'conditional'})
        self.states(b(['layered-focus'],[r('P',focus='sharp')]),{'layered-focus':'conditional'})
        rows[0]['focus']='sharp'
        self.states(b(['selective-focus',g('deep-focus','B')],rows),
                    {'selective-focus':'bound','deep-focus':'bound'})
        for identity in ('selective-focus','deep-focus','layered-focus'):
            self.states(b([identity]),{identity:'bound'})

    def test_same_rank_focus_cannot_confirm_opposed_known_orderings(self):
        rows=[r('P'),r('A',space={'distance_m':8},focus_detail={'sharpness':.9}),
              r('B',space={'distance_m':2},focus_detail={'sharpness':.2})]
        t=[g('layered-focus','A','B')]
        opt={'focal_mm':50,'focus_m':2,'f_number':2,'circle_mm':1}
        self.states(b(t,rows,opt),{'layered-focus':'conditional'})
        rows[1]['space']['distance_m']=2;rows[2]['space']['distance_m']=8
        self.states(b(t,rows,opt),{'layered-focus':'bound'})


if __name__=='__main__':
    unittest.main()
