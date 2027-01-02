"""Independent scene resolver facts, without the technique compiler."""
import unittest
from ds.visual_relations import bind_scene, resolve_scene


def resolve(brief, overrides=None):
    facts=bind_scene(brief)
    decisions={key:{} for key in ('hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion')}
    decisions['composition']['aspect_ratio']='9:16'
    for axis,row in (overrides or {}).items():decisions[axis].update(row)
    return facts, *resolve_scene(facts,decisions,[]), decisions


class V3SceneFactsTests(unittest.TestCase):
    def test_sparse_graph_keeps_unknown_geometry_and_focus(self):
        f,g,issues,d=resolve({'relations':{'regions':[{'id':'p','role':'primary'}]}})
        assert not f.issues and not issues
        assert g['geometry']['anchor'] is None
        assert g['geometry']['visible_height'] is None
        assert g['geometry']['primary_box'] is None
        assert g['focus_targets']['p']['value']=='unspecified'


    def test_exact_lock_and_same_direction(self):
        anchor=[.520000000001,.5000000000001]
        f,g,issues,d=resolve({'constraints':{'anchor':anchor,'key_azimuth_deg':360,'key_elevation_deg':0},
            'relations':{'lights':[{'id':'k','role':'key','azimuth_deg':0,'elevation_deg':0}]}})
        assert not f.issues
        assert d['composition']['anchor']==anchor
        assert f.constraints['key_azimuth_deg']==360
        assert g['lights'][0]['vector']==[0,0,1]


    def test_occlusion_primary_distance_fallback(self):
        f=bind_scene({'relations':{'optics':{'distance_m':5},'regions':[{'id':'p','role':'primary'},
            {'id':'s','role':'support','space':{'distance_m':2}}],
            'links':[{'from':'p','to':'s','kind':'occludes'}]}})
        assert any(i['code']=='OCCLUSION_DISTANCE_CONFLICT' for i in f.issues)


    def test_inactive_backface_and_split(self):
        b={'relations':{'regions':[{'id':'p','role':'primary','surface':{'reflectance':'mirror','normal':[0,0,1]},
            'focus_detail':{'plane_index':0}},{'id':'s','role':'support','focus_detail':{'plane_index':1}}],
            'optics':{'focus_planes_m':[2,5]},'lights':[{'id':'k','role':'key','azimuth_deg':180,'elevation_deg':0,
            'strength':0,'effects':[{'region':'p','kind':'specular','direct':True}]}]}}
        f,g,issues,d=resolve(b,{'focus':{'focus':'split'}})
        assert not issues
        assert g['illumination']['p'][0]['ideal_mirror_camera_alignment'] is None
        assert g['focus_targets']['p']['value']=='sharp'
        assert g['focus_targets']['s']['value']=='sharp'

    def test_partial_height_still_respects_author_parent_bounds(self):
        b={'constraints':{'visible_height':.6},'relations':{'regions':[
            {'id':'outer','role':'support','box':[.25,.25,.5,.5]},
            {'id':'p','role':'primary','parent':'outer','shape_ratio':1}]}}
        f,g,issues,d=resolve(b)
        assert g['geometry']['anchor'] is None
        assert any(row['code']=='SHAPE_OUT_OF_FRAME' for row in issues)

    def test_active_direct_mirror_on_backface_cannot_illuminate(self):
        b={'relations':{'regions':[{'id':'p','role':'primary','surface':{'reflectance':'mirror','normal':[0,0,1]}}],
            'lights':[{'id':'k','role':'key','azimuth_deg':180,'elevation_deg':0,
            'strength':1,'effects':[{'region':'p','kind':'specular','direct':True}]}]}}
        f,g,issues,d=resolve(b)
        assert any(i['code']=='DIRECT_RECEIVER_BACKFACE' for i in issues)
        assert g['illumination']['p'][0]['ideal_mirror_camera_alignment'] is None

    def test_inactive_key_does_not_compete_with_active_key(self):
        b={'relations':{'lights':[{'id':'inactive','role':'key','azimuth_deg':180,'elevation_deg':0,'strength':0},
            {'id':'active','role':'key','azimuth_deg':0,'elevation_deg':30,'strength':1}]}}
        f,g,issues,d=resolve(b)
        assert not f.issues and not issues
        assert f.constraints['key_azimuth_deg']==0
        assert g['lights'][0]['active'] is False

    def test_independent_key_scopes_and_local_direction(self):
        f=bind_scene({'relations':{'regions':[{'id':'p','role':'primary'}, {'id':'s','role':'support'}],
             'lights':[{'id':'kp','role':'key','effects':[{'region':'p','kind':'diffuse'}]},
                       {'id':'ks','role':'key','azimuth_deg':160,'elevation_deg':25,
                        'effects':[{'region':'s','kind':'diffuse'}]}]}})
        assert not any(i['severity']=='error' for i in f.issues)
        assert 'key_azimuth_deg' not in f.constraints
        decisions={axis:{} for axis in ('hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion')}
        scope={'kind':'light','ids':['kp']}
        decisions['lighting']['local_targets']=[{'role':'key_direction','scope':scope,
                                                  'targets':{'key_azimuth_deg':-45,'key_elevation_deg':45}}]
        g,issues=resolve_scene(f,decisions,[{'id':'rembrandt','scope':scope}])
        assert g['lights'][0]['vector_source']=='technique'
        assert g['lights'][1]['vector_source']=='author'
        assert g['lights'][1]['azimuth_deg']==160
        assert 'key_vector' not in decisions['lighting']

    def test_selected_anchor_reduces_unlocked_extent_before_drifting(self):
        f=bind_scene({'framing':'full','relations':{'regions':[{'id':'p','role':'primary','shape_ratio':1.2}]}})
        decisions={axis:{} for axis in ('hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion')}
        g,issues=resolve_scene(f,decisions,[{'id':'thirds','scope':{'kind':'frame','ids':[]}}])
        assert not issues
        assert abs(g['geometry']['anchor'][0]-2/3)<1e-8
        assert g['geometry']['primary_box'][2]<.7
