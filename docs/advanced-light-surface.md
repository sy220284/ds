# 高级光影与材质：事实和证据

仅作者显式事实和可定位的实际关系才能确认机制。选技法不补发光对象、材质、方向或光谱；输出是设计侧证据，并非渲染器结果。位置和光束发射轴采用 x 向右、y 向上、z 向远处；现有法线、指向光源的向量 z 向镜头。

## 八项光影机制

- motivated-light：已声明可见发光区 light.emitter 与另一实际受光区，发光源也可承担主光等角色。没有正贡献或可见发光区证据则待证。
- transmitted-light：正受光关系经过明确相容的透光载体，且载体不同于接收面；复用 light.effect.path，零作用不认证。
- colored-shadow：同一阴影接收区域，一异色源被遮挡且另一有正受光；全区阴影或明确覆盖份额证明重合。比较相对线性 RGB 色度，不推算实际阴影色。
- ambient-occlusion：明确环境光的实际遮挡关系。若已声明 shadow.contact_point，须同对同点与公共 contacts 证据一致，不从二维框重合推断遮蔽。
- contact-hardening：比较同一明确有限角尺寸光源下，实际光向上的遮挡间距与作者影缘软硬。已有接收平面时使用射线与明确平面交会距离；缺法线仅报告代表点轴向代理，标清口径。接触间距零来自真实接触证据，不由中心重合推出。不声称实际半影宽度。
- wrap-light：中心入射余弦保持原值；angular_size_deg 为全角直径，angular_reach_cosine 只描述可能的角域支持，不计算光量。有限角域进入表面前半球时不因中心背向而误判物理冲突；恰好相切为零几何支持，不认证正贡献。
- distance-falloff：明确 light.geometry="isotropic-point" 且有发光区和接收区三维位置，独立求点源方向、距离及 cosine_inverse_square 相对几何因子。不是绝对照度；无此模型不使用平方反比。面积光可由明确位置及实际声明取得中心方向，原作者方向优先。
- caustics：同源、所选接收区、不同传播方向的多条显式相容反射/透射光路汇聚到同一作者接收点。light.effect.ray_points_m 按发射点、每个路径载体实际交会点、接收点排列，长度为 path 项数+2。与区域代表点、成像观察折射链区分；不自动求出光线或宣称射线追踪。

## 光影现有机制深化

- gobo 接受既有定向遮挡，或正受光关系上的 pattern_source 显式图样载体（实际轮廓/纹理），不由灯具名推断图样。非遮挡投射不要求不存在的遮挡物。
- angular_span_deg 两个明确全角跨度 [horizontal,vertical]，导出长宽比而非推测源形。beam_axis 是发射方向；beam_profile 为严格按角度递增的 {angle_deg,gain} 目标（角度 0–180、gain 0–1）。只有明确直接路径及源/受体位置，或已有射线的真实首段，才给出离轴角和剖面增益，段内线性插值，不外推，不覆盖受光强度。明确束增益为零是无有效作用；间接路径不借最终接收区推断出射角。
- 宽面/窄面比较只用同源正受光面、明确零贡献面、显式同归属或公共真实接触/共同轮廓连接及已有框；报告框面积代理，不冒充实际可见表面面积。
- 光路 hop 的 transfer_rgb=[r,g,b] 为明确线性工作 RGB 相对分量传递率（0–1），不是源谱；各 hop 齐备时导出乘积；明确累计零通道支持无有效作用。与既有标量 path factor 独立，不混成渲染亮度或色彩。
- 光路 hop 的 length_mm 为实际在载体内的传播长度；absorption_per_mm、scattering_per_mm 为明确标量系数，仅计算已知部分的指数衰减，两项齐备才求无散射未吸收束的合计衰减。scattering_asymmetry [-1,1] 与明确入/出射线支持 Henyey–Greenstein 相函数相对各向同性值，端点 ±1 无有限密度；明确散射系数为零不作为散射路径有效作用。

## 七项材质机制

- anisotropic-specular：既有 anisotropy>0、texture_angle_deg 的明确视觉方向和实际镜面受光；不把纹理方向当作已测三维切向或高光形状。
- fresnel-grazing：明确 metallic=0、refractive_index 与 surrounding_refractive_index（绝对实折射率、正数、无空气默认）、已知法线与视向、正镜面贡献。导出非偏振平滑介电界面正视与当前视向反射率，仅为局部模型。
- fiber-sheen：明确 fiber_sheen 0–1 的非零微纤维响应、已知倾斜视向与正受光；不猜材质名称。
- dual-lobe-highlight：基础 roughness、coat_strength>0、coat_roughness（均 0–1）和实际镜面响应且粗糙度尺度可区分；等粗糙度不冒充双尺度。
- angle-dependent-color：angular_colors 有序 {angle_deg,hex}，从表面法线起算 0–90°；多个不同相对色度与实际视向、正受光。只有角度匹配作者采样才报告目标色，不插值光谱。
- multiscale-texture：texture_bands 为不重复 {period_mm,contrast}，正周期、反差 0–1；至少两个不同正反差周期。已知旧单周期和反差可作为参考尺度，同周期不重复计。沿现有薄透镜倍率导出各尺度投影周期。
- thickness-absorption：明确吸收系数与透射光路长度。optical_thickness_mm 为明确实际路径长度（非自动推断法向厚度），hop 已知长度优先。单独算相对透射吸收 e^(-系数×路径长度)。

## 材质现有机制深化

- 真实局部次表面散射返回：同接收区实际散射路径与 subsurface>0 共同说明柔化响应；仍区分不透明材质漫反射与相容透光材质。
- directional-grain 区域组仅依公共真实接触或明确共享轮廓关系，报告方向差，不强制曲面上的投影方向相同。
- relief_height_mm 非负，实际高度与周期明确才计算比例；明确高度零不认证微起伏，保留独立有色纹路。
- 材料状态复用相同材料维度；真实正镜面受光才导出明确金属/介电/混合响应标记，不猜高光颜色。
- dispersion 按波长递增 {wavelength_nm,refractive_index}（均为正实数），明确界面外部折射率、法线及光路入射点才求各波长 Snell 折射角或全反射条件；不将波长直接变成 RGB 或混用镜头成像路径。全部已声明采样波长全反射时不作为已确认透射机制，但有限样本不能推断全部光谱为零。
