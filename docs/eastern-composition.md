# 东方章法：单画面可选方法

16 项方法均通过 `method list/schema/render/apply/compose` 调用，属于类别 `32`。
每项有五个独立可调参数及成图检查清单。它们是画面组织方法，**不自动把摄影改成水墨、不改人物外貌、不创建组图、不添加视频运镜**。仅显式选中时生效。

## 从寻找方法到应用

```sh
python -m ds method list --category 32 --json
python -m ds method schema east-high-distance --json
python -m ds method render east-high-distance --params high-distance.json --json
python -m ds method apply scene.json east-high-distance --params high-distance.json --json
```

`high-distance.json` 的最小覆盖示例（其余参数会使用该方法 schema 展示的配方默认值）：

```json
{
  "base": "已在场景声明的近坡",
  "summit": "已在场景声明的高塔顶部",
  "base_y": 88,
  "summit_y": 12,
  "ascent": "逐层折转上行"
}
```

这些预设文字描述的是构图载体，不是对象绑定或实际像素坐标。应替换为当前场景已声明的对应载体。涉及强制物件存在、保留或遮挡的任务，同时使用既有 `production.blocking`、`layout`、`framing` 结构进行约束。画面占比、坐标和细节强度是创作意图，仍须对成图检查。

`apply` 沿用既有锁定、N/A、结构化值及单轮边界保护；同一字段组合须显式 `append`。已有锁定构图不会被本组方法解锁。

## 方法和区别

| ID（均以 east- 开头） | 名称 | 可调内容 | 与既有方法的关系 |
|---|---|---|---|
| high-distance | 高远法 | 起点、顶点、两端画高、上升线 | 重点是自下而上的层级；不等同于低机位 |
| deep-distance | 深远法 | 前中后载体、层数、通道宽度 | 是遮叠转折的阅读路径，不等同于镜头景深 |
| level-distance | 平远法 | 近远载体、分界高度、展开宽度、方向 | 是横向空间经营，不自动改地平线或焦距 |
| three-distances | 三远综合 | 主空间、上升/内进/横展载体、主导占比 | 一幅画内部协调三种空间关系，非拼接三张图 |
| scattered-viewpoints | 散点透视 | 分区数、首末区、衔接、尺度策略 | 多观察位置的连续画面，不能当成单次真实相机投影 |
| wandering-view | 游观式构图 | 入画/停驻/回收、路线、观察方式 | 单帧视线游历；可选单视点或多视点，无人物连续复制 |
| two-banks | 一河两岸 | 两岸载体、河宽、转折错位、去向 | 两岸与水域的关系，不只是空白 |
| corner-scene | 边角式构图 | 角位、实景、面积、展开、呼应 | 与偏心构图相邻，明确实景的入边生长及对角呼应 |
| cropped-scene | 截景式构图 | 载体、入边、辨识段、可见比、延伸线索 | 与通用裁切相邻，突出局部暗示整体，保留关键部位 |
| selected-branch | 折枝式构图 | 枝段、来向、末梢、展开宽、末梢留边 | 是花鸟画的局部取景概念，不指折断植物 |
| white-as-form | 计白当黑 | 空域形、围合实形、面积、连通宽、作用 | 不重复已有大面积留白；设计空域自己的轮廓与连通性 |
| solid-and-void | 虚实相生 | 虚实区域、各自细节强度、转换 | 继承既有层次；以边缘/概括/遮掩组织，不强加光学虚化 |
| host-and-guest | 主宾关系 | 主宾载体、权重、呼应 | 主宾是物象角色，不隐含双人；注意力权重不等于面积 |
| opening-and-closing | 开合章法 | 展开/收束载体、面积、通口、焦点 | 单画面的展开与回收，不是时间轴 |
| conceal-and-reveal | 藏露关系 | 遮挡双方、露出线索、遮蔽比、节奏 | 不重复普通遮挡；明确靠露出部分提示连接的办法 |
| lean-and-upright | 欹正关系 | 倾/稳载体、倾角、回应、间隔 | 倾斜属于物象，不自动横滚机位 |

## 可执行校验

- 数值严格区分布尔/数字，拒绝 NaN、无限值和范围外值；枚举有明确选值。
- 高远顶点须高于起点；深远入口/终点、主宾、虚实等不可用完全相同载体。
- 虚处细节强度小于实处；宾景注意力权重小于主景。并不把这些权重当成客观审美评分。
- 散点透视和显式多视点游观，与 `focus.value.controls.projection.model` 中的整幅单一投影冲突时返回 `EASTERN_PROJECTION_CONFLICT`，不输出半成品。
- 此校验需要已应用方法的来源和仍在场景中的多视点声明。普通摄影文字、过期方法来源、自由引用、未指定投影，不被猜成硬冲突。
- 单视点游观、高远、平远、深远不自动触发该限制。散点透视不强加水墨媒介；插画、拼贴式单图等表现也可选择。
- 所有 `checks` 均为**成图后待检查项**，CLI 未观察图片时不声称已验证像素比例或美感。

## 来源与改写

分类与术语参考 **nevertoday / 350-layout-compositions** 的《中国传统构图》315–334：

- https://github.com/nevertoday/350-layout-compositions
- https://github.com/nevertoday/350-layout-compositions/blob/main/docs/350/07-chinese-composition.md
- 原项目许可：**CC BY 4.0**，https://creativecommons.org/licenses/by/4.0/

本实现独立编写了参数、适用边界、说明、约束和测试，进行了单图化与跨维度协调改写；没有复制源项目的样图、SVG 或程序代码。上述链接用于溯源而不是运行依赖。保留既有留白与疏密方法，不将源目录全部重复登记。
