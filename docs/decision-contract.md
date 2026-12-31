# 审美决策协议 v1

## 输入

`ds design [FILE|-]` 接收 JSON 对象，未知非审美字段会得到明确的输入错误，而不是视觉内容词表限制。允许的顶层字段：

- `objective`：`balanced`、`subject-led`、`environment-led`、`intimate`、`dynamic`、`quiet`、`dramatic`、`graphic`、`monumental`。没有创作主题或人物预设。
- `aspect_ratio`：正数之比，默认 `9:16`；`framing`：`close`、`medium`、`full`、`environment`、`wide`，默认由视觉目的选定（普通情况为完整主体）。
- `available`：已知可用的抽象视觉载体，如 `leading_line`、`depth_layers`、`repetition`、`reflective_surface`、`motion`。`true` 表示已声明存在，`false` 表示明确不存在，省略表示尚未确认。`ds catalog` 查看真实技法的前提。
- `techniques`：明确选择的目录 ID 列表。可按不同职责结合构图及辅助构图，互相竞争的主决策须明确取舍。
- `constraints`：已有视觉参数和明确要求，不包含具体人物、动作、道具或其他创作内容。
- `count`：1–3 个相互区别的方案。

## 约束

| 领域 | 字段 |
|---|---|
| 主次与画面 | `priority`, `anchor`, `visible_height`, `primary_box`, `negative_space` |
| 空间与相机 | `depth`, `camera_height`, `pitch_deg`, `yaw_deg`, `roll_deg`, `projection`, `focal_mm`, `focus` |
| 受光 | `key_azimuth_deg`, `key_elevation_deg`, `quality`, `fill`, `contrast_ev`, `front_detail_required` |
| 色彩 | `color_mode`, `color_relationship`, `temperature`, `saturation` |
| 质感与成像 | `detail`, `medium`, `tonal_curve`, `grain`, `halation`, `capture` |

`anchor` 为 `[x,y]`，`primary_box` 为 `[left,top,width,height]`，全部归一化到画幅。`visible_height` 表示计划中可辨范围的相对画幅高度，不推测完整人物的实际身高；已有框完全保留，不对图片裁切或重缩放。所有角度分别控制，俯仰正值向上；主光方位 0° 正面，±90° 侧面，180° 背面。`focal_mm` 为等效视觉视角，不是拍摄设备实测值。彩度 0–1；光比 `contrast_ev` 为亮暗差。分类字段可通过 `ds catalog` 中的 `defaults` 了解具体审美取值。

## 输出

整体报告 `kind=aesthetic_decisions`，给出 `options`、`recommended_option` 和推荐依据。方案 `kind=aesthetic_decision`，包含十维 `decisions`，每维有主技法及效果，构图可以拥有兼容的辅助技法。透视、可见高度、实际光源关系、色彩、材质与成像联合协调。保留 `author_constraints`、`author_techniques`、`author_frame` 作为当前视觉要求；不含人物事实或提示词。`validation` 为 `valid`、`conditional` 或 `invalid`；审美偏好警告不当成硬冲突。

`ds validate` 重新核对方案，检查已有几何、作者锁、明确载体、技术机制和光色矛盾。缺乏证据时只给条件提示，不认定实际场景。所有设计结果的 `image_quality` 都是 `not_inspected`；真实成图审美需要另外观察，不由 DS 伪造。
