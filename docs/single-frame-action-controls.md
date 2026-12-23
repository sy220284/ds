# 单帧动作与接触控制

本扩展只描述**一张图片的一个瞬间**。不生成动画、组图或连续动作；不自动修改表情、呼吸、姿势默认值或外貌锁。接触校验检查显式声明的一致性，不是人体物理仿真，也不证明成图已经正确。

## 从完整示例开始

```sh
python -m ds compile examples/single-frame/body-contacts.json --json
python -m ds schema --json
python -m ds assets list --tag 自然表现扩展 --json
python -m ds assets list --tag 单帧动态姿态 --json
python -m ds assets show natural-head-left-back --json
```

自然头部角度与视线分开选。比如 `natural-head-left-back` 只改变 `head_pose`，并不意味着微笑、屏息或看镜头；`natural-gaze-distant-scene` 必须绑定实际登记的远景物件，并明确该物件可见。原有字段锁定与 `not_applicable` 继续生效。共新增13项自然头部/动作/站姿/视线，以及6项可选动态姿态。

## 多部位接触

在 `production.blocking.actors.a.contacts` 写数组，每项包含：

- `part`：明确的左/右手、前臂、肘、膝、脚、肩，以及 `hips`、`back`、`head`。
- `target`：`object:chair` 等已声明物件，或 `body:a:left_knee` 等已声明人物的具体部位。
- `mode`：`touch` 轻触、`grip` 握持、`bear` 由目标承托重量、`lean` 倚靠承托、`pull` 拉住。
- 可选 `grip`：具体握法。
- 可选 `role`：`stabilize` 稳定、`operate` 操作、`carry` 承重、`receive` 接入、`pass` 递出。

`bear/lean` 的外物应登记为 `kind: support`。用手托着杯子，应描述为手掌托握杯子、手负责 `carry`，而不是说杯子承托身体。`body:a:left_knee` 可以表示左肘靠在自己的左膝上，不能引用同一部位接触它自己。每个部位仅有一个主要接触；不同部位可同时接触不同物件。

```json
{
  "contacts": [
    {"part":"hips","target":"object:chair","mode":"bear"},
    {"part":"left_hand","target":"object:cup","mode":"grip","grip":"palm_cradle","role":"stabilize"},
    {"part":"right_hand","target":"object:cup","mode":"touch","grip":"fingertip_press","role":"operate"}
  ]
}
```

旧的 `hands`、`support` 仍然可用。新旧声明同一只手时，目标必须一致。腾空不能同时声明外物承托；不同手/肘/脚的接触不被自动合并为同一个支撑。

### 8种握法

| grip | 表现 |
|---|---|
| edge_pinch | 指腹捏住薄边 |
| precision | 指尖精细握持 |
| palm_cradle | 掌心从下方托住 |
| handle_wrap | 手指环握把手 |
| hanging_carry | 勾住提携 |
| forearm_embrace | 前臂环抱，part 应是前臂 |
| fingertip_press | 指腹平压 |
| interlaced | 自己双手交扣，target 应指向另一只手 |

## 日常动作阶段：8组27个瞬间

仍使用现有 `actors.a.action_stage` 或 `subjects.a.action.value.action_stage`。必要字段是 `action`、`phase`、`target`。不能同时选择同一道具的两个互斥瞬间。

| action | phase |
|---|---|
| open_close | opening / open / closing / closed |
| fold_unfold | folding / folded / unfolding |
| wrap_tie | wrapping / tying / secured |
| insert_remove | aligning / inserting / seated / removing |
| button_knob | pressing / turning / released |
| hand_transfer | offering / shared / received |
| tool_action | approach / working / withdraw |
| small_addition | ready / liquid / solid / settled |

插取、工具操作和小量添加还需要 `destination: object:<id>`，目标必须另外登记，不能凭空增加一个容器或工作面：

```json
{"action":"small_addition","phase":"liquid","target":"object:jug","destination":"object:cup"}
```

这不是“先准备再倒入”的连贯视频指令，而是仅选其中的液线瞬间。`target` 和 `destination` 在提示词中按登记名称呈现。

## 动态姿态：6个可选组合

- `dynamic-pose-stretch`：双脚支撑的站立伸展。
- `dynamic-pose-run`：左脚支撑、右腿向前的跑步相。
- `dynamic-pose-jump`：明确腾空，不并存外部承托。
- `dynamic-pose-dribble`：手球刚分离；需要明确空手和无接触声明。
- `dynamic-pose-shoot`：球已离手、右腕跟随，不同时握球。
- `dynamic-pose-cycle`：座面、两侧脚踏、车把各自绑定，使用多部位接触。

用 `assets show <id> --json` 查看绑定和前提，再用 `assets apply` 选择。资产只写姿态字段，不私自建立物件、改写接触或替换其他字段。踩踏面/地面/座面必须是真正声明的支撑面，不能把“骑车”作为自动成立的接触证据。
