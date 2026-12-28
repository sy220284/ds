"""Evidence mapping must never convert missing/paused checks into passes."""
import copy
import json
from pathlib import Path
import unittest

from tools.quality_direction_witnesses import Outcomes, grade_directions, validate_manifest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "evaluation/overhaul/direction-witnesses.json").read_text())
IDS = [r["id"] for r in json.loads((ROOT / "evaluation/overhaul/directions.json").read_text())["directions"]]


class DirectionWitnessTests(unittest.TestCase):
    def test_fixed_100_directions_and_no_image_substitutions(self):
        self.assertEqual(len(validate_manifest(MANIFEST, IDS)), 100)
        for mutate in (
            lambda m: m["directions"].pop(),
            lambda m: m["directions"][0].update(witness_tests=[]),
            lambda m: m["directions"][0].update(witness_tests=[{}]),
            lambda m: m["directions"][0].update(witness_tests=["os.system"]),
            lambda m: m["directions"][98].update(witness_tests=m["directions"][0]["witness_tests"]),
            lambda m: m["directions"][0].update(remaining_kind="code_gap", remaining=None),
        ):
            with self.subTest(mutate=mutate):
                bad=copy.deepcopy(MANIFEST)
                mutate(bad)
                with self.assertRaises(ValueError):
                    validate_manifest(bad, IDS)

    def test_missing_partial_and_paused_are_not_scope_passes(self):
        rows=MANIFEST["directions"]
        observed={n:"pass" for r in rows for n in r["witness_tests"]}
        self.assertEqual(grade_directions(rows, observed)[98]["witness_result"], "image_paused")
        self.assertEqual(grade_directions(rows, observed)[1]["witness_result"], "scoped_witness_pass_remaining")
        first=rows[0]["witness_tests"][0]
        observed.pop(first)
        self.assertEqual(grade_directions(rows, observed)[0]["witness_result"], "not_measured")
        observed[first]="fail"
        self.assertEqual(grade_directions(rows, observed)[0]["witness_result"], "fail")

    def test_subtest_failure_and_partial_skip_never_promoted(self):
        class Fixtures(unittest.TestCase):
            def test_pass(self): pass
            def test_fail(self):
                with self.subTest(i=1): self.fail("bad")
            def test_skip(self):
                with self.subTest(i=1): self.skipTest("unmeasured")
            @unittest.expectedFailure
            def test_expected(self): self.fail("unresolved")
        cases=unittest.defaultTestLoader.loadTestsFromTestCase(Fixtures)
        result=Outcomes()
        cases.run(result)
        states={k.rsplit(".",1)[-1]:v for k,v in result.outcomes.items()}
        self.assertEqual(states, {"test_pass":"pass","test_fail":"fail","test_skip":"not_measured","test_expected":"not_measured"})
