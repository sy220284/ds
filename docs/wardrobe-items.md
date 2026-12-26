# 逐件服装、鞋袜与配饰

`wardrobe` 将面料、结构、鞋型、袜长和配饰绑定到**具体主体的具体项目**。它不是穿搭生成器，不自动选择年龄、性别、色板、画幅，也不生成图片。已有 `assets apply/compose` 的单字段冲突保护保持原样。

## 最短路径

```sh
python -m ds wardrobe list --query 灯芯绒 --json
python -m ds wardrobe list --kind accessory --json
python -m ds wardrobe schema --json
python -m ds wardrobe preview scene.json --plan wardrobe.json --json > reviewed.json
python -m ds wardrobe apply scene.json --plan wardrobe.json --confirm reviewed.json --json > dressed.json
python -m ds validate dressed.json --json
python -m ds compile dressed.json --json
```

`scene.json` 必须先通过 `draft` 声明主体。下面示例只绑定已声明的 `a`，不改变其他人物或全局场景：

```json
{
  "subject": "a",
  "items": [
    {"id": "coat", "kind": "garment", "region": "上身外层",
     "options": ["fabric-corduroy", "collar-stand", "sleeve-lantern"]},
    {"id": "skirt", "kind": "garment", "region": "下身",
     "options": ["pw-material-silk-satin", "detail-pleated"]},
    {"id": "shoes", "kind": "footwear", "region": "双脚",
     "options": ["shoe-mary-jane", "fabric-canvas"]},
    {"id": "socks", "kind": "hosiery", "region": "双脚至脚踝",
     "options": ["sock-ankle"]},
    {"id": "earrings", "kind": "accessory", "location": "both_ears",
     "options": ["ornament-ear-clip", "ornament-material-brushed-silver"],
     "values": {"count": 2}},
    {"id": "watch", "kind": "accessory", "location": "left_wrist",
     "options": ["ornament-watch"]},
    {"id": "ribbon", "kind": "accessory", "location": "hair_back",
     "options": ["ornament-hair-bow"]}
  ]
}
```

面料、表面工艺复用现有素材 ID，例如罗纹针织和织锦没有复制一套新库。新增选值是通用合成定义，不包含私有人物数据、固定服装组合或人口属性。

## 保存结构与可调细节

- `production.look.subjects.a.garments[]`：沿用原有 `id/region/cut/material/pattern/colors/wind_response/motion`；新增可选 `kind`（garment/footwear/hosiery）、`construction`、`fiber/weave/finish/thickness/body/fold_response`。
- `construction`：衣装的 collar/sleeve/waist/hem/skirt/closure/pocket；鞋履的 shoe_type/toe/sole/opening/fastening/shaft；袜类的 sock_length。错类型结构拒绝写入。
- `production.look.subjects.a.accessories[]`：`id/location/state`，可选 label/shape/size/count/material/finish/attachment/contact/colors。
- `values` 可补充上述细节。对已有项目只需给 `id/kind/options` 或 `values`，不用重抄 region/location。
- 已有配饰仅移动位置时可只写 `{id:"watch",kind:"accessory",location:"right_wrist"}`；不用重选手表。原项目内容和其他配饰保持不变。
- 每个选值和属性都是选择性填写；不强迫每件衣服填写所有参数。

## 配色继续共用 look.palette

先在场景声明：

```json
{"palette":{"blue":{"color":"雾蓝","role":"dominant"},"cream":{"color":"暖白","role":"secondary"}}}
```

该对象属于 `production.look`。项目内用 `"values":{"colors":{"衣身":"blue","袖口":"cream"}}`。配饰也可用 `colors` 将表带、表盘等绑定到原色板。未声明的色 ID 会报错；不会替用户编造色值、百分比或改变环境反射色。

## 冲突与替换

- 同一次计划为同一件衣服选择两种不同 material，拒绝整批应用。不同衣服可以各用一种面料。
- `preview` 一次列出整批 `conflicts`（属性路径、旧值、新值）及 `needs_confirmation`；这是待确认提案，不等于写入。`apply --confirm reviewed.json` 确认本次预览全部精确变化，无需逐条复制多个替换路径。场景、请求或审阅范围变化后拒绝旧确认，必须重新预览；锁定永远不因确认而解除。
- 仍可使用专业逐字段替换：后续修改已有 material 需要明确路径：
  `--replace production.look.subjects.a.garments.coat.material`。
- 路径用项目 ID，不用数组序号。拼错或未实际修改的替换路径报错；不会扩大替换范围。
- `clothing/ornament` 及对应面料、工艺、配色等字段的锁定或“不适用”不会被绕过。
- 配饰按佩戴位置占位。`both_ears` 同时占用左右耳，与另一个 left_ear/right_ear 项目冲突。确实要在同一部位叠戴时，用一个明确的组合项目说明 count/shape/contact，而不是让条目悄悄覆盖。
- 只取消耳饰：对原耳饰项目写 `values:{"state":"absent"}`，并显式替换该项目的 `.state`。手表、发饰不变；编译只输出该位置不佩戴，不输出原耳饰细节。保留原项目的描述便于显式恢复。
- 所有变更先在副本计划中完成。`apply` 遇到未确认替换或无效结构时不返回部分场景；`preview` 可返回待确认的完整提案。冲突发生在同一请求的两个选项之间时，先修正请求，不使用确认令其静默覆盖。

## 单一造型来源与画内细节

逐件衣装中已声明的版型/结构、材质和可见表面，分别为 clothing、material、texture 提供覆盖依据，不必将相同内容再写三遍。只使用已有信息，不从“连衣裙”推断丝绸，也不将衣物材质当作场景其他物体的材质。覆盖来源保留在校验结果中；原字段不会被自动填写或覆盖。

旧 clothing/ornament 概述仍可能表达有效内搭或整体意图，默认保留，并在 `warnings` 中列出待核对的原文。如果整套造型确定改由逐件项目负责，可在请求中显式添加：

```json
"summary_policy": {"clothing":"items", "ornament":"items"}
```

预览会将对应原概述的退出列为待确认变化。确认后该未锁定概述成为 unknown，由现有逐件事实提供覆盖；原文保留在预览 `summary_resolution` 中。没有可替代衣装的项目不能清空 clothing；锁定及 not_applicable 不能被该选项解除。不需要处理的概述可省略，或选 `preserve`。

画内可见性只投影到提示词，不删存档：明确 `framing.shot:"half_body"` 时不输出鞋袜，`subject_visibility` 的局部范围保留能看到的耳饰/发饰。`visible` 中按 `item:a:shoes`（或完整项目路径）限定主体的衣物，或 `subject:a.feet` 部位可覆盖景别提示，明确出画仍优先。自由文本里提到“半身裙”不会被当作半身景别。不明确的物体区域不猜测、不强删。预览 `omitted_from_prompt` 列出本镜省略的项目。 对双脚鞋袜、双手衣件、双耳配饰，单侧明确出画时只投送另一侧（例如右脚玛丽珍鞋、右耳耳夹）；双侧均出画才省略整件。原项目、总数和佩戴位置保留在 SceneSpec；不能确认可见侧数量时不猜测。

## 验收边界

检查已声明的项目类别、位置占用、色板引用、重复 ID、风况以及锁定；不把“防水/保暖”等用途词当作验证过的性能，不从银色/珐琅/玳瑁纹反推基材或真品。

自然语言概述的冲突不会被伪装成已自动理解。明确选择 items 之前保留原文并提示核对；工具不计算真实布料或保证生成模型准确复现。全量、紧凑和 legacy 提示词输出当前镜头可见的逐件造型，完整衣装继续保存在 SceneSpec。
