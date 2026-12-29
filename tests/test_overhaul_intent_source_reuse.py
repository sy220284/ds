"""One request-local source partition, shared by planner and final goal consumers."""
from collections import Counter
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

from ds import author_facts as facts, intent_planner as planner
from ds.create import create_portraits
from ds.goal_claims import goal_pieces


class IntentSourceReuseTests(unittest.TestCase):
    def test_real_create_and_goal_claims_share_exact_partition(self):
        brief = "女生在车站，海报写着“不要回头”，若下雨就撑伞，否则收伞；9:16"
        original = planner._recognition_view
        calls = Counter()
        def observe(text):
            calls[text] += 1
            return original(text)
        with facts.lexical_work_scope(), patch.object(planner, "_recognition_view", side_effect=observe):
            before = planner._clause_sources(brief)
            scans = calls[brief]
            self.assertGreater(scans, 0)
            goal_pieces({"goal": brief})
            self.assertEqual(planner._clause_sources(brief), before)
            self.assertEqual(calls[brief], scans)
        # A real creation request must reuse the full source partition across
        # its planner, validation passes, alternatives and final compilation.
        brief = "女生在车站，正面全身照"
        with patch.object(planner, "_derive_clause_sources", wraps=planner._derive_clause_sources) as derive:
            report = create_portraits(brief, count=3)
            self.assertEqual(report["delivery_status"], "ready")
            self.assertEqual(sum(call.args[0] == brief for call in derive.call_args_list), 1)

    def test_route_mask_is_part_of_partition_key_and_list_is_private(self):
        brief = "人物全身照；场景：日本古园，9:16"
        routed = frozenset({brief.index("场景")})
        normal = planner._clause_sources(brief)
        other = planner._clause_sources(brief, routed_starts=routed)
        self.assertNotEqual(normal, other)
        original = planner._recognition_view
        with facts.lexical_work_scope(), patch.object(planner, "_recognition_view", wraps=original) as scans:
            first = planner._clause_sources(brief)
            first.clear()
            self.assertEqual(planner._clause_sources(brief), normal)
            routed_value = planner._clause_sources(brief, routed_starts=routed)
            self.assertEqual(routed_value, other)
            count = scans.call_count
            self.assertEqual(planner._clause_sources(brief, routed_starts=routed), other)
            self.assertEqual(scans.call_count, count)
            for part in normal + other:
                for span in part.runs((0, len(part.text))):
                    self.assertEqual(brief[span.start:span.end], span.text)

    def test_scope_does_not_leak_partition_to_threads_or_later_requests(self):
        text = "女生在花园，半身人像"
        original = planner._recognition_view
        counts = Counter()
        def observe(value):
            counts[value] += 1
            return original(value)
        with patch.object(planner, "_recognition_view", side_effect=observe):
            with facts.lexical_work_scope():
                expected = planner._clause_sources(text)
                escaped = copy_context()
                baseline = counts[text]
                with ThreadPoolExecutor(max_workers=1) as pool:
                    self.assertEqual(pool.submit(escaped.run, planner._clause_sources, text).result(), expected)
                self.assertGreater(counts[text], baseline)
                baseline = counts[text]
                self.assertEqual(planner._clause_sources(text), expected)
                self.assertEqual(counts[text], baseline)
            previous = counts[text]
            self.assertEqual(escaped.run(planner._clause_sources, text), expected)
            self.assertGreater(counts[text], previous)

    def test_long_and_excess_sources_do_not_accumulate(self):
        with facts.lexical_work_scope(), patch.object(facts, "_LEXICAL_LIMIT", 2):
            for text in ("女生在车站", "女生在花园", "女生在唱片店", "景" * (facts._LEXICAL_TEXT_LIMIT + 1)):
                planner._clause_sources(text)
            work = facts._lexical_work.get()
            self.assertLessEqual(len(work.intent_clauses), 2)
            self.assertTrue(all(len(key[0]) <= facts._LEXICAL_TEXT_LIMIT for key in work.intent_clauses))
