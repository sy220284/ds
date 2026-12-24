# 从一句话到可复用的单人镜头

给出一位人物和一个地点。以下命令生成文字提示和场景规格，全部在本地运行。

```sh
ds create "雨后的街角，一个女生回头微笑"
ds create "雨后的街角，一个女生回头微笑" --count 5 --json
ds create "女生在天台看向左侧" --direction eastern-ink-space
ds create "穿蓝裙的女孩在窗边微笑" --scene-only > portrait.json
ds compile portrait.json --delivery --require-coordination --prompt-style compact --handoff --json
```

普通输出只打印精简提示词，提醒写到 stderr。JSON 中每个 `options` 项包含候选 ID、可复用的 `scene` 和 `prompt`。查看 `defaults`、`questions`、`shortfall` 可了解补入的设置、待确认文字和未凑足的数量。识别不到地点时可使用「场景：雨后街角」明确标注。多人、复杂布局和完整专业校验请继续使用 `plan`、`draft` 与 `compile`。

## 默认值和排序

只有新入口在未指定时选择 4:5 和生活抓拍，人物沿用已有默认值。不会生成指定服装、地点或道具。需要限制额外装饰时使用 `--closed-set`。创作入口按 core 要求检查，再逐个执行交付与协调校验。现有专业模式的必需字段保持不变。

默认返回一个方案，最多八个。显式手部动作或姿态会限制自动裁切。明确左视时倾向右侧站位，反之亦然。首选方案参考动作、视线和环境意图，其余方案优先拉开景别、位置、人物高度与视角差异。此排序只衡量构图选择，不代表实际成图质量。精确限制只识别已支持的独立短语，例如「人物居中」「人物只占画高5%」。未解析的文字仍需核实。

## 复用和历史

```sh
ds create "女生在天台微笑" --project private/portrait --remember
ds create "女生在天台微笑" --project private/portrait --avoid-recent 10 --count 3
ds create "女生在天台微笑" --avoid portrait.json
```

默认不保存。只有 `--remember` 才会把一个方案保存为新文件，内容包含原始需求和场景字段。项目目录仅读取 ds-shot-*.json，默认最近十份，连同显式 `--avoid` 最多比较 32 份。去重依据为相同的镜头参数和系列审计结果，未检查图像。已用完的方案不会自动重放。

## 从计划继续

```sh
ds plan --text "雨后的街角，一个女生回头微笑，4:5" --json > plan.json
ds apply-plan plan.json --candidate literal --json > open.json
ds shot-options open.json --expand --explore natural-snapshot --json
ds shot-options open.json --expand --explore natural-snapshot --select natural-snapshot/portrait-left --json > full.json
ds frame-review full.json --measure-figures --json
```

新版自然语言 core 人像计划会给系统建立的空构图、景别和风格标注 `source=plan:open`。普通 unknown 仍由作者决定，旧计划可以从原始简报重新生成。扩展模式增加全身、环境、半身和面部特写的左中右站位，在适用时接受指定景别或居中构图。选择时保留预览所用参数。

同一场景两轮人工记录可使用以下命令。记录格式见[人物复核](shot-options.md)。

```sh
ds frame-review full.json --measure-figures --observed after.json --previous before.json --json
```

`comparison` 列出各轴绝对误差的变化，正数表示偏差增大。缺少可比观测，或者有指标超差且恶化时，暂停给出下一轮修正提示。通过的指标会在修正其他轴时注明保留。两份记录须使用同一计划 ID，CLI 不读取图片或覆盖原图。
