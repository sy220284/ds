# External visual acceptance (not the DS runtime)

DS validates an authored visual plan. It does not generate, transform, score, or inspect images. This small standalone Python standard-library helper supports a separately run, human/agent-led visual experiment. No new DS command or dependency.

1. Freeze independent briefs, a strong professional **without DS** design and a same-content **with DS** plan, actual model inputs/prompt, DS input/output/version, model identity (unknown if unconfirmed), and allocation/order before generation. Match authoring and generation budget; generate two independent replicates per condition, use the same requested generator and settings, alternate arms in randomized order. Keep requests rejected by the service and unattempted slots separately; record any retry, never silently replace results.
   - Before freezing prompts, review their semantic diff. Hold the author-supplied subject, action phase, gaze, setting, medium, items, and explicit constraints equivalent in both arms (prefer identical wording for shared facts). Vary only the visual relationships under study. Do not replace an action with a static description, or turn a visibility/framing constraint into a physical object or protective cover. Treat ambiguity as an external authoring issue, not a DS preset or keyword rule.
   - For a transfer-only comparison, freeze a single DS plan and the same geometry/lighting targets before writing either arm. Both arms must express equivalent locations, extents, subject details, supports/contact, light receivers, material and mandatory content. A numeric-coordinate arm versus a relational-language arm is **not** a DS/no-DS aesthetic test. If the author-supplied support/contact placement is absent, settle it before generation; never let the model infer a floating object from a moved bounding box. Compare explicit author locks, soft design preferences, and model-unsupported controls separately.
   - For text-only execution, translate the selected design into concrete visual relationships first: where the eye lands, framing within existing boundaries, contact/support, light-facing surfaces and shadows, color area interplay and material/edge clarity. Keep an exact box/light value in the frozen measurement contract; express only essential numeric anchors in the input when the model can use them. Use native controls when available; do not dump the entire JSON or restate derived metrics as independent commands. Missing local color or incidence data remains unknown, not a requirement to invent a material or light.
2. Check actual generator capabilities. Use native dimensions/controls only if supported. Otherwise record a semantic/approximate target; no invented seed, camera control or exact resolution. For the built-in image tool used in the initial pilot, model version, seed and native size controls are not exposed; target ratio provided in prompt only.
3. Keep full native PNG files unchanged, including wrong ratios and failed attempts. Never crop, stretch or select only attractive outputs. Put experiment metadata in a private directory, not the repository. Before leaving a run or handing off to independent reviewers, retain the raw images, frozen manifests, anonymous pairs, observations, and the separate private key in durable authorized storage; verify that a fresh session can reopen them. Do not assume a temporary cloud workspace will persist. Report inaccessible evidence as unavailable rather than reconstructing it or regenerating samples. Manifest JSON: `{"briefs":[{"id":"unique","category":"portrait","brief":"shared task","aspect_ratio":"9:16","samples":[{"arm":"baseline","rep":1,"path":"native.png","status":"generated","prompt":"actual input","error":null,"attempted":true}]}]}`. Each brief pre-registers both conditions and both replicates. Failed slot uses `status:"failed"`, `path:null`, actual reason and whether attempted. Preserve raw size and request evidence.
4. Run `python pilot_review.py MANIFEST... --out NEW_REVIEW_DIR`. It fully decodes each single-frame upright PNG, records SHA-256 and aspect ratio relative error (initial 1% tolerance), and copies complete pairs unchanged to a randomized anonymous folder. Give reviewers only the `blind/` folder, not the private key, prompts or measurements. Never infer missing observations. Reviewers independently choose left/right/tie/uncertain on **overall aesthetics**, then separately record explicit goal adherence (e.g., full subject, light receiver, key direction, scale and camera geometry) and visible reasons. Allow intentional artistic deviations and unknowns. A failed generation cannot count as a tie or an aesthetic win; report it separately. One physical input file cannot fill multiple generation slots. Distinct files with identical bytes are preserved and counted; cross-brief identical hashes or missing hash provenance in reviewed samples prevent reporting an independence-based confidence interval.
5. Record normalized target and manually annotated observed boxes only where the same region is meaningful. `geometry_observation` compares width/height and center differences, and reports bounding-box IoU (not mask overlap or aesthetic score); initial tolerance 10 percentage points per extent and 7% per center axis is a study target, not a universal artistic rule. Assess protected region visibility, local illumination direction and shape, non-target drift, and material appearance separately. No automatic image quality score or claim of physical render precision.
6. After review, call `summarize_judgments(key, {"P001":"left",...})`; it reports win/tie/loss and an exploratory brief-weighted bootstrap interval. For multiple independent raters, aggregate each separately or freeze tie/consensus rule first. Repeated images are not independent briefs. Keep the preliminary pilot separate from a future locked formal test. Success goal: effect >=60% preference with 95% interval lower bound >50%, and no meaningful drop in hard constraints/efficiency; estimate sample size from pilot rather than treating this as demonstrated. Use explicit H/M/L confidence for qualitative failure attribution: design gap, external mapping gap, unsupported model control, generation divergence, uncertain. Update DS only for reproducible, clearly attributable and useful design defects.
7. Separate single-variable A/B (same unchanged content and design except the declared variable, same-source edit where supported) from this from-scratch paired experiment. Keep full output images and note incidental drift. Do not add a restriction or delete a meaningful design parameter from one failure. If repeated observations show indistinguishable technical roles and visual outcomes, merge or retire those fields only after checking distinctive uses.

Run offline helper tests: `python -m unittest -q` from this directory.

## 独立真实像素观察（可选）

`observe_image.py` 不属于 DS 包和三个核心命令；仅需安装独立评估环境的 Pillow：
```bash
python -m pip install -r requirements.txt
python observe_image.py mask target.png observed.png --protected detail.png
python observe_image.py color output.png region.png --target '#E4B596' --reference background.png
```

掩膜须由作者或外部已验证标注提供：像素255表示可见目标，0表示其他区域。只读不写原图；同向、同尺寸的 1/L 二值无透明 PNG，拒绝软掩膜、尺寸不符、自动阈值及重采样。目标非空，观察全空是缺失目标；可选保护区须是非空目标子集。输出实际面积份额、交并比、精确四邻域边界 IoU（含孔洞边界）、目标保留率、观察中新增像素比例、归一化重心偏差和保护区像素保留率。边界 IoU 对单像素偏移敏感；不同分辨率不直接比较。若蒙版没有区分遮挡，工具不声称观察到真正可见性。

颜色观察读取不透明正向8位 RGB PNG/JPEG，用同尺寸非空二值区域取样。ICC 标注图像转换到 sRGB（内存中），无色彩标签显式标记 assumed_srgb；拒绝非标准无 ICC 的 PNG gamma/色度、透明或未应用 EXIF 方向的影像。最多两千万像素。输出真实样本的相对亮度均值、D65 CIE L*a*b* 像素均值及其色相角（近中性色不报色相）、0.1 L* 分箱的最近秩 P90−P10 明度范围。可选目标/参考区域提供均值间 Delta E76 与参考区域有符号明度差；它们不是光源强度、白平衡校准、主观美学分数或逐像素一致性。区域必须按同一语义标注。非目标区域不参与局部统计。不对无同源、无对齐或含不明确色彩管理的图像宣称精度。

## 与 DS 决策绑定的像素证据（外部）

先安装当前 DS 和外部评估依赖，通过核心 design 导出协议 v2 的决策。
```bash
python observe_image.py evidence decision.json native.png annotations.json
```
`annotations.json` 以已经存在的 DS 区域 ID 为键，值只有 `observed`（明确标注的可见像素二值 PNG）和可选 `target`（同一网格的目标二值 PNG）：
```json
{"P":{"observed":"p-observed.png","target":"p-target.png"},"B":{"observed":"background.png"}}
```

工具先调用同一 DS 重放验收，再用已声明的区域/设计目标色计算像素证据，并记录相应决策、图像、标注及蒙版哈希。目标缺失时不推测保留率，观测全空时不编造颜色，并保留零可见结果。若已声明 separates 关系且两端均有实际颜色观察，则报告实测色差及亮度差和已声明目标亮度差。保护细部可使用其独立区域 ID 提供目标/观察掩膜。不自动分割、不改变图像、不返回美学胜率，不将观察回写模板。多帧输入须由作者另行明确提供单帧，不默认取首帧。
