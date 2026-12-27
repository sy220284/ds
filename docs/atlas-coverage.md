# 单人精修版图集索引

当前离线索引 `atlas-solo-refined-v1` 对应 338 页、47 册《图片创作手法图集·单人精修版》。页码从封面算起。旧版来源 ID、章节编号和页码不能直接套用。已保存的手法卡 ID 仍可使用。

```sh
python -m ds.atlas_coverage --summary
python -m ds.atlas_coverage --chapter 13
python -m ds.atlas_coverage --page 24
python -m ds.atlas_coverage --query 硬光投影 --state reusable_card
python -m ds visual-cards cast-shadow-band --json
```

`--query` 匹配标题、类别、来源 ID、卡片和规则编号。可叠加 `--kind single|diagram|practice`、`--state`、`--chapter`、`--page`。筛选改变 matched，total 维持 284。

- 276 个精读页、6 个第 26 册练习和 2 个布光附图各占一条。每条的 overview_page 指向对应六图对照页。封面目录 5 页、47 个对照页及末尾 2 页意图导航不重复计数。第 26 册使用本册页眉，不沿用示意图内嵌编号。
- 20 条 reusable_card 已对应可查询卡片，71 条 related_rules 关联同名手法供进一步核对，193 条 indexed 仅提供索引。同名不能证明场景适用，更不能作为成图验收结果。
- 稳定编号采用版本加册号和图号，附图以 diagram 结尾。分开的灯塔六格参考不计入本书。仓库不附原图、PDF、私人目录或原始提示词。

## 单人取景

```sh
python -m ds create '一个女生在海边灯塔旁，全身，人物为主' --json
python -m ds create '一个女生在海边灯塔旁，全身，人物占画面高度的85%' --json
python -m ds create '一个女生在车站，垂直顶拍' --json
python -m ds create '一个女生在窗边，百叶窗硬光投影，光带避开眼睛' --json
```

一般全身优先保留人物尺度，地标仍需有可辨空间。环境人像采用较宽松的环境占比；明确要求大远景时保留小人物。作者给出画高时按完整人物框检查。半身、头肩与面部框只代表当前可见部分，不能当作全身占高。左右留白按保护框边界预留，不能保证生成后的背景没有杂物。最终请按实际画面复查。
