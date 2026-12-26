# 素材覆盖与能力入口

`ds assets coverage --json` 是离线盘点，不是审美打分，也不是成图验收。
**某维度素材数为 0，只表示没有以它为主 target 的直接选值条目，不表示功能空白。**

## 计数口径

- `primary_assets`：主 target 指向该维度的素材。
- `linked_assets`：通过 patches 联动写入该维度的素材；同一素材在同一维度只计一次。
- `preset_count`：组合预设独立计数，仅在 `preset` 行汇总；不与素材数量相加。
- `preset_writes`：展开预设后写入此维度的预设数量；不是新增素材数量。
- `primary_methods`／`linked_methods`：手法主目标／联动写入；不等于成图能保证的效果。
- `primary_methods_by_scope`：按指令正文复核的单帧、跨镜头参考、运动设计静帧、多图框和多次采集合成分别统计。`unreviewed` 不会被默认为单帧。
- `template_output_ids`：模板直接写入此维度；`template_input_ids`：模板要求先提供的维度。
- `related_template_ids`：经过核对、通过其他结构表达本维度的模板，例如用 layout 表达遮挡。
- `direction_ids`：按方向登记的实际可能写入字段统计，包括条件写入，不是名称猜测或已修改当前场景的声明；`direction_write_modes` 区分普通缺省、宽画幅缺省（epic-widescreen）与合并投影（isometric-diorama）。`ds directions --writes --json` 的 `writes` 提供同一写入契约。
- `structured_paths`／`capability_routes`：已有结构、命令和示例。`image_verification=not_performed` 表示未检查真实图片。

不同层可能作用于同一字段，不能相加成“总能力数”。`count_sources` 区分用户选定的素材目录和内置手法、模板、方向。
旧字段 `assets` 保留兼容：唯独 `dimension=preset` 行仍是预设数量；新消费者使用 `primary_assets` 和 `preset_count`。
`target_balance` 仅统计素材主目标，不能据此评价整个项目偏向人物或产品。

## 零主目标素材维度怎么用

### 画幅 aspect_ratio

在简报 `fields.aspect_ratio` 填 `"4:5"` 等宽高比，然后 `ds draft`；不要把“4K”当画幅。
常用 1:1、3:4、4:5、9:16、16:9 都使用同一个字段，不新增另一套画幅素材。

```bash
python -m ds resolutions --ratio 4:5 --json
python -m ds reframe --help
python -m ds preflight --help
```

`resolutions` 规划尺寸，`reframe` 处理既有布局变化，`preflight` 对照后端声明能力；均不证明图片已经按该尺寸生成。

### 遮挡 occlusion：绑定对象的单图范例

不新增“前景遮住一点”这类无法验证的通用文字素材。已有 `inside-container-viewpoint` 模板同时提供：
- 参数 `actor` 绑定已声明人物，`container` 绑定 `production.blocking.objects` 中的实际物件。
- 近侧口沿与上身有 `occludes` 关系，层级和归一化框位明确。
- 四个前景边缘与面部有 `no_overlap` 关系，脸部列为必可见。
- 缺少物件、脸已被排除、已锁构图冲突时拒绝应用，不静默覆盖。

直接运行仓库内完整示例：

```bash
python -m ds template show inside-container-viewpoint --json
python -m ds template preview examples/single-frame/occlusion-container-scene.json inside-container-viewpoint --params examples/single-frame/occlusion-container-params.json --json
python -m ds template apply examples/single-frame/occlusion-container-scene.json inside-container-viewpoint --params examples/single-frame/occlusion-container-params.json --json > /tmp/ds-occlusion-scene.json
python -m ds validate /tmp/ds-occlusion-scene.json --strict --json
python -m ds compile /tmp/ds-occlusion-scene.json
```

这是**单张、单人、静态画面**。改示例时同步修改物件声明及参数绑定；不要只换描述却留下旧对象 ID。
框位校验只能检查已声明布局，不能识别成图中的脸是否真的被遮挡；实际图片另用 `frame-review` 记录观察与量测。

### 审美 aesthetics、情绪 mood 与影调 grading

`ds directions --json` 列出已有方向。在简报选择 `"direction":"natural-raw"` 等 ID，再走 `ds draft`。
方向会共同设置风格、审美目标、光线与配色；自己已明确的固定项与它冲突时会报告。

`aesthetics` 当前有 20 项直接素材；`mood` 有 16 项直接素材。`grading` 有 1 项中性材质辨色填空素材，另有独立的 `fields.grading` 结构、九段影调/黑白场/调色/颗粒手法、7 项 [相机观感参考](camera-look.md) 及 `light-study` 对照入口。另有材质 material、纹理 texture 各 2 项绑定实际可见物件的结构化素材。商品 product 不添加虚构身份，仍为 0 项，可走只读单物路线。具体 [结构化填空素材](bound-content-assets.md)。三者不是同一计数项，不把素材数量当审美分数。

### 逐件服装 clothing / wardrobe

已有场景未指定衣装时，可显式运行 ds wardrobe recommend SCENE --subject ID --json 查看按情境拆分的可选逐件方案（不自动应用，不构成人物默认服装）。见 [自适应衣装推荐](wardrobe-recommendations.md)。

概括服装可继续用 `clothing` 字段；需要逐件选择、替换和确认时使用：

```bash
python -m ds wardrobe list --json
python -m ds wardrobe schema --json
python -m ds wardrobe preview --help
```

逐件数据写入 `production.look.subjects.<id>.garments` 与 `accessories`，颜色引用已声明色板。`clothing` 行显示零个主目标素材，不再被解释为“没有服装结构入口”。

### 连续性 continuity

已有 `locked_fields`／`varied_fields` 是本轮规格契约，不是自动串图功能：

```json
{
  "subjects.a.appearance": {"status":"specified", "value":"本轮人物外貌依据", "locked":true},
  "subjects.a.expression": {"status":"variable", "value":"自然微笑"},
  "continuity": {"status":"specified", "value": {
    "locked_fields":["subjects.a.appearance"],
    "varied_fields":["subjects.a.expression"]
  }}
}
```

上面是 SceneSpec 的 `fields` 片段。固定项必须真实设置 `locked=true`，同一路径不能又固定又可变。
同轮用 `revise`、`merge` 等保留契约；不同提示词用 `round` 清理旧锁及旧 continuity。
仅在已有独立画面明确需要对照基准时使用 `audit-series --baseline`；不新增组图、分镜或视频功能。

## 366 条手法适用范围复核

`ds method schema ID --json` 返回 `applicability`；`ds assets coverage --json` 返回 `method_scope_summary`。复核清单位于 `ds/review_data/scope_reviews.json`，按 33 个批次记录正文判断、例外和批次数量；数量与内置目录不一致时盘点会直接报过期，避免新条目悄悄继承旧结论。

本轮 366 条均已复核（含 7 项相机观感参考和 4 项区域成像与双端层次），`unreviewed=0`：

| 范围 | 数量 | 判定边界 |
|---|---:|---|
| `single_frame` | 343 | 一个完整静态画面或一次成像结果；长曝光、频闪、静帧动作仍属于此类 |
| `cross_frame_reference` | 4 | 需要前后帧、反切、切点或多个时间位置对照 |
| `motion_design_still` | 14 | 服务镜头/画幅运动设计，但只交付一个阶段或终点关键帧 |
| `multi_capture_composite` | 3 | 焦点堆栈、双重曝光、曝光融合，依赖多次采集或图层合成 |
| `multi_panel_composition` | 2 | 跨框接力与双联画，同一交付物含独立图框 |

这些标签不删除或禁用旧手法，也不表示图片已生成或已通过审美验收。分类解决“这条指令实际依赖什么”，不解决“生成结果是否好看”。
