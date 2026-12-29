"""Request-scoped reuse of pure scene evidence, not frame validation."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import unittest
from unittest.mock import patch

from ds import scene_visual_effects as effects
from ds import author_facts as facts
from ds.create import create_portraits

def field(value):
    return {"status":"specified","value":value}

class PhysicalContextReuseTests(unittest.TestCase):
    def test_prepared_context_revalidates_depth_and_focus(self):
        for path, value in (
            ("depth","灯塔只是环境提示不必完整入画"),
            ("focus","远处灯塔可以稍虚"),
        ):
            scene={"goal":"女生在灯塔旁","fields":{"scene":field("远处灯塔旁")}}
            prepared=effects.prepare_scene_context(scene)
            self.assertEqual(prepared["context"]["kind"],"named_landmark")
            scene["fields"][path]=field(value)
            self.assertIsNone(effects.context_for(scene))
            self.assertIsNone(effects.scene_context_for(scene,prepared)[0])

    def test_reuse_actual_derivations_and_no_cross_request(self):
        briefs=("女生在车站","女生在花园","女生在唱片店","女生在玻璃温室",
                "女生在海边灯塔旁，全身，人物为主","女生在街边，全身，9:16，人物占画面高度的75%")
        with patch.object(effects,"_derive_scene_visual_evidence",wraps=effects._derive_scene_visual_evidence) as ev, \
             patch.object(effects,"_derive_context",wraps=effects._derive_context) as ctx:
            for brief in briefs:
                ev.reset_mock();ctx.reset_mock()
                first=create_portraits(brief,count=3)
                self.assertEqual(first["delivery_status"],"ready")
                self.assertEqual(ev.call_count,1,brief)
                self.assertLessEqual(ctx.call_count,3,brief)
                ev.reset_mock()
                self.assertEqual(create_portraits(brief,count=3),first)
                self.assertEqual(ev.call_count,1)

    def test_scoped_composition_cues_reuse_without_sharing_mutable_rows(self):
        import ds.composition_policy as policy
        with patch.object(policy,"_derive_cue_rows",wraps=policy._derive_cue_rows) as scans:
            for brief in ("女生在车站","女生在海边灯塔旁，全身，人物为主",
                          "女生在街边，全身，9:16，人物占画面高度的75%"):
                scans.reset_mock()
                result=create_portraits(brief,count=3)
                self.assertEqual(result["delivery_status"],"ready")
                self.assertLessEqual(scans.call_count,30,brief)
        with facts.lexical_work_scope():
            raw="人物为主，竖幅9:16，画面不要出现文字"
            before=list(policy._cue_rows(raw,"goal"))
            edited=list(policy._cue_rows(raw,"goal"));edited[0]["state"]="edited"
            self.assertEqual(list(policy._cue_rows(raw,"goal")),before)
            self.assertEqual(list(policy._cue_rows(raw,"goal",set())),[])
            self.assertEqual(list(policy._cue_rows(raw,"goal",{"ratio"})),
                             [r for r in before if r["fact"]=="ratio"])

    def test_changed_sources_and_returned_mutations(self):
        scene={"goal":"女生在咖啡馆","fields":{"scene":field("咖啡馆")}}
        with facts.lexical_work_scope():
            old=effects.scene_visual_evidence(scene)
            original=deepcopy(old);old["components"].clear()
            self.assertEqual(effects.scene_visual_evidence(scene),original)
            ctx=effects.context_for(scene);ctx["kind"]="bogus"
            self.assertEqual(effects.context_for(scene)["kind"],"cafe")
            for path,value in (("scene","花园"),("negative","不要植被"),("time_of_day","夜晚"),("weather","阴天"),("atmosphere","晴朗无云")):
                scene["fields"][path]=field(value)
                with patch.object(effects,"_derive_scene_visual_evidence",wraps=effects._derive_scene_visual_evidence) as ev:
                    effects.scene_visual_evidence(scene);effects.scene_visual_evidence(scene)
                    self.assertEqual(ev.call_count,1,path)
            escaped=copy_context()
        previous=escaped.run(facts._lexical_work.get)
        self.assertFalse(previous.active)
        self.assertFalse(previous.source_analysis)

    def test_supplied_evidence_cannot_poison_normal_context(self):
        scene={"goal":"女生在咖啡馆","fields":{"scene":field("咖啡馆")}}
        with facts.lexical_work_scope():
            expected=effects.context_for(scene)
            fake=effects.scene_visual_evidence(scene);fake["components"].clear()
            self.assertNotEqual(effects.context_for(scene,_evidence=fake),expected)
            self.assertEqual(effects.context_for(scene),expected)
            with ThreadPoolExecutor(max_workers=1) as pool:
                result=pool.submit(copy_context().run,effects.context_for,scene).result()
            self.assertEqual(result,expected)
