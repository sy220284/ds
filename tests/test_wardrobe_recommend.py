"""Read-only context-driven wardrobe choices exercised through actual CLI."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.compiler import compile_scene
from ds.production import coordination_report
from test_compiler import make_scene, add_subject, field
from test_method_cli import run


def source(scene_text, *, weather=None, action=None, style=None, goal='单人场景肖像'):
    scene=make_scene('portrait')
    add_subject(scene,'a')
    scene['goal']=goal
    f=scene['fields']
    f['scene']=field(scene_text)
    f['framing']=field('全身')
    f['subjects.a.pose']=field('自然站姿')
    f.pop('subjects.a.clothing')
    if weather is not None:f['weather']=field(weather)
    if action is not None:f['subjects.a.action']=field(action)
    if style is not None:f['style']=field(style)
    return scene


def cli(*args,scene):
    return run(*args,'--json',data=json.dumps(scene,ensure_ascii=False))


def recommend(scene,subject=None,context=None):
    options=('--subject',subject) if subject is not None else ()
    with tempfile.TemporaryDirectory() as d:
        if context is not None:
            p=Path(d)/'context.json';p.write_text(json.dumps(context,ensure_ascii=False))
            options=(*options,'--context',str(p))
        return cli('wardrobe','recommend','-',*options,scene=scene)


class WardrobeRecommendTests(unittest.TestCase):
    def replay(self, scene, candidate):
        self.assertEqual(candidate['status'],'ready',candidate)
        self.assertTrue(candidate['validation']['strict_delivery'])
        self.assertTrue(candidate['validation']['coordination'])
        self.assertIn('plan',candidate)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json';p.write_text(json.dumps(candidate['plan'],ensure_ascii=False))
            rc, preview=cli('wardrobe','preview','-','--plan',str(p),scene=scene)
            self.assertEqual(rc,0,preview)
            self.assertFalse(preview['needs_confirmation'])
            self.assertEqual(preview['confirmation'],candidate['preview']['confirmation'])
            self.assertEqual(preview['changes'],candidate['preview']['changes'])
            q=Path(d)/'preview.json';q.write_text(json.dumps(preview,ensure_ascii=False))
            rc, after=cli('wardrobe','apply','-','--plan',str(p),'--confirm',str(q),scene=scene)
        self.assertEqual(rc,0,after)
        self.assertEqual(after,preview['scene'])
        self.assertEqual(after['fields'],scene['fields'])
        self.assertEqual(after['goal'],scene['goal'])
        self.assertTrue(compile_scene(after,delivery=True)['ok'])
        self.assertTrue(coordination_report(after)['ok'])
        rc, compiled=cli('compile','-','--delivery','--require-coordination',scene=after)
        self.assertEqual(rc,0,compiled)
        self.assertEqual(compiled['coordination_status'],'ready')
        return after

    def test_rain_sun_indoor_and_formal_each_has_distinct_coherent_replay(self):
        examples=[
            (source('夏季室外天台，原有矮墙',weather='小雨',action='站立'), 'rain', 'outdoor','rain'),
            (source('夏季室外草地',weather='晴天',action='步行'), 'sun', 'outdoor','sun'),
            (source('室内窗边书桌',action='阅读'), 'reading', 'indoor',None),
            (source('室内正式场合',style='商务肖像摄影',action='站立'), 'formal', 'indoor',None),
        ]
        ids=set()
        for scene,family,location,weather in examples:
            with self.subTest(family=family):
                before=deepcopy(scene)
                rc, report=recommend(scene)
                self.assertEqual(rc,0,report)
                self.assertEqual(report['status'],'ready',report)
                self.assertEqual(report['subject'],'a')
                self.assertEqual(report['family'],family)
                self.assertFalse(report['applied'])
                self.assertEqual(report['actual_image'],'not_inspected')
                self.assertEqual(report['context']['location']['value'],location)
                if weather:self.assertEqual(report['context']['weather']['value'],weather)
                self.assertTrue(2<=len(report['candidates'])<=4)
                for candidate in report['candidates']:
                    self.assertNotIn('score',candidate)
                    self.assertNotIn(candidate['id'],ids)
                    ids.add(candidate['id'])
                    after=self.replay(scene,candidate)
                    owner=after['production']['look']['subjects']['a']
                    self.assertTrue(owner['garments'])
                    self.assertNotIn('accessories',owner)
                    self.assertTrue(all('colors' not in x for x in owner['garments']))
                    self.assertTrue(all(x.get('kind') in ('garment','footwear') for x in owner['garments']))
                self.assertEqual(scene,before)
        # No universal default even for a known declared person.
        self.assertEqual(len(ids),8)

    def test_existing_author_fields_locks_and_wardrobe_refs_are_not_overwritten(self):
        original=source('室内正式场合',style='商务肖像摄影')
        cases=[]
        s=deepcopy(original);s['fields']['subjects.a.clothing']=field('自选蓝色衬衣');cases.append((s,'preserved','WARDROBE_EXISTING_CLOTHING'))
        s=deepcopy(original);s['fields']['subjects.a.clothing']=field('自选蓝色衬衣',locked=True);cases.append((s,'disabled','WARDROBE_LOCKED'))
        s=deepcopy(original);s['fields']['subjects.a.garment_material']=field('明确已有亚麻');cases.append((s,'conditional','WARDROBE_EXISTING_AXIS'))
        s=deepcopy(original);s['refs']=[{'id':'outfit','role':'clothing','subject':'a','path':'author-outfit.jpg'}];cases.append((s,'conditional','WARDROBE_REFERENCE_REVIEW'))
        s=deepcopy(original);s['goal']='人物身穿红色西装，在室内站立。';cases.append((s,'conditional','WARDROBE_GOAL_REVIEW'))
        s=deepcopy(original);s['production']={'look':{'subjects':{'a':{'garments':[{'id':'top','kind':'garment','region':'上身','cut':'自选衬衣'}]}}}};cases.append((s,'preserved','WARDROBE_EXISTING_ITEMS'))
        for scene,status,reason in cases:
            with self.subTest(reason=reason):
                before=deepcopy(scene)
                rc, report=recommend(scene)
                self.assertEqual(rc,0,report)
                self.assertEqual(report['status'],status,report)
                self.assertEqual(report['candidates'],[])
                self.assertIn(reason,{x['code'] for x in report['reasons']})
                self.assertEqual(scene,before)

    def test_multi_actor_requires_binding_and_preserves_other_subject(self):
        scene=source('室内窗边',action='阅读')
        add_subject(scene,'b')
        rc, report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional')
        self.assertEqual(report['candidates'],[])
        self.assertIn('WARDROBE_SUBJECT_REQUIRED',{x['code'] for x in report['reasons']})
        rc, report=recommend(scene,'a')
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional',report)
        self.assertIn('WARDROBE_DELIVERY_REVIEW',{x['code'] for x in report['reasons']})
        self.assertIn('interaction',{x['path'] for x in report['candidates'][0]['validation']['issues']})
        scene['goal']='两位虚构成年人在室内各自活动。'
        scene['fields']['interaction']=field('两人各自独立活动，无直接接触')
        rc, report=recommend(scene,'a')
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        after=self.replay(scene,report['candidates'][0])
        self.assertNotIn('b',after['production']['look']['subjects'])
        self.assertEqual(after['fields']['subjects.b.clothing'],scene['fields']['subjects.b.clothing'])
        product=make_scene('scene')
        rc, blocked=recommend(product)
        self.assertEqual(rc,0,blocked)
        self.assertEqual(blocked['status'],'disabled')
        self.assertEqual(blocked['candidates'],[])

    def test_wardrobe_reference_scope_does_not_attach_another_actors_clothing(self):
        scene=source('室内窗边',action='阅读')
        add_subject(scene,'b')
        scene['goal']='两位虚构成年人在室内各自活动。'
        scene['fields']['interaction']=field('两人各自独立活动，无直接接触')
        scene['refs']=[{'id':'outfit-b','role':'clothing','path':'author-outfit-b.jpg'}]
        scene['production']={'reference_bindings':[{'ref_id':'outfit-b','subject':'b','parts':['clothing'],'priority':100}]}
        rc, report=recommend(scene,'a')
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['subject'],'a')
        self.assertEqual(report['candidates'][0]['plan']['subject'],'a')
        self.assertTrue(all(p['path'].startswith('production.look.subjects.a.') for p in report['candidates'][0]['preview']['changes']))

    def test_context_conflict_uncertain_and_confirmed_selection(self):
        scene=source('不在室外，窗玻璃上有人写着「下雨」')
        rc, report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional',report)
        self.assertEqual(report['context']['location']['value'],None)
        self.assertEqual(report['context']['weather']['value'],None)
        self.assertFalse(any(x['status']=='ready' for x in report['candidates']))
        scene=source('明确在室外天台',weather='小雨',action='步行')
        rc, report=recommend(scene,context={'weather':'sun'})
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'disabled',report)
        self.assertIn('WARDROBE_CONTEXT_CONFLICT',{x['code'] for x in report['reasons']})
        self.assertEqual(report['candidates'],[])
        neutral=source('原有场景')
        rc, report=recommend(neutral,context={'location':'室内','activity':'阅读','season':'冬季'})
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        self.assertEqual(report['context']['season']['value'],'winter')
        self.assertTrue(all(x['plan']['subject']=='a' for x in report['candidates']))
        self.assertEqual(report['context']['activity']['value'],'reading')

    def test_wind_cold_and_default_identity_are_explicit_not_assumed(self):
        windy=source('室外屋顶',weather='晴天',action='站立')
        windy['production']={'look':{'environment':{'wind':{'state':'present','direction':'left_to_right'}}}}
        rc, report=recommend(windy)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['family'],'wind')
        self.assertEqual(report['context']['wind']['value'],'windy')
        self.assertEqual(report['status'],'ready')
        self.assertEqual(self.replay(windy,report['candidates'][0])['production']['look']['environment'],
                         windy['production']['look']['environment'])
        cold=source('冬季室外草地',weather='晴天',action='步行')
        rc, report=recommend(cold)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['family'],'cold')
        self.assertEqual(report['status'],'ready')
        # Current temperature takes priority over a broad season cue.
        rc, warm=recommend(cold,context={'temperature':'hot'})
        self.assertEqual(rc,0,warm)
        self.assertEqual(warm['family'],'sun')
        self.assertEqual(warm['status'],'ready')
        # Actual entry point retains only the deliberate identity/hair defaults.
        brief={'goal':'单人肖像，室内阅读','profile':'portrait','subjects':['a'],'detail_level':'core'}
        rc, drafted=cli('draft','-',scene=brief)
        self.assertEqual(rc,0,drafted)
        fields=drafted['scene']['fields']
        self.assertEqual(fields['subjects.a.appearance']['value'],'20岁女性')
        self.assertEqual(fields['subjects.a.hair']['value'],'披肩散发')
        self.assertNotIn('subjects.a.clothing',fields)
        self.assertNotIn('look',drafted['scene'].get('production',{}))

    def test_complete_wardrobe_cannot_certify_pending_coordination(self):
        from test_coherent_frame import portrait
        scene=portrait()
        fields=scene['fields']
        fields.pop('subjects.a.clothing')
        fields['scene']=field('室内窗边书桌')
        fields['subjects.a.action']=field('阅读')
        fields['layout']['value']['attention']=['face']
        fields['visual_priority']=field('先看人物脸部，再读不可描述的背景线索')
        before=deepcopy(scene)
        rc,report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'conditional',report)
        self.assertTrue(report['candidates'])
        candidate=report['candidates'][0]
        self.assertEqual(candidate['status'],'conditional')
        self.assertTrue(candidate['validation']['strict_delivery'])
        self.assertFalse(candidate['validation']['coordination'])
        self.assertEqual(candidate['validation']['coordination_status'],'needs_review')
        self.assertIsNone(candidate['apply_command'])
        codes={r['code'] for r in candidate['validation']['issues']}
        self.assertTrue({'HARMONY_PRIORITY_REVIEW','COORDINATION_REVIEW_REQUIRED'}<=codes)
        self.assertIn('WARDROBE_DELIVERY_REVIEW',{r['code'] for r in report['reasons']})
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'plan.json';path.write_text(json.dumps(candidate['plan'],ensure_ascii=False))
            rc,preview=cli('wardrobe','preview','-','--plan',str(path),scene=scene)
        self.assertEqual(rc,0,preview)
        rc,blocked=cli('compile','-','--delivery','--require-coordination',scene=preview['scene'])
        self.assertEqual(rc,2,blocked)
        self.assertEqual(blocked['coordination_status'],'needs_review')
        self.assertEqual(scene,before)
        fields['visual_priority']=field({'anchor':'face'})
        rc,report=recommend(scene)
        self.assertEqual((rc,report['status']),(0,'ready'),report)
        self.replay(scene,report['candidates'][0])

    def test_professional_derived_wardrobe_material_texture_covers_real_gap(self):
        scene=source('室内书房',action='阅读')
        scene['fields'].pop('material')
        scene['fields'].pop('texture')
        self.assertFalse(compile_scene(scene,delivery=True)['ok'])
        rc, report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        after=self.replay(scene,report['candidates'][0])
        self.assertNotIn('subjects.a.clothing',after['fields'])
        self.assertNotIn('material',after['fields'])
        self.assertNotIn('texture',after['fields'])

    def test_only_visible_clothing_is_suggested_and_unchanged_fields_remain(self):
        scene=source('室内窗边',action='阅读')
        scene['fields']['framing']=field('半身')
        rc, report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertEqual(report['status'],'ready',report)
        for candidate in report['candidates']:
            self.assertTrue(all(x['region'] not in ('下身','双脚') for x in candidate['plan']['items']))
            self.assertFalse(candidate['preview']['omitted_from_prompt'])
        scene['fields']['framing']=field('面部特写')
        rc, report=recommend(scene)
        self.assertEqual(rc,0,report)
        self.assertNotEqual(report['status'],'ready')
        self.assertFalse(any(x['status']=='ready' for x in report['candidates']))
