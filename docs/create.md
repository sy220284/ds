# 开放创作简报与视觉设计

CLI 只负责设计画面，不决定人物是谁、穿什么、做什么或出现在哪里。
自然语言与作者结构化字段进入同一视觉设计、选择和编译流程。无需将动作、场景或物品写成词表里的固定用语。

```sh
ds create "雨后的街角，一个人在修补旧自行车" --count 3 --out candidates.json
ds choose candidates.json --number 1 --out scene.json
ds compile scene.json --out handoff.json
```

候选只改变未明确指定的构图、视觉主次、尺度、空间组织、镜头、光影、色彩和质感。
没有充分几何依据时保留原文和可执行的视觉关系，不宣称已经精确理解所有内容。
明确的画幅、景别、人物比例、姿态和光源等要求优先；真正物理冲突需由作者修订。
默认画幅为 9:16；不执行自动裁切或拉伸。

## 结构化作者入口

智能体或人工可直接提供 JSON 文件：

```json
{
  "profile": "portrait",
  "goal": "一个人正在修补旧自行车，低调侧光",
  "subjects": ["a"],
  "fields": {
    "subjects.a.appearance": {"status": "specified", "value": "人物"},
    "subjects.a.action": {"status": "specified", "value": "修补旧自行车"},
    "aspect_ratio": {"status": "specified", "value": "9:16"},
    "light": {"status": "specified", "value": "低调侧光"}
  }
}
```

```sh
ds create --brief brief.json --count 3 --out candidates.json
```

结构化入口不使用内容解析器。自由文本字段、明确的 unknown 和 not_applicable、身份参考和锁保持作者所有。
可使用 `--direction` 指定视觉风格，或用 `ds recommend SCENE --atlas` 查看适用构图手法。
只在存在真实待确认事务时使用 `confirm-intent`；陌生内容不是必须确认的理由。

## 交付与复核

候选中的 `scene`、`prompt` 与审美决策依据可供选择和复核。`compile --out` 严格校验后输出提示词与交付规格。
`frame-review` 依据具体画面检查要求组织复核；没有提供实际观测时不声称检查或生成图片。
更细的镜头几何操作参见 [shot-options](shot-options.md)。
