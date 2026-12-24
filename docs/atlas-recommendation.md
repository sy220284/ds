# 按镜头职责推荐：完整交付门禁（可选）

`ds recommend SCENE --atlas` 使用当前 SceneSpec 的统一构图策略职责，优先检索相应构图/焦点手法；也可显式限定手法、维度、查询、原子组合或风格预设：

```sh
ds recommend scene.json --atlas --json
ds recommend scene.json --dimension composition --limit 6 --atlas --json
ds recommend scene.json --method atl-04-05aa77ec19ba --params selected.json --atlas --json
ds recommend scene.json --selections selections.json --atlas --json
ds recommend scene.json --preset limited-ink-poster --bindings request.json --atlas --json
```

现有无旗标的单手法/组合推荐保留原有适用性及参数域语义；它们的 `ready` 表示局部可应用，不代表完整交付。风格/工作路线原本承诺严格交付和协调，因此现在对未解决协调复核返回 `conditional`。新旗标不修改已存场景、人物、物件、字段、锁或外观引用，不调用生成器。

Atlas 只比较同一 bounded search 已发现的实际合法候选。每个原本 ready 的完整推荐以原参数重放 canonical method compose，再执行与 `compile --delivery --require-coordination` 相同的实际门禁；明确未入画的眼部、人像方法与非摄影物理参数冲突、无主人的多人眼位、需要真实对角斜边/运动、轴对称/空域/重复组等证据不足会禁用或提示复核，不能从手法名创造道具、动作、光源或结构。未验证的几何及自由文本不自动认作事实；可用现有构图几何计划和已声明可见锚点、风格槽位或明确字段/动作来补充证据。已有作者字段、unknown/N/A 及锁不擅自替换；仅可通过现有显式追加、真实槽位或明确 revise 使候选满足作者值。只有未被改写、未锁定且确实匹配本版本实际发出值的 atlas 系统默认可以参与新的可交付共同见证；变更预览保留原 source 和原因。不强求完整场景一定存在新 ready 手法。

- `atlas.classification` 给出源策略版本、角色、证据、镜头尺度建议及仍需复核的源事实。
- `atlas.canonical_status` 是原适用性；顶层 status 及 `atlas.status` 才是本次真实完整共同见证的状态。条件项/禁用项没有新的 ready 推荐；未检索不能等同禁用。原参数行仍是局部 canonical advisor 适用性，不是完整交付保证。
- `atlas.validation` 记录严格交付/协调状态及真实原因；若完整重放通过且未产生冲突，可用 recommended/whole_scheme 或 `atlas.selection` 的精确选择重放。
- 推荐按完整门禁、明确检索匹配、已知镜头职责、作者字段保留和少改动、稳定 ID 排序；不把角色匹配或参数数值冒充审美评分。所有成图范围一律 `not_inspected`。

目录中手法名不代表几何、物体、光源或真实测量已经存在；现有登记契约提供实际参数类型及联动，未知场景不编造焦距、曝光、风、空域或物件。仅有限已核验的额外场景约束会阻止假就绪，不能把通过这些规格检查理解成实际模型必然遵守或画面美观。
