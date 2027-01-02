"""Authored image-plane and exposure facts; no rendered-pixel claims."""
import copy
import json
import unittest

from ds.decision_engine import design, validate, validate_report


def region(rid, role='support', **kw):
    return {'id':rid, 'role':role, **kw}


def result(identity, regions, scope='frame', constraints=None, **relations):
    brief={'techniques':[{'id':identity,'scope':scope}] if identity else [],
           'relations':{'regions':regions, **relations}}
    if constraints is not None:
        brief['constraints']=constraints
    out=design(brief)
    json.dumps(out,allow_nan=False)
    if out['options']:
        plan=out['options'][0]
        assert plan['author_brief']==brief
        assert validate(plan)['status']==out['status']
        assert validate_report(out)['status']==out['status']
    return out


def receipt(out):
    return out['options'][0]['technique_receipts'][0]['status']


class SharedImageMarks(unittest.TestCase):
    def test_mark_is_authored_imaging_not_material_texture(self):
        mark={'kind':'dot','period':.015,'coverage':.3}
        rs=[region('A','primary',finish={'mark':mark},surface={'texture':False},color={'hex':'#ff0000','area':.1})]
        out=result(None,rs)
        self.assertNotEqual(out['status'],'invalid')
        self.assertEqual(out['options'][0]['relations']['precision']['finish']['regions']['A']['mark'],mark)

    def test_bad_mark_values_fail_schema(self):
        for mark in ({'kind':'dot','period':0,'coverage':.1},
                     {'kind':'line','period':.1,'coverage':1.1},
                     {'kind':'bad','period':.1,'coverage':.1},
                     {'kind':'dot','period':.1,'coverage':.1,'unknown':True}):
            with self.subTest(mark=mark):
                self.assertEqual(result(None,[region('A','primary',finish={'mark':mark})])['status'],'invalid')

    def test_micro_units_are_scoped_and_exclude_zero(self):
        from ds.finish_motion import micro_units
        from ds.visual_relations import bind_scene
        mark=lambda kind,coverage:{'kind':kind,'period':.01,'coverage':coverage}
        rs=[region('A','primary',finish={'mark':mark('dot',.5)},color={'hex':'#aaff00','area':.4}),
            region('B',finish={'mark':mark('line',.4)},color={'hex':'#ffaa00','area':.2}),
            region('C',finish={'mark':mark('dot',0)},color={'hex':'#aaff00'}),
            region('D',finish={'mark':mark('dot',.4)},color={'hex':'#aabb00','area':0})]
        facts=bind_scene({'relations':{'regions':rs}})
        row={'id':'film-grain','scope':{'kind':'frame','ids':[]}}
        self.assertEqual([r['region'] for r in micro_units(facts,{'geometry':{'canvas_aspect':9/16}},row)],['A'])
        self.assertEqual([r['region'] for r in micro_units(facts,{'geometry':{'canvas_aspect':9/16}},row,kinds=('dot','line','grid'))],['A','B'])
        row['scope']={'kind':'region','ids':['B']}
        self.assertEqual(micro_units(facts,{'geometry':{'canvas_aspect':9/16}},row),[])


def layer(source, operation='over', opacity=1, coverage=1, **kw):
    return {'source':source,'operation':operation,'opacity':opacity,'coverage':coverage,**kw}


def spread(origin, **kw):
    return {'source':{'region':'B'},'origin':origin,'weight':.7,**kw}


class FinishMechanisms(unittest.TestCase):
    def check_case(self,identity, rs, change, **relations):
        self.assertEqual(receipt(result(identity,rs,**relations)),'bound',identity)
        negative=copy.deepcopy(rs)
        change(negative)
        self.assertEqual(receipt(result(identity,negative,**relations)),'conditional',identity)

    def test_optical_spread_distinguishes_sources_geometry_and_nonzero(self):
        for identity, positive, negative in (
                ('highlight-bloom',spread('diffusion',radius=.03),spread('diffusion')),
                ('halation',spread('film-base',radius=.03),spread('diffusion',radius=.03)),
                ('lens-ghost',spread('lens-reflection',offsets=[[.15,.1]]),spread('lens-reflection',offsets=[[0,0]])),
                ('diffraction-star',spread('aperture',radius=.03,rays_deg=[0,45,180,225]),
                    spread('aperture',radius=.03,rays_deg=[0,360]))):
            with self.subTest(identity=identity):
                rs=[region('A','primary',finish={'spread':[positive]}),
                    region('B',finish={'input_value':.9}),region('U')]
                self.check_case(identity,rs,lambda r:r[0]['finish'].update(spread=[negative]))
                self.assertEqual(receipt(result(identity,rs,scope={'region':'U'})),'conditional')
                rs[0]['finish']['spread'][0]['weight']=0
                self.assertEqual(receipt(result(identity,rs)),'conditional')
                rs[0]['finish']['spread'][0]['weight']=1
                rs[1]['finish']['input_value']=0
                self.assertEqual(receipt(result(identity,rs)),'conditional')

    def test_existing_local_glow_and_visible_active_emitter(self):
        rs=[region('A','primary',finish={'glow':.5})]
        light={'id':'L','role':'practical','emitter':'A','strength':1}
        self.assertEqual(receipt(result('highlight-bloom',rs,lights=[light])),'bound')
        light['strength']=0
        self.assertEqual(receipt(result('highlight-bloom',rs,lights=[light])),'conditional')

    def test_vignette_field_has_explicit_spatial_change(self):
        rs=[region('A','primary')]
        falloff={'center':[.3,.4],'center_gain':1,'edge_gain':.5}
        self.assertEqual(receipt(result('vignette',rs,tone={'falloff':falloff})),'bound')
        falloff['edge_gain']=1
        self.assertEqual(receipt(result('vignette',rs,tone={'falloff':falloff})),'conditional')
        falloff['edge_gain']=1.5 # inverse vignette is a deliberate image-plane effect
        self.assertEqual(receipt(result('vignette',rs,tone={'falloff':falloff})),'bound')

    def test_channel_displacement_requires_differing_channel_positions(self):
        rs=[region('A','primary',finish={'channel_offsets':{'r':[.01,0],'g':[0,0]}})]
        self.check_case('channel-displacement',rs,lambda r:r[0]['finish']['channel_offsets'].update(g=[.01,0]))

    def test_step_curve_is_discrete_and_local_curve_takes_precedence(self):
        rs=[region('A','primary',finish={'input_value':.49}),region('B',finish={'input_value':.5}),
            region('C',finish={'input_value':.5,'curve':[[0,0],[1,1]]})]
        tone={'curve':[[0,0],[.5,.7],[1,1]],'curve_mode':'step'}
        out=result('posterize',rs,tone=tone)
        self.assertEqual(receipt(out),'bound')
        finish=out['options'][0]['relations']['precision']['finish']['regions']
        self.assertEqual([finish[r]['tone_curve_sample'] for r in 'ABC'],[0,.7,.5])
        self.assertEqual(receipt(result('posterize',rs,scope={'region':'C'},tone=tone)),'conditional')
        tone['curve_mode']='linear'
        self.assertEqual(receipt(result('posterize',rs,tone=tone)),'conditional')

    def test_mark_tones_are_not_grain_or_linework(self):
        for identity, mark in (
                ('screen-tone',{'kind':'dot','period':.02,'coverage':.4}),
                ('hatching',{'kind':'line','period':.02,'coverage':.4,'angle_deg':45}),
                ('pixel-grid',{'kind':'grid','period':.02,'coverage':1})):
            with self.subTest(identity=identity):
                rs=[region('A','primary',finish={'mark':mark,'input_value':.6}),region('B')]
                self.check_case(identity,rs,lambda r:r[0]['finish']['mark'].update(coverage=0))
                self.assertEqual(receipt(result(identity,rs,scope={'region':'B'})),'conditional')
                rs[0]['finish'].pop('mark')
                rs[0]['surface']={'texture':True,'texture_period_mm':.02}
                self.assertEqual(receipt(result(identity,rs)),'conditional')

    def test_layer_composition_uses_ordered_active_image_sources(self):
        for identity,layers,negative in (
            ('image-overlay',[layer('B'),layer('C',opacity=.4)],[layer('B'),layer('C',opacity=1)]),
            ('glazing',[layer('B'),layer('C','transmit',.4)],[layer('B'),layer('C','transmit',1)]),
            ('scumbling',[layer('B'),layer('C','deposit',1,.4)],[layer('C'),layer('B','deposit',1,.4)]),
            ('sgraffito',[layer('B'),layer('C'),layer('C','remove',1,.4,path=[[.1,.1],[.3,.2]])],
                        [layer('B'),layer('C'),layer('C','remove',1,.4,path=[[.1,.1],[.1,.1]])]),
            ('frottage',[layer('B','transfer',1,.4)],[layer('C','transfer',1,.4)]),
            ('moire',[layer('B'),layer('C',opacity=.5)],[layer('B'),layer('C',opacity=1)])):
            with self.subTest(identity=identity):
                rs=[region('A','primary',finish={'layer_stack':layers}),
                    region('B',finish={'input_value':.2,'mark':{'kind':'line','period':.02,'coverage':.3,'angle_deg':0}},
                           surface={'texture':True}),
                    region('C',finish={'input_value':.7,'mark':{'kind':'line','period':.021,'coverage':.3,'angle_deg':0}})]
                self.check_case(identity,rs,lambda r:r[0]['finish'].update(layer_stack=negative))
                self.assertEqual(receipt(result(identity,rs,scope={'region':'B'})),'conditional')
                rs[0]['finish']['layer_stack'][0]['opacity']=0
                self.assertEqual(receipt(result(identity,rs)),'conditional')

    def test_moire_needs_different_periodic_sources_not_two_identical_screens(self):
        mark={'kind':'grid','period':.01,'coverage':.5,'angle_deg':0}
        rs=[region('A','primary',finish={'layer_stack':[layer('B'),layer('C',opacity=.4)]}),
            region('B',finish={'mark':copy.deepcopy(mark)}),region('C',finish={'mark':copy.deepcopy(mark)})]
        self.assertEqual(receipt(result('moire',rs)),'conditional')
        rs[2]['finish']['mark']['angle_deg']=90
        self.assertEqual(receipt(result('moire',rs)),'conditional')
        rs[2]['finish']['mark']['angle_deg']=30
        self.assertEqual(receipt(result('moire',rs)),'bound')

    def test_finish_sources_must_exist_even_when_zero(self):
        for finish in ({'spread':[{'origin':'diffusion','source':{'region':'missing'},'weight':0,'radius':.1}]},
                       {'layer_stack':[layer('missing',opacity=0)]}):
            self.assertEqual(result(None,[region('A','primary',finish=finish)])['status'],'invalid')

    def test_opaque_later_layer_blocks_earlier_overlay_evidence(self):
        rs=[region('A','primary',finish={'layer_stack':[layer('B'),layer('C',opacity=.4),layer('D')]}),
            region('B'),region('C'),region('D')]
        self.assertEqual(receipt(result('image-overlay',rs)),'conditional')
        rs[0]['finish']['layer_stack'][-1]['coverage']=0
        self.assertEqual(receipt(result('image-overlay',rs)),'bound')

    def test_image_channel_and_global_falloff_do_not_claim_unselected_region(self):
        rs=[region('A','primary'),region('B')]
        tone={'channel_offsets':{'r':[.1,0],'g':[0,0]}}
        self.assertEqual(receipt(result('channel-displacement',rs,tone=tone)),'bound')
        self.assertEqual(receipt(result('channel-displacement',rs,scope={'region':'B'},tone=tone)),'conditional')

    def test_absent_facts_are_conditional_not_bound(self):
        for identity in ('highlight-bloom','halation','lens-ghost','diffraction-star','vignette',
                         'channel-displacement','posterize','screen-tone','hatching','pixel-grid',
                         'image-overlay','glazing','scumbling','sgraffito','frottage','moire'):
            with self.subTest(identity=identity):
                self.assertEqual(receipt(result(identity,[region('A','primary')])),'conditional')


class MotionMechanisms(unittest.TestCase):
    def moving(self):
        return [region('A','primary',box=[.2,.2,.2,.3],motion={'path':[[.3,.35],[.7,.35]],'interval_s':1}),
                region('S',box=[.1,.1,.1,.1],motion={'path':[[.15,.15],[.15,.15]],'interval_s':1})]

    def test_flash_drag_requires_continuous_and_discrete_exposure_on_actual_move(self):
        rs=self.moving()
        exp={'duration_s':1,'sampling':{'continuous_weight':.4,'pulses':[{'time_s':1,'weight':1}]}}
        out=result('flash-drag',rs,exposure=exp)
        self.assertEqual(receipt(out),'bound')
        motion=out['options'][0]['relations']['precision']['motion']['A']
        self.assertAlmostEqual(motion['exposure_samples'][0]['relative_offset'][0],.4)
        self.assertEqual(motion['exposure_samples'][0]['relative_offset'][1],0)
        exp['sampling']['pulses'][0]['time_s']=0
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'bound')
        self.assertEqual(receipt(result('flash-drag',rs,scope={'region':'S'},exposure=exp)),'conditional')
        exp['sampling']['continuous_weight']=0
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'conditional')
        exp['sampling']['continuous_weight']=1
        exp['sampling']['pulses'][0]['time_s']=1.5
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'conditional')
        exp['sampling']['pulses'][0]['time_s']=.5
        exp.update(interval_s=1,camera_path=[[0,0],[.4,0]])
        self.assertEqual(receipt(result('flash-drag',rs,scope={'region':'A'},exposure=exp)),'conditional')

    def test_strobe_distinct_samples_and_actual_illumination_scope(self):
        rs=self.moving()
        exp={'duration_s':1,'sampling':{'pulses':[{'time_s':0,'weight':1,'light':'L'},
                                                {'time_s':.5,'weight':1,'light':'L'}]}}
        light={'id':'L','role':'fill','strength':1,'effects':[{'region':'A','kind':'diffuse','strength':1}]}
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'bound')
        light['effects'][0]['region']='S'
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'conditional')
        light['effects'][0]['region']='A'
        exp['sampling']['pulses'][1]['time_s']=0
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'conditional')
        exp['sampling']['pulses'][1]['time_s']=.5
        exp['sampling']['pulses'][1]['weight']=0
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'conditional')

    def test_zoom_burst_needs_actual_exposed_scaling_and_geometry(self):
        rs=self.moving()
        exp={'duration_s':1,'interval_s':1,'transform':{'center':[.3,.35],'scales':[1,1,2]}}
        self.assertEqual(receipt(result('zoom-burst',rs,exposure=exp)),'bound')
        exp['duration_s']=.25
        self.assertEqual(receipt(result('zoom-burst',rs,exposure=exp)),'conditional')
        exp['duration_s']=1
        self.assertEqual(receipt(result('zoom-burst',[region('A','primary',anchor=[.3,.35])],exposure=exp)),'conditional')
        self.assertEqual(receipt(result('zoom-burst',[region('A','primary',anchor=[.4,.35])],exposure=exp)),'bound')
        exp['transform']['scales']=[1,1]
        self.assertEqual(receipt(result('zoom-burst',rs,exposure=exp)),'conditional')

    def test_local_rotation_works_with_fixed_centroid_and_camera_can_cancel(self):
        rs=[region('A','primary',box=[.2,.2,.2,.2],motion={'interval_s':1,'transform':{'center':[.3,.3],'angles_deg':[0,360]}}),region('S')]
        exp={'duration_s':1}
        self.assertEqual(receipt(result('rotation-blur',rs,exposure=exp)),'bound')
        self.assertEqual(receipt(result('rotation-blur',rs,scope={'region':'S'},exposure=exp)),'conditional')
        exp.update(interval_s=1,transform={'center':[.3,.3],'angles_deg':[0,-180,-360]})
        self.assertEqual(receipt(result('rotation-blur',rs,scope={'region':'A'},exposure=exp)),'conditional')
        exp['transform']['angles_deg']=[0,-180,0]
        self.assertEqual(receipt(result('rotation-blur',rs,scope={'region':'A'},exposure=exp)),'bound')
        exp['duration_s']=.25
        self.assertEqual(receipt(result('rotation-blur',rs,scope={'region':'A'},exposure=exp)),'conditional')

    def test_scan_time_uses_rows_in_actual_moving_region(self):
        rs=self.moving()
        exp={'duration_s':1,'scan':{'axis':'y','span_s':.8}}
        out=result('scan-time',rs,exposure=exp)
        self.assertEqual(receipt(out),'bound')
        self.assertEqual(receipt(result('scan-time',rs,scope={'region':'S'},exposure=exp)),'conditional')
        rs[0]['motion']['path']=[[.3,.35],[.3,.35],[.7,.35]]
        self.assertEqual(receipt(result('scan-time',rs,exposure=exp)),'conditional') # rows sampled in stationary segment
        exp['scan']['reverse']=True
        self.assertEqual(receipt(result('scan-time',rs,exposure=exp)),'bound')
        exp['scan']['span_s']=0
        self.assertEqual(receipt(result('scan-time',rs,exposure=exp)),'conditional')

    def test_motion_marks_are_independent_of_physical_capture(self):
        rs=[region('A','primary',motion={'glyphs':[{'operation':'stroke','path':[[.2,.3],[.5,.4]],'width':.01}]}),region('S')]
        self.assertEqual(receipt(result('motion-lines',rs)),'bound')
        self.assertEqual(receipt(result('motion-lines',rs,scope={'region':'S'})),'conditional')
        self.assertEqual(receipt(result('directional-blur',rs)),'conditional')
        rs[0]['motion']['glyphs'][0]['path']=[[.2,.3],[.2,.3]]
        self.assertEqual(receipt(result('motion-lines',rs)),'conditional')
        rs[0]['motion']['glyphs']=[{'operation':'stretch','path':[[.2,.3],[.5,.4]],'scale':[2,.5]}]
        self.assertEqual(receipt(result('smear-drawing',rs)),'bound')
        rs[0]['motion']['glyphs'][0]['scale']=[2,2]
        self.assertEqual(receipt(result('smear-drawing',rs)),'conditional')

    def test_motion_extension_full_exposure_distance_retains_closed_path(self):
        rs=[region('A','primary',motion={'path':[[.2,.2],[.8,.2],[.2,.2]],'interval_s':1})]
        out=result('long-exposure',rs,exposure={'duration_s':1})
        motion=out['options'][0]['relations']['precision']['motion']['A']
        self.assertEqual(motion['relative_blur_vector'],[0,0])
        self.assertAlmostEqual(motion['exposure_path_length_frame_widths'],1.2)

    def test_absent_motion_facts_and_unknown_light_are_not_bound(self):
        for identity in ('flash-drag','stroboscopic','zoom-burst','rotation-blur','scan-time','motion-lines','smear-drawing'):
            self.assertEqual(receipt(result(identity,[region('A','primary')])),'conditional')
        exp={'duration_s':1,'sampling':{'pulses':[{'time_s':.1,'weight':0,'light':'missing'}]}}
        self.assertEqual(result(None,self.moving(),exposure=exp)['status'],'invalid')


class ExistingDepthExtensions(unittest.TestCase):
    def test_local_curve_mode_may_reuse_global_curve_without_changing_other_regions(self):
        rs=[region('A','primary',finish={'input_value':.4,'curve_mode':'step'}),
            region('B',finish={'input_value':.4}),region('C',finish={'input_value':.4,'curve':[[0,1],[1,0]]})]
        out=result('posterize',rs,scope={'region':'A'},tone={'curve':[[0,0],[.5,.8],[1,1]]})
        self.assertEqual(receipt(out),'bound')
        finish=out['options'][0]['relations']['precision']['finish']['regions']
        self.assertEqual([finish[r]['tone_curve_sample'] for r in 'ABC'],[0,.64,.6])

    def test_actual_author_primary_geometry_limits_marks_and_supports_transform(self):
        rs=[region('A','primary',finish={'mark':{'kind':'dot','period':.2,'coverage':.3},'input_value':.5})]
        self.assertEqual(receipt(result('screen-tone',rs,constraints={'primary_box':[.1,.1,.04,.04]})),'conditional')
        self.assertEqual(receipt(result('screen-tone',rs,constraints={'primary_box':[.1,.1,.4,.4]})),'bound')
        rs=[region('A','primary')]
        exp={'duration_s':1,'interval_s':1,'transform':{'center':[.3,.3],'scales':[1,2]}}
        self.assertEqual(receipt(result('zoom-burst',rs,constraints={'primary_box':[.2,.2,.2,.2]},exposure=exp)),'bound')
        self.assertEqual(receipt(result('zoom-burst',rs,constraints={'anchor':[.3,.3]},exposure=exp)),'conditional')

    def test_zero_line_weight_is_not_linework(self):
        rs=[region('A','primary',finish={'line_weight':0})]
        self.assertEqual(receipt(result('linework',rs)),'conditional')
        rs[0]['finish']['line_weight']=1e-300
        self.assertEqual(receipt(result('linework',rs)),'bound')

    def test_moire_cannot_use_screen_period_larger_than_known_source_area(self):
        rs=[region('A','primary',finish={'layer_stack':[layer('B'),layer('C',opacity=.4)]}),
            region('B',box=[.1,.1,.02,.02],finish={'mark':{'kind':'line','period':.5,'coverage':.4}}),
            region('C',box=[.1,.1,.02,.02],finish={'mark':{'kind':'line','period':.6,'coverage':.4}})]
        self.assertEqual(receipt(result('moire',rs)),'conditional')

    def test_weighted_continuous_trail_uses_only_exposed_movement(self):
        rs=[region('A','primary',motion={'path':[[.2,.2],[.2,.2],[.8,.2]],'interval_s':1})]
        exp={'duration_s':1,'sampling':{'continuous_weight':[1,0,0],
                                       'pulses':[{'time_s':1,'weight':1}]}}
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'conditional')
        exp['sampling']['continuous_weight']=[0,0,1]
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'bound')
        exp['sampling']['continuous_weight']=[0,0,0]
        self.assertEqual(receipt(result('flash-drag',rs,exposure=exp)),'conditional')

    def test_synchronized_subregion_relative_motion_is_not_assumed_inertia(self):
        rs=[region('A','primary',motion={'path':[[.2,.2],[.4,.2]],'interval_s':1}),
            region('B',parent='A',motion={'path':[[.3,.3],[.6,.3]],'interval_s':1})]
        out=result(None,rs,exposure={'duration_s':1})
        m=out['options'][0]['relations']['precision']['motion']['B']
        self.assertAlmostEqual(m['parent_relative_displacement'][0],.1)
        self.assertAlmostEqual(m['parent_relative_path_length_frame_widths'],.1)
        rs[1]['motion']['interval_s']=2
        m=result(None,rs,exposure={'duration_s':1})['options'][0]['relations']['precision']['motion']['B']
        self.assertNotIn('parent_relative_displacement',m)


    def test_dot_or_line_pattern_without_tone_target_is_not_tonal_encoding(self):
        for identity,kind in (('screen-tone','dot'),('hatching','line')):
            rs=[region('A','primary',finish={'mark':{'kind':kind,'period':.02,'coverage':.4,'angle_deg':45}})]
            self.assertEqual(receipt(result(identity,rs)),'conditional')
            rs[0]['finish']['input_value']=.5
            self.assertEqual(receipt(result(identity,rs)),'bound')


class CrossReviewF(unittest.TestCase):
    def test_spread_sources_reach_actual_receiver(self):
        for identity,origin,kw in (
                ('highlight-bloom','diffusion',{'radius':.1}),
                ('halation','film-base',{'radius':.1}),
                ('diffraction-star','aperture',{'radius':.1,'rays_deg':[0,90,180,270]})):
            rs=[region('A','primary',box=[.15,.15,.1,.1],finish={'spread':[spread(origin,**kw)]}),
                region('B',anchor=[.2,.2],finish={'input_value':.9})]
            self.assertEqual(receipt(result(identity,rs)),'bound')
            rs[0]['box']=[.7,.7,.1,.1]
            self.assertEqual(receipt(result(identity,rs)),'conditional')
        rs=[region('A','primary',box=[.65,.65,.1,.1],finish={'spread':[spread('lens-reflection',offsets=[[.5,.5]])]}),
            region('B',anchor=[.2,.2],finish={'input_value':.9})]
        self.assertEqual(receipt(result('lens-ghost',rs)),'bound')
        for offset in ([3,0],[.1,0]):
            rs[0]['finish']['spread'][0]['offsets']=[offset]
            self.assertEqual(receipt(result('lens-ghost',rs)),'conditional')
        rs[0]['box']=[.15,.15,.1,.1]
        rs[0]['finish']['spread']=[spread('aperture',radius=.1,rays_deg=[0,180])]
        self.assertEqual(receipt(result('diffraction-star',rs)),'conditional')

    def test_line_period_transverse_and_channel_visibility(self):
        rs=[region('A','primary',box=[.4,.05,.01,.9],finish={
            'mark':{'kind':'line','period':.3,'coverage':.4,'angle_deg':90},'input_value':.5})]
        self.assertEqual(receipt(result('hatching',rs)),'conditional')
        for angle in (0,-1e-320):
            rs[0]['finish']['mark']['angle_deg']=angle
            self.assertEqual(receipt(result('hatching',rs)),'bound')
        rs[0]['finish']={'channel_offsets':{'r':[3,0],'b':[4,0]}}
        self.assertEqual(receipt(result('channel-displacement',rs)),'conditional')
        rs[0]['finish']['channel_offsets']={'r':[.01,0],'b':[0,0]}
        self.assertEqual(receipt(result('channel-displacement',rs)),'bound')

    def test_layer_overlap_is_not_assumed_from_shared_receiving_domain(self):
        for ident,operation in (('image-overlay','over'),('glazing','transmit'),
                                ('moire','over'),('scumbling','deposit')):
            rs=[region('A','primary',finish={'layer_stack':[layer('B',coverage=.25),
                               layer('C',operation,opacity=.4,coverage=.25)]}),
                region('B',finish={'input_value':.2,'mark':{'kind':'line','period':.02,'coverage':.4,'angle_deg':0}}),
                region('C',finish={'input_value':.9,'mark':{'kind':'line','period':.03,'coverage':.4,'angle_deg':0}})]
            self.assertEqual(receipt(result(ident,rs)),'conditional')
            for l in rs[0]['finish']['layer_stack']:l['coverage']=.75
            self.assertEqual(receipt(result(ident,rs)),'bound')
        rs[0]['finish']['layer_stack']=[layer('B'),layer('C',opacity=.4,coverage=.25),
                                       layer('A',coverage=.75)]
        self.assertEqual(receipt(result('image-overlay',rs)),'conditional')
        rs[0]['finish']['layer_stack'][-1]['coverage']=.1
        self.assertEqual(receipt(result('image-overlay',rs)),'bound')
        rs[0]['finish']['layer_stack']=[layer('B'),layer('C',opacity=.4)]
        rs[0]['box']=[.4,.4,.005,.005]
        self.assertEqual(receipt(result('moire',rs)),'conditional')

    def test_sgraffito_requires_path_and_remaining_upper_layer(self):
        rs=[region('A','primary',box=[.1,.1,.2,.2],finish={
            'layer_stack':[layer('B'),layer('C'),layer('C','remove',coverage=.4,path=[[.8,.8],[.9,.9]])]}),
            region('B'),region('C')]
        self.assertEqual(receipt(result('sgraffito',rs)),'conditional')
        rs[0]['finish']['layer_stack'][-1]['path']=[[0,.2],[.5,.2]]
        self.assertEqual(receipt(result('sgraffito',rs)),'bound')
        rs[0]['finish']['layer_stack'][-1]['coverage']=1
        self.assertEqual(receipt(result('sgraffito',rs)),'conditional')

    def test_transform_and_legacy_blur_require_positive_active_window(self):
        rs=[region('A','primary',box=[.2,.2,.3,.3],motion={'path':[[.2,.2],[.2,.2],[.8,.2]],'interval_s':1,'trail':'continuous'})]
        for ident,key,values in (('zoom-burst','scales',[1,1,2]),('rotation-blur','angles_deg',[0,0,90])):
            exp={'duration_s':1,'interval_s':1,'transform':{'center':[.5,.5],key:values},
                 'sampling':{'continuous_weight':0,'pulses':[{'time_s':.5,'weight':1}]}}
            for tech in (ident,'directional-blur','long-exposure'):
                self.assertEqual(receipt(result(tech,rs,exposure=exp)),'conditional')
            exp['sampling']['continuous_weight']=[1,0,0]
            for tech in (ident,'directional-blur','long-exposure'):
                self.assertEqual(receipt(result(tech,rs,exposure=exp)),'conditional')
            exp['sampling']['continuous_weight']=[0,0,1]
            for tech in (ident,'directional-blur','long-exposure'):
                self.assertEqual(receipt(result(tech,rs,exposure=exp)),'bound')

    def test_known_pulse_tangent_and_local_positive_source(self):
        rs=[region('A','primary',motion={'path':[[.2,.4],[.8,.4]],'interval_s':1},surface={'normal':[0,0,1]})]
        exp={'duration_s':1,'sampling':{'pulses':[{'time_s':0,'weight':1,'light':'L'},{'time_s':1,'weight':1,'light':'L'}]}}
        light={'id':'L','role':'key','azimuth_deg':90,'elevation_deg':0,'strength':1,
               'effects':[{'region':'A','kind':'diffuse','direct':True,'strength':.8}]}
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'conditional')
        light['azimuth_deg']=0;light.pop('strength')
        self.assertEqual(receipt(result('stroboscopic',rs,exposure=exp,lights=[light])),'bound')

    def test_scan_samples_never_exceed_exposure_or_overflow(self):
        rs=[region('A','primary',box=[.2,.5,.2,.5000000005],motion={
            'path':[[.2,.4],[.2,.4],[.8,.4]],'interval_s':2})]
        self.assertEqual(receipt(result('scan-time',rs,exposure={'duration_s':1,'scan':{'axis':'y','span_s':1}})),'conditional')
        maximum=1.7976931348623157e308
        rs[0]['motion']['interval_s']=maximum
        out=result('scan-time',rs,exposure={'duration_s':maximum,'scan':{'axis':'y','span_s':maximum}})
        self.assertEqual(receipt(out),'bound')
        samples=out['options'][0]['relations']['precision']['motion']['A']['scan_samples']
        self.assertLessEqual(max(p['time_s'] for p in samples),maximum)
