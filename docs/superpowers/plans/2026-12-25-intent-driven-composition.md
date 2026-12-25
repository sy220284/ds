# 意图驱动构图决策链 Implementation Plan

> For agentic workers: use superpowers:executing-plans with test-driven-development. Run each test red then green; record results per task, conduct final review.

**Goal:** 修复构图趋同、信息丢失、规格语言泄漏、风格名实不符、比例与动作缺陷，保持 #28 闭环。
**Architecture:** extend existing planner, composition_policy, shot_options, direction/style services, compact projection, motion/geometry and scene-effect modules; no second SceneSpec. Evidence/decision report additive.
**Tech Stack:** Python 3.14, stdlib/unittest, existing quality tools.
**Spec:** docs/superpowers/specs/2026-12-25-intent-driven-composition-design.md

## Global constraints
No new runtime deps/online backend; retain legacy interface, user values, source locks and explicit sizes; branch only, no main merge. Default single 20 female shoulder-length loose hair, no automatic clothing or marks. Photograph vs stylized and explicit scene roles are distinct. No private inputs in Git.

## Review focus
- Dense clauses with scene label followed by person action/gaze/hair, quoted content and questions, multi-person ambiguity.
- Explicit framing, symmetry, ratio, user locks; no impossible diversity fallback.
- Pose and scale extremes, visible foot requirements, partial crop, stylization.
- Percentages in generated geometry vs user-authored text, visible facts vs handoff controls.
- Missing preset object binding, strict compile and backend status; CI coverage evidence retained, no generated images in public repo.

## Tasks
### 1. Baseline and facts
Files: tests/test_intent_decision.py, ds/intent_planner.py, ds/create.py; tools/intent_decision_benchmark.py.
- [ ] Freeze synthetic briefs and original outputs outside git; add rerunnable offline benchmark cases (23 directions, explicit 4:5, expression, gaze, hair, full/partial, pose, styles and locks). Record exact baseline tree.
- [ ] RED: hair full phrase and multiple details remain structured or explicit residual; label-separated or unlabeled controls parse conservatively; full text not silently lost; explicit ratio not conflated with head count. Create response includes additive fact receipt.
- [ ] GREEN: extend existing parser evidence/receipt with actual span attribution; preserve ambiguity and existing label rules. Test planner, create, goal preservation, no regression.
### 2. Intent and candidate selection
Files: ds/composition_policy.py, ds/shot_options.py, ds/create.py, ds/directions.py; tests/test_intent_decision.py.
- [ ] RED: 23 explicitly chosen directions no longer 22 same first choices; actual candidate geometry matches style; expression reading and full-action cases select appropriate legal crop. Exact scale/intent wins; partial status and historical exclusion retained.
- [ ] GREEN: shared intent/candidate decision metadata, typed soft direction priors, hard constraint screening, deterministic rank and novelty across visual strategy. Extend valid shot families only with geometry + projection + validator witnesses. Scoped direction constraints honor explicit author values; no global quota.
### 3. Prompt projection and actual light/construction
Files: ds/render/compact_prompt.py, ds/render/model_visual_language.py, ds/scene_visual_effects.py, ds/shot_options.py; tests/test_intent_decision.py.
- [ ] RED: generated layout numbers translated to visible prose with retained exact structured values; no duplicated gaze/expression or contradictory macro instruction; deliberate author's precise anchors and output sizes persist in handoff; scene light differs by context and role.
- [ ] GREEN: provenance-aware projection and semantic dedup, scene-grounded lighting/position/crop coordination; keep full/legacy compatible and user locks.
### 4. Geometry and motion
Files: ds/portrait_motion.py, ds/figure_scale.py, ds/action_stages.py, ds/shot_options.py; tests/test_intent_decision.py.
- [ ] RED: explicit head count, standing face-size conflict, wide/low-angle review, action-phase support/reach, stretch/yawn/backstep variants, lying and crouching; direct author and shot workflows. No blanket numerical anatomy in text.
- [ ] GREEN: extend existing shared geometry/pose and action cues, keep authored constraints exact, add deterministic review warnings and appropriate composition crop.
### 5. Style presets and inventions
Files: ds/directions.py, ds/style_presets.py, ds/style_preset_cli.py, shared existing validation/projection, tests/test_intent_decision.py.
- [ ] RED: default widescreen horizontal (explicit conflict explained); symmetry layout; Polaroid style vs framed presentation; preset apply uses a real common witness and refuses missing slots; scene negatives do not invent people/props or suppress necessary objects.
- [ ] GREEN: split direction semantics, explicit override/selection, reuse method apply and draft/compile; scope negative rules. No fake readiness.
### 6. Validation and feedback
Files: tools/intent_decision_benchmark.py, docs/intent-driven-composition.md, .github/workflows if necessary; tests/test_intent_decision.py.
- [ ] Benchmark before/after, 23 directions and varied briefs, regressions and strict compile/revise/recommend/style-preset chain, installation and quality gates; preserve coverage threshold and child proof. Address 30-minute CI timeout by correct parallel shards or bounded timeout with retained coverage.
- [ ] Independent same-model image A/B, fixed prompts/config, repeated samples when available; label visual results and limitations, compare per axis and do not overclaim. Actual images remain private.
- [ ] Final frozen full suite and wheel verification; review diff, update docs and commit only verified changes. Submit stacked PR on #28 branch if still open, otherwise branch against equivalent latest main; verify base and exact tree; wait CI, no automatic merge.
