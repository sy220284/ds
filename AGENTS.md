# Use ds from an agent

1. Give each person a stable ID. Record who owns each look, pose, garment, gaze and prop. If a brief asks to match a reference, separate the face, wardrobe, composition and light bindings. Keep private references outside the repository.
2. Use `ds schema --json` for the machine contract. Search the local catalog, read the chosen entry, then put the observable result into the scene and record the catalog ID in the field's `source`. Pick one primary visual method; add secondary methods only if their effects support the goal.
3. Use `ds validate scene.json --strict --json`. Fix errors rather than asking the renderer to infer missing decisions. Use an explicit `not_applicable` only where a dimension genuinely does not apply. Keep observations from a reference separate from creative choices.
4. Use `ds compile scene.json --json`. Pass the complete prompt and the explicitly selected references to the production tool separately. Do not claim that the compiler matched a face or inspected an image: it only checks and renders the supplied specification.
5. For a series, lock face, hair, wardrobe and continuity as requested. Set only eligible changing fields to `variable`; provide specific options and a seed. Compile each output as its own complete scene. For an edit, use `ds revise` and inspect `ds diff` before compiling again.
6. Never publish a local catalog, reference PDF, source photo, actual project configuration, or generated user image with the public code. Use synthetic fixtures in changes and tests.
