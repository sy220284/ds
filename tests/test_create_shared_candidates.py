"""Create ranks and uses a request's actual admitted candidates, not replays."""
import unittest
import json
from pathlib import Path
from unittest.mock import patch

from ds import shot_options as shots
from ds.create import create_portraits


class SharedCandidateTests(unittest.TestCase):
    def test_shot_candidates_do_not_build_unused_dimension_reports(self):
        from ds.draft import build_draft
        root = Path(__file__).resolve().parents[1]
        brief = json.loads((root / "docs/bridge-shot-brief.json").read_text())
        with patch("ds.unified_mode.dimension_coverage", side_effect=AssertionError("unused candidate report")):
            preview = shots.shot_options(brief, explore=["graphic-high-chroma"])
            self.assertTrue(preview["options"])
        # A user-facing draft still owns and returns its dimension ledger.
        report = build_draft(brief)
        self.assertIn("dimension_coverage", report)

    def test_ranked_candidate_is_not_built_twice_and_still_finally_validated(self):
        from ds import create
        classifications = []
        real_classify = shots.classify_scene

        def classify(scene):
            classifications.append(json.dumps(scene, sort_keys=True))
            return real_classify(scene)

        with patch.object(shots, "classify_scene", side_effect=classify), \
             patch.object(shots, "_candidate", wraps=shots._candidate) as candidate, \
             patch.object(create, "_compile_with_projection", wraps=create._compile_with_projection) as final:
            result = create_portraits("女生在车站，4:5", count=1)
        self.assertEqual(len(result["options"]), 1)
        # Multiple directions are valid, but this request chooses exactly one.
        names = [call.args[2] for call in candidate.call_args_list]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertEqual(len(classifications), len(set(classifications)))
        self.assertEqual(final.call_count, 1)
        self.assertTrue(final.call_args.kwargs["delivery"])
        self.assertEqual(final.call_args.args[0], result["options"][0]["scene"])


if __name__ == "__main__":
    unittest.main()
