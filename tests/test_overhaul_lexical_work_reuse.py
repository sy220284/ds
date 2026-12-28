"""S8: reuse only pure, request-local source-clause scans."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import ds.author_facts as facts
from ds.compiler import compile_scene
from ds.create import create_portraits


class LexicalWorkReuseTests(unittest.TestCase):
    def test_create_scans_each_short_source_once_per_request(self):
        brief = "女生在车站"
        original = facts._unquoted_characters
        calls = Counter()

        def observe(text):
            calls[text] += 1
            return original(text)

        with patch.object(facts, "_unquoted_characters", side_effect=observe):
            first = create_portraits(brief, count=3)
            self.assertEqual(first["delivery_status"], "ready")
            self.assertEqual(calls[brief], 1)
            self.assertEqual(max(calls.values()), 1)
            calls.clear()
            second = create_portraits(brief, count=3)
            self.assertEqual(first, second)
            self.assertEqual(calls[brief], 1)
            self.assertEqual(max(calls.values()), 1)

    def test_compile_scans_each_short_source_once(self):
        scene = json.loads((Path(__file__).resolve().parents[1] /
                            "examples/00-portrait-single.json").read_text())
        original = facts._unquoted_characters
        calls = Counter()

        def observe(text):
            calls[text] += 1
            return original(text)

        with patch.object(facts, "_unquoted_characters", side_effect=observe):
            result = compile_scene(scene)
            self.assertTrue(result["ok"], result["issues"])
            self.assertGreater(len(calls), 0)
            self.assertEqual(max(calls.values()), 1)

    def test_clauses_are_not_a_shared_mutable_list(self):
        source = "女生在车站，若有风就回头，但不要微笑"
        expected = facts.scoped_clauses(source)
        with facts.lexical_work_scope():
            cached = facts.scoped_clauses(source)
            self.assertEqual(expected, cached)
            cached.clear()
            self.assertEqual(facts.scoped_clauses(source), expected)

    def test_scope_preserves_quotes_author_offsets_and_modality(self):
        text = '女生在车站，海报写着“不要回头”，如果下雨就撑伞，否则收伞；不要微笑'
        expected = facts.scoped_clauses(text)
        expected_matches = facts.scoped_matches(text, r"撑伞|收伞|微笑|回头")
        with facts.lexical_work_scope():
            self.assertEqual(facts.scoped_clauses(text), expected)
            with facts.lexical_work_scope():
                self.assertEqual(facts.scoped_matches(text, r"撑伞|收伞|微笑|回头"), expected_matches)
        self.assertEqual(facts.scoped_matches(text, r"撑伞|收伞|微笑|回头"), expected_matches)

    def test_nested_scope_reuses_but_failed_outer_scope_does_not_leak(self):
        text = "一位女生在车站"
        original = facts._unquoted_characters
        with patch.object(facts, "_unquoted_characters", wraps=original) as scan:
            with self.assertRaises(RuntimeError):
                with facts.lexical_work_scope():
                    facts.visible_text(text)
                    escaped = copy_context()
                    with facts.lexical_work_scope():
                        facts.visible_text(text)
                    self.assertEqual(scan.call_count, 1)
                    raise RuntimeError("test cleanup")
            previous = escaped.run(facts._lexical_work.get)
            self.assertFalse(previous.active)
            self.assertFalse(previous.visible)
            self.assertFalse(previous.clauses)
            with facts.lexical_work_scope():
                facts.visible_text(text)
            self.assertEqual(scan.call_count, 2)

    def test_explicitly_inherited_thread_context_starts_isolated_cache(self):
        parent = "母场景"
        child = "子场景"
        def worker():
            # Explicit handoff of a Context must not expose mutable parent caches.
            facts.visible_text(child)
            with facts.lexical_work_scope():
                facts.scoped_clauses(child)
                work = facts._lexical_work.get()
                return work.owner, set(work.visible), set(work.clauses)
        with facts.lexical_work_scope():
            facts.scoped_clauses(parent)
            current = facts._lexical_work.get()
            with ThreadPoolExecutor(max_workers=1) as pool:
                owner, visible, scoped = pool.submit(copy_context().run, worker).result()
            self.assertIsNot(owner, current.owner)
            self.assertEqual(visible, {child})
            self.assertEqual(scoped, {child})
            self.assertEqual(set(current.visible), {parent})
            self.assertEqual(set(current.clauses), {parent})

    def test_escaped_context_cannot_retain_or_reuse_completed_request_text(self):
        text = "请求结束后不可留存的原文"
        with facts.lexical_work_scope():
            facts.scoped_clauses(text)
            escaped = copy_context()
        previous = escaped.run(facts._lexical_work.get)
        self.assertFalse(previous.active)
        self.assertFalse(previous.visible)
        self.assertFalse(previous.clauses)
        with patch.object(facts, "_unquoted_characters", wraps=facts._unquoted_characters) as scan:
            escaped.run(facts.visible_text, text)
            self.assertEqual(scan.call_count, 1)
            def later_request():
                with facts.lexical_work_scope():
                    facts.visible_text(text)
                    facts.visible_text(text)
                    self.assertIsNot(facts._lexical_work.get(), previous)
            escaped.run(later_request)
            self.assertEqual(scan.call_count, 2)
        self.assertFalse(previous.visible)

    def test_cache_bounds_without_changing_text_behavior(self):
        long = "景" * (facts._LEXICAL_TEXT_LIMIT + 1)
        with facts.lexical_work_scope(), patch.object(facts, "_LEXICAL_LIMIT", 2):
            for text in ("甲", "乙", "丙", long):
                self.assertEqual(facts.visible_text(text), text)
                self.assertEqual(facts.scoped_clauses(text), [(0, text, False)])
            current = facts._lexical_work.get()
            self.assertEqual(len(current.visible), 2)
            self.assertEqual(len(current.clauses), 2)
            self.assertNotIn(long, current.visible)
            self.assertNotIn(long, current.clauses)


if __name__ == "__main__":
    unittest.main()
