# 构图协调性：先有画面意图，再选择元素

DS 是离线场景编译器，不是图像生成或自动审美模型。字段齐全、几何可行、真实画面好看，是三件不同的事。人物默认预设、Python 3.14.x 和 SceneSpec v1 不变。

## 新工作流

1. 先写一条可被画面证明的目标，例如「收衣时阵风吹起白衫，人物躲闪露笑」。静态肖像可以是形式、光色、空间或表情，产品可以是材质和轮廓；不必硬编事件。
2. 首要阅读点只设一个，`layout.attention` 是结构化顺序；`composition.plan.intent` 使用同一顺序。独立 `visual_priority` 可以只引用 `{"anchor":"face"}`，或写准确的锚点名称。如有另一段不能精确核对的重心文字，需复核而不是自动删掉。
3. 仅添加支持意图的物件，给已有元素写职责，不为填卡额外添花、道具、光效。动作片先确定这一帧的手部接触、视线及事件线索。通过现有 `blocking`、`layout`、`scene.controls` 表达，不另建独立故事时间线。
4. 校验后检查协调性；再编译成适合模型的可见事实。使用：
   ```sh
   ds validate scene.json --strict --require-coordination --json
   ds compile scene.json --delivery --require-coordination --prompt-style compact --json
   ds frame-review scene.json --json
   ```

## 已有控制的增量扩展

放入 `fields.scene.value.controls`（其他既有场景字段保留）。以下是合成收衣示例中的控制片段，须同时声明对应人物、布局锚点、道具和 blocking；它不是完整 SceneSpec。

```json
{
  "event_beat": {
    "event": "阵风吹起晾衣绳上的白衫",
    "phase": "onset",
    "evidence": "布料朝人物脸旁鼓起"
  },
  "story_relations": [{
    "effect": "anticipation",
    "subject": "a",
    "cue_anchor": "shirt",
    "mechanism": "approach",
    "evidence": "白衫被风吹向脸部",
    "reaction": "偏头躲闪、空着的左手抬到脸旁，露出笑容",
    "left_hand_contact": "free",
    "right_hand_contact": "object:clip",
    "reaction_gaze_target": "object:shirt"
  }],
  "element_duties": [
    {"anchor":"face","role":"primary","reason":"第一眼读到被风逗笑的表情"},
    {"anchor":"shirt","role":"support","reason":"解释躲闪动作的触发线索"},
    {"anchor":"clip","role":"support","reason":"交代她原本在收衣"},
    {"anchor":"rooftops","role":"context","reason":"简洁交代生活空间"}
  ]
}
```

- 每个职责引用本帧已有 anchor，或直接以 `{"object":"clip","role":"support","reason":"说明收衣动作"}` 引用已声明 blocking.objects 物件；无需新造物件或为简单场景强制添加布局。role 为 primary（主落点）、support（支持意图）、context（环境交代）、optional（弱化辅助）。reason 是决策依据，不是额外的模型物件描述。已有 keep/出画约束仍生效。
- `left_hand_contact/right_hand_contact` 为 `free` 或 blocking 已声明的接触目标（例如 object:clip）。`free` 表示该手在此瞬间没有已声明的主要接触；不等于推断真实手部力学。非 free 必须由同一手的 blocking.hands 或 contacts 承载。
- `reaction_gaze_target` 引用同帧已有的结构化人物或布局视线。与同一人的其他目标冲突时拒绝。
- 老的自由反应文字不会被当作已经完成语义验证；在手被占用却没有对应声明时提醒复核。不会擅自删除玻璃罐，也不会猜测用户的隐喻或抽象表达。

## 协调性状态和门禁

`ok` 仍表示原有规格符合性。另有 `coordination_status`：

- `blocked`：存在规格错误或明确事实冲突（含明确阅读顺序互相矛盾、手部/视线互斥）。
- `needs_review`：有未解释的多个显眼持物、反应与接触缺少对应、重心文字无法精确对应、同一留白区占比竞争等。传统命令仍给出诊断；新增 `--require-coordination` 则拒绝输出可直接投送的 prompt。
- `ready`：没有已探测的阻塞性协调问题，**不**代表通过真实图像或任意自然语言的审美评测。不存在手法分类不是错误；观看动线、空间、配重、光色的缺项、单纯图层数量和同一范围的密度提醒都是建议，可以用既有形式和光色承担，不要求增加图层，也不会仅因数量拦截。

对自由文字，只有明确第一落点、无歧义标签和明确 typed 事实才做硬性判断；不确定的文字保留并要求复核。多持物本身不是错误；同一人物多个明确可见持物的角色未解释时提醒，即使没声明 layout 或 attention。可以直接声明物件职责，不必强制新增锚点。出画手部不要求叙事接触声明。即使首落点一致，也检查余下明确的阅读顺序；无法核对的余文只提醒复核。

## 统一逐镜投影与验收

原始人物身份、锁定和场景仍保留。prompt、layout-map、结构化预检、frame-review 使用同一帧投影；保留原始排除声明及其诊断。没有明确 body-part 绑定的局部锚点不靠名称猜测其部位。旧式显式 excluded 与 keep/visible 的冲突仍不能进入结构化投送。紧凑投影以粗略相对占幅表达明确框位；精确坐标留在 source/conditioned handoff。光向和光质进入模型文字，色温与相对亮度意图保留，精确灯位设置与复核清单移入 trace；锁定灯位保留原设置。

人工 `frame-review` 增加整体主次、元素关系以及有明确事件时的因果观察。关键项的 `evidence_required` 要求 pass 时附可见观察 note；无证据视为 unknown，结构与艺术观察分别报告。CLI 始终标记 media_read=false 和 actual_image_quality=not_inspected。机械填表不能证明实际照片质量。

## 回归与真实图像实验

运行 `python3.14 -m unittest discover -s tests -p test_coherent_frame.py`。合成案例覆盖多道具拼凑、单一事件、手部/视线冲突、优先级、手法重叠、构图尺度、出画、目标同步和锚点重命名。两种 prompt 的规范测试并不能证明实际生成优劣。

真实成图实验建议同一模型/版本、尺寸、参考、种子（支持时）比较原版与新版，每个场景至少三次、随机顺序匿名查看；观察事件是否一眼可读、持物/动作是否合理、主次/空间/色光是否协调、是否忠实用户意图，报告实际失败与未知。没有这些观察前不声称质量提升。
