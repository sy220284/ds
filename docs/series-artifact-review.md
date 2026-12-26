# 系列成图：按镜头验收

`series-plan` 检查的是创作规格。出图之后，用 `series-review` 把每张本地图、镜头 ID 和人工观察串起来。它不改动 `frame-review` 或 `manifest` 的默认行为，不调用生成端或识图模型，也不上传文件。

## 三步验收

1. 保留原始系列计划，导出当前镜头的检查项：

   ```sh
   ds series-plan BASE.json --beats BEATS.json --delivery --json > plan.json
   ds series-review plan.json --json > checklist.json
   ```

   `--delivery` 要求每镜严格交付校验；可另加 `--require-coordination` 采用与单镜 compile 相同的协调复核门禁。任意镜头失败都不输出部分提示词。未使用 delivery 的规格预览或待确认作者意图仍可生成检查单，但不视为已准入交付；待确认项按该镜原 purpose 填写 accept_prose，再重新规划。

   取 `checklist.json` 的 `series_plan_id`，按 `shots[].shot_id` 认镜头。每镜的 `plan_id` 只供该镜使用；`frame_review.requirements` 是相应的人工检查项。

2. 把成图放入一个本地目录。在源码目录用 `python -m pip install '.[review]'` 安装可选依赖。先建一份只填文件名的 `receipt.json`：

   ```json
   {
     "series_plan_id": "<checklist.json 的 series_plan_id>",
     "shots": [
       {"shot_id": "first", "path": "in/first.png"},
       {"shot_id": "second", "path": "in/second.png"}
     ]
   }
   ```

   ```sh
   ds series-review plan.json --receipt receipt.json --artifact-root ./artifacts --json > review.json
   ```

   检查 `shots[].artifact`，记录其中的 `sha256`。首轮还没填人工观察，退出码为 2（尚未就绪），JSON 仍可读取。路径从显式指定的 `--artifact-root` 起算；不接受网址、绝对路径、上级路径和目录内的符号链接。

3. 逐张看对应文件，完成后在每镜记录里补 `observations`，然后运行同一个命令：

   ```json
   {
     "shot_id": "first",
     "path": "in/first.png",
     "observations": {
       "plan_id": "<checklist.json 中 first 的 plan_id>",
       "artifact_sha256": "<确已看过的 first 文件的 sha256>",
       "items": [
         {"id": "delivery.text", "state": "pass"}
       ]
     }
   }
   ```

   `delivery.text` 只是在计划限制画面文字时出现的示例。状态使用 `pass`、`fail`、`unknown` 或 `not_applicable`；仅可选项能用 `not_applicable`，且须附 `note`。缺项、不确定、未配置可见检查、文件变化或元数据不符都不会得到 `ready: true`。更新任何镜头规划或提示词后重新导出检查计划；替换文件后重新看图并绑定新摘要。

## 分开看三层结果

- **计划**：v2 系列包保留原基准及其摘要、实际要求的 delivery / coordination / prompt-style / 可选后端档案，逐镜保存实际渲染样式、原场景摘要、提示词和诊断。检查单按保存的策略重新编译及离线预检，独立复算基准连续性、变化预算和跨镜制作层/时间线（`recomputed_audit`），不采信旧 `audit`。新版默认请求 full 时实际渲染样式为 layered；二者分别记录。
- **本地证据**：只检查 PNG、JPEG、WebP 的容器元数据以及文件字节摘要。宽高是存储像素尺寸，透明项是文件通道/透明能力的元数据。每镜要有不同字节的单帧文件；换文件名无法掩盖完全相同的文件。这里不做逐像素解码、自动画质评估、近似查重、OCR 或身份比对。
- **人工观察**：`review` 显示观察人填写的判定，`observation_binding` 显示它是否绑定本次读取的文件。未传 `--artifact-root` 时只汇总提交的记录（`receipt_only`），不会访问所填路径或把人工判定当成本地验收通过。文件来源及观察人身份不由此命令证明。

`ready` 与旧退出码仍只表示本地容器元数据及已配置的人工检查就绪（`ready_scope: local_container_metadata_and_configured_manual_checks_only`）。新增 `production_ready` 是更严格的汇总：已保存并重放的 delivery 准入、跨镜规格审计和每镜 `frame_review.production_ready` 均通过，且本地证据绑定就绪。缺项列于 `production_missing_evidence`；这仍不证明像素质量、生成来源或艺术效果，仅表示当前已声明规格与人工证据范围内的条件成立。

历史带 `prompt_style` 的系列（包括旧 full 输出的 layered）仍重编译并逐字核对提示词，但因为没有保存原交付策略、基准，标为 `legacy_unverified`，不能声明 production_ready。没有渲染样式的旧手工提示词保留其作者原文，不推断生成来源；旧基准缺失时只复核现有镜头，不猜测最初锁定值、变化预算或首镜前的时间线状态（`audit_replay.complete: false`）；仍呈现可复算的相邻镜头审计。要取得严格可重放的计划，请从原基准和 beats 重新 `series-plan --delivery`，再导出检查单。新旧检查单的摘要不是签名或身份鉴定；程序只检验当前提交的内部一致性，不证明内容确由当时模型生成。

`series-review ... --receipt receipt.json --artifact-root ./artifacts --strict-production --json` 以 `production_ready` 而非旧 `ready` 决定退出码 0/2。系列仍重放创建时明确保存的准入策略；即使该策略未开启协调性强制，严格成品状态也要求每镜通过当前交付与协调性门槛。旧配置人工观察与文件容器检查的状态、默认退出码保持原义，不据此推断像素或生成来源。
