# 逐件服装、鞋袜与配饰

`wardrobe` 将面料、结构、鞋型、袜长和配饰绑定到**具体主体的具体项目**。它不是穿搭生成器，不自动选择年龄、性别、色板、画幅，也不生成图片。已有 `assets apply/compose` 的单字段冲突保护保持原样。

## 最短路径

```sh
python -m ds wardrobe list --query 灯芯绒 --json
python -m ds wardrobe list --kind accessory --json
python -m ds wardrobe schema --json
python -m ds wardrobe preview scene.json --plan wardrobe.json --json
python -m ds wardrobe apply scene.json --plan wardrobe.json --json > dressed.json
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
- 每个选值和属性都是选择性填写；不强迫每件衣服填写所有参数。

## 配色继续共用 look.palette

先在场景声明：

```json
{"palette":{"blue":{"color":"雾蓝","role":"dominant"},"cream":{"color":"暖白","role":"secondary"}}}
```

该对象属于 `production.look`。项目内用 `"values":{"colors":{"衣身":"blue","袖口":"cream"}}`。配饰也可用 `colors` 将表带、表盘等绑定到原色板。未声明的色 ID 会报错；不会替用户编造色值、百分比或改变环境反射色。

## 冲突与替换

- 同一次计划为同一件衣服选择两种不同 material，拒绝整批应用。不同衣服可以各用一种面料。
- 后续修改已有 material 需要明确路径：
  `--replace production.look.subjects.a.garments.coat.material`。
- 路径用项目 ID，不用数组序号。拼错或未实际修改的替换路径报错；不会扩大替换范围。
- `clothing/ornament` 及对应面料、工艺、配色等字段的锁定或“不适用”不会被绕过。
- 配饰按佩戴位置占位。`both_ears` 同时占用左右耳，与另一个 left_ear/right_ear 项目冲突。确实要在同一部位叠戴时，用一个明确的组合项目说明 count/shape/contact，而不是让条目悄悄覆盖。
- 只取消耳饰：对原耳饰项目写 `values:{"state":"absent"}`，并显式替换该项目的 `.state`。手表、发饰不变；编译只输出该位置不佩戴，不输出原耳饰细节。保留原项目的描述便于显式恢复。
- 所有变更先在副本计划中完成，验证通过才返回。preview/apply 共享规划器，任何错误都不返回部分场景。

## 验收边界

检查已声明的项目类别、位置占用、色板引用、重复 ID、风况以及锁定；不把“防水/保暖”等用途词当作验证过的性能，不从银色/珐琅/玳瑁纹反推基材或真品。

自然语言的旧 `clothing/ornament` 概述仍需与新增项目核对。工具不声称理解任意文本的语义矛盾，也不计算真实布料或保证生成模型准确复现。全量、紧凑和 legacy 提示词都会保留逐件造型。
