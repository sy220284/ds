# 构图和视觉风格预设（自适应规格与显式应用）

风格预设不等于素材目录、人物默认预设、固定方向或已有艺术路线。它们是一组独立登记的画面策略，复用已有可执行手法、艺术路线的绑定及守卫、同一参数求解器和原子 compose。不会修改原始 SceneSpec、自动添加人物/物件/场景/灯光、设定新的宽高比或执行图像生成。关联的既有 direction ID 只是参考，**不在共同见证中偷偷应用方向**。

```sh
python -m ds style-preset list --profile portrait --json
python -m ds style-preset list --family composition --query 留白 --json
python -m ds style-preset show context-candid --json
python -m ds style-preset recommend scene.json --preset context-candid --bindings request.json --json > review.json
# 只有共同规格见证 ready 后，明确应用原子组合并编译
python -m ds style-preset apply scene.json --preset context-candid --bindings request.json --json > applied.json
# 或从简报探索合格单人候选，明确绑定仍然必需
python -m ds style-preset apply --brief '一位女生在窗边阅读' --preset window-intimate --bindings request.json --json
# 同一引擎的简写
python -m ds recommend scene.json --preset context-candid --bindings request.json --json
```

`show` 提供实际方法编号、绑定和登记域。以下是首批及后续扩展预设示例（完整目录通过 list 获取）：

| ID | 适用的已有明确事实 | 方法协同及参数参考 |
|---|---|---|
| context-candid | 摄影，既有单人眼手动作与环境 | 三分视线 + 主次清晰 + 中间调；保留眼手和情境 |
| window-intimate | 既有窗面/可解释柔光，单人眼手近半身 | 三分视线 + 主次清晰 + 保护本色的小幅调色；不是自动新增柔光 |
| sculptural-editorial | 既有整身服饰与方向性光、姿态/斜线，确切全身框（若有结构化布局） | 对角线 + 完整人物取景 + 影调；由已有全身框绑定上下余量 |
| high-key-copyspace | 单主商品，已有侧向连续留空框（32–45% 面积规格）；对侧已有主读和收束 | 开合章法 + 高调；框面积为作者布局规格，不修改图像 |
| reflective-packshot | 已有单件反光材质商品、真实接触、反射装置及配重、普通摄影 | 接触阴影 + 多层清晰 + 现有配重 + 镜面反射塑形；光圈硬域 f/8–11；已设 f/11 不会改成 f/9 或 f/8 |
| direct-flash-snapshot | 有明确近轴硬质裸主光并明确确认直闪、既有单人动作 | 三分视线 + 主次清晰 + 克制颗粒/无晕光；不新建闪灯或物理 ISO |
| overhead-modular | 已声明四件不同 prop、实际 2×2 可见框、-90° 顶拍及已知画幅 | 点阵和垂直顶拍；区域框、最小间距按真实归一化声明换算，不重新摆放 |
| architectural-corrected | 既有轴线与三层空间、已知水平机位、作者明确高度/灭点位置 | 引导线 + 三层空间 + 一点灭点端墙；不虚构相机高度或移轴 |
| layered-tele-landscape | 已有三层和明确观看距离、36×24mm 有效感光区 + 3:2、现有或可选实际长焦 135–200mm | C 引导层次 + 长焦压缩观感；仅确切一一对应时写实际焦距，不猜等效转换 |
| blue-hour-reflection | 暖实景灯 typed light ID、同一物件倒影、原暮色/夜景已确认 | 原首读和层次 + 克制颗粒与窄暖晕；光源/倒影/色温保持不改 |
| monochrome-graphic | 已声明全幅灰阶或黑白、现有单件商品，保持标记与材质 | C 配重细节 + 黑白灰块的真实联合参数约束 + 黑白场，不自动转黑白 |
| limited-ink-poster | 已是印刷插画，两个既有轮廓之间实际可读空隙、明确现有限色版 | 负形组织 + 限色版画；明确选已有 2–4 版，不加颜色或摄影参数 |

例如已有窗边阅读肖像，使用原场景实际内容（不是编造新道具）：

```json
{
  "bindings": {
    "actor": {"ref":"subject:a"},
    "subject_line":"右侧纵向三分线",
    "minor_clue":{"text":"浅木桌和窗框","confirmed":true},
    "priority":{"text":"近侧眼","confirmed":true},
    "secondary":{"text":"扶书页的手","confirmed":true},
    "distractor":{"text":"远侧窗框亮边","confirmed":true},
    "window":{"text":"原有窗面","confirmed":true},
    "window_context_confirmed":true,
    "protect":{"text":"肤色和浅木桌固有色","confirmed":true}
  }
}
```

绑定方式复用 `route` 的 stable ref 和作者确认的文字；有 typed layout 时以实际可见锚点、唯一对象区域、已有首读/焦点和布局为准。留白专用槽只能引用已声明 `reserved:<id>`，不是物件；组槽用 `{"refs":["anchor:a","anchor:b",...]}`，逐项核对唯一可见绑定。实景灯槽用 `{"ref":"light:<id>"}` 指向已声明光源。少数位置、实际高度、距离和色版数须按 `show.required_params` 明确提供，不能由目录示例伪造。确认值 `true` 只用于明确既有事实，不表示允许软件发明情节或实体。已有物理/作者字段和明确用户已选值是硬限制；风格 hard range、fixed、allowed 与原方法域相交，prefer 仅决定采样次序，不修改原值。参数报告中的范围是登记约束包络而非每个值都能产生共同见证。

现有明确机位词和时段优先于风格确认：建筑校正不追加会与已声明仰俯方向矛盾的水平机位；顶拍不把明确平视、仰拍或轻微俯拍文字当成垂直俯视。仅核对登记完整角度词及既有结构化俯仰，低机位等位置不等于俯仰。蓝调暖灯倒影策略拒绝明确白昼时段；晨间需复核；未指定时段仍须原有暮夜环境明确确认，不自动填入时间。

- `ready`：唯一原子方法共同见证可按 `recommended.selection` 回放，严格交付及协调检查通过；`recommended.preview` 报告字段实际前后值，并保留来源、原目标及结构。
- `conditional`：缺确认/绑定、相容性未知或有限检索未找到全解。不可直接应用。
- `disabled`：确切已知不适用、硬域/原值冲突、锁、出画、明确相反几何/光位等。不可直接应用。

`parameter_domains` 是现有 advisor 的逐方法动态范围和状态（作用于该分支前缀）；完整组合以上方独立 canonical witness 为准。风格参数来源区分原作者、当前选择、绑定/几何、fixed、style_preferred、catalog_default 与 constraint_adjusted；不把词义命中或偏好称为真实审美分。灰阶等明确全幅色彩模式与暖色调/暖晕策略冲突时直接禁止；留白或负形有可能仍可见的元素时请求复核而非自动删除。报告带原场景 SHA-256、预设/路线/方法/方向签名；按原始源重放，并先复核指纹，裸 compose 不是一个防止过期的应用回执。

```sh
python -c 'import json; p=json.load(open("review.json")); assert p["status"]=="ready"; print(json.dumps(p["recommended"]["selection"],ensure_ascii=False))' > witness.json
python -m ds method compose scene.json --selections witness.json --json > proposed.json
python -m ds validate proposed.json --strict --delivery --json
python -m ds compile proposed.json --delivery --require-coordination --json
```

仅验证作者规格；实际镜头、曝光、图像像素、反光源、纹理及画面质量尚未验图，`actual_image:not_inspected`。焦距、光圈、区域框等不是图片生成器/摄影设备的执行保证。未声明感光面、真实距离或实际布光不从默认数据猜测。

## 来源

数据 `ds/style_preset_data/v1.json` 的文字与组合为本仓独立策划的 synthetic 内容，参考组件化工作流及物理/生成参数区分。研究链接（S1–S9）是上游文档及代码概念证据，非导入样图、外部 prompt 或实现；没有复制图像或下载模型、执行外部节点。上游分支可能变化，未声称固定 SHA 或成图效果。

- S1 [Black Forest Labs FLUX 指南](https://github.com/black-forest-labs/skills/blob/master/skills/flux-image-best-practices/rules/t2i-prompting.md)
- S2 [Kiko Prompt Builder](https://github.com/ComfyAssets/kiko-flux2-prompt-builder)
- S3 [ComfyUI Prompt Vault 数据](https://github.com/jeremieLouvaert/ComfyUI-Prompt-Vault/blob/main/vault_data.py)
- S4 [Cinematic Look Library 组件目录](https://github.com/DrMacabre/ComfyUI-Cinematic-Look-Library/blob/main/web/catalog.json)
- S5 [Prompt Camera Assistant](https://github.com/bcasadei/ComfyUI-Prompt-Camera-Assistant)
- S6 [FLUX2 JSON Prompt Builder](https://github.com/MushroomFleet/ComfyUI-FLUX2-JSON)
- S7 [Diffusers 条件生成文档](https://github.com/huggingface/diffusers/blob/main/docs/source/en/using-diffusers/conditional_image_generation.md)
- S8 [ComfyUI 组件节点](https://github.com/Comfy-Org/ComfyUI/blob/master/nodes.py)
- S9 [GLIGEN](https://github.com/gligen/GLIGEN)
