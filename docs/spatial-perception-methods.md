# 单画面的空间与视觉知觉手法

本组补充 13 个显式选用的方法。没有新增默认构图，不改变人物数量、身份、姿态或相机数值；每项都有可调参数与成图复核清单。

## 查找、试配、应用

```bash
python -m ds method list --category 31 --json
python -m ds method schema ds-spatial-deep-space --json
python -m ds method render ds-spatial-deep-space --json
```

先检查默认承载物是否已在自己的场景中声明，再以 JSON 参数文件替换承载物描述。例如 `depth-params.json`：

```json
{
  "near_m": 1,
  "middle_m": 4,
  "far_m": 16,
  "near_size": 0.4,
  "far_size": 0.1,
  "carriers": "场景中已有的门边、人物与远处墙面"
}
```

```bash
python -m ds method apply scene.json ds-spatial-deep-space --params depth-params.json --json > deep-scene.json
python -m ds validate deep-scene.json --strict --json
python -m ds compile deep-scene.json --json
```

`method apply` 输出是新的 SceneSpec；不改原文件。普通方法遵守现有方法命令的替换规则，`--append` 才保留原有纯文本。锁定和 `not_applicable` 一直受保护。正交/斜投影会在 `focus.value.controls.projection` 写入所选模型及可选的 `views` 数组（每项为 `{method,parameters}`，使用对应方法 schema 的完整解析参数），保留已有主焦点、焦平面和描述。编译时从 `views` 渲染所选投影指令，不再把生成指令追加到焦点描述中。直接重新选择同一模型时，不带 `--append` 替换原投影选项；`--append` 可为不同承载物保留不同视点，但不能要求同一承载物同时使用不同正交视点、等距轴测旋转或斜投影退深/保形参数。如果已指定另一种投影模型，会报冲突，要求先明确修改。

原有只含 `model` 的规格继续可用；旧方法生成的投影文字与原焦点描述可能共存，无法无损拆分。已有旧投影方法来源和描述、却没有 `views` 时，重新应用投影方法会要求先复核并去除旧投影指令，保留原焦点，不猜测文字参数。不同区域的分层计划仍可使用独立局部视点；对有明确同一承载物和重叠作用域的分层/直接方法选项，共用确定视点冲突判断。

## 空间与投影

| 方法 ID 后缀（统一前缀 `ds-spatial-`） | 可调参数与实质区别 |
|---|---|
| `parallel-projection` | 正面/侧面/俯视正交、主体画高占比、留量、结构承载物；等尺寸不随距离缩小，平行线不汇聚。写入 `orthographic`。 |
| `oblique-projection` | 保形面、退深轴角度、退深缩尺、承载物；正面保持原形，退深线仍平行。写入 `oblique`。 |
| `isometric-projection` | 单位轴投影长度、整组平面旋转、原点、承载物；三轴固定等缩短、互成120°，不能随意改角再称等距。写入 `orthographic`。 |
| `flat-space` | 浅层数量、同尺寸参照尺度变化上限、遮挡比例、分离方式；降低纵深但保留形块边界。 |
| `deep-space` | 前/中/远距离、近远同尺寸参照占比、层间承载物；距离严格递增、同尺寸近大远小。 |
| `layered-foreground` | 2–5层、共同开口宽度、层间横移、遮挡上限、保护部位与遮挡物；各层独立有洞不等于共同通道成立。 |

**几何界限：** 平行、斜投影和等距轴测适用于绘制/图解/三维视图，不能以普通相机焦距保证。原有焦距、传感器不被改写，已有光学报告对非直线透视投影跳过薄透镜估算。若声明 `style/aesthetics/post.value` 为 `{"scope":"whole_frame","render_medium":"photography"}`，再选择这些严格投影会报告冲突。局部混合媒介不作整幅判断。

`method render` 的投影构建数据使用画面短边为单位、平面坐标右正下正；它是作者目标，不是成图坐标、实际物体大小、传感器成像或验收通过证据。

## 视觉知觉

| 方法 | 可调参数与验收焦点 |
|---|---|
| 晶体式平衡 `crystalline-balance` | 分区数、覆盖面积、区域相对重量上下限、边缘处理；全场均布而非机械网格；区间须容纳均值1。 |
| 图底互换 `figure-ground-reversal` | 正/负形、共边比例、明度差、先后读法；单图共边双读，不新增人物或双格。 |
| 闭合补全 `gestalt-closure` | 保留轮廓比例、断口数、最大断口转角、辨识点；通过端点方向/曲率补全，不补画实体封口。 |
| 共同区域 `common-region` | 成员、共同边界、边界留量、外间隔、边界强度；与原有“接近/相似分组”不同。 |
| 共同方向 `common-direction` | 成员、方向角、偏差上限、轮廓/姿态/静态拖痕；静帧只规划可见趋向，不能由此证明真实共同运动。 |
| 孤立突出 `isolation` | 焦点/群、群内间距、群外间距、距离或色值联合强调；焦点间距须大于群内间距。 |
| 明暗大形 `value-masses` | 暗灰亮面积、两个相对明度阈值、亮块数、亮部焦点/暗部承载；三档面积合计100，阈值递增，色相不改。 |

面积、重量、明度阈值是可复用创作目标。当前方法输出不执行图像分割/显著性测量、不据此给美感分数；生成后才检查目标是否兑现。

## 已有能力如何复用

- 原有 `focus.controls.projection` 已有正交，新增方法把它接到可发现的选值链；新增斜投影模型，不另造 camera 焦距。
- 原有前中后景、遮挡、跨层呼应继续使用；本组增加层间量化目标与互斥检测，不重复建立场景系统。
- 原有 `layout.controls.grouping` 的接近/相似不变；共同区域/共同方向提供另一分组依据，不把每条相似描述再登记一次。
- 原有色相/材质/环境反射独立；明暗大形只规划画面大色块的明度与面积，不自动变黑白、不设灯光能量。
- 全幅平面化与全幅深空间不能在同一字段 `--append` 强制共存；想局部混用时需明确范围自行设计，不能套两个全幅配方。

## 来源与改写

分类线索参考 [nevertoday / 350-layout-compositions](https://github.com/nevertoday/350-layout-compositions)，许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。原仓库分类与名称经本项目去重、限定为单帧、重新定义为参数化配方并新增校验；本文与配方为重写说明，未搬运原图、截图或第三方代码。通用几何/知觉原理不等同于保证生成模型执行准确。
