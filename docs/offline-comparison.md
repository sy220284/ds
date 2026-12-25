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

### 胸上构图与长衣摆、脚部、关键道具

`framing.value.shot` 可以明确选择 `chest_up`、`upper_body`、`胸上中近景` 或 `上半身裁切` 等。也识别完整景别短句和少量明确补语，例如「胸上中近景，关键动作和手保留」。普通「中近景」、宽画幅和广角镜头并不等于指定人体裁切。

- **报错 `COHERENCE_CROP_VISIBILITY_CONFLICT`**：明确上半身裁切，又在 `framing.visible`、构图/场景/服装/姿态/动作/交互 `must_show` 或关键布局锚点明确要求长衣下摆、完整长衣长度、脚部、鞋子、脚接地点或脚和路缘的位置关系。可使用 `long_coat_hem`、`full_long_garment_length`、`feet`、`left_foot`、`right_foot`、`shoes`、`foot_ground_contact`、`curb_contact`，也可绑定主体，例如 `subjects.a.left_foot`。完整指令「落地衣摆必须入画」也属于明确要求。
- **仅提醒 `COHERENCE_CROP_READABILITY_WARNING`**：长衣摆展开或脚下/路缘承担构图与动作信息，但没有声明必须入画；或者只要求 `garment_hem`、`full_garment_length`，衣物长短仍不明确。提醒不阻断提示词输出。
- **同名道具冲突**：`must_show: ["map-fold"]` 与 `framing.excluded: ["map-fold"]` 矛盾；不因「胸上中近景」推定地图或背景路缘不可入画。支持确切短标识（如 `map-fold`、`object:map-fold`、`地图折痕`），不自动把「地图」与「地图折痕」视作同一项。对布局锚点原样同 ID 的保留/排除冲突继续使用 `FRAMING_LAYOUT_CONFLICT`；新增护栏支持明确 `keep: true` 或 `attention` 中的已命名身体细节锚点参与景别判断。

例如以下 `fields` 片段会报错：

```json
{
  "framing": {"status":"specified", "value":{"shot":"chest_up"}},
  "subjects.a.clothing": {"status":"specified", "value":{"description":"灰色落地长外套", "must_show":["long_coat_hem"]}}
}
```

两条比较样稿中，「人物偏右，左侧留出落地衣摆的展开空间，不做商品海报」和「路面斜线从画边指向人物脚下，地图轮廓压住一处纯色」在同一胸上景别下都只有提醒。前者可改为能看到衣摆的景别，或将重点改为领口、门襟和上身材质；后者可补脚与地面的取景，或将引导线改为可入画的手和地图。普通背景描述、引语和假设句不当作硬性要求。规则与词表见 `ds schema --json` → `coherence.composition_readability.lower_frame`。

### 已注册手法、资产与当前画面事实的硬冲突

已知配方必须服从同一画面中已经明确选定的事实。以下检查在普通规格验证、严格交付、协调门禁、资产/手法应用、组合与自适应推荐的共同验证入口生效；发生矛盾时报错，不会自动更换原有字段或锁。

| 诊断 | 确切触发 | 修复方式 |
| --- | --- | --- |
| `COHERENCE_COLOR_CONFLICT` | 全幅无彩／灰阶，与 `ds-aesthetic-colour-treatment` 仍在场景中生效的明确色偏（青橙、绿红、冷蓝紫之一且影响强度大于零） | 统一全局色彩方向，或选不引入色相的明度处理 |
| `FACE_TEETH_VISIBILITY_CONFLICT` / `FACE_MOUTH_EXPRESSION_CONFLICT` | 同一主体的结构化闭唇或不露齿，与资产 `smile-broad-open` 的明确上齿可见相冲突 | 统一该人的表情、唇部状态与笑容 |
| `COHERENCE_HAIR_TIE_CONFLICT` | 同一在画主体明确完全散发／未扎，与高束马尾资产 `hair-style-soft-high-ponytail` 同时存在 | 在原字段明确保留散发或改为扎发 |
| `FRAME_SHOT_SCALE_CONFLICT` | 单一在画主体同时保留半身、全身或头肩／面部互斥景别，且有对应仍有效的全身或近景注册配方 | 选择一种景别；替换旧景别而非 `--append` 叠加 |
| `FRAME_EMPTY_SHOT_ACTOR_CONFLICT` | 单主体人像中明确要求人物入画，又应用空镜手法 `atl-11-50e36abc7cc1` 要求行动主角不入画 | 选择含人物的构图，或明确调整逐镜可见性与原构图说明 |

来源 ID 本身不构成证据，须仍保留相应注册指令。局部点色、零强度调色、缺少眼/唇状态的泛化微笑、不同人物的不同表情、非固定的默认散发、换用单一新景别、无人物的场景或明确画外的保留角色均不因这些规则误判。多人物的无归属景别/配方不会被强行绑定到某一角色；引文、假设、自由叙述和未注册指令不做任意语义推断。检查的是规格中的确证事实，不是实图一致性或美学合格证明。

## 2. 一次只改一个值的 A/B 导出

仓库自带无真实身份、无外部素材的合成案例。全部操作离线：

```sh
python -m ds validate examples/one-factor/synthetic-studio.json --delivery --json

# 只改镜头机位
python -m ds.compare create examples/one-factor/synthetic-studio.json \
  --field camera.angle --value '"轻微俯拍"' --json > /tmp/ds-angle-ab.json
python -m ds.compare verify /tmp/ds-angle-ab.json --json

# 复合字段只选一个叶节点：只改光质，光向不动
python -m ds.compare create examples/one-factor/synthetic-studio.json \
  --field light --pointer /quality --value '"硬光"' --json > /tmp/ds-light-ab.json
python -m ds.compare verify /tmp/ds-light-ab.json --json
```

可选择构图、景别、镜头、光色、风格、后期，或已存在的主体动作/姿态/神态/视线字段。人物身份、头发、服装、场景、目标描述及其余所有数据保持原样。已锁定字段不可修改，未填写字段不能新增，A/B 值相同不能导出，双方均须通过与 `ds compile --delivery` 相同的交付校验；这不是草稿预览入口。待确认作者原文须先核实，按提示修订或显式 `ds confirm-intent SCENE --accept-prose`（重新保存场景），然后重新 create。任何一侧被阻断都不导出 A/B 提示词。

默认 `--prompt-style legacy` 保持旧比较入口提示词，不自动切换到主 CLI 的 full；亦可明确使用 `--prompt-style full` 或 `compact`，与单镜 compile/handoff 对应样式相同。可增加 `--require-coordination`，使双方通过与单镜相同的可选协调复核门禁。比较不调用模型或后端预检。

字段对象或数组需要 JSON Pointer 选择已有标量，例如 `/quality` 或 `/0`；单次不替换整个对象。自然语言的语义可能仍含多个变化，作者需确保文字只表达一个变量。 若 A 的共同创作目标 goal 明确写了某项旧取值，且 B 的改动将其删除（不是引用文字或已登记的等价表达），比较包会整体拒绝，A/B 两侧都不导出提示词。请先用 ds revise 明确保存不指定实验变量取值的共同中性目标，核对后重新 create；不会替作者改写任一侧 goal。旧 v1 和 v2 包 verify 同样复核此条件。系统验证的是「一个已记录的标量改动」，不是语义因果证明。

导出 JSON 包含：

- 新版 v2 A/B 完整 SceneSpec 和指定样式的正向提示词、对应 CLI issues；每侧保留与单镜 handoff 相同的原始场景 SHA-256、哈希口径和协调状态。
- 明确的交付、提示词样式和协调门禁策略；verify 按记录重放。
- 唯一变更的字段、叶节点、前值和后值。
- 首轮计划 2 张；实际生成 0 张、调用 0 次、实际费用未知。
- `generator_compliance: not_tested`、`actual_image_quality: not_inspected`。

`verify` 用 A 的规格及变更记录重建 B，重新编译两条提示词，拒绝未记录字段变化、提示词被修改、声称已经生成或已经通过实图验收的比较包。它是当前编译器下的内部一致性验证，不鉴定材料来源，也不接受把人工图片评审结论直接填进去冒充代码结果。升级编译器后可重新导出。旧 v1 包仍按 legacy 样式逐字重新编译并执行当前交付门禁；如果有待确认原文、规格冲突或提示词已经因编译器变化而不一致，verify 会拒绝，请核实原场景后重新 create。不会自动升级、修改已保存提示词或把历史草稿标为可交付。

文件、stdin（`-`）和 `--value` 使用与主 CLI 相同的严格 UTF-8 JSON 解码，拒绝重复键、非有限数字、无效 UTF-8 字符；允许 UTF-8 BOM。

### 后续真的生图时

另行确定预算与生成入口；固定模型/版本、模型参数、人物参考、场景和可用随机种子，只改目标变量。分别生成 A/B 独立图，再人工检查：变化是否落实、身份/地点是否漂移、非目标细节是否被改动、构图是否更清楚。记录实际模型回执、尺寸、耗费和失败次数。相同种子不是跨模型或跨调用的完全一致保证。

离线比较包始终保留「模型效果未测试」。实际图片评审与回执另存，不覆盖 CLI 规格验证状态。
