"""Keep physical scene context shared without weakening final validation."""
import sys
import unittest
from collections import Counter

from ds.create import create_portraits


class RequestSceneDesign(unittest.TestCase):
    def test_shared_scene_evidence_does_not_repeat_for_every_owned_effect(self):
        counts = Counter()

        def profile(frame, event, arg):
            if (event == "call" and frame.f_code.co_filename.endswith("scene_visual_effects.py")
                    and frame.f_code.co_name in ("scene_visual_evidence", "specific_light")):
                counts[frame.f_code.co_name] += 1

        previous = sys.getprofile()
        try:
            sys.setprofile(profile)
            report = create_portraits("一位女生在花园漫步", count=3)
        finally:
            sys.setprofile(previous)
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(len(report["options"]), 3)
        for candidate in report["options"]:
            fields = candidate["scene"]["fields"]
            self.assertEqual(fields["subjects.a.action"]["value"], "漫步")
            self.assertIn("植被", fields["depth"]["value"])
            self.assertEqual(fields["aspect_ratio"]["value"], "9:16")
            self.assertIn("全身", fields["framing"]["value"])
        # Seven actual candidate builds, 31 independent validation passes;
        # the old path analyzes the same scene evidence 101 times.
        self.assertLessEqual(counts["scene_visual_evidence"], 30, counts)
        self.assertLessEqual(counts["specific_light"], 7, counts)

    def test_unknown_site_does_not_prevent_distinct_action_design(self):
        walk = create_portraits("一位女生在早市漫步")["options"][0]
        read = create_portraits("一位女生在旧书店里看书")["options"][0]
        w, r = walk["scene"]["fields"], read["scene"]["fields"]
        self.assertEqual(w["subjects.a.action"]["value"], "漫步")
        self.assertEqual(r["subjects.a.action"]["value"], "看书")
        self.assertNotIn("摊位", walk["prompt"])
        self.assertNotIn("书架", read["prompt"])
        self.assertNotIn("手持书", read["prompt"])
        self.assertIn("行进方向朝画面", walk["prompt"])
        self.assertNotIn("行进方向朝画面", read["prompt"])
        self.assertEqual(w["aspect_ratio"]["value"], "9:16")
        self.assertIn("全身", w["framing"]["value"])

    def test_current_scene_key_not_stale_after_edit(self):
        from copy import deepcopy
        from ds.scene_visual_effects import prepare_scene_context, scene_context_for, context_for
        source = create_portraits("一位女生在花园漫步")["options"][0]["scene"]
        prepared = prepare_scene_context(source)
        changed = deepcopy(source)
        changed["goal"] = "一位女生在花园漫步，夜间"
        changed["fields"]["time_of_day"] = {"status":"specified","value":"夜间","source":"author"}
        fresh, evidence = scene_context_for(changed, prepared)
        self.assertEqual(fresh, context_for(changed))
        self.assertEqual(fresh["kind"], "night_unspecified")
        self.assertEqual(evidence["night"], "affirmed")
        self.assertEqual(scene_context_for(source, prepared)[0]["kind"], "flower_garden")
        # Receipt edits cannot mutate the request-local source evidence.
        returned, ev = scene_context_for(source, prepared)
        returned["kind"] = "fake"
        ev["components"].clear()
        ctx, unchanged = scene_context_for(source, prepared)
        self.assertEqual(ctx["kind"], "flower_garden")
        self.assertTrue(unchanged["components"])
        changed = deepcopy(source)
        changed["fields"]["negative"] = {"status":"specified","value":"花朵","source":"author"}
        fresh, _ = scene_context_for(changed, prepared)
        self.assertEqual(fresh, context_for(changed))
        self.assertEqual(fresh["kind"], "garden")
        changed = deepcopy(source)
        changed["fields"]["framing"] = {"status":"specified","value":"全身；不要花朵","source":"author"}
        fresh, _ = scene_context_for(changed, prepared)
        self.assertEqual(fresh, context_for(changed))
        self.assertEqual(fresh["kind"], "garden")

    def test_walking_relation_rederived_and_author_composition_preserved(self):
        from copy import deepcopy
        from ds.visual_director import build_visual_director
        row = create_portraits("一位女生在早市漫步")["options"][0]
        scene = row["scene"]
        def cues(s):
            return {r["id"] for r in build_visual_director(s)["relations"]}
        self.assertIn("motion.walk-space", cues(scene))
        changed = deepcopy(scene)
        changed["fields"]["subjects.a.action"]["value"] = "站着"
        changed["goal"] = "一位女生在早市站着"
        self.assertNotIn("motion.walk-space", cues(changed))
        center = create_portraits("一位女生在早市漫步，人物居中")["options"][0]
        self.assertEqual(center["scene"]["fields"]["composition"]["value"], "人物居中")
        self.assertNotIn("motion.walk-space", cues(center["scene"]))
        author = create_portraits("一位女生在早市漫步，光线：正面柔光")["options"][0]
        self.assertEqual(author["scene"]["fields"]["light"]["value"], "正面柔光")
