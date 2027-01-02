"""Independent cross-review counterexamples: real coverage and active support."""
import unittest

from ds.decision_engine import design,validate_report
from tests.decision_core.test_quality_finish_motion_f import reg,receipt,layer


class FinishCrossReview(unittest.TestCase):
    def test_actual_curve_inheritance_and_exhausted_frame(self):
        curve=[[0,0],[.2,.1],[.5,.5],[.8,.9],[1,1]]
        linear=[[0,0],[1,1]]
        rows=[reg('P','primary',box=[.1,.1,.2,.2])]
        self.assertEqual(receipt('tone-compression',rows,scope={'region':'P'},tone={'curve':curve}),'bound')
        rows[0]['box']=[0,0,1,1];rows[0]['color']={'area':1};rows[0]['finish']={'curve':linear}
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'conditional')
        rows[0]['box']=[0,0,.5,1];rows[0]['color']['area']=.5
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'bound')
        rows.append(reg('B',box=[.5,0,.5,1],color={'area':.5},finish={'curve':linear}))
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'conditional')
        rows[1]['finish'].pop('curve')
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'bound')
        # A bounding box may be larger than the explicitly known color area
        # or closed contour; neither fact may fabricate exhausted support.
        rows=[reg('P','primary',box=[0,0,1,1],color={'area':.4},finish={'curve':linear})]
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'bound')
        rows[0]['color']['area']=1
        rows[0]['contour']=[[0,0],[1,0],[0,1],[0,0]]
        self.assertEqual(receipt('tone-compression',rows,tone={'curve':curve}),'bound')

    def test_gray_lock_can_describe_constant_local_fill_without_hex(self):
        rows=[reg('P','primary',box=[.1,.1,.3,.3],finish={'curve':[[0,.4],[1,.4]]})]
        for lock in ({'color_mode':'achromatic'},{'saturation':0}):
            self.assertEqual(receipt('flat-fill',rows,scope={'region':'P'},constraints=lock),'bound')
        self.assertEqual(receipt('flat-fill',rows,scope={'region':'P'}),'conditional')

    def test_pigment_actual_closed_contour_and_positive_interior_reach(self):
        spread={'spread':[{'source':{'region':'S'},'origin':'pigment-flow','radius':.1,'weight':.5}]}
        rows=[reg('P','primary',contour=[[.23,.23],[.27,.23],[.27,.27],[.23,.27],[.23,.23]],finish=spread),
              reg('S',anchor=[.2,.2],color={'hex':'#000000'})]
        self.assertEqual(receipt('pigment-bleed',rows),'bound')
        # Only tangency to a closed receiver gives no positive area.
        rows[0].pop('contour');rows[0]['box']=[.2,.05,.1,.1];rows[1]['anchor']=[.1,.1]
        self.assertEqual(receipt('pigment-bleed',rows),'conditional')
        rows[0]['box'][0]=.19
        self.assertEqual(receipt('pigment-bleed',rows),'bound')
        # A diagonal triangle's bounding box contains the point, not its actual region.
        rows[0].pop('box');rows[0]['contour']=[[.1,.8],[.8,.8],[.8,.1],[.1,.8]]
        self.assertEqual(receipt('pigment-bleed',rows),'conditional')
        rows[1]['anchor']=[.7,.7]
        self.assertEqual(receipt('pigment-bleed',rows),'bound')

    def test_pigment_load_requires_guaranteed_decimal_overlap(self):
        rows=[reg('P','primary',finish={'layer_stack':[layer('B',coverage=.1),layer('S','transmit',.4,.9)]}),
              reg('Q',finish={'layer_stack':[layer('B',coverage=.1),layer('S','transmit',.8,.9)]}),
              reg('S',color={'hex':'#000000'}),reg('B',color={'hex':'#ffffff'})]
        self.assertEqual(receipt('ink-wash',rows,scope={'regions':['P','Q']}),'conditional')
        for r in rows[:2]:r['finish']['layer_stack'][0]['coverage']=.2
        self.assertEqual(receipt('ink-wash',rows,scope={'regions':['P','Q']}),'bound')

    def test_deposit_path_is_not_replaced_by_unrelated_stroke(self):
        rows=[reg('P','primary',box=[.1,.1,.4,.4],finish={'stroke':'visible','stroke_angle_deg':20,
              'layer_stack':[layer('S','deposit',relief_height_frame_widths=.02,path=[[.7,.7],[.9,.9]])]}),
              reg('S',color={'hex':'#aa7755'})]
        deposit=rows[0]['finish']['layer_stack'][0]
        self.assertEqual(receipt('impasto',rows),'conditional')
        deposit['path']=[[0,.1],[.1,.1]]
        self.assertEqual(receipt('impasto',rows),'conditional')
        deposit['path']=[[.15,.15],[.3,.3]]
        self.assertEqual(receipt('impasto',rows),'bound')
        deposit.pop('path')
        self.assertEqual(receipt('impasto',rows),'bound')
        # A deliberate positive-length deposited edge is still an actual path.
        deposit['path']=[[.1,.1],[.4,.1]]
        self.assertEqual(receipt('impasto',rows),'bound')

    def test_key_area_tie_is_not_majority(self):
        rows=[reg('P','primary',color={'hex':'#101010','area':.1}),reg('A',color={'hex':'#202020','area':.2}),
              reg('Q',color={'hex':'#eeeeee','area':.3})]
        scope={'regions':['P','A','Q']}
        self.assertEqual(receipt('low-key',rows,scope=scope),'conditional')
        self.assertEqual(receipt('high-key',rows,scope=scope),'conditional')
        rows[0]['color']['area']=.2
        self.assertEqual(receipt('low-key',rows,scope=scope),'bound')


class MotionCrossReview(unittest.TestCase):
    def test_panning_requires_known_independent_dominant_background_motion(self):
        rows=[reg('P','primary',layer='near',motion={'path':[[.1,.3],[.9,.3]],'interval_s':1}),
              reg('Q',layer='far',motion={'path':[[.3,.5],[.7,.5]],'interval_s':1})]
        camera={'duration_s':1,'interval_s':1,'camera_path':[[0,0],[.5,0]]}
        self.assertEqual(receipt('panning',rows,exposure=camera),'conditional')
        rows[1]['motion']['path']=[[.3,.5],[.3,.5]]
        self.assertEqual(receipt('panning',rows,exposure=camera),'bound')
        rows[1]['layer']='near'
        self.assertEqual(receipt('panning',rows,exposure=camera),'conditional')
        self.assertEqual(receipt('panning',rows,exposure=camera,links=[{'from':'P','to':'Q','kind':'occludes','coverage':.3}]),'bound')

    def test_isolated_freeze_single_visible_phase_and_explicit_strobe_combination(self):
        rows=[reg('P','primary',motion={'path':[[.2,.3],[.6,.3]],'interval_s':1})]
        exp={'duration_s':1,'sampling':{'continuous_weight':0,'pulses':[{'time_s':.2,'weight':1},{'time_s':.8,'weight':1}]}}
        self.assertEqual(receipt('freeze',rows,exposure=exp),'conditional')
        self.assertEqual(receipt('stroboscopic',rows,exposure=exp),'bound')
        req={'techniques':['freeze','stroboscopic'],'relations':{'regions':rows,'exposure':exp}}
        result=design(req)
        self.assertEqual(result['status'],validate_report(result)['status'])
        self.assertEqual({r['id']:r['status'] for r in result['options'][0]['technique_receipts']},{'freeze':'bound','stroboscopic':'bound'})
        exp['sampling']['pulses'][1]['time_s']=.2
        self.assertEqual(receipt('freeze',rows,exposure=exp),'bound')


if __name__=='__main__':unittest.main()
