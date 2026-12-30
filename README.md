# ds｜画面规格命令行

把构图、审美、光色、材质、机位和人物动作写成一份可复用的 JSON。ds 检查漏项、生成提示词、控制系列变化；不替你生图，也不把审美偏好当成程序能判定的正确答案。

## 从源码离线运行

只需 Python 3.14.x。在仓库根目录执行，无须安装、联网或配置账号：

```sh
python -m ds start
python -m ds --help
python -m ds validate examples/00-portrait-single.json --strict --json
python -m ds compile examples/00-portrait-single.json
```

如果本机已装好 setuptools（≥61）及 wheel，可运行 `python -m pip install --no-index --no-deps --no-build-isolation .`，之后用 `ds` 替换 `python -m ds`。直接从源码运行不依赖这些打包工具。

## 第一次使用：从一张图开始

意图驱动的候选按景别、主体阅读职责、场景及方向先验共同排序，而不是给每套风格相同框位。详见[自适应构图决策链](docs/intent-driven-composition.md)。单人构图可以先试 `python -m ds create "雨后的街角，一个女生回头微笑" --count 5`。查看[一句话创作、历史与复核](docs/create.md)了解默认值、场景复用和纠偏。

建议日常单人创作使用四步快速链（不生成图片）：

```sh
python -m ds create "雨后的街角，一个女生回头微笑" --count 3 --out candidates.json
python -m ds choose candidates.json --number 1 --out scene.json
python -m ds compile scene.json --out handoff.json
# 外部成图后；actual.png 改为实际图像路径
python -m ds frame-review scene.json --handoff handoff.json --artifact-image actual.png --json > review-plan.json
```

按实际候选序号选择，未确认原文随场景保存为待确认状态；核对后修订请求或明确 `confirm-intent --accept-prose`。精修可选 `python -m ds recommend scene.json --atlas --out recommendations.json`，仅对报告中可重放的 ready 项按给出的 choose 指令执行；conditional 根据 next_command / binding_parameters 补真实绑定并重新推荐。后续编译和复核必须使用最新选定的规格。多人、无人和精确简报用原有 `plan` / `apply-plan` 或 `draft`，明确主体并检查缺口，不自动套单人流程。成图后按验收清单提供真实观察，再加 `--observed observations.json --strict-production` 复查。

`--out` 不覆盖旧文件。choose、confirm-intent 和 apply-plan 另存场景后默认显示摘要，需要原样 SceneSpec 时显式加 `--json`；无 `--out` 的原格式保持。compile --out 自动启用 delivery 和 require-coordination，并保存完整 handoff；失败不保存。显式机器接口 `compile SCENE --delivery --require-coordination --handoff --json` 保持兼容，不带完整门禁的 plain compile 标为预览。

运行 `python -m ds start` 查看「描述 → 选择/精修 → 导出 → 复查」的可复制路径，`--help` 按核心和高级能力查找原命令。
`start --example brief`、`params`、`selections`、`blocking` 分别输出真实可运行的 JSON 样例，
无需翻源码找字段。完整教程见 [女生在螺旋楼梯上回眸](docs/first-task.md)。
整句找候选与状态精确匹配见 [用日常短语找选项](docs/search-retrieval.md)。
在已选手法/场景和参数基础上，可使用只读 [自适应选值与组合推荐](docs/adaptive-recommendations.md) 检查可用候选、禁用理由与共同见证。
新单人创作按镜头职责应用可撤销的低风险默认；已有场景可以用 [`ds recommend SCENE --atlas --json`](docs/atlas-recommendation.md) 检查真实严格交付共同见证、条件与禁用原因。
服装留空时可用 [`ds wardrobe recommend SCENE --subject a --json`](docs/wardrobe-recommendations.md) 查看上下文相容的可选组合，不会自动填衣服。
这些是主动选取的教学设定，不会成为其他任务的默认人物、风格或生理状态。

## 智能体用法

从短简报起稿可用 `draft BRIEF --json`，明确选择统一画风可用 `directions --json`。看 [人物创作流程](docs/人物创作流程.md) 的三镜示例；`validate --delivery`、`compile --delivery` 和 `audit-series --baseline` 负责出提示词前的交付校验。

普通人像简报省略 `subjects` 时，`draft` 默认准备一位人物 `a`。每位人物默认 **20 岁、女性、披肩散发**。可用 `subjects.a.appearance` 和 `subjects.a.hair` 分别指定其他外貌和发型，或用 `prepare` 留待填写。已有外貌、发型、身份参考、显式 `unknown` 和 `not_applicable` 优先。默认项可编辑，来源为 `default:person`。

场景和商品简报不默认加人。编译已有规格时，只为已声明的人物补齐缺省项，保留名单和角色别名，不回写输入文件。用 `python -m ds schema --json` 查看 `person_defaults`。

1. 场景写“画面里有什么”，目标写“先看哪里、希望读到什么”，不用把同一幕重述两遍。按需查询目录，只选择能落到画面上的手法。
2. 把要求写到对应字段，锁住身份、服装等不能动的内容；不知道的记为 `unknown`，不适用的记为 `not_applicable`。
3. 使用 `compile SCENE --out handoff.json` 严格核对交付；成功才把提示词及明确绑定的参考、结构化条件交给经授权的出图工具。系列图用 `variants`，改图用 `revise` / `merge`，改完用 `diff` 查实际变化。

```sh
# 从 stdin 读单人规格；接下来的 variants、revise 和 merge 使用明确指定的双人演示数据。
cat examples/00-portrait-single.json | python -m ds compile - --json
python -m ds variants examples/01-portrait.json --options examples/04-series-options.json --count 4 --seed 7 --json
python -m ds revise examples/01-portrait.json --changes examples/05-expression-change.json --json > portrait-revised.json
python -m ds diff examples/01-portrait.json portrait-revised.json --json
python -m ds merge examples/01-portrait.json examples/06-light-overlay.json --json
python -m ds schema --summary --json
```

系列示例有意选择 [双人交接](examples/01-portrait.json)，锁住两位虚构人物的外貌、发型、服装，开放构图、机位和一人的动作。单变量对照只传一个轴；组合探索可传多个轴，无须重写人物描述。焦距、对焦距离等候选在组合后遇到校验冲突时，`variants` 会按同一种子跳过错误组合并补抽，仍不足才报告有效数量、搜索范围和主要冲突。需要改已锁字段时，按字段显式传入 `--unlock`。变体选项 JSON 是“字段路径 → 候选值列表”，改图 JSON 是“字段路径 → 新值”，合并输入含 `fields` 与完整字段记录；未覆盖的 `specified` 字段合并后标为 `inherited`，值和锁不变。可用 `--help` 查看每条命令的完整参数。

`variants --report --json` 可选返回带 `variants` 的搜索报告：请求量、排除基准后的不同组合数、实际检查/返回/拒绝数量、失败原因和修正路径。数量不足仍以非零退出，不把未完成集合伪装成成功，也不改变默认的裸场景数组。 原规格可严格交付时，候选也必须通过对应严格/交付检查；草稿仍可探索，但报告明确标为 draft_only，不能当作交付就绪。变体中换景同样必须能精确同步原目标，不能证明的候选会被单独拒绝并按原种子补抽；确需新目标时用 `series-plan` 为每镜明确 purpose。`merge --receipt` 与 `revise --receipt` 可返回新 `scene` 及目标变更回执（前后 goal、是否变更、作者显式修改或精确字段同步、变动路径）；默认仍返回 SceneSpec。合并默认只采用叠加字段，不采用不同的 `overlay.goal`；忽略时 stderr 提示 `overlay_goal_ignored`，回执中 `goal.ignored_overlay_goal` 为 true。旧字段的精确目标片段仍可同步。确需采用叠加层新目标，须显式使用 `merge --replace-goal`（叠加层必须提供 `goal`）；Python API 使用 `merge_scenes(..., replace_goal=True)`。若希望拒绝任何不同叠加目标及隐式目标同步，加互斥的 `--preserve-goal`。主动替换已写场景而无法精确同步旧目标时，须在同一次 `revise` 明确填入 `goal`，或在 `merge --replace-goal` 确认叠加层目标（也可明确确认沿用原句）。

### 艺术指导与样图复用

```sh
python -m ds art-plan examples/15-lighthouse-art-plan.json --json
python -m ds visual-cards lighthouse-six-light --json
python -m ds.atlas_coverage --summary
python -m ds.atlas_coverage --chapter 13
python -m ds.atlas_coverage --query 垂直顶拍
python -m ds visual-cards vertical-overhead --json
python -m ds relocate examples/00-portrait-single.json --json
```

从三个灯塔方向中明确选择一条，把该路线的 `brief` 交给 `draft`，调整后再严格校验。样图卡区分锁定手法、可换槽位与验看点；索引中的候选对应关系不是已经复刻的样图。改地点时先用 `relocate` 列出旧场景相关项，再用 `--plan` 确认保留、替换或清空。见 [单图艺术路线](docs/单图艺术路线.md)、[明确换景](docs/明确换景.md)、[图集覆盖索引](docs/atlas-coverage.md)。

对照实验用 `light-study`：保留构图和人物身份，分别编译不同主光位置的单图提示词。[灯塔六镜示例](docs/light-study.md) 展示如何逐镜更换场景与光线。ds 只输出独立的画面规格和提示词，不拼接图片。[系列成图验收](docs/series-artifact-review.md) 可读取外部已生成图片的文件元数据与指纹，以镜头 ID 对应人工观察。

### 规格长什么样

以下是结构片段。可运行的完整样例见 [单人人像](examples/00-portrait-single.json)、[双人交接](examples/01-portrait.json)、[场景](examples/02-scene.json)、[产品](examples/03-product.json)。

```json
{
  "schema_version": 1,
  "goal": "突出窗边一位人物的目光",
  "profile": "portrait",
  "fields": {
    "camera.lens_mm": {"value": 50, "status": "specified"},
    "composition": {"value": "人物偏右，左侧留出视线空间", "status": "variable"},
    "subjects.a.hair": {"value": "栗色长发低束", "status": "specified", "locked": true}
  }
}
```

更精细的人物制作可追加 `production`：角色身份与参考部位、左右手和支点、风与服装／色板、连续镜头状态、参考快门及交付尺寸。用 `coordination` 检查跨模块冲突，用 `manifest` 分开列计划与核对外部提供的元数据。 选 2K、4K、8K 前，可用 `resolutions --ratio 9:16` 查看实际计划宽高。见 [人物制作规格与连续三拍](docs/人物创作流程.md#制作规格细化人物动作和交付)。

`fields` 用点路径。全局字段包括场景、构图、景别、画幅比例、风格、审美、配色、布光、材质、纹理、镜头和角度。每位人物按 ID 分别写外貌、发型、服装、姿态、表情、视线、互动。五个状态分别为 `specified`（明确）、`inherited`（继承）、`variable`（可变）、`unknown`（待定）和 `not_applicable`（不适用）；值与状态分开，`source` 可记录来源。

### 资料目录

```sh
mkdir -p out
python -m zipfile -c out/demo-skill.zip examples/synthetic-skill
python -m ds import-skill out/demo-skill.zip --out out/demo-catalog --json
python -m ds search '背光' --catalog out/demo-catalog --json
# 把实际条目ID替换成上一条结果中的 id。
python -m ds show '实际条目ID' --catalog out/demo-catalog --json
```

上面导入的是仓库内的合成纸雕示例。换成自己的本地技能 ZIP 时，可加 `--original-pdf` 与 `--supplement-pdf` 指定原始图集与带样图的补充卷，导入时可用本机 Poppler 的 `pdfinfo`、`pdftotext` 建立精确页码索引。只查询已有目录、只导入技能 ZIP 和编译提示词都不需要 Poppler。目录生成后，可用环境变量 `DS_CATALOG` 指向包目录或 `catalog.json`。公开仓库只放工具与合成样例；技能包、人物参考、项目规格和生成素材另行本地保存，不要提交。

## 情绪、影调与审美达成度

`mood` 与 `grading` 是显式可选维度，分别描述情绪读感和整体影调／调色；不替换人物表情、灯组或画面色板。可查询 16 项情绪素材、20 项审美目标，按读感和视觉强度检索手法，或用 `light-study --mode tonality` 编译高长调／中长调／低短调三张独立规格。`directions` 现含 24 套显式方向，新增胶片、电影、插画、梦境和史诗路线。详见[情绪、影调与审美达成度](docs/审美维度与验收.md)。

```sh
python -m ds assets list --dimension 情绪 --json
python -m ds method list --mood 恢宏 --impact 极致 --json
python -m ds validate examples/16-aesthetic-epic.json --strict --json
python -m ds compile examples/16-aesthetic-epic.json
```

单人简报还没确定构图时，可用 `shot-options` 比较机位、景别和人物位置，用 `--avoid` 排除相似历史方案。出图后可用 `frame-review --measure-figures` 录入人物占比和中心位置，获取修正提示。见[镜头候选与成图复核](docs/shot-options.md)。

`frame-review` 对显式填写的 `mood`、`grading`、`secondary_read` 生成审美达成观察项，并对当前可见的固定身份/服装及明确绑定的身份参考生成需人工依据的检查项。`coverage.uncovered_authored_paths` 列出未转成检查项的已写字段；`ready_scope` 只表示已配置检查项通过，不代表整张图片质量或项目交付全部合格。仍由人看成图，不把形容词或参数通过当成画面达标。

## 原图集 148 项与新增手法

不导入图集也能从 `python -m ds method list --dimension 景别 --json` 等命令查询固定 ID，再用 `method schema` 查看参数、默认值和范围。要查原 PDF 页码与参考用 `search` / `show`；直接应用规则不需要 PDF。详见 [手法参数化说明](docs/手法参数化.md)。

## 画面布局与系列复核

需要精确安排主体、动作焦点和留白时，可在原规格加可选布局。编译先交代看见什么、各自在哪里，再写人物动作、光色质感和拍摄参数。旧规格不加布局也能用。见 [布局、改裁与系列复核](docs/画面布局.md)。

每个系列镜头可以一次调整同一基底的机位、动作和锚点，而不用逐张手工复制规格。用 `series-plan BASE --beats FILE --json` 输出提示词与查重，或直接将结果交给 `audit-series - --json` 重算。

若某镜换了带未解析事实的新 purpose，或基底已有待确认/已接受的未解析原文而改变了目的，先不加 `--delivery` 查看该镜的 `draft_preview` 和当前 `intent_review`。核对后在该镜 beat JSON 中填写 `"accept_prose": "<逐字复制本镜 purpose>"`，再执行 `ds series-plan BASE --beats FILE --delivery --json`；不借用旧目的的确认，也不跳过任何规格冲突；同一人物年龄/性别等明确互斥备选必须先选定并同步修改目标，不能只确认保留原文。原目的已确认且保持不变时无需重复确认。若 variants 因新增未确认原文而报告 `revise_and_confirm_intent`，先用 `ds revise BASE --changes CHANGES.json --json > edited.json` 得到待确认规格，再用 `ds confirm-intent edited.json --accept-prose --out confirmed.json` 逐字审阅确认后重试。

[人物工作流快速索引](docs/人物工作流快速索引.md) 汇总如何分开选画风、镜头与人物细节，以及怎样做系列和单变量复核。 借用旧规格时用 `round` 另起一条提示词，默认不沿用原锁；详见 [提示词单轮锁定](docs/提示词单轮锁定.md)。

## 可执行构图模板

使用 `ds template list` / `show` 查参数；`preview` 预览结构化差异和验收项，再由 `apply` 输出同一新场景。内置 10 套单帧单人模板：6 套空间构图，以及掌缘远物借位、透窗对位、双手持物、有支撑伸手 4 套人物物件关系。均需显式选用、绑定当前人物和物件，保留外貌、服装、媒介和光色。见[全部构图模板](docs/构图模板.md)与[人物物件关系说明](docs/人物物件关系模板.md)。

## 已有场景的艺术路线

用 [可复用艺术路线](docs/art-routes.md) 显式选择产品接触、无人空间首读或单人眼手动作构图。路线只读返回共同方法见证，不自动补地点、人物或物件；现有 `art-plan` 样案与默认人物常规不变。

[构图与视觉风格预设](docs/style-presets.md) 提供 19 项真实规格组合，以 `ds style-preset list --json` / `show ID` 浏览，有场景后使用 `ds style-preset recommend SCENE --preset ID --bindings REQUEST.json --json`。复用自适应参数与原子方法共同见证，保留原目标、锁和实际对象；显式 `ds style-preset apply SCENE --preset ID --bindings REQUEST.json --json` 直接应用就绪见证并编译，成图仍需另验。

## 人物选值素材

`ds assets list --dimension 肤质 --json` 查询人物候选，`ds assets show ID --json` 查看条件，`ds assets compose SCENE --selections FILE --json` 组合明确选中的值。简报可用 `ds draft BRIEF --assets FILE --json` 一次选择；不指定时不自动填素材。内建目录只包含合成示例，私有目录须显式指定，不自动合并。选值层继续使用场景和交付校验；不给图像生成器的命中率背书。

用 `ds assets coverage --json` 盘点每个维度有哪些独立素材与参数；
快速浏览可选 `schema --summary`、`method coverage --summary`、`assets coverage --summary`；用 `schema --section PATH` 或 `coverage --dimension AXIS` 查完整细节。默认素材列表为空时 stdout 仍是 `[]`（退出码 0），stderr 简明区分已知维度无直接素材或筛选未命中；用 `assets list --summary --json` 查看结构化原因和回查入口。无选项 `--json` 始终保留完整契约。
`assets import-atlas` 可将个人色卡/材质/搭配 TSV 转成离线选值目录。详见 [全维度审计](docs/维度审计.md)。

## 可选子维度

用 `python -m ds method list --dimension 笑容 --json` 等命令按子维度选方法；可把不同人物的姿势、动作、神情、笑容和眼神独立组合。详见 [可选子维度](docs/可选子维度.md)。虹膜、肤质、肤色、发型结构、发色与局部标记也可分开选择；雀斑默认无。见 [外貌独立控制](docs/外貌独立控制.md)。

脸型、基础唇形、眉形、眼型与鼻型，以及单帧眼神、眼睑、嘴角状态现可独立选择；见 [人物五官与神态](docs/人物五官与神态.md)。

人物汗、潮红、呼吸可见形态等请独立用 `physiology`，不写成永久肤色或面部结构。见 [人物即时生理状态](docs/人物即时生理状态.md)。

## 光学与多灯

可分别配置实际焦距、感光面、对焦距离与相机三轴朝向，并给主光、补光、轮廓光分别指定目标与灯位。详见 [光学与多灯](docs/光学与多灯.md) 和 [维度审计](docs/维度审计.md)。

## 送进生图模型前

`preflight SCENE --backend JSON` 对照声明或观察到的原生尺寸。可把 `--backend` 传给编译和系列计划作为输出门禁。新建规格统一使用单一全维度创作策略，编译统一输出专业画面语言；旧 `full/compact/legacy` 参数仅作为兼容别名，不再改变新提示词。使用 `compile SCENE --out handoff.json` 或等价显式机器接口 `compile SCENE --delivery --require-coordination --handoff --json` 作为新生图流程。所有适用的可见维度保留；数值经来源与语义校验转换为可执行画面语言。精确控制在规格和语义记录中保留；明确且不能等价表达的作者精度要求仍保留必要字面值。历史回执依据其原版本重放。

### 严格保存投送凭据（默认推荐）

```sh
ds compile scene.json --out handoff.json
# 兼容机器接口，stdout 完整 JSON
ds compile scene.json --delivery --require-coordination --handoff --json
```

`--out` 自动启用严格交付、协调检查和现有 handoff 回执，成功才另存，不覆盖旧文件；默认显示精简摘要与提示词，加 `--json` 可直接取得完整回执。单独使用 `--handoff` 仍需要 `--json`，不会改变原有校验、提示词或默认编译输出。精简凭据保留 `ok`/`status`、`prompt_scope`、`coordination_status`、诊断和实际 `prompt`，以及参考记录的声明顺序、限定部位绑定、参考编辑要求、交付尺寸／格式、作者约束、投影省略记录、91 维适用性审查、精确参数语义追踪和完整 `render_preflight`（如果有）。省略重复的 `scene`、`sections`、`prompt_blocks` 和 `prompt_projection.lines`。`source_scene_sha256` 是输入 SceneSpec 的 canonical JSON UTF-8 SHA-256（键排序、无格式空白、保留数组顺序，在补默认值前计算），应和源规格一起保存；精简凭据不是可编辑 SceneSpec 或生成结果。

`status=admitted` 和 `ok=true` 仅表示通过本次请求的编译策略。正式投送只使用 `ok=true`、`prompt_scope=delivery_admitted` 且启用协调门禁的提示词（`--out` 或显式 `--delivery --require-coordination`）。`draft_preview` 表示作者原文仍待确认，`specification_preview` 表示尚未请求严格交付门禁，两者都只供查看；`blocked` 不返回提示词。旧凭据没有该新增字段，应从原场景重新编译确认，不从旧 status 推断投送权限。严格通过仍不证明成图或模型效果。投送时明确选择并独立传递参考图；有结构化布局要求时还要传递 `render_preflight.layout_preflight.handoff`。`author_constraints`、`coverage`、各 projection 和诊断是作者与适配器的备查信息，不要再拼入提示词（其中可能有原规格中被明确省略的画外信息）。声明的参考路径不表示 CLI 已读取或传输图片。门禁、长度限制或后端预检失败时仍 exit 2，不提供可投送的 prompt。完整编译 JSON 默认保持原样。若编译使用了 `--backend backend.json`，回执只保存原档案的规范 JSON 摘要和预检结果。复核时用 `ds frame-review scene.json --handoff handoff.json --backend backend.json --json`，重新核对原档案与完整预检；提交观察时也提供同一档案。省略档案会记录 `FRAME_REVIEW_HANDOFF_PREFLIGHT_UNVERIFIED`，不能确认 production_ready；旧回执若无档案摘要则需重新编译。重放只是离线能力声明检查，不调用生成端，不要删除预检规避验收。

### 明确要求结构化构图

仅核对尺寸时不加布局参数。若场景已有 `layout.anchors` 框位或 `layout.controls.geometry` 构图路径，可按需重复添加 `--layout-control`：

```sh
ds preflight scene.json --backend backend.json --layout-control geometry=required --json
ds compile scene.json --backend backend.json --layout-control geometry=required --layout-control regions=preferred --json
```

例如，场景声明 3:2、2K 交付时，`backend.json` 可以这样记录所选生成端的能力：

```json
{
  "name": "示例适配器",
  "evidence": "declared",
  "sizes": [{"width_px": 2049, "height_px": 1366}],
  "layout_controls": {
    "evidence": "declared",
    "features": {"geometry": "conditioned", "regions": "prompt_only"}
  }
}
```

`required` 要求场景有对应控制数据，生成端也能接收结构化输入；仅支持提示词、明确不支持或能力未知时拦截。相同情况对 `preferred` 只告警。能力证据可分别标为 `declared`（调用者声明，可能尚未实测）或 `observed`（调用者曾观察到该配置接收这类输入）。

通过后，把 `layout_preflight.handoff`（编译结果中位于 `render_preflight` 下）连同提示词交给兼容的外部适配器；仅复制提示词不会传递框位或路径。预检不调用生成端，也不核验成图是否匹配。

## 回归和边界

```sh
python -m unittest discover -s tests
```

开发验收另见 [测试覆盖与依赖门禁](docs/quality-checks.md)；[示例清单](docs/examples-manifest.json) 区分完整场景、待填基底、简报、参数和资料文件，CI 按各自真实命令验证，不把全部 JSON 当作 SceneSpec。

验证的是字段完整、变体受控、编译可复现，并非保证生成器照做。画面另按 [验收方法](docs/验收.md) 看图；实现边界见 [实现路线](docs/实现计划.md)。

## 准确描述一张图

需要把视线落点、裁切许可、介质、焦平面、局部明暗和纹理单独控制时，按需使用[全局单图控制](docs/全局单图控制.md)。已有字段及默认行为保留，无需给每个维度填值。


### 单帧多手法分层构图

用 `ds composition-plan schema` 查看主骨架、观看动线、空间、重量、框景与光色六种职责。
可选 `intent` 先定义一句整体画面目标和已有锚点的阅读顺序，让六类层与 `mood`、`grading`、光色共同服务一个画面；冲突不会静默覆盖。
计划保留方法参数、作用域和锚点绑定，不把多个配方压成互相覆盖的一段文字。
`preview` 只预览，`apply` 只输出新场景；移动已有框需逐项 `--move`，不会解除锁定。
[逻辑先行、元素职责及协调性交付门禁](docs/coherent-frame.md)；[完整可复制旋梯例子与边界](docs/composition-plan.md)；[整体协调原则与提醒](docs/构图整体协调.md)。六题真实成图匿名对照见[第一轮结果](evaluation/blind-review/README.md)：协调版 4 胜 2 负、总分 138∶137，下一步据此优先做去重和任务适配，不宣称稳定提升。

## 许可协议

自有代码采用 [MIT-NC（MIT No Claude）](LICENSE)：在 MIT 基础条款之外禁止 Claude 及 Anthropic 运营的模型、代理、集成与服务使用。此前已授予的权利及第三方独立许可不变。
