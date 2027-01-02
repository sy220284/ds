# 审美决策协议 v2

## 三种入口

- `ds catalog --templates`：同类人工成图评估由高到低排列。每份模板的技术组合、默认视觉约束、真实载体前提、人工评分及其适用边界可直接查看；它们不是针对当前简报的推荐。 `--template ID` 查看单项。
- `ds design --template ID [FILE|-]`：明确应用模板，或用 `ds design [FILE|-]` 手动选择视觉技法和约束。没有选择则返回指引。输出仅一个方案，不生成候选或推荐分数。
- `ds validate FILE|-`：从作者记录重放一个方案或恰含一个方案的报告，不信任旧验收记号；拒绝元数据、来源、派生结果漂移。 `ds catalog --axis AXIS` 或 `--id ID` 仍可查看纯审美技法；`ds catalog --relations` 查看视觉关系字段与取值。

## 输入

构图目录的 `responsibility` 直接公开现有组合职责（锚点、配重、负形、动线、骨架、框景、图底、节奏），并非额外的推荐等级。相同职责不必然互斥，独立关系可共存。输出的 `author_techniques` 记录显式选定技法（含所选模板内技法）；报告中的 `template` 区分模板与手动来源，其他维度为结构化约束或固定中性补齐所落实的技法。

- `template`：模板 ID，可直接在命令参数给出。模板与手动 `techniques` 是两条明确选择路径，不混用。
- `objective`：`balanced`、`subject-led`、`environment-led`、`intimate`、`dynamic`、`quiet`、`dramatic`、`graphic`、`monumental`。仅表达视觉目标，不触发自动选择。
- `aspect_ratio`：正数之比，未指定则使用模板或 9:16；`framing`：`close`、`medium`、`full`、`environment`、`wide`。
- `available`：已知可用的抽象视觉载体，如 `leading_line`、`depth_layers`、`repetition`、`reflective_surface`、`motion`。true 已确认，false 明确不存在，省略未确认。选模板不等于确认载体。
- `techniques`：手动选择既有技法 ID。不同构图职责可组合；独立动线可以共存，同一定位主锚点冲突须取舍，其余重复关系仅提示。手动未选择的轴使用固定中性补齐；明确视觉参数依据其本身的语义落值，不按题材猜测。
- `constraints`：明确视觉参数，不含人物、场景、动作、道具等具体内容。模板默认参数低于用户明确值；已有框覆盖模板的计划锚点和占高。
- `relations`：可选统一的显式视觉关系对象，见下文。没有这项时仍可直接选择同一份审美手法。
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

单份报告 `kind=aesthetic_decisions`，`options` 恰有一个有效或条件设计对象（无效时为空）。`template` 标识明确选择，`template_modified` 表明视觉约束与原模板不同；不含推荐字段。保留 `author_constraints`、`author_techniques` 和 `author_frame`，其中 author_frame 记录明确选定的模板 ID（仅模板选择时），不把模板默认冒充作者约束。协议版本2，新旧版本不混用；从原简报重新生成旧报告。重放验证当前声明来源与整个输出的自洽性，不是历史作者身份认证。验证为 valid、conditional 或 invalid。当前出图质量始终是 not_inspected。

模板目录的 `review` 为已有样图的暂定人工观察，五项各20分（视觉焦点、构成、光色、形体、质感）；不是跨类型通用预测。只有确实观察过的方案才可登记分数；样本量、版本不明和弱点一起呈现。


## 统一视觉关系（relations）

所有 ID 为创作者指定的抽象视觉区域/光源标识，不解析其名称。以下五项均为可选；有区域时明确一个 primary。区域已知轴向距离时，与 near/mid/far 的先后次序不能矛盾。可参考 `examples/visual-relations.json`。

| 字段 | 作用 |
|---|---|
| regions | 区域 id、role（primary/support/quiet）、layer（near/mid/far）、box 或 anchor、shape_ratio（实际可见形体宽/高）、weight、focus（sharp/soft）、protected、parent、color、surface |
| read_order | 明确的首遍阅读区域 ID 顺序；未写时仅按已声明主次顺序组织，不产生候选 |
| links | from/to 区域 ID、kind（leads-to/frames/occludes/balances/separates/mirror/repeats）、可选 shape、points、technique |
| lights | 区别 key/fill/rim/ambient/practical 独立光源角色；id、成对 azimuth_deg/elevation_deg、quality、temperature、color_hex、strength、emitter、effects |
| shadows | 明确实际 light、blocker、receiver 三项来源及接收关系 |

- 区域：`box` 是明确归一化框，`anchor` 为其中心（若只给点则宽度未知）；`shape_ratio` 是可见形体的宽高比，不是人物或产品预设。只调整未锁定的规划，保留真实已有框、作者约束和子区。多个区域可通过 parent 归属；已知细部框或锚点必须处于每个已知祖先框内，中间层未给框不应掩盖明确矛盾。未锁定的主区规划也考虑这些明确细部点；protected 仅表示明确禁止遮挡该细区。框重合风险不是像素遮挡测量。首读主区可以是任何类型视觉形体。
- 视觉权重：正相对 weight，仅在同一层级全部明确时做归一化；子区域单独归一化，不稀释整体主次。focus 由作者声明优先，否则按选定焦域技法给出设计目标。
- color：`hex` 为渲染目标 #RRGGBB，role 为 dominant/support/accent，area 可选。根区域 area 是全画面内互斥色块目标份额；子区是父区域局部份额，两组不重复计算。色相、目标相对亮度与分离提示是设计色推导，不是图片实测。
- surface：reflectance（matte/glossy/mirror/mixed）、transmission（opaque/translucent/transparent）、texture 布尔值、normal（相机坐标右、上、向镜头的非零方向向量）、roughness/transmission_factor 可选 0–1。法线归一化只用于已明确的几何关系。
- light effects：每个条目 `region` + `kind`（diffuse/specular/transmission/rim），可选 direct 布尔、coverage（接收区内目标覆盖份额0–1）、strength（局部非负相对设计强度）。source strength 与局部 strength 为独立非负设计值、无实测光功率含义；零源强、零局部强度或零覆盖表示无有效作用。缺少方向允许保留角色，但不会推测定向物理光。只有给出定向光、真实法线与 direct=true 时，才计算几何入射余弦与理想镜面朝向；间接光不套用直射余弦。显式不透光与有效透射矛盾；零贡献不产生有效透射。镜面或软硬影缘的合理创作偏差提示而不强制限制。
- shadows：由明确源向量与给定接收面法线形成平面切向提示，未知平面或无方向则不宣称投影角度、像素或影长。
- 链路：独立同类动线可以共存；用 technique 绑定具体角色，points 可直接给出归一化路点；明确引导路线不能所有路点重合。实际已有框、已保护细部、局部色块和图底关系共同复核；主区已知纵向范围在宽度未知时依然约束明确细部 y 坐标。能够直接从声明关系确认的载体（弧线、框架、层次、材质等）与原 available 合并；如果作者明确否定，返回矛盾而不是覆盖。

输出保留 `author_relations` 与 `relations`，后者集中提供 geometry（框来源、边距、形状比例）、regions/layers、read_order、attention_weights/detail_weights、focus_targets、palette/color_areas/detail_color_areas、links、lights、按区域 illumination 与 shadows。validate 独立重验作者关系、明确视觉锁、载体及所有导出推导，不相信旧 validation 字段。模板仍只明确选用，关系改动不继承历史评分。

三角要求三点非共线，放射要求不同方向的引导关系汇入主区，闭环要求返回路径或有向回读闭环，S 形要求路径反折证据。通用载体仅能支持条件设计；不凭空补坐标、路径或实体。其他技法以明确载体、设计目标和对应数值推导为准，不声称独立成图算法。

在实际图像外部生成、观察并复核，DS 仍不编写生图提示词，不生成图，不宣称实际图片达到设计或给质量预测分。
