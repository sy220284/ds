# 系列成图：按镜头验收

`series-plan` 检查的是创作规格。出图之后，用 `series-review` 把每张本地图、镜头 ID 和人工观察串起来。它不改动 `frame-review` 或 `manifest` 的默认行为，不调用生成端或识图模型，也不上传文件。

## 三步验收

1. 保留原始系列计划，导出当前镜头的检查项：

   ```sh
   ds series-plan BASE.json --beats BEATS.json --json > plan.json
   ds series-review plan.json --json > checklist.json
   ```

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

- **计划**：只据镜头 ID、内容和提示词生成标记，不采信系列 JSON 里的旧审计结论。
- **本地证据**：只检查 PNG、JPEG、WebP 的容器元数据以及文件字节摘要。宽高是存储像素尺寸，透明项是文件通道/透明能力的元数据。每镜要有不同字节的单帧文件；换文件名无法掩盖完全相同的文件。这里不做逐像素解码、自动画质评估、近似查重、OCR 或身份比对。
- **人工观察**：`review` 显示观察人填写的判定，`observation_binding` 显示它是否绑定本次读取的文件。未传 `--artifact-root` 时只汇总提交的记录（`receipt_only`），不会访问所填路径或把人工判定当成本地验收通过。文件来源及观察人身份不由此命令证明。

带有 `prompt_style` 的已生成镜头在验收规划时重新编译并核对提示词；如果提示词与规格不一致，重新运行 `series-plan`，而不是拿旧场景检查表验收另一张图。历史纯手工计划没有这个编译来源声明，仍只代表作者提供的检查范围，不能证明生成提示的来源。
