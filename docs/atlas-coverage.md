# 精修图集来源覆盖索引

`python -m ds.atlas_coverage --summary` 查看口径；
`python -m ds.atlas_coverage --state reusable_card` 查可复用卡；
`python -m ds.atlas_coverage --page 49` 按 1 起算的 PDF 页码查询。
支持按 `--kind single|diagram|practice` 过滤。没有条目的页面仍可能是索引、导航或说明页。

数据以封面、目录、编号页与正文标题交叉核对：173 个单幅样图、6 张构图图解和 6 个进阶练习，共 185 条。稳定来源 ID 采用版本标识加样图编号/练习编号。只保留原始标题、类别、页码以及必要的索引/映射元数据，不收录图像、提示词或示范人物。灯塔六格是独立 PNG，不计入这个 PDF 的分母。

- `indexed`：原始标题及页码已对照，未登记对应规则。
- `related_rules`：列出可继续检查的候选 DS 规则，不能当作规则已能复现样图或跨题材适用。
- `reusable_card`：已核对精确页码、参考图及手法卡映射。指手法可以调用，不表示新成图已看过或通过。
