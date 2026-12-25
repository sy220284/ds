# 用日常短语找选项

`discover` 只查已有目录，不应用选项、不修改简报、不生成图片。完整句子会按**已登记短语**拆成候选；不是通用语义模型，也不会把句中没识别的场景补出来。

```sh
python -m ds discover '女生在春日山径停步看向远山' --json
python -m ds discover '女生在螺旋楼梯上回眸' --json
python -m ds method list --query '在山径使用三分法' --json
python -m ds assets list --query '呼吸平缓' --json
python -m ds assets list --query '笑容渐渐展开' --json
python -m ds assets list --query '下眼睑微微抬起' --json
```

山径示例能识别「停步」「看向远山」。停步候选处于沿原方向减速的阶段，不能当成已经站稳；远眺手法有近物与远点前提，须查看 schema 后决定是否适用。春日、山径及未识别的其他要求不会由这次检索自动写入。

## 类别和状态分开

- 搜「呼吸」只提示 `physiology` 维度，不把屏息、急促或某次吸/呼气当作答案。
- 搜「呼吸平缓」返回低幅胸肩线索；单帧无法证明呼吸频率。
- 搜「笑容渐渐展开」返回展开中的笑弧，不返回笑意消退。
- 搜「下眼睑微微抬起」返回局部下睑轻托，不返回眨眼/闭眼。
- 搜「呼吸奇怪地闪烁」只识别类别，未登记的状态不会被猜成已有状态。

`discover` 的 `dimension_suggestions` 提供维度与下一条命令。例如只想浏览所有生理选项，直接用：

```sh
python -m ds assets list --dimension physiology --json
```

有 `--dimension` 时检索不会自动放宽到别的维度；类别建议也遵守该筛选。已有 `assets list`、`method list` 和 `template list` 的 JSON 仍是数组，额外引导放在 `discover` 的对象中。

## 怎么判断候选

CLI 默认只展示前 6 个候选的名称、实际 `target`、匹配理由和下一条命令，不展开大段取值。`--details` 展开 `value`、绑定及要求，`--limit N` 调整数量；Python `discover_choices()` 默认仍提供完整结果，既有智能体调用保持兼容。`match.term` 是命中的登记短语，`match.reason` 说明候选的含义和适用条件。多项命中不是已组合好的场景，也不证明全部需求均已覆盖。先 `show`/`schema` 检查，再显式 `apply`。

`usage` 将结果标成常用、精调或特定需求，**仅是阅读层级，不是必填清单，也不是审美评分**。只有作用字段、取值、绑定、前置条件完全相同的内置素材才折叠为一项，其他编号列在 `equivalent_ids`；措辞相近并不合并。目录和按 ID 查看始终保留全部原选项。

## 持物、配饰和跨维度查找

```sh
python -m ds discover '捧杯' --json
python -m ds discover '耳环' --kind wardrobe --json
python -m ds discover '前景' --kind method --dimension 构图 --json
python -m ds discover '螺旋楼梯' --kind template --dimension 构图 --json
python -m ds discover '柔光' --profile product --json
```

- 「捧杯」「双手持物」找到现有双手分工模板，而不是推定吞咽、看杯子或微笑。模板适用于双手；单手捧物应另写真实接触关系。只搜「杯子」时不推断动作。
- 「耳环」返回当前耳夹与耳针垂饰两个不同候选，进入 `wardrobe list --query ID` 查看后，再在同一穿搭请求中显式选择佩戴位置。直接 `wardrobe list --query 耳环` 复用同一套匹配规则，`--kind` 仍保持筛选。`discover` 增加 `wardrobe` 目录但不代替原有 `wardrobe` 命令。
- 前景遮挡实际属于 `occlusion`，前景对焦属于 `focus`。误加 `--dimension 构图` 不会偷偷放宽筛选；`related_searches` 单独给出实际维度、代表候选的 `write_paths` 和保留原检索约束的切换命令。指路来自有限的宽范围候选，不代表穷尽。原有 list 命令 JSON 仍返回数组，终端非 JSON 输出另附提示。
- `discover --dimension` 按登记的实际输出筛选：模板采用 `template show` 的 `write_fields`，不把所需输入（例如画幅）当作输出，不给多轴模板虚构主维度。原子素材的补充写入和组合预设展开的登记写入也可按实际维度检索，`matched_write_paths` 记录命中的路径（未绑定的主体占位符保留）。`assets list --dimension` 和覆盖报告的主素材数仍保持原主目标／预设目录口径，链接写入分别统计。
- 可选 `--profile product/scene` 是**无人物检索范围**：不推荐依赖人物的素材、配饰和模板。混合场景有人物时省略此筛选；完整 ID 仍可定位并提示语境要求。有按枚举选择变化的人数要求时，复用已登记人数下限、枚举域和原约束有限验证：`actorless_parameter_status=witness` 表示存在通过原渲染器的无人参数组合（不代表当前场景适用），`conditional` 表示非枚举或预算限制下尚未证实，`impossible` 仅在有限域证实无解时出现（完整 ID 仍可定位）。此处是目录条件筛选，不声称判断任意文字是否存在人体隐喻。
- 只搜「全身」不推定走廊场景，只搜「近景」不因素材正文提到近景就加入衣领。明确的完整模板名/ID 和原目录文字检索不受此推荐收敛影响。

检索规则依次保留精确编号、完整名称、登记别名/意图片段和完整原文检索。整句切分只使用登记短语，不把任意两字片段或通用标签拆开扩召回。完整登记的 ID 是精确定位，先于词法匹配；即使其中含有 bokeh 或其他手法编号前缀，也不会召回无关项。维度、目录和实际场景门禁仍生效。同一处长短短语重叠时取最长的，例如「停步回身」不会同时召回仅沿原方向减速的「停步」。

否定句采取保守策略（包括 don’t、never、而非等明确排除措辞）：不会将「不要回头」「没回头」「尚未笑容展开」转成正向候选。混合正负要求请分别检索需要保留的正向状态；精确编号和完整名称仍可直接定位；目录备注中的否定原文仍可作完整文字检索，但不会扩展成正向状态。此规则是离线词法处理，不声称完成任意中文语义消歧。

## 摄影、构图词汇与混合查询

```sh
python -m ds discover '背景虚化和轮廓光' --kind method --json
python -m ds discover '三分构图、柔光、焦点堆叠' --kind method --limit 12 --json
python -m ds discover '黄金比例和一点透视的消失点' --kind method --json
python -m ds discover '眯眼微笑，视线落在手中物件' --kind asset --json
python -m ds recommend examples/03-product.json --query '背景虚化和轮廓光' --json
```

摄影词表新增背景虚化／散景（bokeh）、焦点堆叠（focus stacking）、长焦透视压缩、伦勃朗布光、轮廓光、拉焦、曝光中变焦等常用说法；加入负空间、黄金比例、消失点、一至三点透视和二维平面化等构图别名。可识别同一句中的多个完整登记名称、别名或意图短语；每项保留自己实际命中的词和理由，重叠优先取更长的登记词，例如「一点透视的消失点」不是泛指两点透视。「不对称构图」只检索已登记的不对称配重方法，不把词内的「对称」扩展成相反手法。「摇拍」保留横向追拍与水平摇摄两个有明确区别的候选；没有替用户确定快门或运动对象。

「抿嘴」「嘴角微扬」「眼睛看向远方」「视线落在手中物件」「眯眼微笑」复用已有口部、眼睑、笑容和视线选值，仍是独立轴的候选，不推断整体情绪、不自动决定左右手，也不创建新素材。披肩散发的发型选择仍是显式的独立外貌参数。

词法检索不证明真实画面更美，也不证明候选一定适用于场景。提供实际 SceneSpec 后可使用 `recommend` 的同一套检索与只读适用性校验：作者示例中未绑定的物件／人物槽可以标为 conditional；锁、明确人数等冲突仍按实际规格禁用。不要把分别找到的多个候选当作已经验证过的组合。陌生词和含义未明确的否定句仍保守处理，不自动泛化为相反要求。

## 减少长 JSON 输出

原有无选项 `schema --json`、`method coverage --json`、`assets coverage --json` 和 `assets list --json` 完整机器契约保持原样。直接运行不带 `--json`、过滤或查看模式的三个完整盘点命令时，stderr 会提示简洁查看选项，stdout 仍为完整 JSON。使用下面的显式查看模式节省上下文：

```sh
python -m ds schema --summary --json
python -m ds schema --section global_controls.scene --json
python -m ds schema --section production.blocking --json
python -m ds schema --section dimensions.camera.lens_mm --json
python -m ds method coverage --summary --json
python -m ds method coverage --dimension 镜头 --json
python -m ds assets coverage --summary --json
python -m ds assets coverage --dimension 影调 --json
python -m ds assets list --dimension 影调 --summary --json
```

摘要是索引而非裁剪后的完整契约：`full_command`／`dimension_command`／`section_command` 指回完整或精确区段，保留主目标、关联写入、结构能力与适用范围的独立计数、不默认把手法数当质量。schema 的 `--section` 返回带路径的完整原始子值（包括键名本身带句点的字段）；方法覆盖的 `--dimension` 返回原始完整维度行；素材覆盖的 `--dimension` 返回该维度完整能力说明。

例如商品 product 是已知维度，但当前不提供自动填入商品身份的独立主目标素材；默认列表 stdout 仍精确返回 `[]`，退出码 0；stderr 输出一行说明和查阅入口，即使带 `--json` 亦如此。加 `--summary` 时只在 stdout JSON 中明确报告 `known_dimension_no_primary_assets`、相关参数方法和结构化入口。已知维度里的关键词没命中是 `no_matching_assets`，未登记维度仍报错；不会静默扩大筛选。内置目录无关键词匹配时，说明同时保留跨维度 discover 回查命令；显式自定义目录不会建议切到内置目录。没有新素材并不代表没有手填或结构控制能力。显式 `--catalog` 时，摘要的回查命令保留所选本地目录。
