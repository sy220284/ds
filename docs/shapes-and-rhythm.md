# 单画面线形与节奏骨架

这组方法用于布置**已声明的元素**，不是创建人物、生成图片或输出拼版。每个方法通过现有 `method schema/render/apply` 调用；旧方法内容保持不变。不选本组方法时，原有输出不改变。

## 操作路径

```bash
python -m ds method list --query 波浪 --json
python -m ds method schema pattern-wave --json
printf '%s' '{"elements":"已有花藤和窗框阴影","cycles":3,"amplitude":0.25}' > /tmp/pattern-params.json
python -m ds method render pattern-wave --params /tmp/pattern-params.json --json
python -m ds method apply examples/02-scene.json pattern-wave --params /tmp/pattern-params.json --json > /tmp/pattern-scene.json
python -m ds compile /tmp/pattern-scene.json --prompt-style full --json
```

显式 `method apply` 会按旧行为替换未锁定的目标文字字段；`--append` 是明确叠加。不要叠加互相矛盾的构图骨架。锁定字段仍受既有保护。

## 可调范围

公共参数：`elements` 指定画内承载物；`center_x/center_y`、`width/height` 决定分布区域。x 按画宽、y 按画高分别归一化，左上为原点，y 向下；数值不是世界米数或摄影机角度。宽高不同形成的视觉伸缩是明确设计，不假装物理等长。

| 方法 | 主要独立参数与计算 |
|---|---|
| `pattern-t` | T形横杆与竖杆，`junction` 控制相交位置 |
| `pattern-v` | V形两臂与底端，`vertex` 控制底端偏移 |
| `pattern-wave` | 正弦曲线，`cycles` 周期与 `amplitude` 波幅 |
| `pattern-zigzag` | 交替折点，`teeth` 控制齿数 |
| `pattern-triangle` | `apex` 控制 up/down/left/right 三角节点，倒三角取 down |
| `pattern-diamond` | 上右下左四节点闭合菱形 |
| `pattern-concentric` | `rings`、`inner_ratio` 控制嵌套同心椭圆；每层24采样点 |
| `pattern-quadrants` | `split_x/split_y` 定分界，`primary` 明确主象限 |
| `pattern-radial` | `count/phase_deg` 控制方向束，`direction` 选 inward/outward |
| `pattern-off-axis` | `offset/tilt` 控制偏轴位置与斜率，不接受零偏移 |
| `pattern-dual-axis` | `axis_a_deg/axis_b_deg` 主辅轴，归一化平面夹角至少5度 |
| `pattern-odd` | `count` 取3–63的奇数，中间节点先读，两侧次读 |
| `pattern-grid` | `rows/columns` 控制均距行列点阵 |
| `pattern-scatter` | `count/seed/min_gap` 控制可复现的非均匀散点及最小间隔 |
| `pattern-checkerboard` | 行列交替A/B，`trait_a/trait_b` 必须不同 |
| `pattern-stair` | `steps` 个水平加竖向节拍，构成连续阶梯路径 |
| `pattern-cascade` | `count/spacing_power/start_scale/end_scale` 联动级联位置与尺度 |
| `pattern-branch` | `branches/junction_level` 控制主干分叉和末端 |
| `pattern-alternating` | 线性A/B节拍，数量与具体差异分别可选 |
| `pattern-progressive` | 起止相对尺度不同，线性单调变化 |
| `pattern-random` | `seed/jitter/scale_jitter` 控制有界位置与尺度扰动 |

数量是图中可见的物件、轮廓节点或色块数量，**不是人物数量**；方法不会填写人物身份、人物数、姿势或表情。四象限与棋盘都是同一个画面的布局，不是四宫格或组图。

## 去重与细化

- 原 `atl-04-75612c4f7aa2` 已有三角构图且默认尖端向下，保留原编号和正文；`pattern-triangle` 只补可计算三节点坐标，不能把倒三角统计成首次覆盖。
- 原 `atl-23-016f51a93c4f` 已有放射聚点与分叉末端；`pattern-radial` 补精确方向束与向心/离心的有向路径，`pattern-branch` 补主干—分叉—末端拓扑。
- 原 `atl-04-3a64a5e9f41e` 处理重复与单一破格；本组交替、渐进、随机针对不同节奏的计算规则，不复制该方法。
- 波浪以多个连续起伏区别于原S形单次折转；点阵/棋盘是区域排列，区别于原接近性/相似性分组。

## 验证与结果边界

渲染结果的 `scaffold` 返回 `points/paths/regions`、有向顺序、相对尺度或A/B类别。节点都是设计目标，`evidence=designed_coordinates_only`、`actual_image=not_inspected`。`method apply` 沿用文字字段契约，保存生成的提示文字；如外部适配器需要完整点位，应读取 `method render --json` 的 `scaffold`，不能假设已写入 `fields.layout`。

- 类型、范围、NaN/Infinity、越界区域及越界节点会报错，不静默夹紧。
- 奇数规则拒绝偶数；双轴拒绝近重合和反向共线；A/B拒绝相同特征；渐进拒绝同起止尺度。
- 散点用有上限的确定性尝试放置，未找到满足间距和数量的布局时明确失败。失败不等于数学上证明无解；可扩大区域、减小数量或间距。间距单位是上述归一化二维空间，不是像素间距。
- 原身份锁定、仅改当前字段、原有来源标注和编译三种排版继续有效。
- 这里只检验设计数据，没有分析成图，也不输出“美观得分”。较多采样点在提示词中取稀疏关键点，完整点位仅在渲染JSON中。

## 资料来源与实现

分类检索参考 [nevertoday/350-layout-compositions](https://github.com/nevertoday/350-layout-compositions)，作者 nevertoday，原目录许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本实现重新组织为单图参数、独立计算函数、约束与中文验收条件；未复制样图、第三方代码或素材文件。矩阵、路径、随机分布和提示投影为本仓库独立实现。原目录的名称并非普适审美硬规则，如奇数只是可选节奏，不是对偶数构图的否定。
