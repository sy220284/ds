# 意图驱动的自适应构图决策链

DS 保持纯 Python 3.14 离线 CLI。一个合法规格不等于好看的成图。
本设计用现有 SceneSpec、验证和编译路径实现意图驱动推荐，不引入额外模型依赖。

## 使用方式

- `ds plan --text '一位女生，纯黑超长发空气刘海，场景：雨后街角，笑意刚起，视线看向路边店铺，竖幅4:5' --json`
  的 `fact_receipt` 记录原文、来源范围与字段路径。状态包括 structured、retained_prose、needs_review、not_preserved。它是源码保真核销，不代表模型或图片已经执行。每个 create 候选的 fact_projection 标出逐段是否在最终提示词中逐字呈现、是否存在已证明的投影替代、或尚未逐字核实；不将未逐字核实等同于内容丢失。
- `ds create '一位女生，场景：古镇石桥，回眸' --count 4 --json` 生成已通过规格约束的不同候选。ranking.decision 说明首读职责、优选景别和方向先验。排名不是美学概率。明确动作、尺度、构图和画幅先于软推荐；可用数量不足会保留 partial。
- `ds create '一位女生，场景：雨后街角，七分身' --json` 真实大腿以上裁切，不作为完整人体框；若明确下肢动作需要足部入画，候选会被拒绝。
- `ds create '一位女生，场景：古镇石桥' --direction epic-widescreen --json` 默认 16:9。指定不相容竖幅时报告冲突。柔色对称单人方向选中轴。`polaroid-memento` 是无白边即时成像质感，`polaroid-framed` 是带白边相纸版式。
- `ds switch-direction scene.json --direction natural-raw --json` 仅切换上一方向来源一致的字段，正式作者锁、场景、画幅与布局不自动改写。不相容即拒绝；回执记录 from/to/retired。
- `ds style-preset apply scene.json --preset window-intimate --bindings request.json --json` 直接应用当前已就绪的原子共同见证，返回 scene 和 compact prompt。也支持 `--brief TEXT` 路径；缺少绑定或真实对象拒绝应用，不猜造内容。

## 投影与验收

自动候选的 layout source 标记 `shot:<id>:auto`。compact 将默认百分比位置及大小转为可见画面语言；精确几何仍在 scene、policy.planned_geometry 与 backend layout handoff 中。作者明确的尺度保留；手工选择 shot-options 的旧精确投影兼容。自然直立成人的 anatomy_plan 只表示软参考与实际未检查，不能当作测量结果。已有动作力学使用共享规则，不修改被保护的字段。背景附加抑制只在已可解释的场景深度下建议，显式背景行人等原文优先。

图像 A/B 独立于离线 CI：使用同一后端和配置、独立图片，报告成图主体比例、动作阶段、构图/光影显著性、简报事实、风格版式与意外增物。无法控制的随机性要说明，不以合成规格测试取代视觉结果。工具输出无生成端调用。可复跑离线基准：

```sh
PYTHONPATH=. python tools/intent_decision_benchmark.py > benchmark.json
python tools/quality_test_shards.py --workers 2 --dry-run
python tools/quality_test_shards.py --workers 2 --coverage
```

测试分片完整分配 unittest 发现的模块，若发现或数量不一致即报错，不跳过测试；各进程写独立 coverage 数据，CI 保持原覆盖率门槛及安装子进程证据。

### 人像事实和成图检查补充

- plan 的事实回执不仅核对原文保留：有界独立动作、神情、手势、肤质及排除控制还核查所属字段；明显落入错误域的字面不算结构化成功，标记 needs_review。保留标签内真实环境词组。
- 可见外观默认值独立于动作和神情。真实单人全身/动作候选不补近景毛孔，不新增随身包或装饰，也不替换作者明确的持物或肤质。远景、参考、锁与遮挡仍限制自动建议。
- policy.motion_plan 给出相位、源字段、可用局部轴与模型可读描述；显式脚步、重心、身体朝向字段优先，动作相位不等于成图测量。动态、蹲坐与透视参考不能把外接框高度当直立身高。
- ds frame-review SCENE --json 对生成单人摄影镜头增加与当前可见范围相符的运动、人体、配饰/肤质、构图与光影检查。evidence_required 须有人工作出的可见依据；看不清填 unknown。对带观察依据的失败项返回 portrait_correction，保留已通过项；如果几何修正与失败动作可能抵触，先进行局部修正再测量，不输出互相冲突的修正指令。CLI 不读取像素或自动判定成图合格。
