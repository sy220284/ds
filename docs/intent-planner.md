# 离线需求计划：先看会写什么，再明确应用

`ds plan` 把有限中文短语或精确简报变成**一个单幅场景的候选计划**。它不是通用语言模型，不生成图，不保证任意一句话就能直接编译。当前只有忠实字面方案 `literal`，以及使用你明确选定素材的 `selected`；不会为凑齐字段擅自选画风、表情、服装、物件或模板。

## 最短入口

```sh
# 1 预览，不改场景。--out 只创建新文件，绝不覆盖已有文件。
ds plan --text '女生在螺旋楼梯上回眸，画幅3:4，全身' --out plan.json
# 2 阅读 candidates.patch、conflicts、questions、next，再选择明确的候选。
ds apply-plan plan.json --candidate literal --out scene.json
# 3 填写 next 提示的未知字段后校验、导出。
ds validate scene.json --strict --json
ds compile scene.json
```

这是“计划 → 显式采用 → 补缺/编译”，不是“任意自然话三步成图”。短句示例仍缺构图和媒介，编译会指出缺口，不会悄悄加入样例默认值。自然简报默认 core 基本验收；专业交付可以使用 `--detail-level professional` 或完整 `goal/profile/subjects/fields` 简报。

`ds plan request.json` 接受下面两种结构，二选一：

- `{text, profile?, detail_level?, subjects?, fields?, production?, refs?, coherence?, selections?}`：有限短语解析；`fields` 为精确补充，与文字冲突时要求修正。
- `{goal, profile, detail_level?, subjects?, fields, production?, refs?, coherence?, selections?}`：精确简报，与 `draft` 使用相同的字段记录；不再次解析 goal 来猜测内容。未给 subjects 时可从已有 subjects 字段派生，不编造人物资料。

字段记录使用 `{ "status": "specified", "value": ... }`。精确字段和原场景中的值、不适用、锁定均不被素材覆盖。示例见 `examples/intent-planner/stair-request.json`，它仍是待补缺的教学示例。

## 降低填写成本，但不偷换语义

可识别带标签的 `场景：…；服装：…；发型：…；光线：…；配色：…；画风：…；构图：…；景别：…；材质：…；纹理：…`，以及明确的 `画幅3:4`、`50mm镜头`、`平视`、`看镜头` 等。人物字段只对明确的唯一主体绑定；多主体字段请使用精确 `subjects.a.*`、`subjects.b.*` 指定归属。

- “半身裙”不当半身取景，“墙上远景画作”不当远景镜头。
- “旋梯旁/旋梯上方阳台”不当台阶支撑，甚至“站在旋梯上”也不会凭一句话创建 blocking 物件和支撑绑定。
- “道具文字3:4”不是画幅，“屏幕上的女孩”不是实体人物。
- 坐姿回头不建议/接受停步资产；回眸不自动变成欣喜、屏息或指定向左转头。
- 否定信号不转为正向素材；无法可靠解析的部分保留在 goal 和 questions，要求明确结构。
- 不同请求不共享任何隐式锁定或候选状态。

短语识别是有界规则，**不是全中文语义理解**。同一短句包含多个对象、复杂否定、所有权或多个同类动作时，优先使用完整字段记录。`choices` 来自现有离线 discover/assets/template，只供检查；`eligible:false` 表示尚未完成显式参数和适用性检查，不等于方法不可用。

## 素材与模板

把明确挑选的素材放在 `selections`，如 `[{"id":"gaze-camera","subject":"a"}]`。预览新增 `selected` 候选并展示完整差异；`literal` 仍可比较。素材批量应用复用资产引擎的要求/可见性校验，失败不提交部分改动。冲突留在 `conflicts`，应用会拒绝，避免输出旧场景冒充新请求。

模板永不自动选择或应用。查看 `choices[].next_command` 后，仍走已有 `ds template show/preview/apply` 流程，显式声明已有物件、人物和支撑。旋梯模板的12%人物尺度不等同近景神态，不会为了满足文字偷偷改成脚部特写。

## 已有场景、过期与输出

```sh
ds plan --text '屏息' --scene current.json --out plan.json
ds apply-plan plan.json --candidate literal --scene current.json --out updated.json
```

仅填当前空/unknown字段；已有值、不适用、锁、主体人数、人物身份相关总锁及结构均保留。修改原有决定请另用 `revise`/模板显式替换，先审核，不在计划器内默许覆盖。每次 apply 会基于原请求和**当前源场景**重新计算并比较完整预览：场景变了、计划被手改、目录变化都会要求重新预览。

已有场景若精确简报提供了不同 `goal`，计划会提出待确认项，而不是用旧目标冒充新需求。明确 `goal_mode: "replace"`（或 CLI `--goal-mode replace`）才替换目标，`preserve` 明确保留原目标。候选 `goal_change` 分别列出原目标、新目标及授权方式；只保留原文但没有实际写入时，`change_status` 为 `unchanged`。已有源场景中的待明确文字如果不会被任何新目标保留，禁止应用；新简报的未理解自由文本可按原文保留为待补的草稿，人数等归属歧义或空标签则必须先确认。

计划 JSON 保存源场景快照，可能含私人引用和描述，只在自己的工作区保存；不要公开上传。输出文件原子创建，失败不留下半文件、不覆盖旧文件。

## 结果含义

- `ready`：当前场景通过严格校验，且未有待确认问题/冲突；不是成图验收。
- `can_apply`：无阻断问题或冲突，才可采用；并不表示已经达到编译/交付所需字段。`next_commands` 只列当前可执行入口；草稿缺项时先应用、补缺，不预告必失败的编译命令。
- `patch`：本候选相对原场景会写入的字段，含完整 before/after。已有底稿另列 `goal_change`，不会把目标替换隐含在字段补充中。
- `evidence`：短语来源、作用字段和主体归属；不会把检索相关性当已授权的值。
- `next`：编译器要求补齐的字段；`questions`：解析范围/归属待确认；`conflicts`：不能自动处理的矛盾。

当前候选生成不做全组合枚举或“审美分”排名；优先减少额外假设与保留已有决定。输入最多12000字/80短句，超限明确报错，不截断后假称无解。多帧、组图、图像生成、在线模型均不在这个流程内。

## 新手成本收敛（2026-12）

新建自然简报默认 `detail_level: core`，只要求画面主体/场景、构图、景别、比例和媒介。人物需要身份描述，产品需要物品描述。没有提到的服装、毛孔、瞳孔、呼吸、镜头参数不再逐项追问，也不自动填入默认值；你明确给出的光色、神态或材质仍保留并验证。完整结构简报及已有场景继续默认/沿用 `professional`，不会因经过计划器而悄悄降低验收。

```sh
ds plan --text '一位成年女生在海边回眸，右三分构图，左侧留白，全身，竖幅3:4，自然摄影' --out plan.json
ds apply-plan plan.json --candidate literal --out scene.json
ds compile scene.json --prompt-style compact > prompt.txt
```

这里的三步适用于已经明确基本画面信息的示例；缺少构图或景别仍会列出真正的缺口。专业交付可显式 `--detail-level professional`；精确模板、光学与接触结构继续使用原命令，按任务需要进入，不是每次都走一遍。

`plan --out plan.json` 现在只在终端输出简短预览：识别值、候选 ID、完整冲突/问题与缺口。完整计划仍写入指定文件，`apply-plan` 仍需重算原计划，并明确检查阻断性待确认项。加 `--verbose` 显示完整计划；不加 `--out` 仍输出完整 JSON，旧管道脚本不变。摘要不是可应用计划，请使用其 `saved_plan` 文件。

标签值保留逗号，例如 `外貌：鹅蛋脸，颧骨平缓；构图：人物右三分位，左侧留白`；连续逗号描述中遇到明确、完整的另一控制（如 `在天台，竖幅3:4，中景，自然光`）才分开归属，不把它吞进服装。标签冒号前可留空格；空标签会要求填写。新增 `神态/视线/焦距/产品` 等常用别名。有限自然解析可区分年龄、银发、姿态、手中动作、表情和注视对象；`35mm平视` 可直接拆开，`无人山谷` 只排除人物，不排除山谷本身。仍不自动创建设备、支撑或接触绑定；无法确定的内容仍列在 questions。

## 自然句覆盖与提示词去重

- `主体：成年女性` 是唯一人物的外貌别名；商品仍用 `产品：…`，多人仍需明确字段归属。
- `雨夜便利店门口，女生撑透明伞回头，霓虹反光` 可拆出场景、人物、撑伞动作、头部朝向和光线，不自动创建伞、站位或接触绑定。
- 匹配了人物或回头，不代表整句已理解。`女生掂着旧钥匙回头` 会单独提示尚未转换的 `掂着旧钥匙`；每个待答问题展示对应片段。普通残片附当前解析短句及其局部 `span`，不是整段原文的字符偏移。
- `然后/同时/正在/了` 等先后关系和动作阶段不能当冗词删掉。复杂否定、意愿和双重否定保留整句待明确；多人局部否定不提升为全局排除项。
- `full/compact/legacy` 都只从模型提示词中移除**已经按原值实际输出**的重复表单或完全覆盖的短句。原始 `scene.goal`、完整 `sections` 和未解析创意不变；引号内文字、未输出值、来源不明值和人物归属不明的目标不会作为可删重复。去重只改变提示词显示，不改变用户简报。

### 创作目标改动提示

直接调用 merge 或 revise 的默认 JSON 仍是一份可复用的 SceneSpec。merge 默认只采用叠加字段，不把不同的 overlay.goal 当成作者授权：忽略时 raw 输出在 stderr 提示 overlay_goal_ignored，--receipt 中 receipt.goal.ignored_overlay_goal 为 true。原目标仍可按实际字段进行精确文字同步；无法证明同步时拒绝相应编辑。确需采用提交的目标时显式使用 merge --replace-goal（必须提供 overlay.goal）；--preserve-goal 与其互斥，拒绝不同叠加目标及隐式目标同步。成功编辑实际改变 goal 时，raw CLI 在 stderr 输出短提示 goal_changed；两类提示均不回显长原文、不破坏 stdout JSON 或成功退出码。--receipt 提供结构化原目标、新目标、授权来源及忽略标记，不重复提示。无忽略且目标未变时不额外提示，失败时保留原结构化错误。

### 成熟艺术提示词（显式 opt-in）

普通简报和快速创作入口的行为不变。已经写明构图、光线、神情、衣装、材质与后期的完整提示词，可以使用：

```bash
ds plan --mature --text '一位女生，暗色摄影背景，头肩近景，非对称构图，眼神凌厉直视镜头，指尖轻触下唇，侧上方伦勃朗光，强明暗对比，电影感肖像' --out plan.json --json
ds apply-plan plan.json --candidate literal --out scene.json
ds validate scene.json --strict --json
ds compile scene.json --delivery --require-coordination --prompt-style compact --handoff --json
```

也支持请求 JSON 中显式设置 `"mode": "mature"`（必须使用 `text` 原文）。计划保存完整请求，`apply-plan` 按原模式重建和核对，仍遵守原有保护字段、冲突和意图确认门禁。

`mature_coverage` 逐段记录原文范围、已归类字段、精确相关目录项、待确认与未支持文字。目录匹配是可继续查询的建议，不代表使用了手法的默认参数，也不是真实渲染或图片验收。没有明确光位角度、参考身份或物理地点时不猜测。只有明确要求绑定身份参考且未提供时，才阻止这一绑定；普通模糊的面部约束保留待确认。其它未知文字保留在原文，严格交付前可按实际需求修正或明确接受保留文字。明确互斥要求不得靠确认绕过。

近距离人物特写不擅自等同于只裁脸部；触唇动作保留可见接触处，不擅自指定左右手。原文裙摆等可能出画的服装细节需要根据实际取景确认。影调、锐利眼神、发丝动势或非对称构图等已明确的视觉强度保留，而不是替换成统一的柔和默认风格。当前为有限、可核实的中文视觉短语规则，不是任意自然语言的自动理解。

成熟提示词的 `mature_coverage.spans[].catalog_options` 是逐原文证据的真实目录发现。每项包含 `catalog_kind`（method/asset/wardrobe/direction）、`relation`（exact/conditional/analogical）、`source_field` 与目录目标、`next_action`（查询）、`selection_command`（显式选择或预览）以及绑定提示。所有建议的 `applied`、`parameters_bound` 为 false；即使原文已写入场景字段，也不代表目录手法或素材被应用。不兼容的已有文字、锁、身份约束仍按原有规则处理；无需为了选择素材替换已经可以编译的原文。

- 古风配饰、叠领衣装和局部刺绣须确认真实主体、项目与实际入画 region/location，将对应 ID 放入 wardrobe 计划的 options，先 preview 再确认。近景不凭裙摆描述猜测它必须入画。
- 红雾、漏光只表示局部成像观感：先看方法 schema，填写实际允许区域与参数，再用 recommend 检查。原文区域可作为未绑定提示，未声明区域绝不代填模板默认值。
- LOMO、HDR、UE 只提供可选视觉类比，不是实际设备、曝光文件、校准滤镜或渲染引擎。无法确定的原文继续留在待确认中。
