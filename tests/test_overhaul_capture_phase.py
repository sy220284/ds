"""One still frame selects a current phase, not a bag of past/future actions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.goal_claims import goal_pieces
from ds.semantic_facts import candidate_value_matches, supports_fact


class CapturePhaseTests(unittest.TestCase):
    def report(self, brief):
        return create_portraits(brief, count=1)

    def current(self, report, axis):
        return report["options"][0]["scene"]["fields"].get("subjects.a."+axis, {}).get("value")

    def test_capture_selects_release_not_earlier_smile(self):
        text = "女生在展厅，先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间"
        report = self.report(text)
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(report["questions"], [])
        self.assertEqual(self.current(report, "expression"), "收起笑意")
        option = report["options"][0]
        self.assertEqual(option["scene"]["goal"], text)
        self.assertIn("收起笑意", option["prompt"])
        self.assertNotIn("微笑", option["prompt"])
        self.assertEqual(report["fact_receipt"]["discarded"], [])
        self.assertEqual(option["fact_projection"]["unverified_count"],0)
        self.assertTrue(any(row["state"]=="non_current_frame" and "微笑" in row["text"]
                            for row in option["fact_projection"]["spans"]))
        plan = plan_intent({"text": text}, _include_choices=False)
        phases = plan["semantic_facts"]["temporal_frames"]
        self.assertEqual([stage["state"] for stage in phases[0]["stages"]], ["non_current", "current"])
        for stage in phases[0]["stages"]:
            self.assertEqual(text[slice(*stage["span"])], stage["raw"])
        facts = [f for f in plan["semantic_facts"]["facts"] if f["axis"] == "expression"]
        self.assertEqual([f["canonical"] for f in facts], ["smile_releasing"])
        self.assertTrue(supports_fact("a","expression","smile_releasing","affirmed","asserted"))
        self.assertTrue(candidate_value_matches(facts[0],option["scene"]["fields"]["subjects.a.expression"]))
        self.assertFalse(candidate_value_matches(facts[0],{"value":"微笑"}))
        self.assertEqual(text[slice(*phases[0]["selector_span"])],phases[0]["selector_raw"])

    def test_sequence_without_capture_is_not_a_current_smile(self):
        report = self.report("女生在展厅，先微笑，然后收起笑意")
        self.assertEqual(report["delivery_status"], "needs_confirmation")
        self.assertIsNone(self.current(report, "expression"))

    def test_select_first_stage_and_compact_syntax(self):
        report = self.report("女生在展厅，先微笑然后收起笑意；捕捉微笑的瞬间")
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(self.current(report, "expression"), "微笑")
        self.assertNotIn("收起笑意", report["options"][0]["prompt"])

    def test_bare_first_stage_is_only_current_when_explicitly_selected(self):
        report = self.report("女生在展厅，微笑，然后收起笑意；画面捕捉收起笑意的一瞬间")
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(self.current(report, "expression"), "收起笑意")

    def test_fused_location_and_pronoun_keep_exact_author_scope(self):
        for text in (
            "女生在展厅先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间",
            "女生在展厅先微笑后收起笑意；捕捉收起笑意的瞬间；红色侧光",
            "女生在展厅，她先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间",
            "女生在展厅，先微笑，她随后收起笑意；画面捕捉收起笑意的一瞬间",
        ):
            with self.subTest(text=text):
                report=self.report(text)
                option=report["options"][0]
                self.assertEqual(report["delivery_status"],"ready")
                self.assertEqual(option["scene"]["goal"],text)
                self.assertEqual(option["scene"]["fields"]["scene"]["value"],"在展厅")
                self.assertEqual(self.current(report,"expression"),"收起笑意")
                self.assertNotIn("微笑",option["prompt"])
                if "红色侧光" in text:
                    self.assertIn("红色侧光",option["prompt"])

    def test_explicit_action_selection_does_not_invent_a_past_pose(self):
        report = self.report("女生在展厅，先站立，再慢慢行走；镜头捕捉慢慢行走的一刻")
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(self.current(report, "action"), "慢慢行走")
        self.assertIsNone(self.current(report, "pose"))
        self.assertNotIn("先站立", report["options"][0]["prompt"])

    def test_current_landing_not_historical_airborne(self):
        report = self.report("女生在展厅，先腾空，然后落地；捕捉落地的瞬间")
        self.assertEqual(report["delivery_status"], "ready")
        self.assertEqual(self.current(report, "action"), "落地")
        option = report["options"][0]
        self.assertNotIn("腾空",option["prompt"])
        self.assertIn("脚掌已经接触地面",option["prompt"])
        self.assertEqual([word for _,word in goal_pieces(option["scene"])],["女生在展厅","落地"])

    def test_bare_historical_actor_control_is_not_required_in_current_receipt(self):
        report=self.report("女生在展厅，落地，然后腾空；捕捉腾空的瞬间")
        self.assertEqual(report["delivery_status"],"ready")
        self.assertEqual(self.current(report,"action"),"腾空")
        self.assertNotIn("落地",report["options"][0]["prompt"])
        self.assertTrue(any("落地" in span["text"] and span["state"]=="retained_prose"
                            for span in report["fact_receipt"]["spans"]))

    def test_current_selection_survives_cli_choose_and_strict_compile(self):
        root=Path(__file__).resolve().parents[1]
        brief="女生在展厅，先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间"
        def cli(*args):
            result=subprocess.run([sys.executable,"-m","ds",*args],cwd=root,capture_output=True,text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            return json.loads(result.stdout)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"report.json"
            cli("create",brief,"--count","1","--out",str(path),"--json")
            report=json.loads(path.read_text(encoding="utf-8"))
            scene=cli("choose",str(path),"--number","1","--json")
            scene_path=Path(directory)/"scene.json"
            scene_path.write_text(json.dumps(scene,ensure_ascii=False),encoding="utf-8")
            compiled=cli("compile",str(scene_path),"--delivery","--require-coordination","--json")
            self.assertEqual(scene["goal"],brief)
            self.assertTrue(compiled["ok"])
            self.assertNotIn("微笑",compiled["prompt"])
            self.assertEqual(compiled["prompt"],report["options"][0]["prompt"])

    def test_edited_current_phase_must_agree_with_explicit_selector(self):
        report=self.report("女生在展厅，先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间")
        scene=report["options"][0]["scene"]
        scene["fields"]["subjects.a.expression"]["value"]="微笑"
        compiled=compile_scene(scene,delivery=True)
        self.assertFalse(compiled["ok"])
        self.assertTrue(any(issue["code"]=="GOAL_LITERAL_CONFLICT" and issue["path"]=="fields.subjects.a.expression"
                            for issue in compiled["issues"]))

    def test_visual_reading_order_is_not_actor_temporal_chain(self):
        report=self.report("女生在海边，先看面部，再看海面")
        self.assertTrue(any("先看面部" in row["prompt"] for row in report["options"]))
        self.assertFalse(any("先后阶段" in q["message"] for q in report["questions"]))

    def test_unbound_conditional_quoted_or_negated_sequence_remains_pending(self):
        briefs = (
            "女生在展厅，如果下雨就先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间",
            "女生在展厅，先“微笑”，然后收起笑意；画面捕捉收起笑意的一瞬间",
            "女生在展厅，先微笑，然后不要收起笑意；画面捕捉收起笑意的一瞬间",
            "女生在展厅，先微笑，然后收起笑意；画面捕捉惊喜的一瞬间",
            "女生在展厅，先微笑，然后她的朋友收起笑意；捕捉收起笑意的一瞬间",
            "女生在展厅，他先微笑，然后收起笑意；捕捉收起笑意的一瞬间",
            "女生在展厅，先微笑，然后收起笑意；画面捕捉收起笑意的一瞬间？",
            "女生在展厅，先微笑，然后收起笑意；捕捉收起笑意的一瞬间；画面捕捉微笑的一瞬间",
        )
        for text in briefs:
            with self.subTest(text=text):
                report = self.report(text)
                self.assertEqual(report["delivery_status"], "needs_confirmation")
                self.assertIsNone(self.current(report, "expression"))
                self.assertEqual(report["options"][0]["scene"]["goal"], text)


if __name__ == "__main__":
    unittest.main()
