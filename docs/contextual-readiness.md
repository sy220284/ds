# 按任务需要填写，不必填满所有维度

SceneSpec 可选 `detail_level`：

- `core`：简洁任务入口。必需场景、构图、景别、画幅、风格，以及人像的主体外貌或商品图的物品身份。其余维度按需填写，不会为凑齐字段而编造服装、情绪、光线或相机参数。
- `professional`：完整显式覆盖。旧文件未设置该项时仍使用此规则，保持兼容。

两种层级都校验已填写值、锁定项、对象声明、支撑/遮挡等约束。`core` 不是忽略错误的开关，也不会把专业值删掉；选了 35mm、精确材质或动作，它们仍会进入提示词。`unknown` 表示尚未填写，不等同于不适用。

## 提示词可用，不等于所有结构化报告可用

`ds validate scene.json --strict --json` 保留原来的 `ok`、`issues`、`coverage`，
另外提供只读的 `capabilities`：

- `prompt.ready`：当前层级的必填内容和校验是否满足。普通非 strict 校验允许缺项并给警告时，
  `ok` 仍按旧规则返回，但 `prompt.ready` 会为 false，避免把草稿误认为可完整编译。
- `lighting-report.ready`：是否声明有效的 `fields.light.value.lights` 灯组。
  “窗边柔光”这样的文字仍可生成提示词，不会被强制改成灯组。
- `layout-map.ready`：是否声明有效的 `fields.layout.value.anchors` 框位。
  文字构图没有坐标，不会被猜测成矩形框。
- `camera-report.ready`：相机参数报告能否运行；其 `estimates.field_of_view.ready` 与
  `estimates.depth_of_field.ready` 分别说明能否估算视场角、景深。
  空参数报告可运行，但不代表数值估算已可用，也不把特殊投影当作普通透视。

每项返回 `ready` 与 `issues`。不可用时给出路径、原因、修法；灯组和框位还附最小结构示例。
示例只用于展示结构，必须按当前画面意图调整，不会自动写入场景。
直接运行缺参数的 `lighting-report` / `layout-map` 时，原错误码和退出码保持不变，
增加同一套修复信息。报告不要求补齐无关的提示词字段；例如缺构图文案仍可检查已声明灯组。

这些状态只评价**输入规格**，不代表已生成图片、验证真实布光或验收画面质量。

专业层确认采用水彩、水墨、版画等非摄影媒介时，不再强制补焦距和机位；明确给出的镜头参数仍保留、校验。媒介只根据风格或全幅媒介声明判断，不根据“摄影展”“水彩画廊”等场景名称猜测。摄影与绘画混合的风格仍保留专业机位要求。

## 服装只填写一遍

`production.look.subjects.<id>.garments` 中可见的款式、材质、织纹已经是具体描述。校验器可用这些记录满足服装、材质、纹理的覆盖要求，结果的 `coverage.derived` 会列出准确来源，而不是往 `fields` 再塞一份重复文字。

- 不覆盖已写值、锁定值或显式“不适用”。
- 没有材质描述就不推断材质；没有纹理线索就不假装纹理已完整。
- 人物衣服不作为商品主体材质的证据。
- 不在画面内的鞋袜不算当前画面服装证据；原始条目仍保留在 SceneSpec。

## 修改画面目标与细节

原 `revise --changes` 仍可按字段路径修改；现在同一份 changes 还可包含 `goal`：

```json
{
  "goal": "海边人物，冷白与浅蓝配色，手里的旧信封保持完整",
  "palette": ["冷白", "浅蓝"]
}
```

整个修改一起校验，锁定项失败时不会留下半份结果。最初目标保存在 `provenance.original_goal`，不会进入正向或反向提示词。

只修改一个字段时，旧值如果作为**完整文字片段**出现在当前目标里，会同步替换该片段，保留其他叙事内容及引用文字。只有部分旧配色词能对应时，不猜测删掉目标；会给出 `GOAL_STALE_VALUE` 并要求在同一次 revise 中明确 `goal`。

`revise`、`merge`、`variants` 共用目标同步逻辑。批量修改先在原目标中定位全部旧值，再一起替换。新写入的词不会被下一项修改再次替换。多个字段命中重叠片段且无法合并时，保留原文并报告 `GOAL_STALE_VALUE`。修订可显式提供最终 `goal`；合并默认只叠加字段，忽略不同的 `overlay.goal`，仍按实际字段修改精确同步目标。无法证明原目标兼容时拒绝该编辑。确需采用叠加层目标，以 `merge --replace-goal` 或 API `merge_scenes(..., replace_goal=True)` 明确授权；`--preserve-goal` 则拒绝不同叠加目标及任何隐式目标同步。变体在校验前同步目标，若目标与候选不兼容，命令会跳过该候选并尝试补抽。

这是有边界的文字同步，不是任意自然语言矛盾识别。直接编辑 JSON、由其他工具变更内容或同义改写仍需审阅。新一轮 `round` 会清除旧目标的 provenance，防止跨任务传递旧判断。

### 失败回执和紧凑校验

- compile 的 CLI 在失败时默认保留退出码 2、ok=false、问题、覆盖与协调状态，scene=null，并给出原始输入规范 JSON 的 SHA-256（source_trace）。失败时不回显整份 SceneSpec，也不会提供可提交给生成端的提示词。若需以旧格式检查完整归一化源，明确使用 compile --json --include-source；它不能与 --handoff 同时使用，且输出可能很大。Python compile_scene API 不变。
- CLI 失败响应超过 64 KiB 时，超长回显与列表被压缩，diagnostic_projection 标注原始字节数、哈希及截断；没有截断成功编译出的 prompt，也不会把失败变成成功。
- validate SCENE --summary --json 将共享诊断合并为稳定本次调用的 issue ID，capabilities 使用 issue_refs；validation_issue_refs 区分根校验问题。需要完整旧格式去掉 --summary，保留同一校验门禁参数。
- manifest 在尚未设置 production.delivery 时返回 unspecified 和空 slots，同时提供 reason 与查看规格的命令。不会把没有交付要求误判为失败，也不会推测输出数量。
