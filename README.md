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
ds catalog --axis lighting --query 逆光
ds catalog --query 框景
ds catalog --relations
ds design examples/visual-relations.json > coordinated.json
ds validate coordinated.json
```

模板保留同类初步视觉观察的历史排序，不是程序预测。首批三套每套仅一张计分样图，原图及评审来源未关联到可复验证据，不能据此证明排名稳定或成图收益。选择模板时可提供实际存在的视觉载体（如弧线或反射面）、画幅和明确视觉约束。未确认载体只被标为条件，不凭空生成，也不会换成另一个模板。

也可以直接明确手法：

```json
{"framing":"close","techniques":["golden-ratio","side-light","tone-on-tone"],"constraints":{"front_detail_required":true}}
```

目录检索仅匹配技法 ID、名称、别名和可见效果，不解析创作简报、不自动应用技法；结果由创作者选择准确 ID。每项技法提供作用描述、可观察效果与使用边界；三角、放射、回环和 S 形还列出具体结构证据，未确认时保留技术选择并返回 conditional。

手动部分选值使用固定中性补齐，而非根据目标推荐。没有明确选择时，`design` 指引查看模板目录。

## 完整视觉关系

在同一份 JSON 的 `relations` 中，创作者明确给出视觉区域和细部、几何联系、前后景、阅读顺序、独立光源及具体受光面、色彩区和表面性质。可保护局部区域；光源分主光、补光、轮廓、环境及实景光，一个光源可作用于不同细部与材质。

- 已有框原样保留；只在未锁的规划中依照实际形状比例、画幅、已知祖先框及全部已知细部共同适配，拒绝真实不可能的尺寸。
- 对明确框景、配重、重复关系，提供框覆盖、同组显式权重的几何配重中心、相对尺寸、同名边/中心对齐和有序重复中心间距；无充分数据不计算，不赋审美分。
- 关系得出可读的色彩权重、焦域、光源向量与局部受光表。作者明确的法线可计算几何入射或镜面方向提示；不仿真亮度、像素或影长。
- 未声明的实体、光源、形状或物理属性不会凭空新增。明确冲突阻止，无确定矛盾的构图、光质、近景遮挡风险只提示。

## 十维精细关系

`ds catalog --relations` 显示精细参数的类型、单位及各维度关联；`ds catalog --axis focus` 等也列出精细关系入口。精细控制可附加到同一视觉区域或视觉关系，不是新的内容预设。示例：

```bash
ds design examples/visual-precision.json > precise.json
ds validate precise.json
```

参数只在有明确数据时计算：实际感光面和焦距给出视角；显式区域轴向距离及焦面和光圈给出薄透镜近似弥散；相机与区域同一时间基准的投影轨迹给出曝光内相对位移。光路传递因子、固有色及终色、局部色差、笔触、颗粒、辉光、纹理与影调曲线均分别登记，不假定真实亮度或成图质量。详见 [精细关系协议](docs/precision-contract.md)。

## 审美维度

主次、构图、空间、机位／投影、焦域、光影、色彩、质感、成像媒介、运动。能够组合不同职责的构图方式，保留作者锁定项、已有主体框、独立相机轴及真实载体。无裁切、无伸缩。输出为设计方案，当前图像质量始终 `not_inspected`；更改模板参数后，原图的审美评分不代表修改结果。

完整协议见 [审美决策协议](docs/decision-contract.md)。0.20 使用协议 v2，从作者来源统一重放导出结果；v1 历史报告从原简报重新生成。

## 外部实图验收（不属于运行时）

严格配对实图实验可使用 [独立验收流程与小工具](evaluation/visual-pilot/README.md)。独立工具可记录实际画幅、标注主体蒙版保持率/轮廓/局部可见比例、指定图像区域的实测光色以及匿名人工评审；不推测分割，不生成、裁切或自动点评图片。实图审美收益必须由独立盲评证明。Pillow 仅为外部工具依赖，不进入 DS 运行时。外部 evidence 模式关联经过重放的设计区域、实际图像及显式标注的哈希与像素观察；不把观测写回设计分数。
