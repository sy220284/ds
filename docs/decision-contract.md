# 审美决策协议 v1

## 三种入口

- `ds catalog --templates`：同类人工成图评估由高到低排列。每份模板的技术组合、默认视觉约束、真实载体前提、人工评分及其适用边界可直接查看；它们不是针对当前简报的推荐。 `--template ID` 查看单项。
- `ds design --template ID [FILE|-]`：明确应用模板，或用 `ds design [FILE|-]` 手动选择视觉技法和约束。没有选择则返回指引。输出仅一个方案，不生成候选或推荐分数。
- `ds validate FILE|-`：重新验证一个方案或包含该方案的设计报告，不信任旧的验证记号。 `ds catalog --axis AXIS` 或 `--id ID` 仍可查看纯审美技法。

## 输入

- `template`：模板 ID，可直接在命令参数给出。模板与手动 `techniques` 是两条明确选择路径，不混用。
- `objective`：`balanced`、`subject-led`、`environment-led`、`intimate`、`dynamic`、`quiet`、`dramatic`、`graphic`、`monumental`。仅表达视觉目标，不触发自动选择。
- `aspect_ratio`：正数之比，未指定则使用模板或 9:16；`framing`：`close`、`medium`、`full`、`environment`、`wide`。
- `available`：已知可用的抽象视觉载体，如 `leading_line`、`depth_layers`、`repetition`、`reflective_surface`、`motion`。true 已确认，false 明确不存在，省略未确认。选模板不等于确认载体。
- `techniques`：手动选择既有技法 ID。不同构图职责可组合；同轴互斥主机制需明确取舍。手动未选择的轴使用固定中性补齐；明确视觉参数依据其本身的语义落值，不按题材猜测。
- `constraints`：明确视觉参数，不含人物、场景、动作、道具等具体内容。模板默认参数低于用户明确值；已有框覆盖模板的计划锚点和占高。
- 不接受旧 `count`、评分或推荐输入。

## 约束

| 领域 | 字段 |
|---|---|
| 主次与画面 | `priority`, `anchor`, `visible_height`, `primary_box`, `negative_space` |
| 空间与相机 | `depth`, `camera_height`, `pitch_deg`, `yaw_deg`, `roll_deg`, `projection`, `focal_mm`, `focus` |
| 受光 | `key_azimuth_deg`, `key_elevation_deg`, `quality`, `fill`, `contrast_ev`, `front_detail_required` |
| 色彩 | `color_mode`, `color_relationship`, `temperature`, `saturation` |
| 质感与成像 | `detail`, `medium`, `tonal_curve`, `grain`, `halation`, `capture` |

`anchor` 为 [x,y]，`primary_box` 为 [left,top,width,height]，全部归一化。已有框原样保留，不裁切或重缩放。所有相机角度独立，俯仰正值向上；主光方位 0° 正面，±90° 侧面，180° 背面。等效焦距表达视觉视角而非实测设备。彩度 0–1，contrast_ev 为亮暗差的设计意图。

## 输出

单份报告 `kind=aesthetic_decisions`，`options` 恰有一个有效或条件设计对象（无效时为空）。`template` 标识明确选择，`template_modified` 表明视觉约束与原模板不同；不含推荐字段。保留 `author_constraints`、`author_techniques` 和 `author_frame`，不把模板默认冒充作者约束。验证为 valid、conditional 或 invalid。当前出图质量始终是 not_inspected。

模板目录的 `review` 为已有样图的暂定人工观察，五项各20分（视觉焦点、构成、光色、形体、质感）；不是跨类型通用预测。只有确实观察过的方案才可登记分数；样本量、版本不明和弱点一起呈现。
