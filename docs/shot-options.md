# 用同一份简报比较镜头

从[过桥简报](bridge-shot-brief.json)开始。在仓库根目录运行下列命令。简报须为单人 portrait，明确画幅，留空构图、布局和景别（省略这三个字段）。人物默认仍为 20 岁女性、披肩散发。

```sh
ds shot-options docs/bridge-shot-brief.json --closed-set --json
ds shot-options docs/bridge-shot-brief.json --closed-set \
  --select graphic-high-chroma/wide-left --json > wide.json
ds compile wide.json --delivery --require-coordination --prompt-style compact --json --handoff
ds shot-options docs/bridge-shot-brief.json --closed-set --avoid wide.json --json
```

预览的 `options` 只包含通过交付和协调检查的方案。`excluded` 说明排除原因。例如摄影方向缺少必要的材质信息时，先补充简报。选择时沿用预览参数，`--select` 直接输出可编译的场景。命令不保存历史，也不调用生图服务。

| 镜头 | 默认机位 | 人物中心（距左、距上） | 人物占画高 |
| --- | --- | --- | --- |
| wide-left | 远处略俯看 | 33.33%、66.67% | 12% |
| center-low | 低机位略仰拍 | 50%、53% | 55% |
| high-right | 高机位斜俯视 | 66.67%、40% | 28% |

- 简报指定的风格、机位和焦距优先。未指定风格时默认尝试水墨、高彩平面、霓虹黑色电影三个方向。可重复传入 `--explore 方向ID` 自选最多 8 个方向。用 `ds directions --json` 查看 ID。
- `--avoid 场景文件` 最多传 32 次，使用系列审计排除相同或相近的规格，不比较图片像素。
- `--closed-set` 在已有排除项后追加限制，减少额外车辆、装饰前景等。锁定的排除项不会被改写。模型仍可能添加物件。

## 用实测值复核

```sh
ds frame-review wide.json --measure-figures --json > plan.json
```

读取计划的 `plan_id` 和检查项 ID。人工标出头顶与脚底，忽略伞、行李及倒影。身高和纵向中心除以画高，横向中心除以画宽。以下为部分记录示例，替换计划 ID 和实测数据后保存为 observed.json。

```json
{
  "plan_id": "替换为本次计划的 plan_id",
  "items": [
    {"id":"layout.measure:figure:height_fraction","state":"fail","measured":0.215},
    {"id":"layout.measure:figure:center_x","state":"fail","measured":0.251},
    {"id":"layout.measure:figure:center_y","state":"fail","measured":0.605}
  ]
}
```

```sh
ds frame-review wide.json --measure-figures --observed observed.json --json
```

中心容差为各轴 3 个百分点。身高容差取目标值的 15% 与 2 个百分点中较小者。12% 的目标允许 10.2% 至 13.8%。超差的数值即使勾选通过也会判为失败，退出码为 2。将返回的 `correction_prompt` 与这张原图一起用于编辑，再重新量取。漏填项仍待复核。

此模式只检查可见、需完整保留且绑定了 subject 的全身锚点，建议设置 `role` 为 `人物全身`。自定义指标使用已有的 `--measure`，两个选项互斥。CLI 不读取图像，也不会把测量通过视为整张图片合格。

全身框与明确属于同一主体的局部景别（例如半身、面部特写、明确只见手部）或已排除双脚不能同时通过规格校验。多人混合景别不把全局半身/特写标签强行归到远处完整人物；只有本镜唯一可见主体时才以全局标签判断其全身框。整人出画仍是逐镜投影：旧布局锚点与固定人物资料留在原规格中，但不输出为本镜全身尺度，也不生成该人的量化检查；若又明确要求其布局锚点入画则需先修订。人物尺度文字仅从未加引号、非提问且无数值备选的明确比例说明中提取，不把牌子上的文字当作真实画面比例。

零身高、实测中心与高度不能共同完整落在画框内的记录返回 `measurement_review`，不生成编辑指令。使用 `--previous PREVIOUS.json` 比较同一计划时，无效观测不会用于误差趋势，缺项、复核项或仍超差的回退轴都会暂停自动整理修正语句。单独修正中心时保护已达容差的实测身高，不把它强行拉回标称值；如新中心无法容纳已保护的高度，或新高度无法围绕已保护的中心完整入画，也需先复核。上述判断只基于作者填写的量化规格和观测，不测量图片本身。
