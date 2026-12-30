# 六题真实成图匿名对照（第一轮）

日期：2026-12-23。对象是真实生成图片，不是 SceneSpec、提示词长度或结构校验结果。

## 结论

**整体协调版 4 胜 2 负，但总分 138∶137，差距不足以证明稳定提升。** 本轮支持的下一步不是继续加字段，而是：

1. **语义去重与紧凑投影**：整体意图、阅读顺序、既有观画顺序和位置参数重复出现，长提示不等于更清晰。
2. **按任务适配职责**：产品从“材质 + 接触 + 主次”获益；暗场不需要通用“三层前景”，人像也不能为了三分线牺牲动作接触。
3. **从现有声明中检查手法相关性**：无人场景不应出现“肤色和面料”，没有三层前景就不该让模型补造三层遮挡。
4. **保护第一阅读点**：低长调和前景框景不能把小而暗的主目标压成背景；优先级应落实到提示词投影，而不是只存一条意图。
5. **下一轮再评估**：同一后端固定种子、每题至少 3 次、增加独立评审；本轮单样本只用于排除错误方向。

## 方法

- 三类任务各两题：人像 P1/P2、场景 S1/S2、产品 R1/R2。
- `baseline` 与 `coordinated` 使用同一 SceneSpec；后者仅新增 `composition.value.plan`，包括整体意图、已有锚点阅读顺序和 2–3 个手法层。
- 12 个条件均先通过严格 SceneSpec 校验和编译；原始编译提示词见 `prompts.json`。
- 生图调用以编译提示词为内容来源，人工去掉面向审计的百分比框位、归一化节点等原始坐标段，并压缩重复字符；没有增加新题材、新人物或新商品。因此本轮评价的是**协调语义的成图表现**，不是对 CLI 原始字符流的逐字基准测试。
- Seedream 5.5；每条件只生成一次，不返修、不淘汰重生成。后端没有提供固定种子。
- 先按 X01–X12 观察画面，再对照 `reveal.json` 揭盲。分数为 5 个维度各 1–5 分，单项任务满分 25；是本轮主观复核记录，不是自动评分或统计显著结论。
- 场景组第一次四图批量请求网络 EOF，未返回图片；随后以相同内容拆成两组执行，不构成审美筛选。

## 匿名观察

| ID | 题目 | 首读 | 空间/配重 | 光色/情绪 | 完整度 | 整体 | 合计 |
|---|---|---:|---:|---:|---:|---:|---:|
| X01 | 窗边读信 | 5 | 4 | 5 | 4 | 4 | 22 |
| X02 | 窗边读信 | 4 | 4 | 4 | 5 | 4 | 21 |
| X03 | 旋梯回望 | 5 | 5 | 4 | 5 | 4 | 23 |
| X04 | 旋梯回望 | 5 | 5 | 5 | 4 | 5 | 24 |
| X05 | 山谷车站 | 5 | 5 | 5 | 5 | 4 | 24 |
| X06 | 山谷车站 | 4 | 5 | 5 | 5 | 4 | 23 |
| X07 | 藏书中庭 | 5 | 5 | 5 | 5 | 4 | 24 |
| X08 | 藏书中庭 | 3 | 5 | 5 | 4 | 4 | 21 |
| X09 | 香水瓶 | 5 | 5 | 4 | 5 | 5 | 24 |
| X10 | 香水瓶 | 5 | 4 | 4 | 4 | 4 | 21 |
| X11 | 手冲壶 | 5 | 5 | 5 | 5 | 5 | 25 |
| X12 | 手冲壶 | 5 | 4 | 5 | 5 | 4 | 23 |

逐图可见优点与缺陷记录在 `review.json`，没有把失败项从统计中删除。

## 揭盲结果

| 题目 | 基线 | 协调 | 观察到的差异 |
|---|---:|---:|---|
| P1 窗边读信 | X02 / 21 | X01 / 22 | 协调版首读稍清楚；基线版人物与椅子接触更完整 |
| P2 旋梯回望 | X03 / 23 | X04 / 24 | 协调版留白与尺度更统一；基线版人物面部相对更易读 |
| S1 山谷车站 | X06 / 23 | X05 / 24 | 两者都有效；协调版暖窗与 S 路的关系略明确 |
| S2 藏书中庭 | X07 / 24 | X08 / 21 | 协调版前景柱和暗场压弱灯桌，是明确反例 |
| R1 香水瓶 | X10 / 21 | X09 / 24 | 材质、接触与左右配重的具体协同收益最明显 |
| R2 手冲壶 | X11 / 25 | X12 / 23 | 基线版壶嘴动势和光影更完整；协调版没有额外收益 |

| 类别 | 基线合计 | 协调合计 | 差值 |
|---|---:|---:|---:|
| 人像 | 44 | 46 | +2 |
| 场景 | 47 | 45 | -2 |
| 产品 | 46 | 47 | +1 |
| 全部 | **137** | **138** | **+1** |

## 图片证据

| ID | 版本 | 实际返回像素 | 链接 |
|---|---|---:|---|
| X01 | coordinated | 1373×1717 | https://aka.doubaocdn.com/s/ZjiaqmFV6M |
| X02 | baseline | 1373×1717 | https://aka.doubaocdn.com/s/EbVQsOynV5 |
| X03 | baseline | 1373×1717 | https://aka.doubaocdn.com/s/tzodAmAxbg |
| X04 | coordinated | 1373×1717 | https://aka.doubaocdn.com/s/4JPkfedlJj |
| X05 | coordinated | 2047×1152 | https://aka.doubaocdn.com/s/lc8dfD6RCQ |
| X06 | baseline | 2047×1152 | https://aka.doubaocdn.com/s/k3XUIc8NlE |
| X07 | baseline | 2047×1152 | https://aka.doubaocdn.com/s/TaOKxUQM3y |
| X08 | coordinated | 2047×1152 | https://aka.doubaocdn.com/s/obVMYoqobl |
| X09 | coordinated | 1536×1536 | https://aka.doubaocdn.com/s/gj7Uxy3GLF |
| X10 | baseline | 1536×1536 | https://aka.doubaocdn.com/s/Sw8T9NTVO3 |
| X11 | baseline | 1536×1536 | https://aka.doubaocdn.com/s/eY6rvcnElW |
| X12 | coordinated | 1536×1536 | https://aka.doubaocdn.com/s/Yp3qutVymd |

短链的跨时效可访问性不由仓库保证；`reveal.json` 保存同一映射供复核。下一轮若需长期归档，应把原始图片纳入明确的素材存储，而不是把短链当永久对象存储。

## 下一轮：留存实际提交与不可抵消的验收

历史文件不含后端逐字实际提交内容、图像 SHA 或编译器 commit，不能补猜。
可从仓库根目录执行：

```bash
python -m tools.quality_image_regression historical > /private/history.json
```

该命令只关联现有 12 张实际图片的**已记录**链接、编译提示、匿名观察和揭盲条件；
无法取得的数据为 `null` / `unknown`，不下载图片、不推断硬目标通过。
下一轮须预先确定题目、版本、完整生成次数和初始参数；同一题至少三次、
后端支持时固定种子，同样记录失败和无返回的尝试，不能只挑选好图。
评审应先独立观察各图，再揭盲，不以总分抵消硬目标失败。

1. 每个版本保留独立 SceneSpec、完整 `compile --handoff` 回执、精确 40 位 Git commit、
   **实际送入后端的文本原始文件**（如有人工改写则记录改后的文本）、后端型号和实际参数
   （seed、分辨率、采样等仅在已知时记录；不可用则省略）。
   若编译使用 `--backend`，同时保存原始生成端档案 JSON，不以模型名称或推测参数替代。
2. 在生成之前导出同一验收计划（如果容器规格需要取整，先选定
   `--artifact-aspect nearest-pixel`）；返回图片后用相同场景、回执与量化配置绑定图像：

   ```bash
   ds frame-review scene.json --handoff handoff.json --artifact-image result.png --json > plan.json
   ```

   若回执绑定生成端档案，两步复核均传原始 `--backend profile.json`。
   从 plan.json 复制 `observation_template` 为 observations.json，填写实际可见依据和量化观察；
   默认为 unknown，不能以场景规范、编译成功或回执证明实际图像通过。
   分开查看 assessment.hard_goals 与 assessment.artistic_goals，不能相互抵消。
   原计划不变时，前后轮使用同一 plan_id 与各自的 artifact_sha256，
   通过 `frame-review --previous ... --previous-artifact-image ...` 对照。
3. 保存每次可核验的真实成图记录：

   ```bash
   python -m tools.quality_image_regression record \
     --task P1 --variant candidate --attempt 1 --compiler-commit "$COMMIT" \
     --backend "$BACKEND" --reviewer "$REVIEWER" --parameters backend-params.json \
     --scene scene.json --handoff handoff.json --image result.png \
     --actual-prompt submitted.txt --observations observations.json > /private/record-P1-1.json
   ```

   编译使用生成端档案时加 `--backend-profile profile.json`（不同于生成器名称
   `--backend` 和实际生成参数 `--parameters`）。档案仅用于重放预检；
   匹配后记录摘要，缺档案仍保留未验证结果，错档案拒绝。
   未知后端参数省略 `--parameters`；如计划有 `--measure-figures`、
   `--measure file.json` 或非默认 `--artifact-aspect`，本命令也传同样的参数。
   记录命令成功仅说明资料可保存；须看 review.production_ready、assessment、
   coverage、artifact_issues 等。失败和不完整观察照常保存，不当成通过。
   如 `actual_prompt_matches_handoff` 为 false，验收仍评估实际图像相对原规格的表现，
   但不得归因给未经改写的 CLI 原提示词。该命令不是后端 attestation，也不自动审图；没有返回图像的生成尝试另记失败日志，
   不计作成图评分。不同编译版本使用各自回执与验收计划，只有事先定义的共同硬目标和
   同一盲评维度可作跨版本对比；不可直接合并不同检查项的 pass 数量。

真实项目的 prompt、图像、观察、私有参考与回执均留在授权私有存储，不提交仓库。
