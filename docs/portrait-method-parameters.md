# 外貌方法：单参数与完整组合

适用于 `ds-27-iris-color`、`ds-27-skin-finish`、`ds-27-skin-tone`、`ds-27-hair-style`、`ds-27-hair-color`。其他构图、镜头、光线方法仍沿用其原有默认配方。

## 单参数是默认方式

```sh
printf '%s' '{"length":"及腰"}' | python -m ds method render ds-27-hair-style --params - --json
```

实际指令为 `头发长度：及腰`。不附带刘海、发型轮廓或发色。`parameters` 只列显式选择，`parameter_sources` 标记 `explicit`。不传参数或传 `{}` 时是无操作，不把参数表中的默认值当成用户选择。

虹膜、肤质、肤色、发色同样按子参数选择：只指定虹膜主色就不选内外环，只指定皮肤润度就不选光泽/毛孔，只指定肤色深浅就不选底调，只指定发色就不选挑染和发根过渡。

## 明确选用完整默认组合

```sh
printf '%s' '{"length":"及腰"}' | python -m ds method render ds-27-hair-style --bundle --params - --json
python -m ds method apply scene.json ds-27-hair-style --subject a --bundle --json
```

`--bundle` 是完整组合的主动选择：参数表中的默认值全部启用，显式参数覆盖其中对应项。JSON 的 `parameter_mode` 为 `bundle`，每个参数分别标注 `explicit` 或 `bundle_default`。未标记 `parameter_policy: explicit` 的其他方法不接受这个新开关。

批量和系列中使用同样的显式开关：

```json
{"selections":[{"id":"ds-27-hair-style","subject":"a","bundle":true,"params":{"length":"及腰"}}]}
```

不需要全套时省略 `bundle` 或设为 `false`。同一批次对同一外貌轴的多个非空方法选择仍视为重复写入；把同一轴要改的多个参数合进一个 `params` 对象。空选择不占用写入位置。系列镜头的 `selections` 使用相同规则。

## 保留作者未选择的内容

已有参数建议按方法参数键或其中文 `label` 保存：

```json
{"value":{"bangs":"薄刘海","silhouette":"柔和大波浪","发饰":"木簪"},"status":"specified","source":"author-design"}
```

再次只设置 `length`，会保留薄刘海、大波浪和木簪。输出使用中文标签，避免把 `silhouette` 等机器参数名混入模型提示词。再次更新长度会替换同一子参数，不拼接旧指令产生两个发长。未选项允许保留作者超出候选表的描述；候选表只限制本次新选项。

`source` 保留方法编号和 JSON 来源记录（以分号分隔）：本次模式、显式选择、组合默认值、保留的子参数及各自来源。来源记录不进入模型提示词。中英文键同时表示同一参数而值不一致时会报错，不能靠键顺序覆盖。

旧版本本方法生成、且 `source` 仍为相应 `method:ID` 的完整标准指令，可以无损拆分后合并。其他已经占用该轴的自由文本不做猜测解析，也不直接覆盖；返回 `APPEARANCE_TEXT_REQUIRES_STRUCTURE`，先按参数键或中文标签整理即可。更上层 `hair` / `appearance` 的自由文本仍保留，本机制不宣称自动识别、解决与其内容的自然语言矛盾；已锁定上层、固定身份和 `not_applicable` 的原有保护继续生效。

独立的 `atl-24-c3831e358467` 保留关闭局部标记的兼容用法及自然毛孔控制；主动增加雀斑、痣、晒色边界及明显不均匀色差的选值已移除，不擦除作者已有标记。结构化参数测试证明字段和提示词处理正确，不等于已验证生图模型会准确执行。
