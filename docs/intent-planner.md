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

计划 JSON 保存源场景快照，可能含私人引用和描述，只在自己的工作区保存；不要公开上传。输出文件原子创建，失败不留下半文件、不覆盖旧文件。

## 结果含义

- `ready`：当前场景通过严格校验，且未有待确认问题/冲突；不是成图验收。
- `patch`：本候选相对原场景会写入的字段，含完整 before/after。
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

`plan --out plan.json` 现在只在终端输出简短预览：识别值、候选 ID、完整冲突/问题与缺口。完整计划仍写入指定文件，`apply-plan` 校验不变。加 `--verbose` 显示完整计划；不加 `--out` 仍输出完整 JSON，旧管道脚本不变。摘要不是可应用计划，请使用其 `saved_plan` 文件。

标签值保留逗号，例如 `外貌：鹅蛋脸，颧骨平缓；构图：人物右三分位，左侧留白`。新增 `神态/视线/焦距/产品` 等常用别名。有限自然解析可区分年龄、银发、姿态、手中动作、表情和注视对象；`35mm平视` 可直接拆开，`无人山谷` 只排除人物，不排除山谷本身。仍不自动创建设备、支撑或接触绑定；无法确定的内容仍列在 questions。
