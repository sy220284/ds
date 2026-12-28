# DS Core Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax.

**Goal:** Deliver a single coherent visual decision pipeline and verify all 100 optimization directions.
**Architecture:** Replace each decision owner in order with a canonical entity/fact/relationship result and shared constraint projection. Preserve proven behavior, measure reductions, and retire superseded branches only after testing.
**Tech Stack:** Python 3.14, stdlib, repository unittest/CI/quality tools, offline JSON contracts.
**Spec:** `docs/superpowers/specs/2026-12-28-ds-core-overhaul-design.md`

## Global constraints
- The current two parser releases precede any S1 production changes. The source of truth is the actual verified main, not an earlier preflight tree.
- Code-only and offline; no image generator, no external required language service, no fabricated evidence or unpublished private source material.
- Preserve explicit intent, author lock, 9:16 default, complete body by default, exact authored crop and ratio. No automatic stretch/crop, no unknown data asserted as fact.
- Use actual red→green reproductions, verified full suite and PR/main CI, no bypass. Update the 100-row ledger only with evidence.
- Each following stage has a plan expanded with precise interfaces/tests when its predecessor's actual main is frozen; do not promise future metrics as current results.

## Review focus
- A painted man, poster subject or reflection must not overwrite a live woman's identity.
- Two-hand support/hold is feasible; simultaneous incompatible use of the same palm is not silently admitted or switched to another hand.
- A negative receiver for direct light must not exclude legitimate reflected light or create a direct facial highlight.
- An authored full figure or ordinary portrait must not become a tiny figure because a style expects a landscape.
- A ready recommendation is replayable, an ambiguous conditional path is not ready, and an unmeasured fact is not a test pass.

### Task S0: Release and freeze
- [ ] Confirm PR #65 exact-head push and independent PR CI, current main/parallel PRs, merge with expected head; confirm actual main tree and full CI.
- [ ] Rebase/verify second optical delta on actual parser main; exact-head push, independent PR and actual main CI. Local preflight source is never a substitute for remote validation.
- [ ] Record actual main SHA, Python version, test counts and gate output. Run current development corpus (not holdout), fixed novel witnesses and ordinary create/choose/compile/recommend timing, call counts, bytes; keep observation and aesthetic results separate. Freeze fixture hashes.

### Task S1a: Fixed denominator witness gate
**Files:** `evaluation/overhaul/semantic-witnesses-dev.json`, new `tools/quality_semantic_gate.py`, new `tests/test_overhaul_semantic_gate.py`; retain `tools/quality_semantic_facts.py`.
**Interfaces:** `evaluate_case(expected: dict, observed: dict) -> dict` reports exact expected/forbidden/admission assertions with pass/fail/unmeasured; `gate_exit_code(results: list[dict]) -> int` returns 0 only if all designated assertions pass. Semantic witness records have fixed case ID, author text, expected live/depic. roles, required/forbidden fact predicates and expected admission. Do not silently shrink assertions when a case has no candidate.
- [ ] Write unit tests for absent positive, unavailable forbidden, invalid span, rejected valid case, valid matching case, correctly blocked invalid case; assert nonzero except proven valid cases. Run `python -m unittest discover -s tests -p test_overhaul_semantic_gate.py -v` and observe red.
- [ ] Implement gate without changing descriptive report or its semantics. Run those tests green, then run gate against baseline; retain honest red expectations for unsolved witness cases. Do not enable required CI until the designated production slice passes.
- [ ] Preserve source span checks and a fixed count of assertions, compare paraphrases by canonical fact/value rather than offsets. Record exact frozen SHA and gate summary.

### Task S1b: Fact graph and parser ownership
**Files:** `ds/semantic_facts.py`, `ds/author_facts.py`, `ds/intent_planner.py`; isolate new types and parser responsibilities behind a small core module, with regression tests in `tests/test_overhaul_author_graph.py`.
**Interfaces:** one typed source model containing entities (live, depicted, reflected, text, object, surface) and assertions (owner, predicate, value, object, polarity, modality, phase, span, source, lock). Its serialized versioned view must be truthful about completeness. Existing SceneSpec projection consumes it; authority remains author facts, not fields invented downstream.
- [ ] Test gallery live actor vs depicted man, correct live count and gaze relation; deny male live actor and false gender conflict. Test both paraphrases, explicit corrective colors and scoped exclusion, alternative/conditional relations and Chinese ratio expression, camera height independent of pitch. Reproduce expected red on frozen base.
- [ ] Build typed entity/actor attribution and shared scope resolution, replace overlapping ownership decisions rather than append a second parser. Preserve exact source and unresolved portions. Verify no unsupported assertion gets promoted. Add multi-person ownership as a bounded slice; do not claim wider coverage before testing it.
- [ ] Run focused author/intent/semantic/CLI end-to-end checks, existing development and old regression suites. S1a gate covers S1 assertions, records remaining S2/S3 witnesses as planned rather than counting them as success. Freeze and run independent holdout only after final candidate, not tuning. Full suite, publish S1 in small ordered slices; actual main green.

#### S1b.1 physical/referred entity boundary (first production slice)
- [x] Freeze `tests/test_overhaul_entity_scope.py` on pending optical source. Observed 5 failing assertions/subcases, 2 existing controls pass; exit 1. No production change in this preflight.
- [ ] On verified S0 main, route the existing represented-person scan, count and actor attribution through one typed scope result (original span, entity role, carrier, ambiguity, physical view). The authoritative scope must feed both `_count_details` and `_parse_text`, not add an unrelated second ownership heuristic. Preserve exact source offsets and current negation/off-frame/quote boundaries.
- [ ] Bare `画中/画里` is a represented carrier only in a proven locative or content phrase, never a substring match on `画面` or an unrelated person. A represented-only action cannot create a live subject. A live actor gazing at a proven represented entity keeps that target as a gaze relation and must not adopt its gender or age.
- [ ] Distinguish separate explicit live actor mentions from a correction or ambiguous repeated person. A known count does not authorize automatic individual-to-ID binding.
- [ ] Parse an explicit location + exclusive live roster as separate grounded facts (e.g. `展厅里只有一位女生`): no location invented from depicted contents. A compatible pronoun may bind the proven unique real actor, not the depicted target.
- [ ] Verify actual public plan/create regressions and the existing conservative represented/uncertain group controls. Split out any remaining ambiguity rather than making every sentence ready. Then project the same typed actor and entity facts into the fixed gate; never infer semantic completeness from mere text retention. Do not rewrite the frozen witness oracle.
- [ ] Run focused intent-count, owner, literal source, semantic-gate, packaging and exact old baseline regression. Full local and remote verification before a production PR. Keep remaining S1 corrections, camera, numeric and scopes as individually tested slices.

### Task S2: Body and geometry
**Files:** `body_contacts.py`, `portrait_motion.py`, `shot_semantics.py`, `shot_options.py`, `figure_scale.py`, `layout_geometry.py`, relevant visibility and transaction modules.
- [ ] Separate contact/hold ownership and support/phase from visibility, prove two hands vs same palm conflict, full figure and author close frame, explicit height and aspect. Use S1 graph.
- [ ] Joint fit with camera and actual silhouette bounds; preserve author scale and allow explicit near/far frame without unrequested stretching or cropping.
- [ ] Reproduce and fix black-white ordinary portrait inappropriately small, independently of style recognition. Check explicit environmental-first tiny subject stays allowed. Full regression and staged PR.

### Task S3: Light, material and color
**Files:** `portrait_cues.py`, `lighting.py`, `scene_visual_effects.py`, `palette_relations.py`, shared decision/result.
- [ ] Fixed witnesses direct light receiver vs explicit exclusion, reflected fill permitted, back and face visibility, multiple light roles and surfaces. Typed source→path→receiver→shadow relations and physical context with no invented carriers.
- [ ] Render only visible supported surfaces and color roles. Validate known light conflicts, old lighting cases and the gate's S3 rows. Full regression and staged PR.

### Task S4: Scene director
**Files:** `visual_director.py`, `scene_context.py`, `composition_policy.py`.
- [ ] Use one intent/geometry/physical result for the story beat, first/second reading, pose/gaze, spatial layers and restrained details; create deterministic contrasting station/garden/store briefs. Measure actual visible semantic differences, not scene word swaps.
- [ ] Preserve authored facts, ask only where missing facts change results; scene-appropriate suggestions instead of invented claims. Full regression and staged PR.

### Task S5: Catalog and recommendation
**Files:** `assets.py`, `method_family_view.py`, `adaptive_recommendations.py`, `adaptive_parameters.py`, `atlas_recommendation.py`.
- [ ] Resolve binding to observed entities first; distinguish complete/conditional/disabled/unexamined. Test recommended rows actually choose/replay/compile; no priority for diversity that violates author.
- [ ] Evidence-based effect equivalence, meaningful method families, no arbitrary near-duplicate deletions. One dominant method and useful supporting relation; measure recommendation apply rate and meaningful differences. Full regression and staged PR.

### Task S6: Unified projection
**Files:** `compiler.py`, `ds/render/unified_prompt.py`, `ds/render/compact_prompt.py`, `ds/render/director_projection.py`.
- [ ] One decision projection; deduplicate semantic relationships, omit invisible detail, convert routine numeric values into accurate professional terms without removing explicit exact requirements. Concrete natural visual relations, no internal schema/audit language.
- [ ] Test visibility, explicit value preservation, recognized relations, lean model-facing output and machine trace separately. Full regression and staged PR.

### Task S7: Workflow
**Files:** `ds/cli/__init__.py`, `flow_contract.py`, `workflow.py`, `relocate.py`, sequence/series and receipt modules.
- [ ] Run actual installed CLI create/choose/recommend/confirm/compile/replay/revise/merge/relocate/series/frame-review including malformed inputs, conditional binding and stale receipts.
- [ ] Separate summary from full machine evidence, explicit next commands, avoid unnecessary old mode compatibility, preserve user constraints through edits. Full regression and staged PR.

### Task S8: Architecture and performance
**Files:** use responsibility-based boundaries in the reviewed large functions, shared validation and decision layers; no new parallel engine.
- [ ] Profile frozen S0 inputs and identify repeated calls/byte contributors. Remove duplicate classifiers and validation/projection where canonical results suffice, separate advanced subsystems.
- [ ] Measure same workload, aim for ≥30% fewer repeat decisions/report bytes; prove no lost author facts or strict delivery checks. Full regression and staged PR.

### Task S9: Closure
- [ ] Independently verify all 100 direction ledger rows against code/actual test evidence, mark remaining limitations honestly; audit fixed-denominator gate and unmeasured cases.
- [ ] Test installation, all CLI surfaces, mutation/replay, malformed inputs, geometry, cross-module semantics; actual main CI green after every merged stage.
- [ ] Blind image review is pending explicit user restart, not substituted with prompt tests. Keep original sources and image-to-brief mapping; no reused/lost image reconstruction. Code work may report this residual validation blocker.
