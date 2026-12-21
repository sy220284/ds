# 构图可读性与离线单变量比较

这两个入口分别回答「规格有没有明确冲突」和「导出的 A/B 是否只改了一个值」。它们不调用生图模型，不读取图片，不评价真实成图。

## 1. 规格护栏

已接入 `ds validate`、`ds compile` 和 `ds coordination` 的现有一致性检查。`ds schema --json` 可查询具体词表（也可通过 Python `from ds.coherence import coherence_schema` 后调用 `coherence_schema()` 查看）。

### 远景与虹膜主焦点

只有以下条件同时成立，才返回 `COHERENCE_IRIS_SCALE_WARNING`：

- `framing.value` 是完整的命名景别，或对象中的 `shot` 是命名景别：全景、远景、大远景、极远景、环境远景、`wide`、`long`、`wide_shot`、`long_shot`、`full_shot`、`extreme_long_shot`。
- 存在有值的 `subjects.a.iris_color`（或 `character.iris_color`）。
- `focus.value.primary` 精确指向该字段；或者 `layout.attention[0]` 指向 `id: iris` / `id: a-iris` 且 `subject: a` 的锚点。

仅填写虹膜颜色、把虹膜设为次要目标、仅使用宽画幅或广角镜头，不触发提醒。提醒不阻止编译，也不表示远景绝不可能辨认虹膜：须在实际成图检查人物占比与细节。

```json
{
  "framing": {"status":"specified", "value":{"shot":"long_shot"}},
  "subjects.a.iris_color": {"status":"specified", "value":"深棕虹膜"},
  "focus": {"status":"specified", "value":{"primary":"subjects.a.iris_color", "description":"虹膜为首要观察目标"}}
}
```

上述是 `fields` 片段。其余主体和场景字段仍需按 SceneSpec 补齐。

### 动作必展示与裁手冲突

`subjects.a.action.value.must_show` 或主体/global `interaction.value.must_show` 可明确列出需要展示的手。支持 `hands`、`left-hand`、`right-hand`、`left_hand`、`right_hand`、双手、手部、左手、右手，以及 `subjects.a.hands/left_hand/right_hand`、`character.hands/left_hand/right_hand`。本地主体动作中的裸 `hands` 只指该主体；全局裸标识指任意主体。

这些标识也可以出现在 `framing.value.visible` / `excluded` 中。已有 `visible` 与 `excluded` 完全同名冲突仍由基础校验处理；新增护栏还处理双手与某一侧手之间的交集。

```json
{
  "subjects.a.action": {"status":"specified", "value":{"description":"右手握住陶杯把手", "must_show":["subjects.a.right_hand"]}},
  "framing": {"status":"specified", "value":{"shot":"中景", "excluded":["subjects.a.hands"]}}
}
```

这会返回 `COHERENCE_HAND_VISIBILITY_CONFLICT` 并阻止输出矛盾提示词。`framing` / `negative` 中完整短句「裁掉双手」「双手不入画」「双手不得入画」「双手被裁掉」也会被识别，可将双手替换为左手或右手。引文、招牌文字、假设句不识别。

仅说「递出杯子」或仅要求杯子可见，不自动推断必须露手。左手与右手、不同主体分别处理。此护栏不会分析照片里的裁切、手部结构或握持真实性。

## 2. 一次只改一个值的 A/B 导出

仓库自带无真实身份、无外部素材的合成案例。全部操作离线：

```sh
python -m ds validate examples/one-factor/synthetic-studio.json --strict --json

# 只改镜头机位
python -m ds.compare create examples/one-factor/synthetic-studio.json \
  --field camera.angle --value '"轻微俯拍"' --json > /tmp/ds-angle-ab.json
python -m ds.compare verify /tmp/ds-angle-ab.json --json

# 复合字段只选一个叶节点：只改光质，光向不动
python -m ds.compare create examples/one-factor/synthetic-studio.json \
  --field light --pointer /quality --value '"硬光"' --json > /tmp/ds-light-ab.json
python -m ds.compare verify /tmp/ds-light-ab.json --json
```

可选择构图、景别、镜头、光色、风格、后期，或已存在的主体动作/姿态/神态/视线字段。人物身份、头发、服装、场景、目标描述及其余所有数据保持原样。已锁定字段不可修改，未填写字段不能新增，A/B 值相同不能导出，双方均须通过严格 CLI 规格校验。

字段对象或数组需要 JSON Pointer 选择已有标量，例如 `/quality` 或 `/0`；单次不替换整个对象。自然语言的语义可能仍含多个变化，作者需确保文字只表达一个变量。系统验证的是「一个已记录的标量改动」，不是语义因果证明。

导出 JSON 包含：

- A/B 完整 SceneSpec 和完整正向提示词、对应 CLI issues。
- 唯一变更的字段、叶节点、前值和后值。
- 首轮计划 2 张；实际生成 0 张、调用 0 次、实际费用未知。
- `generator_compliance: not_tested`、`actual_image_quality: not_inspected`。

`verify` 用 A 的规格及变更记录重建 B，重新编译两条提示词，拒绝未记录字段变化、提示词被修改、声称已经生成或已经通过实图验收的比较包。它是当前编译器下的内部一致性验证，不鉴定材料来源，也不接受把人工图片评审结论直接填进去冒充代码结果。升级编译器后可重新导出。

### 后续真的生图时

另行确定预算与生成入口；固定模型/版本、模型参数、人物参考、场景和可用随机种子，只改目标变量。分别生成 A/B 独立图，再人工检查：变化是否落实、身份/地点是否漂移、非目标细节是否被改动、构图是否更清楚。记录实际模型回执、尺寸、耗费和失败次数。相同种子不是跨模型或跨调用的完全一致保证。

离线比较包始终保留「模型效果未测试」。实际图片评审与回执另存，不覆盖 CLI 规格验证状态。
