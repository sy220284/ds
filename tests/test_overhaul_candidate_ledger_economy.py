"""Compact candidate report preserves the whole evaluated decision ledger."""
import json
from copy import deepcopy
from collections import Counter
import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.render.render_service import prepare_render_prompt
from ds.flow_contract import seal_report, choose_candidate
from ds.dimensions import ASSET_DIMENSIONS
from ds import unified_mode as mode

def size(value):
    return len(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode())

class CandidateLedgerEconomyTests(unittest.TestCase):
    def test_create_reports_reconstruct_exact_full_ledger_and_replay(self):
        brief="女生在车站"
        report=create_portraits(brief,count=3)
        before=deepcopy(report)
        self.assertEqual(report["delivery_status"],"ready")
        legacy=deepcopy(report)
        for option,expanded_option in zip(report["options"],legacy["options"]):
            compact=option["dimension_coverage"]
            self.assertEqual(compact["encoding"],"grouped-dimension-states-v1")
            axes=[axis for group in compact["states"].values() for axis in group]
            self.assertEqual(len(axes),91)
            self.assertEqual(set(axes),set(ASSET_DIMENSIONS))
            self.assertEqual({state:len(group) for state,group in compact["states"].items()},compact["counts"])
            rendered=prepare_render_prompt(compile_scene(option["scene"],delivery=True),"compact",None)
            self.assertTrue(rendered["ok"])
            self.assertEqual(rendered["prompt"],option["prompt"])
            exact=rendered["prompt_projection"]["dimension_coverage"]
            self.assertEqual(mode.expand_candidate_dimension_coverage(compact,option["scene"]),exact)
            expanded_option["dimension_coverage"]=exact
            self.assertLess(size(compact),size(exact)*.4)
        self.assertEqual(report,before)
        self.assertLess(size(report),size(legacy)*.7)
        sealed=seal_report(deepcopy(report))
        selected=choose_candidate(sealed,number=2)
        self.assertEqual(selected,report["options"][1]["scene"])
        after=prepare_render_prompt(compile_scene(selected,delivery=True),"compact",None)
        self.assertEqual(after["prompt"],report["options"][1]["prompt"])
        # Ledger is read-only diagnostic data, not permission to bypass actual
        # source scene digest, delivery checks, or author review.
        forged=deepcopy(sealed);forged["options"][1]["scene"]["goal"]="不同的目标"
        from ds.core.domain_errors import OperationError
        with self.assertRaises(OperationError):
            choose_candidate(forged,number=2)

    def test_compact_format_retains_declared_unknown_mixed_and_derived_records(self):
        from test_identity_contract import authored
        from test_compiler import field
        s=authored();s["detail_level"]="unified"
        s["fields"]["interaction"]=field("画外有人，另一位站在原地")
        s["fields"]["framing"]=field({"subject_visibility":{"a":{"mode":"offscreen"}}})
        for path in ("subjects.a.appearance","subjects.a.hair"):
            s["fields"].pop(path,None)
        s["fields"]["subjects.b.gaze"]={"status":"unknown","value":None,"source":"user:pending"}
        full=mode.dimension_coverage(s,["subjects.b.gaze"],["subjects.b.gaze"])
        compact=mode.compact_candidate_dimension_coverage(full,s)
        self.assertEqual(mode.expand_candidate_dimension_coverage(compact,s),full)
        self.assertEqual(compact["counts"],dict(Counter(r["state"] for r in full["dimensions"])))
        self.assertTrue(any(row["state"]=="mixed" for row in full["dimensions"]))
        self.assertTrue(any(record["state"]=="out_of_frame" for row in full["dimensions"] for record in row["records"]))
        changed_scene=deepcopy(s)
        changed_scene["fields"]["subjects.b.gaze"]={"status":"specified","value":"看向左侧"}
        with self.assertRaises(ValueError):
            mode.expand_candidate_dimension_coverage(compact,changed_scene)
        for bad in ("duplicate","missing","count","detail","erase_explicit"):
            changed=deepcopy(compact)
            if bad=="duplicate":
                group=next(iter(changed["states"].values()));group.append(group[0])
            elif bad=="missing":
                next(iter(changed["states"].values())).pop()
            elif bad=="count":
                changed["evaluated"]-=1
            elif bad=="detail":
                changed["details"]["not_an_axis"]={}
            else:
                changed["details"].pop("gaze")
            with self.assertRaises(ValueError):
                mode.expand_candidate_dimension_coverage(changed,s)

    def test_draft_preview_does_not_lose_pending_dimension(self):
        from ds.flow_contract import preview_scene
        from ds.compiler import _compile_with_projection
        report=create_portraits("女生在车站，若下雨就撑伞，否则收伞",count=1)
        self.assertEqual(report["delivery_status"],"needs_confirmation")
        row=report["options"][0]; self.assertEqual(row["prompt_scope"],"draft_preview")
        preview,_=preview_scene(row["scene"])
        compiled,frame=_compile_with_projection(preview,delivery=True,_draft_intent_preview=True)
        rendered=prepare_render_prompt(compiled,"compact",None,_frame=frame)
        self.assertEqual(mode.expand_candidate_dimension_coverage(row["dimension_coverage"],row["scene"]),
                         rendered["prompt_projection"]["dimension_coverage"])
        # Explicit confirmation changes provenance, not evaluated visuals.
        acknowledged=deepcopy(row["scene"])
        acknowledged["provenance"]["intent_review"]["state"]="accepted"
        self.assertEqual(mode.expand_candidate_dimension_coverage(row["dimension_coverage"],acknowledged),
                         rendered["prompt_projection"]["dimension_coverage"])
