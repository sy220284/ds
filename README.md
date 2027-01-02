# DS · 审美决策

DS 是离线、模型无关的联合视觉设计工具。创作者明确选择技法、视觉目标和存在的视觉载体，DS 协调画面关系，输出一份可从作者原始简报重放的设计。**不做自动推荐、不猜创作内容、不编写提示词、不生成和裁切图片。**

Python 3.14.x，零运行时第三方依赖。

0.26 目录覆盖十维：195 项独立视觉机制及 15 项作用域参数入口，共 210 个可选择 ID。参数入口保留原有局部软目标，不将目标赋值计作成图效果。高级关系事实详见 [布局与感知](docs/perception-contract.md)、[精细关系协议（含镜头与焦域）](docs/precision-contract.md)、[色彩](docs/advanced-color.md)、[光影与质感](docs/advanced-light-surface.md)、[成像与运动](docs/advanced-finish-motion.md)。

## 使用

```bash
python -m pip install .
ds catalog --axis composition
ds catalog --query 框景
ds catalog --relations
ds design examples/visual-brief.json > decision.json
ds validate decision.json
ds design examples/visual-relations.json > coordinated.json
ds validate coordinated.json
```

上面的完整关系示例明确将材质对比绑定至 P、F 两区，设计和复验均为 `valid`。设计合法但仍缺少所选机制的证据时是 `conditional`，不是已落实；两者退出码都是 0。调用方应读取顶层 `status`；若是 `conditional`，看 `options[0].technique_receipts` 的具体技法与原因。例如 `{"techniques":["s-curve"]}` 未声明曲线路径，不会被当成已完成 S 形动线。

手动选择可以很简单：

```json
{"techniques":["low-key","film-grain"]}
```

两项各承担全局影调和颗粒职责，不自动引入摄影媒介、相机、光位或主体比例。未明确画幅默认使用 9:16（产品约定，可覆盖），其他未选择、未给定的视觉维度保持未绑定或未知。

可以给技法指定它实际作用的区域、光源或关系。例如，在明确存在的主区和陪区使用冷暖关系，同时用独立的小面积色彩制造视觉强调。详见 [审美决策协议](docs/decision-contract.md)。

## 设计与约束

十维是单一视觉关系图的阅读视角，不是十套独立状态：

- 主次、构图、空间、镜头、焦域、光影、色彩、质感、成像和运动，依明确视觉职责与实际作用范围联合。独立职责可以共存；同一作用范围确实互斥的要求才提示冲突。
- 明确作者事实和数值原样保留。物理位置、已知范围、焦面、实际光向、局部受光、遮挡、颜色和精细关系只从同一份绑定事实取得，不猜未知设备、尺寸或实体。
- 已有形体不得裁切或拉伸。已声明形状和局部几何可计算可行范围；只有明确选定且有证据的审美偏好才落实规划目标。
- 缺少机制证据时返回定位明确的条件状态；有意视觉取舍与真实物理冲突区别处理。技法目录给出职责、可见效果、证据及边界，不按名称证明质量，不以固定默认值填满所有轴。目录及回执的 `entry_kind` 区分 `mechanism` 与 `parameter`；目录统计单独列出机制与参数入口。

## 重放与实验

当前导出协议 v3 使用完整的 `author_brief` 作为唯一重放来源。作者事实、选定设计目标、派生关系及未知值不相互覆盖。历史报告 v2 不兼容；从原始简报重新设计。历史模板不是运行时的第二套规则，也不以未经链接的分数推荐方案。

详见 [精细关系协议](docs/precision-contract.md) 与 [独立实图验收](evaluation/visual-pilot/README.md)。外部图像观察和匿名人工评审不进入 DS 运行时。真实成图收益仍需以同内容、同设置、独立样本的实际对照证明；编译通过不等于成图质量提升。
