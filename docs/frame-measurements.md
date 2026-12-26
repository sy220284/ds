# 手工量化验收：主体真的只有画高12%吗

`frame-review` 默认沿用人工 `pass/fail/unknown/not_applicable` 清单。需要核对主体占比时，显式添加 `--measure`。它比较你填入的测量数值与当前计划，不读取图片、不自动测量、不把勾选“通过”当作尺寸证据。

## 旋梯例子

将 `spiral-stair-scale` 模板应用后的场景保存为 `scene.json`。默认人物锚点为 `tpl-stair-person`，目标全身高度是画高的0.12。

1. 新建 `measure.json`，为需核对的锚点选择维度和容差：

```json
{"anchors":{"tpl-stair-person":{"height_fraction":0.02,"width_fraction":0.01}}}
```

0.02是**2个百分点绝对容差**，不是目标值的2%。目标12%、容差2个百分点，允许10%–14%。容差要在看成图前按需求确定，不为了让失败图片通过而事后放宽。

2. 导出清单：

```bash
ds frame-review scene.json --measure measure.json --json > review-plan.json
```

新增检查项 `layout.measure:tpl-stair-person:height_fraction`，`expected.target` 从当前人物锚点的外接框高度读取，避免另写一份目标导致漂移。修改场景、选择的维度或容差会改变计划指纹，旧记录不能套用。

3. 查看图片并手工记录**整个对应人物外接框**高度除以画高。如果1200像素高画面中人物高720像素，填写0.60。不要把脸部高度、实际身高或整图其他人的外接框当成该人物高度。

```json
{
  "plan_id":"复制本轮review-plan.json中的plan_id",
  "frame_id":"自行填写这张成图的标记",
  "items":[
    {"id":"layout.measure:tpl-stair-person:height_fraction","state":"pass","measured":0.60,"note":"手工量取全身外接框720像素，画高1200像素"}
  ]
}
```

这是**数值用法示例**，不是已完成的图片测量。实际应填自己观察的数字，并完成计划中的其余检查项。遗漏仍为 unknown。

4. 运行验收：

```bash
ds frame-review scene.json --measure measure.json --observed observed.json --json
```

即使上例勾了 `pass`，60%对12%的偏差48个百分点远大于2个百分点容差，该项仍判 `fail`，整体 `failed`、`ready=false`，CLI退出码2。

## 可选维度

- `height_fraction`：外接框高度 / 画高。
- `width_fraction`：外接框宽度 / 画宽。
- `center_x`：外接框中心距左边 / 画宽。
- `center_y`：外接框中心距上边 / 画高。
- `area_fraction`：外接框宽×高 / 画面面积；**不是人体像素掩码面积**。

所有数值都用0–1的小数。不接受字符串`60%`、布尔值、NaN、Infinity或越界值。非量化检查项不能填写 `measured`。

没有测量时填 `state:"unknown"`，可不填 measured；不会通过。量化项的 `pass/fail` 要提供 measured；人工明确 `fail` 不会被合格数值反转成 pass。即使 unknown 附了数字，仍保留待确认。选入的量化项均是必须项，不接受 not_applicable。

未指定 `--measure` 时，旧计划指纹、旧观察记录、旧提示词保持原样。量化参数不写回场景，也不改变人物构图。`media_read=false` 始终保留；结果来源明确标记 `manual_numeric_observation`。

## 统一复核与修正

自定义 `--measure` 和 `--measure-figures` 使用相同的实测合法性检查：不论容差多宽，可见锚点宽高或面积不能为零；已提供的宽/高与中心不能让框越界，面积须与宽高一致（考虑手工取整）。不可成立的观察返回 `measurement_review`，不生成误导的修正提示。姿态全身框也检查宽度。自定义配置可直接使用 `--previous BEFORE --observed AFTER` 复查误差；已达标的指标保留，不把脸部近景或一般锚点当作站姿人物修正。

复核输出 `spec_ready` 区分规格严格交付检查；`ready` 仍仅表示配置的手工检查，`production_ready` 表示两者皆满足，不代表已经生成、读取或分析图像文件。

手工数值的舍入精度可在 observation item 单独声明 `"resolution":0.0001`（最后一位对应的比例步长，不是审美容差）。只在明确提供该步长时使用半步舍入区间；不自动从数字格式猜测精度。跨越验收容差边界的观测不算确定通过。两锚点均有完整、无额外舍入声明的实测坐标时，验收会交叉复核实际框的非重叠、相接、左右等关系以及已声明留空，不因各轴各自通过就忽略联合冲突。

明确单人持伞或已证局部手持物动作的全身量化场景，计划另有 `layout.held_group:figure` 检查项。请将完整人物及所持物的实际联合外接框（不含投影）以归一化 `"group_box":[x,y,w,h]` 和依据说明提交。联合框尺寸未知时填 unknown；人物尺寸本身不能证明放大或移动后道具仍然完整。纠偏以人工观测联合框为依据，尊重作者留边和硬目标；不满足时输出复核/重规划建议，不执行拉伸，也不自行改变硬目标。

锚点的定性失败若确实只有已量化的位置或尺度偏差，并且完整可见、接触没有独立问题，可在该失败观察项中明确附加 `"failure_scope":"geometry"` 和实际依据说明；它与同锚点数值纠偏合并。若可见性失败，使用 `visibility`；不确定范围用 `unknown` 或省略。旧记录不会被猜测为纯几何失败。两框均有完整的实际数值、各轴通过却不重叠关系失败时，自动且未锁的构图可返回 `joint_replan`：在原有容差内最小移动一个主体，保护其他已测锚点，不实际应用、不改原计划、不视为验收通过，仍需确认后重新测量。

自动摄影候选的投送与量化建议共用同一可见框策略。自动人物/地标的画高目标按预先约定容差生成简洁区间（展示时向区间内侧取整，避免伪造像素精度），另外说明位置与相对上下留边。完整人物检查继续使用原有高度与中心容差，动态姿态宽度与 `--measure-figures` 一致；自动半身、七分身、面部和地标的范围可使用候选的 `policy.review_measurements` 作为 `--measure` 配置。这些是取景计划，不保证模型服从，成图后不可反向放宽验收范围。作者明确固定占高、锁定布局和非摄影方向保留原投送规则。

当单人摄影面部有明确的作者占高区间（例如55–60%）时，候选的 `height_fraction` 可为 `{"tolerance":0.05,"hard_bounds":[0.55,0.6]}`。实际接受区间是作者原文区间与既有预设量化容差的交集；`hard_bounds` 必须与当前明确的作者面部区间完全一致。即使用户仍使用旧的单数值容差写法，明确作者区间也不被绕过。数值舍入区间跨越作者边界时保留不确定性，无真实依据不得标为通过。
