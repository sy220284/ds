# Plan
Base verified remote main 555c096 with exact local tree 69f3b799. Python 3.14.11. Separate branch codex/flow-contract. Tests first for each stage. 
1. intent_planner: finite location and standalone controls + fact receipt ownership; regression tests test_flow_contract.py & test_intent*, test_atlas_create, test_create_portraits. 
2. provenance/validation/create: draft pending/explicit acknowledgement, delivery gate, same round protection, no prompt silently sent; CLI create preview versus deliverable; tests pending/accept/edited/incompatible/legacy. 
3. CLI candidate report --out, concise --summary, choose, history; read-only recommend summary and exact next steps; update onboarding. Tests actual CLI outputs/stale/no overwrite/project history.
4. review: visible general criteria, readiness semantics and failure correction; test synthetic observations only, source/plan identity and unknown. 
5. end-to-end representative positive/negative paths, full suite shards, pyflakes, scoped mypy, import smoke, wheel installed inventory. Verify changes and submit isolated PR targeting exact current main; remote CI monitor, don't merge without request.
