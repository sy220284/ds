# 审美决策协议 v3

## 三条入口

- `ds catalog --axis AXIS`、`--id ID`、`--query TEXT` 查看技法和职责；`--relations` 查看结构化输入。已存在的 ID 与筛选条件不匹配时返回空目录；不存在的 ID 才报未知技法。目录不选技法、不分配题材、不排序成图质量。`count` 为当前筛选的全部入口数，`mechanism_count`、`parameter_count` 分别计数。每项 `entry_kind` 标记独立机制（`mechanism`）或参数型软目标（`parameter`）。
- `ds design FILE|-` 采用明确选择的技法、视觉约束和关系，输出一个有效或有条件的设计；真正的矛盾则返回无效。
- `ds validate FILE|-` 从作者原始简报重新计算并对账派生结果，不信任旧验收记号。

## 输入

- `objective`：任意非空 UTF-8 文本，原样保留。仅作为创作元数据，单凭此项不能生成设计，不触发解析或选法。
- `aspect_ratio`：正数之比；未写采用产品画幅约定 9:16，可显式覆盖。
- `framing`：`close`、`medium`、`full`、`environment`、`wide`；未写不推定景别。
- `available`：抽象视觉载体的作者事实（true 已确认、false 明确不存在、未给则未知）。
- `constraints`：明确视觉目标，保持原始精度和作者意图；不是内容预设。
- `relations`：可选的统一显式视觉关系。
- `techniques`：手动明确选择技法。字符串 ID 或带作用域的对象。作用域可为全局 frame、区域 region、多个区域 regions、光源 light、已声明关系 link。只有唯一明确的可绑定对象才可落实；有歧义标条件。例如：

```json
{"techniques":["low-key","film-grain"]}
```

```json
{
  "techniques":[
    {"id":"warm-cool","scope":{"regions":["P","B"]}},
    {"id":"muted-accent","scope":{"regions":["P","B","A"]}}
  ],
  "relations":{"regions":[
    {"id":"P","role":"primary","color":{"hex":"#B58A5F","role":"dominant","area":0.6}},
    {"id":"B","role":"quiet","color":{"hex":"#6D8992","role":"support","area":0.35}},
    {"id":"A","role":"support","color":{"hex":"#F94835","role":"accent","area":0.05}}
  ]}
}
```

技法的职责和作用范围独立；色相关系与面积强调、主光与局部补光、影调与颗粒等可共存。同一作用范围内确实不可同时落实的要求报告冲突，艺术性偏离保留并给出提示。未经支持的所选机制以条件证据说明，不会被改选为另一技法。

- 共同色相关系按完整区域组登记，不因两个独立配色组共用一个区域而冲突；同一无序组中的互斥目标仍须明确选择。明确局部组至少需要相应的有效载体，已知零面积或相同终色不能冒充不同色相；画幅级配色意图在颜色未知时仍可登记，不替作者补色。
- 全幅灰阶技法允许明确局部有色设计（既有 local_targets 中给出局部彩色模式），独立局部灰阶可作为彩色组的中性成员，局部灰阶或零面积目标均不计入色相关系所需的有效色域，已声明无色相的终色也不能充当多色相载体（同色层次不要求彼此不同的色相）；明确全幅无彩色作者约束优先，不由技法例外覆盖。灰阶和明度分带可共存。
- 关系 technique 标签限定本构图角色，不排除同一实际关系为镜头、层次、颜色或主次提供事实；显式局部比较只使用该组或与单区相关的实际关系和同归属可比对象，不把局部比较对象同时变成技法作用目标。局部锚点参照最近可知所属框，局部配重使用本组明确位置和权重，不能借用无关主区。独立深焦目标在父级继承前落实，明确局部焦域和其他已锁定作者值优先。


未选技法的各维度保留已明确事实或未知，不补一套摄影默认；不得传入旧的 template、count、评分、推荐、具体人物场景等内容。

## 约束

| 领域 | 字段 |
|---|---|
| 主次与画面 | `priority`, `anchor`, `visible_height`, `primary_box`, `negative_space` |
| 空间与相机 | `depth`, `camera_height`, `pitch_deg`, `yaw_deg`, `roll_deg`, `projection`, `focal_mm`, `focus` |
| 受光 | `key_azimuth_deg`, `key_elevation_deg`, `quality`, `fill`, `contrast_ev`, `front_detail_required` |
| 色彩 | `color_mode`, `color_relationship`, `temperature`, `saturation` |
| 质感与成像 | `detail`, `medium`, `tonal_curve`, `grain`, `halation`, `capture` |

`anchor` 为 [x,y]，`primary_box` 为 [left,top,width,height]，全部归一化。已有框原样保留，不裁切或重缩放。所有相机角度独立，俯仰正值向上；主光方位 0° 正面，±90° 侧面，180° 背面。等效焦距表达视觉视角而非实测设备。彩度 0–1，contrast_ev 为亮暗差的设计意图。

主次优先级增加明确的 `polycentric`（多中心并重）、`distributed`（全域均重）目标，不改变已有 dominant/balanced/environment。多个视觉重点仍沿用唯一 primary 作为首读身份；不自动指定唯一优势，也不为新模式补一套固定角色比例。多中心与全域的技术回执需有具体作用域证据，单独声明优先级仍是作者目标而非机制证明。局部组优先级不覆盖全幅锁。象征尺度依据明确权重、已有可见尺寸和非透视目标或同距事实判断，不重新缩放作者实体。

## 输出与重放

报告 `kind=aesthetic_decisions`，协议版本 3；`options` 恰有一个有效或条件设计（无效为空）。设计中 `author_brief` 完整保留原始作者输入，不回注推导的载体、默认画幅或设计结果。十维 `decisions` 是同一状态的稀疏视图；作用域选择与机制证据在 `technique_receipts` 中定位。统一 `relations` 返回可由已声明事实支持的几何和精细关系。未知值不等于否定或实际测量不合格。参数入口绑定表示目标赋值而非独立视觉机制成立；局部参数入口继续通过原有 scope 和 local_targets 表达，不自动提升为全局作者硬锁。机制证据应区分实际已知反向事实、可规划的目标与尚待确认的视觉载体。

`valid` 表示当前证据支持所选设计且没有明确冲突；`conditional` 表示还有所选技术所需的证据或绑定，`invalid` 为结构或明确语义矛盾。艺术选择的非阻断诊断不会修改作者锁。导出始终 `image_quality=not_inspected`。重放验证来源与导出的一致性，不是作者签名认证，也不证明实际生图质量。历史 v2 报告重新使用原始简报生成，不存在双协议兼容通路。

## 统一视觉关系（relations）

所有 ID 为创作者指定的抽象视觉区域/光源标识，不解析其名称。 新增轮廓、感知分组、接触与空间接地关系详见 [感知组织与接地契约](perception-contract.md)。以下五项均为可选；有区域时明确一个 primary。区域已知轴向距离时，与 near/mid/far 的先后次序不能矛盾。可参考 `examples/visual-relations.json`。

| 字段 | 作用 |
|---|---|
| regions | 区域 id、role（primary/support/quiet）、layer（near/mid/far）、box 或 anchor、shape_ratio（实际可见形体宽/高）、weight、focus（sharp/soft）、protected、parent、color、surface |
| read_order | 明确的首遍阅读区域 ID 顺序；未写时仅按已声明主次顺序组织，不产生候选 |
| links | from/to 区域 ID、kind（leads-to/frames/occludes/balances/separates/mirror/repeats）、可选 shape、points、technique |
| lights | 区别 key/fill/rim/ambient/practical 独立光源角色；id、成对 azimuth_deg/elevation_deg、quality、temperature、color_hex、strength、emitter、effects |
| shadows | 明确实际 light、blocker、receiver 三项来源及接收关系 |

- 区域：`box` 是明确归一化框，`anchor` 为其中心（若只给点则宽度未知）；`shape_ratio` 是可见形体的宽高比，不是人物或产品预设。只调整未锁定的规划，保留真实已有框、作者约束和子区。多个区域可通过 parent 归属；已知细部框或锚点必须处于每个已知祖先框内，中间层未给框不应掩盖明确矛盾。仅明确选择和几何足够时，未锁定的主区规划考虑这些明确细部点；protected 仅表示明确禁止遮挡该细区。框重合风险不是像素遮挡测量。首读主区可以是任何类型视觉形体。
- 视觉权重：正相对 weight，仅在同一层级全部明确时做归一化；子区域单独归一化，不稀释整体主次。focus 由作者声明优先；选定且可绑定的焦域技法给出独立目标；否则未知。
- color：终色 `hex`（#RRGGBB）、配色职责 `role`（dominant/support/accent）、面积 `area`、固有色 `intrinsic_hex` 与照明色 `illumination_hex` 可分别声明，互不推定。仅明确终色进入目标调色板、图底明度差和实际像素的目标色对照。只有已知职责的面积计入角色分配；所有明确面积仍参与同归属总量校验。根区域 area 是全画面内互斥色块目标份额；子区是父区域局部份额，两组不重复计算。色相、目标相对亮度与分离提示是设计色推导，不是图片实测。
- surface：reflectance（matte/glossy/mirror/mixed）、transmission（opaque/translucent/transparent）、texture 布尔值、normal（相机坐标右、上、向镜头的非零方向向量）、roughness/transmission_factor 可选 0–1。法线归一化只用于已明确的几何关系。
- light effects：每个条目 `region` + `kind`（diffuse/specular/transmission/rim），可选 direct 布尔、coverage（接收区内目标覆盖份额0–1）、strength（局部非负相对设计强度）。source strength 与局部 strength 为独立非负设计值、无实测光功率含义；零源强、零局部强度、零覆盖、明确零路径因子或零材料透射系数表示无有效作用；未声明的数值仍未知。缺少方向允许保留角色，但不会推测定向物理光。只有给出定向光、真实法线与 direct=true 时，才计算几何入射余弦与理想镜面朝向；间接光不套用直射余弦。显式不透光与有效透射矛盾；零贡献不产生有效透射。镜面或软硬影缘的合理创作偏差提示而不强制限制。
- 图底：每条 `separates` 关系的 `separation_cues` 只描述两端的设计目标。带符号亮度差取 from 减 to；等明度异色、清晰与柔焦、不同局部反差和仅一端明确施加的轮廓照明可分别提供依据。两侧都有轮廓作用时不会只凭不同灯 ID 声称存在亮度差；共有边的色调差也不盖过已明确的局部反差强弱。明示零面积的目标色保留其数值，不作为可见色差的依据，也不抹去独立的焦域与轮廓光。零覆盖的边、零作用的灯、与所选区域无关的灯不证明分离。全幅图底可以组织任何明确的两区；剪影和局部反差聚焦针对主区或显式所选区域。暗形对亮底可以不设实体灯光。没有可确认通道时保留设计为待证，不擅改色或推测实际边界。局部依据不是全图感知排名。
- shadows：由明确源向量与给定接收面法线形成平面切向提示，未知平面或无方向则不宣称投影角度、像素或影长。
- 链路：独立同类动线可以共存；用 technique 绑定具体角色，points 可直接给出归一化路点；明确引导路线不能所有路点重合；双焦点往返需要同一有效动线上的两个不同已知锚点，允许包含真实中间路点的回环。明确零覆盖关系保留引用，但不证明可见作用。实际已有框、已保护细部、局部色块和图底关系共同复核；主区已知纵向范围在宽度未知时依然约束明确细部 y 坐标。能够直接从声明关系确认的载体（弧线、框架、层次、材质等）与原 available 合并；如果作者明确否定，返回矛盾而不是覆盖。

输出以 `author_brief` 保留原始 relations，派生 `relations`，后者集中提供 geometry（框来源、边距、形状比例）、regions/layers、read_order、attention_weights/detail_weights、focus_targets、palette/color_areas/detail_color_areas、links、lights、按区域 illumination 与 shadows。validate 独立重验作者关系、明确视觉锁、载体及所有导出推导，不相信旧 validation 字段。无历史模板排名或自动推荐。

三角要求三点非共线，放射要求不同方向的引导关系汇入主区，闭环要求返回路径或有向回读闭环，S 形要求路径反折证据。通用载体仅能支持条件设计；不凭空补坐标、路径或实体。其他技法以明确载体、设计目标和对应数值推导为准，不声称独立成图算法。

### 明确技法的联合自由量（0.23）

- 当作者选择三分、黄金分割或五分骨架又有实际路点证明的明确引导线/C 弧/S 弯时，仅比较同一骨架两侧各自可行的主区框。如果只有一侧同时接住作用域内的所有有效终点，保留该侧；`anchor_basis=authored_path_endpoints` 记录有关连线。已有框、锚点、明确留白、祖先边界和细部约束优先，缺少形体或双方可行/不可行时不任意替作者改侧。其他复杂动线仍可用，尚不以单一路点推断。此为设计坐标关系，不是实际阅读轨迹。
- 已选侧光的 ±65° 代表等价左右表达而非角度限制。已有方位优先；对同源、有效直射漫射接收面有明确法线及光源高度时，用实际三维方向判断两侧，只有一侧全部获得正向入射时消解该自由量。无数据或歧义保留原技法表达；不同局部光源不共享未声明的高度或接收面。物理入射余弦不是实测亮度。

在实际图像外部生成、观察并复核，DS 仍不编写生图提示词，不生成图，不宣称实际图片达到设计或给质量预测分。
