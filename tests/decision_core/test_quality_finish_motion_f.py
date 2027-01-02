"""0.26 finish and motion: distinct mechanisms, unchanged scoped soft targets."""
import copy
import json
import unittest

from ds.decision_engine import design,validate,validate_report


def reg(rid,role='support',**kw):
    return {'id':rid,'role':role,**kw}


def run(identity,rs=(),scope='frame',constraints=None,**relations):
    brief={'aspect_ratio':'1:1','techniques':[{'id':identity,'scope':scope}],
           'relations':{'regions':list(rs),**relations}}
    if constraints is not None:brief['constraints']=constraints
    old=copy.deepcopy(brief)
    out=design(brief)
    assert old==brief
    json.dumps(out,allow_nan=False)
    assert out['options'],out
    p=out['options'][0]
    assert p['author_brief']==brief and validate(p)['status']==out['status']==validate_report(out)['status']
    return p


def receipt(*args,**kwargs):
    return run(*args,**kwargs)['technique_receipts'][0]['status']


def layer(source,op='over',opacity=1,coverage=1,**kw):
    return {'source':source,'operation':op,'opacity':opacity,'coverage':coverage,**kw}


class FinishQualityF(unittest.TestCase):
    def test_low_high_key_compare_authored_value_area_and_keep_soft_targets(self):
        rs=[reg('P','primary',color={'hex':'#202020','area':.8}),
            reg('Q',color={'hex':'#eeeeee','area':.2})]
        self.assertEqual(receipt('low-key',rs),'bound')
        self.assertEqual(receipt('high-key',rs),'conditional')
        rs[0]['color']['area']=.2;rs[1]['color']['area']=.8
        self.assertEqual(receipt('low-key',rs),'conditional')
        self.assertEqual(receipt('high-key',rs),'bound')
        p=run('low-key',[reg('P','primary')])
        self.assertEqual(p['technique_receipts'][0]['status'],'conditional')
        self.assertEqual(p['decisions']['finish']['tonal_curve'],'low-key')

    def test_local_key_ignores_unrelated_domain_and_unallocated_area(self):
        rs=[reg('P','primary'),reg('B',parent='P',color={'hex':'#101010','area':.8}),
            reg('C',parent='P',color={'hex':'#eeeeee','area':.2}),
            reg('U',color={'hex':'#ffffff','area':1})]
        self.assertEqual(receipt('low-key',rs,scope={'region':'P'}),'bound')
        self.assertEqual(receipt('low-key',rs,scope={'region':'U'}),'conditional')
        rs[1]['color']['area']=.3;rs[2]['color']['area']=.1 # unallocated .6 could dominate
        self.assertEqual(receipt('low-key',rs,scope={'region':'P'}),'conditional')
        self.assertEqual(receipt('low-key',rs,scope={'regions':['B','C']}),'bound') # explicit selected set only

    def test_film_grain_requires_positive_effective_scoped_strength(self):
        rs=[reg('P','primary',finish={'grain':0}),reg('B',finish={'grain':.5})]
        self.assertEqual(receipt('film-grain',rs,scope={'region':'P'},tone={'grain':.5}),'conditional')
        self.assertEqual(receipt('film-grain',rs,scope={'region':'B'},tone={'grain':0}),'bound')
        self.assertEqual(receipt('film-grain',rs,scope={'region':'B'},constraints={'grain':'none'}),'conditional')
        p=run('film-grain',[]);self.assertEqual(p['decisions']['finish']['grain'],'fine')
        self.assertEqual(p['technique_receipts'][0]['status'],'conditional')

    def test_linework_distinguishes_equal_group_targets_from_local_control(self):
        rs=[reg('P','primary',finish={'line_weight':.5}),reg('Q',finish={'line_weight':.5})]
        self.assertEqual(receipt('linework',rs),'conditional')
        self.assertEqual(receipt('linework',rs,scope={'region':'P'}),'bound')
        rs[1]['finish']['line_weight']=.2
        self.assertEqual(receipt('linework',rs),'bound')

    def test_tone_compression_uses_monotonic_slope_not_cinematic_parameter(self):
        curve=[[0,0],[.2,.1],[.5,.5],[.8,.9],[1,1]]
        self.assertEqual(receipt('tone-compression',tone={'curve':curve}),'bound')
        self.assertEqual(receipt('tone-compression',tone={'curve':[[0,0],[1,1]]}),'conditional')
        self.assertEqual(receipt('tone-compression',tone={'curve':curve,'curve_mode':'step'}),'conditional')
        self.assertEqual(receipt('tone-compression',tone={'curve':[[0,0],[.5,1],[1,0]]}),'conditional')
        self.assertEqual(receipt('cinematic'),'bound')
        rs=[reg('P','primary',finish={'curve':[[0,0],[1,1]]}),reg('B',finish={'curve':curve})]
        self.assertEqual(receipt('tone-compression',rs,scope={'region':'P'}),'conditional')
        self.assertEqual(receipt('tone-compression',rs,scope={'region':'B'}),'bound')

    def test_flat_fill_requires_local_uniform_mapping_and_actual_region(self):
        rs=[reg('P','primary',box=[.1,.1,.3,.3],color={'hex':'#aa8877'},finish={'curve':[[0,.4],[1,.4]]})]
        self.assertEqual(receipt('flat-fill',rs),'bound')
        rs[0]['finish']['curve']=[[0,.4],[1,.5]]
        self.assertEqual(receipt('flat-fill',rs),'conditional')
        self.assertEqual(receipt('flat-graphic',rs),'bound') # old medium parameter, no false mechanism

    def test_ink_wash_distinct_shared_pigment_load_even_dry_and_reserved(self):
        rs=[reg('P','primary',finish={'layer_stack':[layer('base'),layer('pigment','transmit',.4)],
                                      'stroke':'visible','edge_softness':0}),
            reg('Q',finish={'layer_stack':[layer('base'),layer('pigment','transmit',.8)]}),
            reg('base',color={'hex':'#ffffff'}),reg('pigment',color={'hex':'#000000'})]
        p=run('ink-wash',rs,scope={'regions':['P','Q']})
        self.assertEqual(p['technique_receipts'][0]['status'],'bound')
        self.assertIn('painting',str(p['decisions']['finish']['local_targets']))
        rs[1]['finish']['layer_stack'][-1]['opacity']=.4
        self.assertEqual(receipt('ink-wash',rs,scope={'regions':['P','Q']}),'conditional')
        rs[1]['finish']['layer_stack'][-1]['coverage']=0  # actual reserved base
        self.assertEqual(receipt('ink-wash',rs,scope={'regions':['P','Q']}),'bound')
        rs[1]['finish']['layer_stack'].append(layer('pigment')) # later actual full opaque cover
        self.assertEqual(receipt('ink-wash',rs,scope={'regions':['P','Q']}),'conditional')

    def test_pigment_bleed_accepts_black_and_checks_reach_not_optical_glow(self):
        f={'spread':[{'source':{'region':'S'},'origin':'pigment-flow','radius':.1,'weight':.5}]}
        rs=[reg('P','primary',box=[.23,.23,.04,.04],finish=f),
            reg('S',anchor=[.2,.2],color={'hex':'#000000'},finish={'stroke':'visible'})]
        self.assertEqual(receipt('pigment-bleed',rs),'bound')
        self.assertEqual(receipt('pigment-bleed',rs,scope={'region':'S'}),'conditional')
        rs[0]['box']=[.7,.7,.1,.1]
        self.assertEqual(receipt('pigment-bleed',rs),'conditional')
        self.assertEqual(receipt('watercolor',rs),'bound') # retained old medium parameter

    def test_impasto_uses_visible_image_deposit_height_not_entity_relief(self):
        rs=[reg('P','primary',box=[.1,.1,.4,.4],finish={'layer_stack':[layer('S','deposit',
                  relief_height_frame_widths=.015,path=[[.15,.15],[.3,.3]])]}),
            reg('S',color={'hex':'#aaff00'})]
        self.assertEqual(receipt('impasto',rs),'bound')
        rs[0]['finish']['layer_stack'][0]['relief_height_frame_widths']=0
        rs[0]['surface']={'texture':True,'relief_height_mm':2}
        self.assertEqual(receipt('impasto',rs),'conditional')
        rs[0]['finish']['layer_stack'][0]['relief_height_frame_widths']=.015
        rs[0]['finish']['layer_stack'].append(layer('P'))
        self.assertEqual(receipt('impasto',rs),'conditional')

    def test_print_plates_need_distinct_visible_color_sources(self):
        rs=[reg('P','primary',finish={'layer_stack':[layer('B'),layer('C','deposit',1,.4)]}),
            reg('B',color={'hex':'#0055aa'}),reg('C',color={'hex':'#ff8800'})]
        self.assertEqual(receipt('limited-print',rs),'bound')
        rs[2]['color']['hex']='#0055AA'
        self.assertEqual(receipt('limited-print',rs),'conditional')
        rs[2]['color']['hex']='#ff8800'
        rs[0]['finish']['layer_stack'][-1]['coverage']=1
        self.assertEqual(receipt('limited-print',rs),'conditional')

    def test_moire_line_beat_requires_receiving_scale_not_merely_different_frequency(self):
        rs=[reg('P','primary',finish={'layer_stack':[layer('B'),layer('C',opacity=.4)]}),
            reg('B',finish={'mark':{'kind':'line','period':.02,'coverage':.4,'angle_deg':0}}),
            reg('C',finish={'mark':{'kind':'line','period':.020000001,'coverage':.4,'angle_deg':0}})]
        self.assertEqual(receipt('moire',rs),'conditional')
        rs[2]['finish']['mark']['period']=.03
        self.assertEqual(receipt('moire',rs),'bound')


    def test_explicit_known_key_majority_not_erased_by_unrelated_unknown_area(self):
        rs=[reg('P','primary',color={'hex':'#101010','area':.8}),
            reg('B',color={'hex':'#eeeeee','area':.2}),reg('U')]
        self.assertEqual(receipt('low-key',rs),'bound')
        self.assertEqual(receipt('high-key',rs),'conditional')

    def test_frame_grain_not_confirmed_when_all_known_regions_override_to_zero(self):
        rs=[reg('P','primary',finish={'grain':0}),reg('B',finish={'grain':0})]
        self.assertEqual(receipt('film-grain',rs,tone={'grain':.4}),'conditional')
        rs[1]['finish'].pop('grain')
        self.assertEqual(receipt('film-grain',rs,tone={'grain':.4}),'bound')

    def test_curve_that_is_decimal_linear_does_not_become_artistic_compression(self):
        self.assertEqual(receipt('tone-compression',tone={'curve':[[0,0],[.1,.03],[.5,.15],[1,.3]]}),'conditional')

    def test_grid_reference_beat_and_declared_dot_axis_use_receiving_domain(self):
        for kind in ('grid','dot'):
            rs=[reg('P','primary',finish={'layer_stack':[layer('B'),layer('C',opacity=.4)]}),
                reg('B',finish={'mark':{'kind':kind,'period':.02,'coverage':.4,'angle_deg':0}}),
                reg('C',finish={'mark':{'kind':kind,'period':.020000001,'coverage':.4,'angle_deg':0}})]
            self.assertEqual(receipt('moire',rs),'conditional')
            rs[2]['finish']['mark']['angle_deg']=30
            self.assertEqual(receipt('moire',rs),'bound')

    def test_pigment_reference_area_zero_does_not_erase_explicit_source_transfer(self):
        rs=[reg('P','primary',box=[.23,.23,.04,.04],
                finish={'spread':[{'source':{'region':'S'},'origin':'pigment-flow','radius':.1}]}),
            reg('S',anchor=[.2,.2],color={'hex':'#000000','area':0})]
        self.assertEqual(receipt('pigment-bleed',rs),'bound')


class MotionQualityF(unittest.TestCase):
    def moving(self):
        return [reg('P','primary',motion={'path':[[.2,.3],[.6,.3]],'interval_s':1})]

    def test_freeze_needs_actual_active_sharp_phase(self):
        rs=self.moving()
        self.assertEqual(receipt('freeze',rs,exposure={'duration_s':1}),'conditional')
        exp={'duration_s':1,'sampling':{'continuous_weight':0,'pulses':[{'time_s':.5,'weight':1}]}}
        self.assertEqual(receipt('freeze',rs,exposure=exp),'bound')
        rs[0]['motion']['blur']=.4
        self.assertEqual(receipt('freeze',rs,exposure=exp),'conditional')
        rs[0]['motion'].pop('blur')
        self.assertEqual(receipt('freeze',rs),'conditional')
        rs[0]['motion']['path']=[[.2,.3],[.2,.3],[.6,.3]]
        self.assertEqual(receipt('freeze',rs,exposure={'duration_s':.25}),'bound')

    def test_directional_blur_and_trace_are_distinct_exposure_requirements(self):
        rs=self.moving();exp={'duration_s':1}
        self.assertEqual(receipt('directional-blur',rs,exposure=exp),'bound')
        self.assertEqual(receipt('directional-blur',rs),'conditional')
        rs[0]['motion']['blur']=0
        self.assertEqual(receipt('directional-blur',rs,exposure=exp),'conditional')
        rs[0]['motion'].pop('blur')
        rs[0]['motion']['trail']='none'
        self.assertEqual(receipt('directional-blur',rs,exposure=exp),'bound') # no extra line trace, actual smear
        self.assertEqual(receipt('long-exposure',rs,exposure=exp),'conditional')
        rs[0]['motion']['trail']='continuous'
        self.assertEqual(receipt('long-exposure',rs,exposure=exp),'bound')
        self.assertEqual(receipt('long-exposure',rs),'conditional')

    def test_panning_known_background_and_actual_active_reduced_subject_movement(self):
        rs=self.moving();camera={'duration_s':1,'interval_s':1,'camera_path':[[0,0],[.4,0]]}
        self.assertEqual(receipt('panning',rs,exposure=camera),'conditional')
        rs.append(reg('B',motion={'path':[[.5,.5],[.5,.5]],'interval_s':1}))
        self.assertEqual(receipt('panning',rs,exposure=camera),'bound')
        rs[1]['motion']['path']=[[.5,.5],[.9,.5]]
        self.assertEqual(receipt('panning',rs,exposure=camera),'conditional')
        rs[1]['motion']['path']=[[.5,.5],[.5,.5]];rs[1]['parent']='P'
        self.assertEqual(receipt('panning',rs,exposure=camera),'conditional') # an attached detail is not background


    def test_freeze_cannot_ignore_actual_scoped_rotation_during_positive_exposure(self):
        rs=[reg('P','primary',box=[.2,.2,.2,.2],
                motion={'path':[[.2,.3],[.2,.3],[.6,.3]],'interval_s':1,
                        'transform':{'center':[.3,.3],'angles_deg':[0,90]}})]
        self.assertEqual(receipt('freeze',rs,exposure={'duration_s':.25}),'conditional')
