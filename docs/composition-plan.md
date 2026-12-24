# 单帧分层构图计划

把一个画面的不同职责分开保存，不新建组图功能、不调用生图服务。

| role | 用途 |
|---|---|
| skeleton | 主骨架，同一作用域一个 |
| path | 观看动线，不等于人物眼神 |
| space | 前中远、遮挡与投影 |
| weight | 视觉重量、疏密与留白 |
| frame | 局部框景和裁切意图 |
| look | 光色、材质、媒介表现 |

## 可复制：旋梯 + 三分 + 留白

两个公开例子使用虚构成年人，没有用户图片或资料。输入场景已声明旋梯、人物和模板布局，保留原旋梯曲线、人物脚部与梯面接触。新增计划只用两种互补职责，不为凑齐分类添加前景遮挡，不替换原构图描述。

```sh
python -m ds composition-plan schema --json
python -m ds composition-plan preview examples/16-layered-composition-scene.json \
  --plan examples/17-layered-composition-plan.json --summary --json
# preview 说明将把人物框横向移到左三分线，尺寸和纵坐标不变。
# 先确认 required_moves 和原构图描述是否协调，再显式授权此框：
python -m ds composition-plan apply examples/16-layered-composition-scene.json \
  --plan examples/17-layered-composition-plan.json --move tpl-stair-person --json > /tmp/ds-layered-scene.json
python -m ds validate /tmp/ds-layered-scene.json --strict --json
python -m ds compile /tmp/ds-layered-scene.json
```

`--summary` 只省略完整场景和逐项旧新值，仍显示所有图层参数、检查项、移动授权和警告；省略该参数可查看完整差异。

命令不原地写输入文件。`preview.scene` 就是授权后 `apply` 输出的新场景；预览不等于已执行。没有 `--move` 的 apply 遇到移动会返回 `PLAN_MOVE_REQUIRED`。任何阶段有错误都不返回部分场景。

## 输入与保存

```json
{
  "version": 1,
  "layers": [{
    "id": "thirds",
    "role": "skeleton",
    "method": "atl-04-cf9e3946d821",
    "params": {"subject_line": "左侧纵向三分线"},
    "scope": "frame",
    "bindings": {"subject": "anchor:tpl-stair-person"}
  }]
}
```

- 完整解析后的参数保存于 `fields.composition.value.plan.layers`。原字符串转为 `description`，结构化原值的其他键不变。
- 可选 `intent:{statement,primary,supporting}` 统摄整体目标和阅读顺序；只绑定已有锚点，应用时同步 `layout.attention`，已有不同顺序会拒绝。见[构图整体协调](构图整体协调.md)与 `examples/18-coordinated-composition-plan.json`。
- 参数名、类型、范围沿用 `method schema ID`。省略的默认参数在 preview 明示，不隐去。
- `scope` 是全幅 `frame` 或已声明的 `anchor:<id>` 区域。
- `bindings` 把方法的文字参数绑定到已有锚点标签。多个承载物可用锚点数组。只有 `subject` 是特殊的几何主体绑定，不会增删人物。
- 三分线方法绑定 `subject` 后约束其框中心横坐标；中轴方法绑定 `subject` 或 `anchor` 后约束相应轴。局部作用域以该区域为归一化范围。
- 可选 `placements:[{"anchor":"id","center":[0.3,0.6]}]` 表示显式框中心约束。不会缩放框来掩盖越界。
- 计划以唯一图层 ID 增量加入。同 ID 且解析后完全相同是幂等；同 ID 不同内容报 `PLAN_LAYER_CONFLICT`，需先显式编辑原计划。不会因后来的层有“主骨架”称号就覆盖早先选择。
- 六类职责是可选组织方式，不是六项必填清单。通常一个主骨架加真正有帮助的一个辅助手法即可；不为完整而叠加。
- 同作用域、参数、绑定和坐标约束完全相同的层会提示冗余。保留其计划记录以供追溯，编译只输出一次；不同参数、不同作用域仍完整保留。
- 编译按六类职责排列，类内保留用户顺序。方法与锚点 ID 留在机器结构中，不混入面向生图模型的构图文字。

## 协调与保护

- 阅读顺序、局部作用域、图层绑定和坐标约束都只能引用画内锚点。锚点本身或所属人物被声明出画时，预览、应用和校验会报告 `PLAN_ANCHOR_EXCLUDED` 并指出引用路径。先调整取景或改用可见锚点。
- 同锚点互斥坐标、中轴/偏轴重叠约束、相斥投影、同区域平面压缩/透视尺度递减会报错。能独立判断的冲突一次性列入 `error.details.conflicts`，不必修一处才发现下一处；首个错误代码保持兼容。
- `前景层层遮挡` 的逐物件绑定列表必须与层数一致，且不能把已声明中景、后景当作前景。`深空间` 的三个绑定按前景、中景、后景排列；不修改锚点来掩盖冲突。没有显式空间层只警告，不从框位置猜深度。同属前景的内部远近不能由当前层级证明，仍需自行核对。
- 单个承载物绑定可代表一组元素，因此仅提示内部层数/顺序需要复核，不强迫为一个组合对象创建许多锚点。自由文字不冒充结构化证据。
- 不重叠局部区域可以独立安排；作用域是否重叠仅按已声明2D框，不假称理解真实物体轮廓。
- 已有 `focus.controls.projection`、旧 `method apply` 的明确方法来源也参加约束检查；全幅严格正交/斜投影与明确全幅普通摄影冲突。
- `locked`、`coherence.fixed`、`not_applicable` 不被覆盖；不改服装、人物、光线等其他字段。被锁定的光线也不能通过 look 图层绕过。
- 移动结果必须再通过既有布局关系/保留区等验证。`--move` 不是放弃关系检查，也不是解锁。
- 非构图目标、身份动作方法和附带跨字段写入的方法不进入这个计划，避免悄悄丢弃写入；它们仍走原 `method apply` 流程。

## 明确边界

这是**单帧创作计划与已声明框位检查**，不是通用几何求解器或成图评分器。除明确框中心和已登记硬冲突外，前景层数、留白面积、配色、文字光影等是创作意图，不是算法已测得的像素事实。

原构图文字保持原样，无法保证任意自由文本都与新参数协调。preview 的 review 项要求人工/智能体复核原描述、绑定内容、全部默认参数与方法检查清单；如发现矛盾，先明确改该项再编译。输出图片后还要复核主体占比、遮挡、负形及真正的手法效果。`actual_image` 始终是 `not_inspected`。

## 计划与交付的一致性

- 移动锚点后重新检查必保框与安全边距、预留区的关系。远近锚点与走廊模板还会检查导线是否脱离指定框。严格校验、交付和布局预检也检查当前取景。无计划的编辑稿仍可先执行裁切。
- 无扩展控制时也识别显式 `anchor:` 入画和出画引用。第一视觉重心使用锚点引用或唯一标签时，必须与整体意图的起点一致。三分线约束绑定框的中心，眼部位置需要独立眼部锚点。
- 全幅平行、等轴和斜投影停用普通镜头视场和景深估算。唯一高位主光有明确左右方向时，接触阴影沿用该方向。手填相反方向会报错。
- 同一画幅的全局影调必须一致。文字型 `subject` 绑定会代入实际标签。前景层未绑定承载物时会提示人工复核。成图验收清单保留每个有效图层的检查项，重复手法只列一次。
- 系列比较区分导线和分层计划的变化。仅改变这类控制会降低重复判定的确定性，不能据此认定两张成图已有充分差异。
