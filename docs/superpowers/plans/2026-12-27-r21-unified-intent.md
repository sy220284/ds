# R21 Unified Intent Implementation Plan

**Goal:** Admit open-vocabulary concrete scenes and normalize verified author predicates before planning geometry, without invented details or silent contradictions.
**Architecture:** Keep one author-owned fact representation and existing scene fields/receipts; extend the bounded grammatical parser, not the photography catalogue. Share exact source-span interpretation and polarity across parser and downstream motion/scene classification.
**Tech Stack:** Python 3.14, stdlib/unittest, offline CLI.
**Spec:** R21–R26 plan approved 2026-12-27 18:41 CST.

## Constraints
No external model dependency, no changes to 9:16 complete-figure default, no crop, no weakened explicit locks/strict validation, no unverified entity or light source. R21 only; defer joint visual plan to R22. No PR until baseline and regression evidence reviewed; branch based on #60 exact tree, rebase only after #60 merged. Do not broaden open grammar by silently assigning arbitrary unparsed text as scene. All author choices preserved in literal receipts.

## Tasks
1. Freeze fresh corpus of >=100 clear natural-language briefs and separate contradictions/ambiguities. Record exact baseline ready/conditional/blocked and fact fidelity, not just status. Include held-out rows and avoid changing fixtures during implementation.
2. Reproduce missing place and seated modifier failure at create/plan. Test whole source place and separated action/polarity/quoted traps. Use shared locative span grammar with open lexical nouns at grammatical boundaries, not a new location catalogue. Existing known place parses remain intact; uncertain tails remain residual.
3. Reuse a shared affirmative posture predicate in parser and geometry; manner adverb must not erase physical seated support. Preserve exact wording, block negatives, subject/quoted scopes and incompatible combinations.
4. Consolidate duplicated fact classification where demonstrably redundant; test same source facts through create, plan, revise and strict compile. Keep provenance, ownership and canonical values. Profile repeated classification; do not add a second speculative parser.
5. Run corpus before/after and actual project CI plus installed journey. Test a frozen holdout, report missed cases honestly. Remain on R21 until actual ready+faithful target is met or report the specific residual cause. No scoring or image-quality claims from text-only tests.
