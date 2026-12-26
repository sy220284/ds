# 绑定既有物件的结构化填空素材

新增五项合成、可检查的独立素材。它们不来自未取得的图鉴扫描、PDF 或照片，不增加手法、产品身份、故事或人物预设。

| ID | 主字段 | 明确需求 |
|---|---|---|
| material-bound-clear-glass | material | 原有可见 prop，作者确认透明玻璃表面 |
| texture-bound-glass-edges | texture | 同一表面 ID，作者确认原有玻璃细节 |
| material-bound-glazed-ceramic | material | 原有可见 prop，作者确认有釉陶瓷 |
| texture-bound-glaze-detail | texture | 同一表面 ID，作者确认原有釉面细节 |
| grading-neutral-material-fidelity | grading | 明确选择中性影调、色彩和层次目标 |

`material` 和 `texture` 素材的 prop 必须已经出现在 `production.blocking.objects`，`kind: prop`，并明确在 `framing.visible` 使用 `object:<id>`，或者有保留的、明确绑定该物件的可见 layout 锚点。排除声明优先；不从正文猜测罐、瓶、杯或身份。绑定该物件 ID 作为结构化 material.controls.surfaces.id，texture.controls.surfaces.surface_id 只引用已存在同镜表面。素材没有写入未知粗糙度、透明度或照明日程。颜色/材质必须由使用者确认，不是软件识别或实测。

例如 `bottle` 已有明确物件、可见声明，且三字段均尚未指定，`selection.json`：

```json
{
  "selections": [
    {"id":"material-bound-clear-glass","bindings":{"prop":"bottle"}},
    {"id":"texture-bound-glass-edges","bindings":{"prop":"bottle"}},
    {"id":"grading-neutral-material-fidelity"}
  ]
}
```

```sh
python -m ds assets list --dimension material --summary --json
python -m ds assets show material-bound-clear-glass --json
python -m ds assets compose scene.json --selections selection.json --json > proposed.json
python -m ds validate proposed.json --strict --delivery --json
python -m ds coordination proposed.json --json
```

新可选目录契约 `requirements.empty_fields` 只允许在原始场景目标字段不存在或 unknown 时填空；已指定、继承、可变、锁定或明确不适用均拒绝。原子组合检查真实表面引用，明确互斥的玻璃／釉面素材组合拒绝；旧目录未声明此约束时原有行为不改变。原场景不写回，失败不提交部分修改。另有可选 `requirements.surface_materials`：纹理只允许绑定最终原子组合中同一 ID 的明确材质（这两项分别为“透明玻璃”和“有釉陶瓷”）；未确认、其他文字或相反材质拒绝，不依赖素材来源标记。作者手写的同一确切材质可用，其他表面和锁定完全保留；不从材质名称或正文推断实物化学成分。

商品和环境不重复增加身份/题材素材；保留现有 scene 选项，推荐使用明确绑定原场景的 `route`。未取得外部源图鉴，不虚构来源、不升级 atlas 索引覆盖。

成图后，使用同一规格的 `frame-review`：已明确绑定可见道具的材质和引用该表面 ID 的纹理分别生成必要的人工观察项，须提交 `note` 中的具体可见依据。仅填写 `pass` 没有依据按 `unknown` 处理。未绑定或被排除的表面不臆造可见检查项，仍列为未覆盖；不从图像鉴定化学成分或测量物理粗糙度。
