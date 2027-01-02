# 成像、图面印记和单幅曝光扩展

新增 16 项成像、7 项运动技法都遵循 v3 原作者简报、作用域和唯一编译重放契约。不生成内容、像素、动作、曝光或物理光源；证据仅表示明确设计机制是否获得相容的几何、来源、时间及参数支持。图面色层不是实体材质；采样量不是感知和实图测量。

## 成像

- `highlight-bloom`：既有正 `finish.glow` 和本区明确发光源，或明确传播来源、diffusion 路径及非零扩散半径。
- `halation / lens-ghost / diffraction-star`：同一 `region.finish.spread` 数组。示例 `[{"source":{"region":"L"},"origin":"aperture","radius":0.02,"rays_deg":[0,90,180,270],"weight":0.4}]`。来源也可为 `{"light":"L"}`。回反的 origin 为 film-base，镜片反射为 lens-reflection 并声明实际非零 `offsets`（有符号画幅位移），孔径方向以度计，radius 为画宽单位。来源必须存在且能确认正向亮度或源强；明确零影响不绑定，不从辉光推断胶片或镜头结构。
- `vignette`：全幅 `tone.falloff` 中的 `center` 是画幅归一化参考位置（可在画幅之外），`center_gain / edge_gain` 为非负相对增益。明确不同才是空间增益变化，允许反向晕影。
- `channel-displacement`：`tone.channel_offsets` 或所选 `region.finish.channel_offsets`，至少两个 r/g/b 显式归一化偏移；例 `{"r":[0.02,0],"b":[0,0]}`。相同移动不是通道分离。
- `posterize`：`tone.curve_mode` 或局部 `finish.curve_mode` 为 step，配合有不同输出的原有 `curve`。阶跃在明确控制点向右连续，输入超出控制点区间不外推；未给任何方式仍按旧 linear 插值。局部曲线可覆盖全幅，局部映射方式也可复用全幅控制点，不修改其它区域的作者输入。反相、明暗局部提压、高光趾肩、非单调映射依然使用同一条曲线。
- `screen-tone / hatching / pixel-grid`：共用 `region.finish.mark`：`{"kind":"line","period":0.02,"coverage":0.4,"angle_deg":45}`。图面周期为画宽单位，不是毫米材质周期；点、线造调需明确局部调子目标，线群有实际方向。点状调子和 E 色彩视觉混合共用已确认范围内微单元，不以实体纹理、默认框、零覆盖或已知超出可用范围的周期冒充可见微图案。没有任意主观微尺度阈值。
- `image-overlay / glazing / scumbling / sgraffito / frottage / moire`：共用 `region.finish.layer_stack`，有序成像来源记载而非图层渲染器。例 `[{"source":"base","operation":"over","opacity":1,"coverage":1},{"source":"upper","operation":"transmit","opacity":0.3,"coverage":1}]`。每个 source 对应已声明区域，opacity 是归一化混合份额，coverage 是共同接收区的有效覆盖。over 指明视觉叠合；transmit 指透明图面色膜（不等于 `surface.transmission`）；deposit 指覆色，较浅底色关系及非完全封盖支持薄擦；remove 按其 source 选择先前图层，coverage 为移除该层的份额，并声明画内 path；transfer 来源需已有相容实体纹理。后续完整不透明覆盖会遮掉前层见证；明确移除可露出既有下层。莫尔只接受相互透叠、不同的可比较周期/方向的明确微单元，不预言实际干涉条纹或像素强度。

## 单幅运动

- `flash-drag / stroboscopic` 共用 `exposure.sampling`，例 `{"continuous_weight":0.4,"pulses":[{"time_s":0,"weight":0.8},{"time_s":0.75,"weight":1,"light":"flash"}]}`。时间相对曝光首点，pulse 视为理想瞬时设计采样，不推断真实闪光持续时间；光源指定时必须实际作用于所选区域，未指定为作者图像采样。超出窗口、明确零权重、非同步、无可区别相位不作为实际见证。持续权重亦可给从首点至曝光末点的等时间距列表，控制连续轨迹衰减，不推断发光亮度。闪光慢门只在正权重的已知相对运动区间和有效脉冲共存时绑定。
- `zoom-burst / rotation-blur` 共用 `exposure.transform` 与 `region.motion.transform`，示例 `{"center":[0.5,0.5],"scales":[1,1.4],"angles_deg":[0,20,0]}`；各自的 interval_s 表示等时间距整段时长，与原结构相同。它们是已声明图面倍率、角度变化，既不推断实际镜头焦距轨迹，也不再次变换原作者投影中心路径。须有作者位置或幅内形态范围和曝光段内的非零有效变化；同步角度轨迹相加，整圈不凭等价末角判停，实际相消不确认旋转。未知同步或未知几何为条件状态。
- `scan-time`：`exposure.scan` 为 `{"axis":"y","span_s":0.8,"reverse":false}`，按作者画幅轴位置对应相对时间，span_s 位于实际曝光窗口内；零跨度不形成扫描时差。按明确区域范围计算行时区间与相对运动，不从任意倾斜边缘推断传感器属性。
- `motion-lines / smear-drawing` 共用 `region.motion.glyphs`：`[{"operation":"stroke","path":[[0.2,0.3],[0.5,0.4]],"width":0.01},{"operation":"stretch","path":[[0.4,0.5],[0.7,0.5]],"scale":[2,0.7]}]`。独立路径和图面线宽或沿/横向形变因子表明绘画动势；不据此推断真实对象运动，不替用户改变形状、裁切或受保护区域。

### 现有控制扩展，不重复新增技法

- 影调、反转和区域化加深减淡复用同一作者曲线采样。已有局部 grain、glow、edge_softness、stroke、stroke_angle_deg 和 line_weight 分别负责颗粒、扩散、虚实、笔触、方向与线宽；明示零线宽不支持线稿机制。虚实、湿接/干接、枯笔、颗粒分布保留这些独立控制和图层关系，不凭媒介名宣称真实颜料、湿度或实际打印工艺。
- 点描、网点、抖动量化及光学混色共享微单元结构，套色偏移复用通道位移；曝光融合使用明确图层叠合与影调，无法仅凭图像确认采集帧数、动态范围或归因。
- 现有局部 freeze/directional-blur/long-exposure 的选择作用域不变，新采样、变换和绘画动势职责不强占全局 capture。同步实际曝光可导出 `exposure_path_length_frame_widths`；闭合路径可具有零净位移和非零行程。
- 有明确归属、共同时间基及完整已知曝光的父子路径时，导出 `parent_relative_displacement` 与 `parent_relative_path_length_frame_widths`。这是作者投影轨迹相对变化，不等于惯性、重力、风向或肢体动力学；未声明独立路径或共同时间基时不求。
- 离散曝光报告 `exposure_samples`、扫描报告 `scan_samples` 只从实际采样窗口、显式轨迹取得相对偏移，不能假称真实成图或推断焦点。纯视频运镜、焦点转移、延时、速度渐变、转场和跨镜动画不加入静态图像目录。

验证：新目录每项包含可检索中文/英文名称、可见现象、独立职责与边界；正反例及未知、非相容作用域、零值、实际来源、遮蔽、轨迹反向与相消均通过同一 design/validate/validate_report 重放。无图像实测结果，无审美分数。


### 独立交叉复核：实际接收区、覆盖与正曝光窗口

- 图面传播依据明确源区域/光源发光区及接收区已有范围；只有方向、半径或偏移且无位置资料时保留设计见证，明确已知不可到达则为条件态。源光无发光区时不猜其位于画幅内或外。星芒职责为可到达的不同方向轴光刺；单轴对向光刺不确认多轴星芒目标。色通道错位至少两个不同偏移的通道仍具有画内支持范围。
- 排线周期须可在实际线群法向及已声明物理画幅宽高范围内重复；仅纵向很长但横向过窄的区域不证明重复竖向排线。保留任意可表示的正微尺度，不取默认区域框，不增加审美尺度阈值。
- layer_stack 的 coverage 是公共接收域内各图层的明确贡献面积目标，不自动代表交集；两层若 coverage 合计不超过接收域，缺少确定交集则为条件态。使用面积包含排除下界，并扣除中间/后续不透明覆盖的可能遮蔽；不假定逐像素蒙版。刮刻的路径必须经过接收域，完全擦掉上层不证明残留刮纹；需实际可见的下层揭示与上层残余。莫尔的参与周期也须能在接收域内重复。
- 显式 sampling 的连续正权重窗口统一供方向模糊、长曝光、追随运动、曝光变焦、旋转曝光、扫描与闪光慢门使用；单个离散采样不是连续模糊。保留已声明运动坐标和完整几何曝光长度，不将零连续权重当作轨迹不存在。真实脉冲若引用光源，直接使用已解析局部照明的正贡献与实际入射关系。
- 扫描位置先在实际归一化画幅内判定，再计算曝光时点；原作者容差边界的框不修改，也不会使实际采样超出曝光或产生非有限时间。
