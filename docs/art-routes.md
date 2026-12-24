# 既有场景的可复用艺术路线

`route` 是独立、只读的编排目录：面对已经有目标、物件或人物的 SceneSpec，明确选择一组现有手法和实际可见的构图槽位，再用相同的参数顾问与原子手法组合做完整乾跑。它不套入地点、不生成故事、不新增人物、物件、新手法或人物外貌预设。旧 `art-plan REQUEST` 及其显式灯塔样案保持原样。

```sh
python -m ds route list --json
python -m ds route list --profile product --query 商品细节 --json
python -m ds route show single-product-readable-contact --json
```

| 路线 ID | 适用范围 | 分支与现有方法 |
|---|---|---|
| `single-product-readable-contact` | 已声明一件主商品、零人物，确切可读的接触/细节 | `contact-focus` 接触阴影＋多层清晰光圈；`balance-focus` 原有配重＋主次清晰 |
| `empty-space-reading-path` | 无人环境，已有通道线、首读点及前中后三个参照 | `layered-path` 引导线＋前中后景 |
| `single-portrait-visible-action` | 一位已声明人物、至少一眼一手未明确出画、有明确姿态/动作 | `visible-action` 三分视线空间＋主次清晰 |

每个分支的 `show` 公开必选槽、枚举和可选参数、真实方法编号、写入字段及回查命令。选已有结构化锚点可用 `{"ref":"anchor:<id>"}`；对象和人物用 `object:<id>`、`subject:<id>`。它们解析为已有可读标签，来源保留在报告中，不把 ID 生硬写进画面描述。如果只有作者已确认的原场景正文，可以明确填写 `{"text":"已有内容的具体称呼","confirmed":true}`；这表示作者确认，不是程序证明画面存在此内容。枚举须明确选择。缺绑定时没有 ready 推荐，未知/出画引用不被偷偷改成别的对象。

例如已有陶杯场景，将以下请求保存为 `bindings.json`：

```json
{
  "branch": "contact-focus",
  "bindings": {
    "product": {"ref":"product"},
    "product_count": 1,
    "contact_patch": {"text":"陶杯露足与素灰拍摄台交界","confirmed":true},
    "key_side": "从画面左上照来",
    "plane": {"text":"杯沿与杯身前缘","confirmed":true},
    "back": {"text":"杯把外轮廓","confirmed":true}
  }
}
```

```sh
python -m ds route recommend examples/03-product.json --route single-product-readable-contact --bindings bindings.json --json > route-preview.json
python -c 'import json; p=json.load(open("route-preview.json")); assert p["status"] == "ready"; print(json.dumps(p["recommended"]["selection"],ensure_ascii=False))' > witness.json
python -m ds method compose examples/03-product.json --selections witness.json --json > proposed.json
python -m ds validate proposed.json --strict --delivery --json
python -m ds coordination proposed.json --json
python -m ds compile proposed.json --delivery --json
```

只有共同见证可按原子 compose 实际重放、且严格交付和协调检查通过，才返回 `ready` 和 `recommended.selection`。未确认分支、绑定、动作或底稿不完整为 `conditional`；已证明不适用（人数、出画、锁定、已知媒介/投影、首读或已有层次冲突）为 `disabled`，均无可直接应用的推荐。 `resolved_bindings`、`parameter_sources`、`binding_options` 与其数量/截取标记解释来源，`preview.changes` 给出实际字段前后值。

- 已有普通构图/焦点/纵深文字只追加，不删除；原结构化 plan 不被平铺替代。支持结构化焦点等现有方法门禁。既有锁及固定字段不解锁；已有光圈优先保持同一数值，如果不在本分支允许范围、或用户选择了不同值，明确提示而不替换。非锁定字段同值仍可能被原子方法重新记录 status/source，实际变化完整显示在 preview；原场景不会被写回。
- 物理光圈分支只服务普通摄影目标；明确全幅插画、正交/斜投影或非摄影媒介不适用。非光学分支也须实际通过既有校验，不自动向场景加道具、人物或光源。
- 对结构化光源只复用唯一全场主光的已声明来向；相反、下方或水平光被挡，多个或局部主光/无法确定左右方位时请求复核。
- 有结构化布局的人像必须另外明确绑定属于该人物的可见眼位/面部框（eye_anchor），三分线须在该框范围内，不能移动既有几何。视觉首读与明确的 focus.primary 分开核对；人像可通过 first_read 指明不同于最清晰细节的既有首读点。没有结构化几何时，作者确认的位置只是意图。
- 物件/主体的稳定引用有一个唯一可见绑定锚点时才作为该区域；存在多个锚点时请提交确切 anchor:id。布局 attention、visual_priority 和场景元素 primary 职责都参加首读核对，不能借别名绕过。
- 绑定已有配重锚点时可引用原归一化框宽；绑定已有前景锚点时用框面积作为覆盖参考的上界，不把矩形面积当作看得见的形体实测面积。
- 仍需人工核对真实画面的接触、可见部位、首读、空间、光线与美感。路线通过只表示当前声明可交付，不代表真实光学模拟或审美获胜。

六组已知规格验证覆盖陶杯/透明香水瓶、温室/夜间中庭、窗边阅读/风吹衬衫人像：同一路线可绑定不同实际对象，不依赖某个固定地点、衣物或默认道具。没有为本路线功能生成新图。
