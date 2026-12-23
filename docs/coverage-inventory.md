# 素材覆盖与能力入口

`ds assets coverage --json` 是离线盘点，不是审美打分，也不是成图验收。
**某维度素材数为 0，只表示没有以它为主 target 的直接选值条目，不表示功能空白。**

## 计数口径

- `primary_assets`：主 target 指向该维度的素材。
- `linked_assets`：通过 patches 联动写入该维度的素材；同一素材在同一维度只计一次。
- `preset_count`：组合预设独立计数，仅在 `preset` 行汇总；不与素材数量相加。
- `preset_writes`：展开预设后写入此维度的预设数量；不是新增素材数量。
- `primary_methods`／`linked_methods`：手法主目标／联动写入；不等于成图能保证的效果。
- `primary_methods_by_scope`：已复核单帧、跨镜头参考、尚未逐条分类分别统计。未分类不是单帧已验收。
- `template_output_ids`：模板直接写入此维度；`template_input_ids`：模板要求先提供的维度。
- `related_template_ids`：经过核对、通过其他结构表达本维度的模板，例如用 layout 表达遮挡。
- `direction_ids`：实际写入此维度的艺术方向，不是名称猜测。
- `structured_paths`／`capability_routes`：已有结构、命令和示例。`image_verification=not_performed` 表示未检查真实图片。

不同层可能作用于同一字段，不能相加成“总能力数”。`count_sources` 区分用户选定的素材目录和内置手法、模板、方向。
旧字段 `assets` 保留兼容：唯独 `dimension=preset` 行仍是预设数量；新消费者使用 `primary_assets` 和 `preset_count`。
`target_balance` 仅统计素材主目标，不能据此评价整个项目偏向人物或产品。

## 四个零素材维度怎么用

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

### 审美 aesthetics

`ds directions --json` 列出已有方向。在简报选择 `"direction":"natural-raw"` 等 ID，再走 `ds draft`。
方向会共同设置风格、审美目标、光线与配色；自己已明确的固定项与它冲突时会报告。
也可不选方向，直接填写具体审美目标。无需再复制相同方向成另一套素材；不要用主观分数代替画面检查。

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

## 连续性旧手法范围

`ds method schema ID --json` 返回 `applicability`，不删除旧手法，不改变它原来的执行结果。

| 手法 | 范围 |
|---|---|
| 同机位省略 `atl-11-7f4dbf3d3f64` | 正文已限定只呈现一个时刻、不增加过渡小格，保留为单帧叙事 |
| 轴线控制 `atl-19-48605ced8bd8` | 正文涉及相关镜头、反切、换侧，标跨镜头参考 |
| 形状匹配转场 `atl-19-71052e5e9766` | 涉及上一镜、下一镜，标跨镜头参考 |
| 动作匹配剪接 `atl-19-c77a69885b49` | 涉及两个关键帧和切点，标跨镜头参考 |

因此这四条不能算作四项单帧能力，也不能仅凭标题把第一条错删为视频功能。
