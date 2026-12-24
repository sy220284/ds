# 自适应服装推荐（可选，不是人物默认值）

`wardrobe recommend` 为已有、明确声明的人物提供若干可选择、可原子预览的逐件服装方案。原有 20 岁女性、披肩散发默认仍按原契约处理；**不增加任何默认服装**，不依据性别、年龄推断衣款，不自动应用、不新增人物、配饰、道具、动作或场景。

## 最短操作

```sh
ds wardrobe recommend scene.json --subject a --json > outfits.json
# 在候选中明确选一套 ready 方案，例如 reading-shirt
python -c 'import json; r=json.load(open("outfits.json")); c=next(x for x in r["candidates"] if x["id"]=="reading-shirt"); assert c["status"]=="ready"; print(json.dumps(c["plan"],ensure_ascii=False))' > wardrobe-plan.json
ds wardrobe preview scene.json --plan wardrobe-plan.json --json > wardrobe-preview.json
ds wardrobe apply scene.json --plan wardrobe-plan.json --confirm wardrobe-preview.json --json > proposed.json
ds compile proposed.json --delivery --require-coordination --json
```

推荐结果的 `context` 逐项说明离散类目、状态、命中的原字段/原文字片段；没有温度数值、审美分数或伪装成天气实测。单人可省略 `--subject`；多人必须给定已存在 ID，不为其他主体分配同一衣装。每套候选的 `plan` 直接使用现有 wardrobe 材质选值 ID 与项目结构，`preview` 是同一原子预览的变化及确认指纹；始终由使用者实际选择，原场景保持不变。要改方案，明确编辑该 plan 后重新 preview。

## 上下文与边界

既有 `weather`、`time_of_day`、`scene`、`style`、该主体 `action`/`pose` 及结构化 `production.look.environment` 的有限正向字面线索用于推荐；疑问、引用、备选和不明归属不当事实。明确有限字面否定保存在 `excluded_values` 和对应来源的 `authored_exclusion_cue` 证据中（如“非雨天”“不寒冷”“不阅读”）；不将它当肯定事实或自动推断相反情境，也不允许显式上下文覆盖同一排除项。问句如“今天是雨天吗？”不作肯定或否定。未声明季节时，不凭晴天、夜晚或人物身份推断实际温度。现有 SceneSpec 不用额外字段来存放衣装推荐上下文；可通过独立 JSON 进行明确补充：

```json
{"location":"室内","season":"冬季","activity":"阅读"}
```

```sh
ds wardrobe recommend scene.json --context context.json --subject a --json
```

报告的 `context_schema` 给出允许的离散值（英文 ID 或对应登记中文词）。可补地点、天气、季节、气温类别、活动、礼仪风格、时段、风况，不会用新上下文覆盖已声明事实。季节或活动未提供，允许中性基础搭配并列出具体假设；缺室内室外判断、户外天气或相互冲突的线索需明确复核。时段本身不等于气温或着装礼仪。

| 已明确情境 | 方案差异 |
|---|---|
| 室外雨雪 | 复合壳料外层或不同细织面外套，完整内层、直筒裤、闭口鞋；不宣称实际防水防滑等级 |
| 室外冬季/寒冷 | 以绗缝层或短绒呢料形成不同层次，实际气温优先于季节词 |
| 室外有风 | 可闭合的细织面/稳挺外层，不自动增加飘动饰物、风速或动作 |
| 晴天户外 | 棉府绸与泡泡纱方案；确认温暖时选更轻的织面，不由晴天气温猜测；明确跑步等运动时优先满足活动余量 |
| 室内阅读 | 衬衣与针织两种衣料、利落袖口，保留原有读书姿态和物件 |
| 正式视觉方向 | 有结构的西式外套与整洁有领衬衣两种组合；里料只作明确衣片可见描述，不伪造额外服装项目 |
| 明确运动/其余中性 | 可活动网面鞋、针织或基础织布，不推断运动项目、制服或职业 |

所有颜色和配饰仍由作者确定，**不从场景全局配色猜衣身配色**。已明确半身/面部等画幅时复用现有服装可见性规则，剔除已明确出画的建议衣件；不添加画外服装，也不改变已有取景。

- `ready`：上下文足够明确，逐件方案真实预览成功，无替换冲突，严格交付及协调均通过。
- `conditional`：存在未复核的上下文、目标衣装、引用、独立服装事实或其它场景缺项；可查看完整计划，但不提供直接应用指令。
- `preserved`：已有衣装描述或逐件服装，维持作者原选择，不另加衣物。
- `disabled`：无主体、明确不适用/锁定、已明示上下文冲突或无可见可用衣装；不提供替换建议。

逐件可见装束可按既有契约满足 professional clothing、相关 material/texture 缺项，但不把衣料当商品或其他物件的材质。未检查实际图像、参考图像内容、产品防护性能或真实审美；本工具仅验证规格和已有原子编辑契约。
