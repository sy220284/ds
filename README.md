# DS · 审美决策

DS 是离线视觉设计工具：直接选择经过实图观察的审美组合，或者手动组合十个维度的技法，再输出一份可复验的协调设计。**不做自动推荐、不猜创作内容、不编写提示词、不生成和裁切图片。** 创作者（或智能体）负责具体人物、场景、动作、物件和媒介内容。

## 使用

Python 3.14，无运行时第三方依赖。

```bash
python -m pip install .
ds catalog --templates
ds catalog --template arc-shadow
ds design --template arc-shadow examples/visual-brief.json > decision.json
ds validate decision.json
ds catalog --axis composition
```

模板按同类实际样图的人工审美评估排序，分数由已观察的图像获得，不是程序预测；首批三套仅为同类试验的初步视觉顺序，不是成图保证。选择模板时可提供实际存在的视觉载体（如弧线或反射面）、画幅和明确视觉约束。未确认载体只被标为条件，不凭空生成，也不会换成另一个模板。

也可以直接明确手法：

```json
{"framing":"close","techniques":["golden-ratio","side-light","tone-on-tone"],"constraints":{"front_detail_required":true}}
```

手动部分选值使用固定中性补齐，而非根据目标推荐。没有明确选择时，`design` 指引查看模板目录。

## 审美维度

主次、构图、空间、机位／投影、焦域、光影、色彩、质感、成像媒介、运动。能够组合不同职责的构图方式，保留作者锁定项、已有主体框、独立相机轴及真实载体。无裁切、无伸缩。输出为设计方案，当前图像质量始终 `not_inspected`；更改模板参数后，原图的审美评分不代表修改结果。

完整协议见 [审美决策协议](docs/decision-contract.md)。0.15 不再生成候选或推荐，历史版本可通过 Git 历史访问。
