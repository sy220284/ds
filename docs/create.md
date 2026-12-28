# 从一句话到可复用的单人镜头

给出一位人物和一个地点。以下命令生成文字提示和场景规格，全部在本地运行。

```sh
ds create "雨后的街角，一个女生回头微笑"
ds create "雨后的街角，一个女生回头微笑" --count 5 --json
ds create "女生在天台看向左侧" --direction eastern-ink-space
ds create "穿蓝裙的女孩在窗边微笑" --scene-only > portrait.json
ds compile portrait.json --delivery --require-coordination --handoff --json
```

普通输出只打印精简提示词，提醒写到 stderr。JSON 中每个 `options` 项包含候选 ID、可复用的 `scene` 和 `prompt`。查看 `defaults`、`questions`、`shortfall` 可了解补入的设置、待确认文字和未凑足的数量。识别不到地点时可使用「场景：雨后街角」明确标注。多人、复杂布局和完整专业校验请继续使用 `plan`、`draft` 与 `compile`。

候选的 `dimension_coverage` 使用 `grouped-dimension-states-v1`：全部 91 维仍逐一评估，`states` 按状态列出完整维度 ID，`counts` 对应该组数量，`details` 保存有效、锁定、待确认、不可见、派生及其他非缺省审查记录。只有完全未声明的 unknown 重复记录按确定规则省略，并以源规格和完整审查指纹绑定。候选选择及实际提示词不改变。需要逐维明细时，先 `ds choose candidates.json --number 1 --out scene.json`，再 `ds compile scene.json --delivery --handoff --json`（有待确认原文先明确确认）；完整 `prompt_projection.dimension_coverage.dimensions` 仍在交付回执中。这是候选报告去重，不是第二种创作模式或减少维度。

## 默认值和排序

新入口使用版本化 `atlas-quality-v1`，先从明确的场景、人物/可见性、媒介、动作、已声明字段和可恢复的目标片段判定镜头职责，再从合法镜头候选中选择。未确认的词、引号与问句不冒充事实。若既有文字解析仍报告未处理的作者片段，保留原文并在候选 `policy.unresolved_author_text` 标明；不再叠加可能矛盾的人物神情、呼吸、视线、姿势、手部、发型、配饰及肤质缺省。场景/衣服/道具/天气/光源/具体色温及焦段不是自动填入值。自动 `create` 未给焦段时只在 `options[].policy.optical_choice` 展示该镜头角色的规划候选等效焦段（candidate_equivalent_focal_mm）（`suggested_not_applied`），不写入 SceneSpec 或提示词；明确焦段原样保留，非摄影投影不附物理焦段。显式 `shot-options --expand` 选择可登记等效视角意图，但不虚构物理焦距；用户已声明等效视角时不再补实际焦距。新单人写实且画幅未给时选择竖幅 9:16；已明确的画幅及宽屏风格格式保持原意。未指定景别时仅推荐完整人物框，从头到脚入画，不以自动局部裁切换取视觉份量；明确半身、头肩或特写时才选择对应拍摄范围。作者画幅未知、局部或画外主体且现有候选无可见性见证，以及未解析的非摄影媒介需要明确条件或改用 `plan`/`draft`。

仅在当前景别和场景支持时提出可撤销的入画手势、配饰和肤质建议，视线、动作瞬间和头肩关系必须有实际场景或动作依据，不采用固定神情、姿态与发丝动势。眼闭、抿嘴、面罩、明确持物、服饰/发型、作者引用及其他媒介优先；远景或局部不补未入画细节。普通自然肤质目标为肤色均匀、真实细腻、低反差细小毛孔与自然血色。面部特写在可见、未明确另设肤质且无相关锁时仅补这一条中性肤质，不补额外视线、神情或身姿；不主动新增局部标记。隐式生活摄影方向的字段是软缺省，作者明确 `--direction` 保持原有风格约束。默认9:16采用1080×1920单幅计划交付；明确4:5时在原有适用范围保留1024×1280计划，其他明确像素或画幅不被覆盖；印字衣物、有文字的道具或明确文字上下文不补无字约束。`production.delivery.source` 只标记该尺寸和/或无字缺省，非实际成图验证，且不进入像素交付清单。已明确的尺寸/交付合同保留。

JSON 增加 `policy`（版本、角色、证据、必要条件）、每候选 `policy`（实际采用、跳过原因、保留的系统来源）和 `ranking`（五项启发式权重及理由，未知项不冒充证据），`excluded` 区分有确定冲突的 disabled 与需要补证据的 conditional。默认只取首选；多张在合格镜头族内分散横向位置及实际采用的光影方案。 单人地点短语支持「女生在雨后街角回头微笑」等有限地点修饰；「人物只占画高5%，大面积海天留白」保留两项作者意图，非定向留白只在小尺度完整人物候选中尝试；更复杂位置/布局仍需明确规格。`environment-*` 保留远景意义，`envfull-*` 为新增环境全身候选。作者明确的精确人物比例、景别与构图优先；选定的可见半身框并非完整全身测量。自然摄影的脸部视觉份量/留白为软意图，不是实测。排序仅衡量已声明意图和规划几何，不是审美概率或已验图评分；没有后端调用。
### 未指定时的场景光影与构图

未显式选择方向或覆盖作者字段时，根据已声明的有限场景线索提出一个空间组织方法和一个可见光效：海边用海天层次和侧向天光，窗边用框景与窗光，公园用植被纵深与明暗分层，街角/雨后用既有通道线条或地面反射，鸟居/柱廊/峡谷用环境尺度与明暗节奏，明确城市夜景用现有夜间亮区与远处灯光。只有场景证据足够、无指定光影冲突时才采用；不凭空设定天气、具体光源物件、色温、曝光档数或焦距。未指定景别时保持人物完整，通过相机距离、主体位置、画幅和现有环境关系调整人物尺度；突出建筑或地形时选择环境全身，不把普通主体变成无意义的小点。显式画高、景别、构图、视线及作者锁优先。效果以可撤销 `default:atlas-quality-v1` 来源、每候选 `policy.scene_effects` 回执记录；改场景或裁切后不再适用的无锁缺省退役，不声称已检验成图。

### 人物画高的明确值与待确认选项

独立、未引用、明确选择的「人物只占画高5%」会约束候选及最终全身框。「人物只占画高5%，还是8%？」或「人物只占画高5%，或8%」仍是未确认的范围选择，`create` 返回条件说明 `scale_choice_required`；直接 `compile --delivery` 也会用 `GOAL_LITERAL_SCALE_CHOICE_REQUIRED` 请求明确，绝不把首项当作确定值。无关的后续配色疑问不取消已明确的人物画高，引号中的文字不成为几何约束。 同一明确主体的可见闭眼与指定凝视目标、可见手部持物与明确所有入画手为空等确定性冲突，最终严格校验返回 `GOAL_LITERAL_CONFLICT`，要求作者明确修订，而不是删除已认领或锁定的事实；单手空着并不排斥另一只手持物。

## 复用和历史

```sh
ds create "女生在天台微笑" --project private/portrait --remember
ds create "女生在天台微笑" --project private/portrait --avoid-recent 10 --count 3
ds create "女生在天台微笑" --avoid portrait.json
```

默认不保存。只有 `--remember` 才会把一个方案保存为新文件，内容包含原始需求和场景字段。项目目录仅读取 ds-shot-*.json，默认最近十份，连同显式 `--avoid` 最多比较 32 份。去重依据为相同的镜头几何与可比镜头参数及系列审计结果；未给焦段不是不同镜头的证据，未检查图像。已用完的方案不会自动重放。

## 从计划继续

```sh
ds plan --text "雨后的街角，一个女生回头微笑，4:5" --json > plan.json
ds apply-plan plan.json --candidate literal --json > open.json
ds shot-options open.json --expand --explore natural-snapshot --json
ds shot-options open.json --expand --explore natural-snapshot --select natural-snapshot/portrait-left --json > full.json
ds frame-review full.json --measure-figures --json
```

新版自然语言 unified 人像计划会给系统建立的空构图、景别和风格标注 `source=plan:open`。普通 unknown 仍由作者决定，旧计划可以从原始简报重新生成。扩展模式增加全身、环境、半身和面部特写的左中右站位，在适用时接受指定景别或居中构图。选择时保留预览所用参数。

同一场景两轮人工记录可使用以下命令。记录格式见[人物复核](shot-options.md)。

```sh
ds frame-review full.json --measure-figures --observed after.json --previous before.json --json
```

`comparison` 列出各轴绝对误差的变化，正数表示偏差增大。缺少可比观测，或者有指标超差且恶化时，暂停给出下一轮修正提示。通过的指标会在修正其他轴时注明保留。两份记录须使用同一计划 ID，CLI 不读取图片或覆盖原图。 面部特写的自动镜头在精简提示词中明确发际线至下颌的画高、中心位置和裁切，不把面部框当全身。扩展候选的 `policy.review_measurements` 可保存为 JSON 直接交给 `ds frame-review SCENE --measure CONFIG --json`（全身沿用既有容差，明确面部框画高容差为 0.05、中心为 0.03）；仅通过人工实测得出验收结果。

## 构图和用光示例

- `ds create '女生在天台，三分构图，看向左侧' --count 3` 将人物放在右侧三分线，左侧为视线留白。也接受独立短语「三分法」「对角线构图」「框中框」和「框中框构图」。候选的 `policy.composition_method` 记录手法 ID、参数和画面说明。
- `ds create '女生在天台，对角线构图，侧逆光'` 保留原光线要求，并说明亮边和背景的关系。未指定光线时，隐式自然摄影可按镜头选择面部侧光、轮廓光、衣料明暗或环境光影层次。仅实际写入的自动方案通过 `policy.lighting_plan` 参与光影评分，同一批候选里首次出现的方案加 3 分，总分不超过 15。显式方向不叠加自动用光。
- `ds create '女生在天台，人物只占画高5%'` 按画高安排人物。问句或备选比例仍需确认。自然呼吸等瞬时生理表现仅在明确要求时使用。

## 人像动作、占幅和交付复核

`create` 先识别单人动作需要看见的部位，再选择景别、分配人物框。以下示例使用合成需求。

| 输入 | 预期行为 |
| --- | --- |
| `女生在天台，倒退着走` | 保留完整下肢，交代后撤脚触地和重心方向。 |
| `女生在天台，半身，双手抱臂` | 可以保留半身。明确手持物件或未知接触仍保守处理。 |
| `女生在天台，面部特写，哈欠打到一半` | 保留面部取景，描述下颌与眼睑的中间状态。 |
| `女生在卧室，侧卧，16:9` | 让身体横向展开，复核轮廓宽度和高度。 |
| `女生在天台，全身，24mm低机位仰拍15度` | 保留作者机位和焦距，提示检查近摄透视。 |
| `女生在天台，面部特写，脸占画高55%` | 面部框按发际线至下颌计算。 |

**占幅按画幅与可见轮廓计算。** 相同宽高比只改变输出像素数时，人物在画面内的相对大小不变。卧姿默认按横向轮廓规划，坐、蹲、跳按各自的身体展开和留白选择框。估算值供构图使用，无法从身高推算真实腿长、拍摄距离或成图比例。需要斜卧、强透视等特殊设计时，可用手工布局明确位置。

**交付检查分两类。**

- 同一人物的全身框和脸部或头部画高要相容。明确七头身时，画高 85% 的直立全身对应约 12.1% 画高的头部。没有指定头身比时，常规写实全身使用 24% 人物框高度作为保守复核上界。该阈值是构图启发式，不能用作人体测量标准。普通半身不再额外指定脸部比例。冲突时请调整占比或改用特写。
- 广角配合大占幅与俯仰机位、远景要求细微神情等情形保留原设置，风险提示写到标准错误和 `options[].policy.portrait_warnings`，不混入模型提示词。用 `frame-review` 提交人工实测值后再判断成图偏差。

识别范围限于明确的单人短语。复杂的连续动作、道具接触和多人交互请用结构化字段，核对 `questions` 和 `excluded`。引号内的画面文字不充当动作或占幅控制。

## 自适应与状态
完整人物的明确画高（如「人物占画面高度5%」）优先于景别推荐和默认占比；无法同时满足明确裁切/可见部位或多个比例时应修订目标，不静默改值。画幅和人物姿态共同决定人物外接框，画面较窄时优先保证自然人体比例及完整姿态；不是把站姿框直接拉伸。已生成的单一、未保护人物框在姿态素材变更时可自动调整；存在作者保护或复杂布局则须重新规划。夜晚的场景推荐使用夜间可用光源，而非沿用白天天光。
JSON 同时给出 `status: complete|partial`、`requested_count` 与 `shortfall`；较少候选不意味着推荐算法偷偷放松约束。

## 候选选择与意图确认闭环

无需从长 JSON 自行提取场景，也不重新计算候选：
```sh
ds create '雨后的街角，一个女生回头微笑' --count 5 --out candidates.json
ds choose candidates.json --number 2 --out scene.json
ds recommend scene.json --atlas --summary --json
ds compile scene.json --delivery --require-coordination --handoff --json
ds frame-review scene.json --json
```
`create --out` 原子保存完整候选报告，stdout 返回简明对比、待确认项及下一步；
`--verbose` 保留完整输出。choose 可改用 `--id`，保存精确候选，检查规格摘要指纹，拒绝覆盖输出。
`choose --project DIR` 将所选且已确认的镜头写入历史，**不是已生成或验收的图片**。
推荐摘要不放宽任何约束；没有 ready 首选时保留原构图，补真实绑定或显式选择其他手法。
单手法/组合/预设仍使用完整参数报告。

候选 `delivery_status=needs_confirmation` 时，完整 JSON 中的提示词仅供草稿预览；
不带 JSON 的 create 不直接输出投送提示词。待确认原文持久保存于
`provenance.intent_review`，普通校验仍可编辑，`compile --delivery` 拦截。
修正原请求重新生成，或读完问题与原始文字后显式
`ds confirm-intent scene.json --accept-prose --out confirmed.json`（亦可在 create 或 choose 使用
`--accept-prose`）。确认表示愿意让模型理解尚未结构化的确切原文，不代表解析正确、也不解除其他冲突。
确认绑定当前 goal；更改目标需重新确认。草稿不能记录为已选历史。
生成型镜头复核包含可观察人物、发型、衣服、环境、画幅、景别、色彩、风格等；
`coverage_complete` 区分配置检查项与未检查字段。焦距等不能从静帧直接证实，
缺证据按 unknown / 未覆盖处理，不宣称整图已自动验收。

需要直接应用精修推荐时，可保存明确的再现凭据（仅候选列表）：
```sh
ds recommend scene.json --atlas --out recommendations.json
# 用实际 ready 候选的序号或 ID，不强行应用 conditional 项。
ds choose recommendations.json --id 实际ID --scene scene.json --out revised.json
ds diff scene.json revised.json --json
```
choose 核对源规格指纹、重新走 canonical method compose，并核对预览的输出指纹；源规格或规则变化时重新推荐。
定性复核也可在同一验收计划下使用 `--previous BEFORE.json --observed AFTER.json`；报告改善/退步/失去证据的观察项，不将文字记录当成像素证据。
