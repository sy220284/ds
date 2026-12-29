# 比例与骨架：可选配方与精确引导线

六项补充均为单画面方法，不新增人物、道具、组图或生图接口。不选它们时，已有提示词与几何输出保持原样。已有 `golden_triangle`（垂足）、`golden_spiral`（对数旋线）、`root_two`（二分递归）继续沿用，不另起同义条目。

## 两种用法

1. `python -m ds method list --category 29 --json` 查配方；`method schema ID` 查参数；`method render ID --params params.json --json` 预览指令；`method apply scene.json ID --params params.json --json` 得到新规格，再 `compile`。
2. 需要几何数据时，在 `fields.layout.value.controls.geometry` 显式设置相应类型；`layout-map` 返回可供绘制的路径，`compile` 同步表达构造意图。文字配方不会静默添加几何控件，也不会替用户移动现有锚点。

```bash
python -m ds method schema ratio-golden-grid --json
python -m ds method render ratio-golden-grid --json
python -m ds recommend scene-with-anchors.json --method ratio-golden-grid --params params.json --json
python -m ds method apply scene-with-anchors.json ratio-golden-grid --params params.json --json > golden-scene.json
python -m ds compile golden-scene.json --json
```

比例骨架的六种手法须先在场景布局中声明两个不同、可见、保留的锚点。用 `--params params.json` 指定 `primary` 与 `secondary`，例如已有 girl 与 rail 锚点时：

```json
{"primary":"anchor:girl","secondary":"anchor:rail","axis":"高度方向","slot":"靠近起始侧的分割线"}
```

该例要求 girl 锚点的纵向中心靠近起始侧黄金分割线（设计容差为画高 2.5%）；若宽高两个方向同时选择，就需两轴同时满足。推荐与直接应用均复核实际锚点；不相容时选择相容位置或明确修改布局，绝不自动移动、裁切或缩放主体。没有实际锚点时仅可 `method render` 预览配方。动态对称还须与实际画幅（局部层使用局部区域宽高）选定主斜线的垂足交会相符；矩形折入须有真实内侧方界，正方形没有可供选择的内侧方界。和谐三角、根号矩形的主次角色可按锚点验证，但手法本身没有唯一主焦坐标，不强造一个点或特定三角区。

几何示例：保留原有 layout anchors，把这条放进 `controls.geometry`；同时明确 `fields.aspect_ratio`。`box` 是构造占用的局部区域，坐标为全画面 `[x,y,宽,高]`。

```json
{"id":"stair-structure","kind":"dynamic_symmetry","box":[0.05,0.05,0.9,0.9],"reciprocals":true,"center_axes":false}
```

## 类型和参数

| 方法 ID / geometry kind | 可调参数 | 精确定义与适用方式 |
| --- | --- | --- |
| `ratio-rabatment` / `rabatment` | `edge: start/end/both` | 矩形折入法：将短边长度折到长边，从起端、末端或两端各内接一个物理等边正方形。横幅从左/右，竖幅从上/下。可用方界安排主体与其余留白。正方形画幅两方界重合，只输出一次。 |
| `ratio-golden-grid` / `golden_grid` | `axis: x/y/both` | 黄金分割线位于 0.381966… 和 0.618034…，以主体、地平线或建筑转折选择性靠线；不把所有交点填满。x 表示分割宽度，生成竖线。 |
| `ratio-fifths` / `fifths` | `axis: x/y/both` | 沿相应维度 20/40/60/80% 建线，提供更靠边或较密的层次选择；不是自动生成五格。 |
| `ratio-dynamic-symmetry` / `dynamic_symmetry` | `reciprocals: true/false`、`center_axes: true/false` | 两条主对角线，按实际宽高比从其余角向主线落垂足；可增加中轴。动态对称不是镜像对称，不强行改人物。 |
| `ratio-harmonious-triangle` / `harmonious_triangle` | `diagonal: down/up` | 本实现采用**边界黄金分点式**：主对角线加两条从剩余角连到对侧长边黄金分点的辅助线。与旧黄金三角垂足法不同；横竖幅按长边组织。 |
| `ratio-root-rectangle`，root_order=3 / `root_three` | `orientation: landscape/portrait`、`subdivide: true/false` | 局部区域居中内接长短边比 √3 的矩形，可沿长边等分 3 份，各子矩形旋转后仍为 √3。 |
| 同一方法，root_order=4 / `root_four` | 同上 | √4=2；沿长边等分 4 份才得到旋转同类矩形，不能照搬根号二的二分递归。 |
| 同一方法，root_order=5 / `root_five` | 同上 | 长短比 √5；沿长边等分 5 份得到旋转同类矩形，适合狭长主次结构。 |

根号矩形只需选择一次配方，再通过 root_order（3、4、5）指定比例和同类切分数。独立几何构造类型仍分别计算对应比例。方法配方的参数是中文选项，可用 `method schema` 查看；上表英文是 geometry 控件参数。它们是两个显式入口，不会偷偷把文案转换为坐标。

## 一致性与检查

- 所有距离、等边、垂直、矩形比例先在实际宽高比度量下计算，再投回 0–1 坐标；不把竖幅的归一化方框误认成正方形。
- 类型外参数、非法枚举、非布尔开关、空区域、越界区域和缺画幅均被拒绝；沿用现有 stable ID、区域边界校验。
- 更换实际画幅比例时须显式重新设计这些引导线；等比例写法更换不改变原意。
- 引导线不等于锚点约束；欲固定人物占比，应另设主体 anchor 及保留关系。
- 输出标记为 `authored_construction_only`；当前 CLI 检查规格和数学构造，不会因此宣称像素符合。可先验收布局，再核查成图主体占比、实际线向、裁切与留白。

## 来源与实现说明

方法清单与分类参考 [nevertoday / 350-layout-compositions](https://github.com/nevertoday/350-layout-compositions)，原图鉴采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本次将相关概念改写为中文参数、独立数学实现与验收规则；未复制或打包原始样图、源码。

和谐三角与黄金三角的术语差异参考 [Blender 4.3 相机引导定义](https://github.com/blender/blender/blob/v4.3.0/source/blender/editors/space_view3d/view3d_draw.cc) 的公开行为。这里的边界黄金分点构造由通用几何公式独立表达，没有移植 Blender 绘制代码。名称存在流派差异，因此明确标注具体构造而非只列名字。
