# 自适应选值与组合推荐（只读规格层）

`recommend` 和 `method schema` 的可选上下文参数使用当前方法注册表、SceneSpec、已声明的光学/投影/可见性、锁和实际 apply/compose 校验。它们不会生成图、修改原场景、自动添加人物或默默覆盖用户已选值。既有 method schema/render/apply 行为和默认人物（20 岁、女性、披肩散发）不变。

## 1. 从已选参数查看可用下游范围

```sh
printf '{"short":70}' | python -m ds method schema atl-10-9e6897e37d8e --params - --json
printf '{"anchor":"杯口中心亮点","short":70}' | python -m ds recommend examples/03-product.json --method atl-10-9e6897e37d8e --params - --json
```

首例依据登记的严格不等式，长端整数范围为 71–200。连续数值则会显示开放端点；`range` 是登记范围及已知限制的包络，不是证明其中每个数都合法。枚举 `choices` 含状态、原因和 `available`；`selected` 值不会被替换。在有限搜索中不能找到见证不等于无解。

- `ready`：推荐参数能实际 render；提供了场景时，还通过 canonical method apply 的只读预演及已知适用性检查。无场景的 ready 仅表示参数渲染可行。
- `conditional`：缺明确主体、角色、作者样例槽绑定、结构事实，或检索预算不足；可能附可渲染的见证，但不得直接当成场景已确认的方案。
- `disabled`：已知锁、不可见部位、人数/选择条件、投影或数值矛盾等明确限制；机器结果保留 reason code/path，未检索项不作禁用判断。

当方法只需要一个主体且场景恰好声明一个主体时，推荐预演自动绑定该真实 ID，并把它写入见证，不为缺 `--subject` 额外阻塞。多人场景必须明确选择归属；条件报告列出已有主体 ID 与下一条 `--subject` 命令。显式 `method apply/compose` 的主体参数仍按原合约。

19 个独立外貌方法仍采用 sparse 策略，未明确选择的身份属性不自动填；`--bundle` 是显式选择整套默认值，不属于自动补齐。

## 2. 根据场景找下一项

```sh
python -m ds recommend examples/03-product.json --query 微距 --json
python -m ds recommend examples/03-product.json --dimension 构图 --json
python -m ds recommend examples/00-portrait-single.json --dimension 眼型 --subject a --json
```

默认 `results` 不含已判定不适用项（见 `disabled`）。`preferred` 是验证通过候选中按规则优先的一个方案，`alternatives` 至多两个；没有 ready 候选则首选为空。排序首先考虑规格可行性、已登记意图/名称命中，再考虑保留现有字段值、减少写入范围，以及采用现有或作者默认的参数；稳定 ID 用于并列排序。作者审美标签命中是有限证据，无命中仍标为 conditional。不是实图美学测量，也不是给作品打分。

非对称重量配平只在真实已声明的可见锚点、首读与对侧大小关系相容时提供完整布局见证。唯一既有对侧配重可自动绑定，宽度由其布局框取整（内部参数），不按示例固定百分比重画主体；多个可用配重必须明确选一个。选择保存真实锚点 ID，提示词输出可读名称与主次关系；后续改变布局或删除锚点必须重新复核。

具体作者例子不得偷偷成为当前场景事实：三角构图原例中的“两人共同关注的物件、两个人物的脸部”，对于无人陶杯为待绑定，而非自动添人。用 `--method atl-04-75612c4f7aa2 --params -` 明确输入 `{"vertex_subject":"杯把","opposite_pair":"杯沿左端与杯底右端"}` 才得到相应的完整见证。已有结构化对象/布局锚点的槽提供 `binding_options`（ID、可见称呼、来源），不擅自猜角色。可迁移的几何、色彩等默认值可使用；已知具体例子及尚未审定的自由文本槽需明确确认，少数登记的人物依赖枚举按名单限制。报告 `binding_coverage` 区分检查的目录范围、明确槽策略和本次待确认数量，并非全目录题材语义覆盖率。

## 3. 组合必须有共同见证

创建 `choices.json`：

```json
{"selections":[
  {"id":"atl-01-39129af7e1ef"},
  {"id":"atl-04-75612c4f7aa2","params":{"vertex_subject":"杯把","opposite_pair":"杯沿左端与杯底右端"}}
]}
```

```sh
python -m ds recommend examples/03-product.json --selections choices.json --json
python -m ds recommend examples/03-product.json --selections choices.json --dimension 光影 --json
```

仅在整个方案通过原有原子 compose 校验时给 `recommended.selection`（或下一候选的 `whole_scheme.selection`）。可复制该对象到 JSON，再显式 `method compose SCENE --selections WITNESS.json --json`；推荐命令本身不应用。部分方案缺事实、不同参数独立首选无法组合或有重叠写入时，结果保留具体原因；有限的逐步搜索不保证找出全局所有解，也不偷偷更改已选前缀。

每次方法检索最多检查 24 个候选，单一参数查询有节点/完整尝试预算，组合至多 12 个明确手法。跨参数与跨手法的 ready 都需共同见证；未审查的候选不作断言。

## 4. 对照和边界

`recommended.parameters`、`sources`（已选、场景已有值、目录默认或约束调整）及 `preview.changes` 提供复现完整参数与结构化改动。 `catalog_baseline` 保留同一用户已选值，在未选项上采用作者默认作对照；默认本身可能不满足当前约束或有未绑定样例，因此不强行展示为可应用的对照。例如在人像场景已有 55mm、背景线索明确且镜头未锁时，标准镜头可以推荐保留 55mm，作者默认对照为 50mm。保留现有参数是规则优先，不代表 55mm 在所有实图中更美。

人像、互动与无人商品/场景按照已声明名册处理；显式全幅正交/斜投影不会推荐普通摄影焦距，也不会因局部投影误判整个画面。已有结构化控制与可见性仍由原有规格验证维护。图组/系列是逐镜推荐：保留该镜已声明连续性、锁、角色与结构；整组仍需 `audit-series`，不自动将单镜首选扩展为其他镜头的事实。最终仍要 `validate --strict` / `compile`，并对实际生成图做独立审美与质量对照。
