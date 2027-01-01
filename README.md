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
ds catalog --relations
ds design examples/visual-relations.json > coordinated.json
ds validate coordinated.json
```

模板按同类实际样图的人工审美评估排序，分数由已观察的图像获得，不是程序预测；首批三套仅为同类试验的初步视觉顺序，不是成图保证。选择模板时可提供实际存在的视觉载体（如弧线或反射面）、画幅和明确视觉约束。未确认载体只被标为条件，不凭空生成，也不会换成另一个模板。

也可以直接明确手法：

```json
{"framing":"close","techniques":["golden-ratio","side-light","tone-on-tone"],"constraints":{"front_detail_required":true}}
```

手动部分选值使用固定中性补齐，而非根据目标推荐。没有明确选择时，`design` 指引查看模板目录。

## 完整视觉关系

在同一份 JSON 的 `relations` 中，创作者明确给出视觉区域和细部、几何联系、前后景、阅读顺序、独立光源及具体受光面、色彩区和表面性质。可保护局部区域；光源分主光、补光、轮廓、环境及实景光，一个光源可作用于不同细部与材质。

- 已有框原样保留；只在未锁的规划中依照实际形状比例、画幅和子区适配，拒绝真实不可能的尺寸。
- 关系得出可读的色彩权重、焦域、光源向量与局部受光表。作者明确的法线可计算几何入射或镜面方向提示；不仿真亮度、像素或影长。
- 未声明的实体、光源、形状或物理属性不会凭空新增。明确冲突阻止，无确定矛盾的构图、光质、近景遮挡风险只提示。

## 审美维度

主次、构图、空间、机位／投影、焦域、光影、色彩、质感、成像媒介、运动。能够组合不同职责的构图方式，保留作者锁定项、已有主体框、独立相机轴及真实载体。无裁切、无伸缩。输出为设计方案，当前图像质量始终 `not_inspected`；更改模板参数后，原图的审美评分不代表修改结果。

完整协议见 [审美决策协议](docs/decision-contract.md)。0.16 延续不生成候选或推荐，历史版本可通过 Git 历史访问。
