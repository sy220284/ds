"""Projection preserves geometry evidence without pretending to measure generated pixels."""
from copy import deepcopy
import unittest

from ds.semantic_geometry import project_geometry, project_optics


def entry(value, source='shot:portrait-center:auto', **kwargs):
    return dict(value=value, status='specified', source=source, **kwargs)


def anchor(box, role='人物全身', **kwargs):
    return dict(id='figure', subject='a', label=role, role=role, box=box, keep=True, **kwargs)


def scene(anchors, framing='全身', **layout):
    return dict(profile='portrait', fields={
        'framing': entry(framing), 'aspect_ratio': entry('4:5'),
        'subjects.a.action': entry('站立'),
        'layout': entry(dict(anchors=anchors, **layout)),
    })


def prose(value):
    return '；'.join(value['priority'] + value['details'] + value['required_literals'])


def _strict_ratio_scene():
    from ds.intent_planner import plan_intent
    s=plan_intent('一位20岁女性，场景：窗边，服装：白衬衫，面部特写，画幅：4:5，构图：人物偏右，光线：自然光，配色：暖灰，风格：纪实摄影，表情：微笑，看向镜头')['candidates'][0]['scene']
    s['fields']['layout']=entry({'anchors':[anchor([.388,.12,.558,.62],'面部')]},'shot:face-right:auto')
    s['goal']='头部占画高70%，面部占画高62%'
    s['fields']['framing']['value']={'description':'面部特写','subject_visibility':{'a':{'mode':'full'}}}
    return s


class SemanticGeometryTests(unittest.TestCase):
    def test_full_figure_scale_is_not_its_crop_or_golden_ratio(self):
        s = scene([anchor([.3,.1,.4,.618])])
        before = deepcopy(s)
        r = project_geometry(s)
        assert '完整' in prose(r) and '黄金' not in prose(r)
        assert '三分线' not in prose(r) and '%' not in prose(r)
        assert r['trace'][0]['value'] == s['fields']['layout']['value']['anchors'][0]['box']
        assert s == before

    def test_distant_full_and_tiny_face_differ(self):
        full = project_geometry(scene([anchor([.32,.4,.026,.055])], '全身远景'))
        face = project_geometry(scene([anchor([.3,.4,.026,.055], '面部')], '远景'))
        assert '小尺度' in prose(full) and '远景' in prose(full)
        assert '完整人物' not in prose(face) and '面部' in prose(face)
        assert '面部特写' not in prose(face)

    def test_face_right_third_and_partial_crop_have_distinct_semantics(self):
        face = project_geometry(scene([anchor([.5,.12,1/3,.62], '面部')], '面部特写'))
        assert '右侧三分线' in prose(face) and '面部特写' in prose(face)
        assert '完整人物' not in prose(face)
        partial = project_geometry(scene([anchor([.25,.12,.5,.76], '人物大腿以上')], '七分身'))
        assert '七分身' in prose(partial) and '膝关节' in prose(partial)
        assert '脚部' in prose(partial) and '完整人物' not in prose(partial)

    def test_declared_umbrella_does_not_invent_union_box(self):
        s = scene([anchor([.25,.18,.5,.76])])
        s['fields']['subjects.a.action'] = entry('撑透明伞','intent:literal')
        r = project_geometry(s)
        assert '整把伞' in prose(r) and '上方与两侧留空间' in prose(r)
        assert any(t['value'].get('group_box') is None for t in r['trace']
                   if isinstance(t['value'],dict) and 'group_box' in t['value'])

    def test_landmark_foreground_priority_and_safety(self):
        person = anchor([.48,.35,.09,.38], layer='midground')
        landmark = dict(id='tower', label='灯塔', role='地标完整可辨',
                        box=[.28,.16,.1,.48], layer='background', keep=True)
        other = dict(id='cliff', label='山崖', role='地标完整可辨',
                     box=[.8,.2,.1,.3], keep=True)
        s=scene([person, landmark,other], '远景', attention=['tower','figure','cliff'],
                relations=[dict(kind='no_overlap',a='figure',b='tower')],
                safe={'top':.03})
        p=project_geometry(s)
        assert '灯塔' in p['priority'][0] and '轮廓不重叠' in prose(p)
        assert '上方留边' in prose(p) and '山崖' in prose(p)
        assert '左侧三分线' in prose(p)
        assert '右侧三分线' not in prose(p)

    def test_explicit_height_hard_literal_and_structured_backend(self):
        s = scene([anchor([.3,.1,.4,.75])])
        s['goal']='全身，人物占画高75%'
        r=project_geometry(s)
        assert any('75%' in x for x in r['required_literals'])
        assert not project_geometry(s,exact_layout_control=True)['required_literals']
        s['fields']['layout']['locked']=True
        r=project_geometry(s)
        assert any('0.75' in x for x in r['required_literals'])

    def test_declared_reserve_and_unknown_composition_are_not_new_motifs(self):
        s=scene([anchor([.3,.1,.4,.6])], reserved=[dict(id='sky',label='天空',box=[0,0,.25,.8])])
        s['fields']['composition']=entry('不明构图')
        r=project_geometry(s)
        assert '天空' in prose(r) and '留空' in prose(r)
        assert '对角线' not in prose(r) and '黄金' not in prose(r)

    def test_optics_unknown_sensor_does_not_infer_fov_or_dof(self):
        s=scene([])
        s['fields']['camera.lens_mm']=entry(85,'intent:literal')
        s['fields']['camera.aperture']=entry(1.4)
        r=project_optics(s)
        all_text='；'.join([row['cue'] for row in r['rows']]+r['required_literals'])
        assert '长焦' not in all_text and '浅景深' not in all_text
        assert any('85' in text for text in r['required_literals'])

    def test_optics_sensor_pitch_and_shallow_dof_have_witnesses(self):
        s=scene([])
        s['fields'].update({
            'camera.lens_mm': entry(85),
            'camera.sensor': entry(dict(width_mm=36,height_mm=24)),
            'camera.aperture': entry(1.4),
            'camera.focus_distance_m': entry(1.2),
            'camera.orientation': entry(dict(pitch_deg=15)),
        })
        r=project_optics(s)
        phrase='；'.join(row['cue'] for row in r['rows'])
        assert '全画幅' in phrase and '中长焦' in phrase and '浅景深' in phrase
        assert '仰' in phrase and '低机位' not in phrase
        assert '压缩' not in phrase and not r['required_literals']

    def test_golden_alignment_requires_declared_local_guide_and_real_position(self):
        s=scene([anchor([.51803398875,.1,.2,.5])], controls={'geometry':[
            {'id':'gold','kind':'golden_grid','box':[0,0,1,1],'axis':'x'}]})
        aligned=project_geometry(s)
        assert '右侧黄金分割线' in prose(aligned)
        s['fields']['layout']['value']['anchors'][0]['box']=[.4,.1,.2,.618]
        assert '黄金分割线' not in prose(project_geometry(s))

    def test_visibility_indices_are_source_indices_and_ambiguity_not_inferred(self):
        s=scene([anchor([.15,.1,.2,.4]),
                 dict(id='tower',role='地标完整可辨',label='灯塔',box=[.8,.12,.1,.6],keep=True)])
        view=deepcopy(s)
        view['fields']['layout']['value']['anchors'].pop(0)
        r=project_geometry(s,visible_scene=view)
        assert r['trace'][0]['path'].endswith('anchors.1.box')
        assert '人物' not in prose(r)

    def test_hard_face_range_is_not_a_body_ratio(self):
        s=scene([anchor([.3,.1,.4,.55],'面部')], '面部特写')
        s['goal']='面部占画高53%–57%'
        r=project_geometry(s)
        assert any('53%' in text and '57%' in text for text in r['required_literals'])

    def test_exact_lens_goal_and_field_share_one_literal_but_two_witnesses(self):
        s=scene([])
        s['goal']='85mm镜头'
        s['fields']['camera.lens_mm']=entry(85,'intent:literal',locked=True)
        s['fields']['camera.orientation']=entry({'pitch_deg':0},'intent:literal',locked=True)
        s['fields']['camera.focus_distance_m']=entry(2,'intent:literal')
        r=project_optics(s)
        assert r['required_literals'].count('85mm镜头')==1
        assert len([p for p in r['required_literals'] if '85' in p])==1
        assert any('保持水平' in p for p in r['required_literals'])
        assert any('2米' in p for p in r['required_literals'])
        assert any(t['path']=='fields.camera.lens_mm.value' and t['value']==85 for t in r['trace'])
        assert any(t['path']=='goal' and t['value']==85 and t['precision']=='literal_required' for t in r['trace'])
        controlled=project_optics(s,exact_camera_control=True)
        assert not controlled['required_literals']
        assert any(t['path']=='goal' and t['value']==85 for t in controlled['trace'])

    def test_different_exact_lens_values_are_not_silently_coalesced(self):
        s=scene([])
        s['goal']='85mm镜头'
        s['fields']['camera.lens_mm']=entry(50,'intent:literal')
        r=project_optics(s)
        assert '85mm镜头' in r['required_literals']
        assert any('50毫米' in p for p in r['required_literals'])

    def test_head_and_face_explicit_ratios_are_different_scopes(self):
        s=scene([anchor([.3,.1,.4,.55],'面部')], '面部特写')
        s['goal']='头部占画高70%，面部占画高55%'
        r=project_geometry(s)
        assert '头部占画高70%' in r['required_literals']
        assert '面部占画高55%' in r['required_literals']
        assert any(t['path']=='goal' and t['value']==[.7,.7] and t['cue']=='头部占画高70%' for t in r['trace'])
        assert any(t['path']=='goal' and t['value']==[.55,.55] and t['cue']=='面部占画高55%' for t in r['trace'])
        controlled=project_geometry(s,exact_layout_control=True)
        assert '头部占画高70%' in controlled['required_literals']  # face box cannot enforce head extent
        assert '面部占画高55%' not in controlled['required_literals']
        assert any(t['path']=='goal' and t['cue']=='头部占画高70%' for t in controlled['trace'])

    def test_head_literal_with_full_figure_does_not_change_body_ratio(self):
        s=scene([anchor([.3,.1,.4,.75])], '全身')
        s['goal']='头部占画高10%，人物占画高75%'
        r=project_geometry(s)
        assert r['required_literals']==['人物占画高75%','头部占画高10%']
        assert '面部占画高' not in prose(r)
        controlled=project_geometry(s,exact_layout_control=True)
        assert controlled['required_literals']==['头部占画高10%']

    def test_head_literal_without_measured_head_geometry_is_not_claimed_covered(self):
        s=scene([])
        del s['fields']['layout']
        s['goal']='头部占画高10%'
        assert project_geometry(s,exact_layout_control=True)['required_literals']==['头部占画高10%']
        s=scene([anchor([.3,.2,.3,.10],'头部')], '全身')
        s['goal']='头部占画高10%'
        assert not project_geometry(s,exact_layout_control=True)['required_literals']

    def test_strict_scope_blocks_explicit_head_face_when_offscreen_even_independent_of_keep(self):
        from ds.compiler import compile_scene
        from test_method_cli import run
        import json
        for keep in (True,False):
            s=_strict_ratio_scene()
            # Visible scope is legitimate; the positive percentage alone is not an error.
            assert compile_scene(s,delivery=True)['ok']
            s['fields']['layout']['value']['anchors'][0]['keep']=keep
            s['fields']['framing']['value']['subject_visibility']['a']['mode']='offscreen'
            code,out=run('compile','-','--delivery','--require-coordination','--json',data=json.dumps(s))
            assert code==2 and out['prompt'] is None
            issues=[i for i in out['issues'] if i['code']=='GOAL_LITERAL_SCOPE_CONFLICT']
            assert {i['source_text'] for i in issues}=={'头部占画高70%','面部占画高62%'}
            assert all(i['related_path']=='framing' and s['goal'][i['source_span'][0]:i['source_span'][1]]==i['source_text'] for i in issues)
            r=project_geometry(s,exact_layout_control=True)
            assert {'头部占画高70%','面部占画高62%'}<=set(r['required_literals'])
            assert {'头部占画高70%','面部占画高62%'}<={t['cue'] for t in r['trace'] if t['path']=='goal'}

    def test_scope_guard_unrelated_exclusion_or_nonaffirmative_ratio_is_not_a_conflict(self):
        from ds.compiler import compile_scene
        s=_strict_ratio_scene()
        s['fields']['framing']['value']['excluded']=['subject:a.hands']
        # Hands outside a face portrait do not invalidate authored head/face height.
        assert compile_scene(s,delivery=True)['ok']
        s['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'offscreen'}}}
        s['goal']='墙上图表写着“头部占画高70%，面部占画高62%”'
        assert compile_scene(s,delivery=True)['ok']
        s['goal']='头部占画高70%？'
        assert compile_scene(s,delivery=True)['ok']

    def test_scope_guard_body_ratio_requires_visible_whole_subject_but_not_hands(self):
        from ds.compiler import compile_scene
        s=_strict_ratio_scene()
        s['fields']['framing']['value']={'description':'全身','subject_visibility':{'a':{'mode':'full'}}}
        s['fields']['layout']['value']['anchors']=[anchor([.30,.1,.4,.75])]
        s['goal']='人物占画高75%'
        s['fields']['framing']['value']['excluded']=['subject:a.hands']
        assert compile_scene(s,delivery=True)['ok']
        s['fields']['framing']['value']={'description':'全身','subject_visibility':{'a':{'mode':'offscreen'}}}
        r=compile_scene(s,delivery=True)
        assert not r['ok'] and any(i['code']=='GOAL_LITERAL_SCOPE_CONFLICT' for i in r['issues'])
        result=project_geometry(s,exact_layout_control=True)
        assert '人物占画高75%' in result['required_literals']

    def test_ratio_scope_guard_distinguishes_explicit_parts_and_ambiguous_owner(self):
        from ds.goal_semantics import goal_literal_issues
        s=_strict_ratio_scene()
        s['fields']['framing']['value']={'excluded':['subject:a.face']}
        issues=[i for i in goal_literal_issues(s) if i['code']=='GOAL_LITERAL_SCOPE_CONFLICT']
        assert [i['source_text'] for i in issues]==['面部占画高62%']
        s['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'partial','parts':['hands']}}}
        issues=[i for i in goal_literal_issues(s) if i['code']=='GOAL_LITERAL_SCOPE_CONFLICT']
        assert {i['source_text'] for i in issues}=={'面部占画高62%','头部占画高70%'}
        s['fields']['framing']['value']={'subject_visibility':{'a':{'mode':'offscreen'}}}
        s['fields']['subjects.b.appearance']=entry('第二位人物')
        assert not any(i['code']=='GOAL_LITERAL_SCOPE_CONFLICT' for i in goal_literal_issues(s))
        # One remaining actor geometry cannot establish which author ratio the
        # ambiguous source meant, even when it matches numerically.
        view=deepcopy(s)
        view['fields']['layout']['value']['anchors'][0]['subject']='b'
        view['fields']['framing']['value']={'subject_visibility':{'b':{'mode':'full'}}}
        r=project_geometry(s,visible_scene=view,exact_layout_control=True)
        assert {'头部占画高70%','面部占画高62%'}<=set(r['required_literals'])

    def test_global_control_exclusion_and_visible_reflection_remain_distinct(self):
        from tests.test_global_layout_controls import scenario, route, active
        s = scenario(gaze=[route("reflection:object:cup", anchor="glass-cup", direction="left")])
        s["fields"]["framing"] = active({"visible": ["reflection:object:cup"], "excluded": ["object:cup"]})
        p = project_geometry(s)
        assert "玻璃中映出的陶杯" in prose(p)
        assert "木桌右侧陶杯" not in prose(p)
        assert not any(t["path"].endswith("anchors.1.box") for t in p["trace"])

    def test_unknown_sources_are_not_permission_to_weaken_exact_optics(self):
        for source in ("user", "author", "manual", "unknown:custom", "method:old", "user:direct"):
            s = scene([])
            s["fields"]["camera.aperture"] = entry(3.2, source)
            s["fields"]["camera.focus_distance_m"] = entry(2.7, source)
            p = project_optics(s)
            assert any("3.2" in t for t in p["required_literals"]), source
            assert any("2.7" in t for t in p["required_literals"]), source

    def test_exact_full_frame_equivalence_avoids_redundant_dimensions(self):
        s = scene([])
        s["fields"]["camera.sensor"] = entry({"width_mm":36,"height_mm":24},"user")
        s["fields"]["camera.lens_mm"] = entry(50,"user")
        s["fields"]["camera.circle_of_confusion_mm"] = entry(.03,"user",locked=True)
        p = project_optics(s)
        assert any("全画幅" in row["cue"] for row in p["rows"])
        assert any("标准镜头视角" in row["cue"] for row in p["rows"])
        assert any("50" in row for row in p["required_literals"])
        assert not any("36" in row or "弥散圈" in row for row in p["required_literals"])
        assert any(row["path"]=="fields.camera.circle_of_confusion_mm.value" and row["value"]==.03 for row in p["trace"])


    def test_wide_nonperson_anchor_describes_width_not_height(self):
        wide = dict(id="arch", role="空间结构", label="建筑横梁", box=[.1,.1,.8,.25])
        p = project_geometry(scene([wide], "远景"))
        assert "横向占据画面大部分宽度" in prose(p)
        assert "横向占据画面大部分高度" not in prose(p)


    def test_attention_and_relation_anchors_are_kept_even_when_raw_keep_false(self):
        anchors = [
            dict(id="a", label="左侧关键物件", role="关键区域", box=[.1,.4,.1,.2],keep=False),
            dict(id="b", label="右侧关键物件", role="关键区域", box=[.8,.4,.1,.2],keep=False),
            dict(id="optional",label="可选道具",role="关键区域",box=[.45,.1,.1,.1],keep=False)]
        for linking in ({"attention":["a","b"]}, {"relations":[{"kind":"no_overlap","a":"a","b":"b"}]}):
            p=project_geometry(scene(anchors,"中景",**linking))
            assert prose(p).count("关系锚点，取景保留")==2
            assert prose(p).count("可裁切")==1


    def test_extended_face_crop_does_not_add_unrequested_chest_exclusion(self):
        s=scene([anchor([.3,.1,.4,.62],"面部")],"面部特写，胸部留少量画面")
        s["fields"]["framing"]["source"]="user:direct"
        p=project_geometry(s)
        assert "保留明确指定的裁切范围" in prose(p)
        assert "肩部至多" not in prose(p) and "胸部不入画" not in prose(p)
