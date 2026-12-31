# DS · 审美决策

DS 是离线视觉设计决策引擎。输入明确的视觉目标、已有视觉载体及约束，输出相互协调的审美决定。它**不设定创作内容、不解析自然语言、不输出生图提示词、不生成或裁切图片**。创作者（或智能体）决定人物、场景、动作、服饰和道具，并将需要的视觉证据转成开放的设计约束。DS 不会补充这些内容。

## 使用

Python 3.14；无需运行时第三方依赖。

```bash
python -m pip install .
ds design examples/visual-brief.json
ds catalog --axis composition
ds catalog --id silhouette
ds validate decision.json
```

`design` 默认竖幅 9:16、完整主体取景、三个不同视觉方案；可输入 JSON 文件或用 `-` 读 stdin。无参数返回默认视觉目标。`validate` 接收一个 `options` 内的方案或整个设计报告，独立复验，不信任已有的校验标记。命令默认输出机器可读 JSON。

## 审美维度

主次、构图、空间、机位／投影、焦域、光影、色彩、质感、成像媒介、运动。单项、辅助构图技法、主次与光色相互支持。明确数值用于内部几何与光学关系；定性描述用于解释实际审美选择，不是模型提示词。机位高度、镜头俯仰、偏航及滚转独立，等效焦距仅代表视觉视角设计，不声称实际镜头设备。

## 示例：审美输入，不是创作内容

```json
{
  "objective": "environment-led",
  "aspect_ratio": "9:16",
  "framing": "full",
  "available": {"leading_line": true, "depth_layers": true},
  "constraints": {"visible_height": 0.74, "camera_height": "high", "pitch_deg": -18},
  "count": 3
}
```

输入没有具体角色或地点。每个方案有独立视觉机制、明确构图锚点和可见高度，以及统一的光色与焦域设计。已有主体框若声明，原样保留，不拉伸或裁切；未知视觉载体不会凭空新增。显式选用需要证据的技法时，未确认载体会标为 `conditional`；明确否定该载体则拒绝互斥方案。审美建议与真实几何／受光矛盾分级。结果始终为设计提案，`image_quality` 为 `not_inspected`。

完整数据约束见 [审美决策协议](docs/decision-contract.md)。0.14 起只保留三个审美核心命令；旧版接口不兼容，原实现及文档可通过版本历史访问。
