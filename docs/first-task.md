# 第一次使用：女生在螺旋楼梯上回眸

目标是一张完整画面的提示词，串起简报、人物素材、即时生理状态和构图模板。
命令可在仓库根目录直接运行；已安装命令时可把 `python -m ds` 换成 `ds`。
请在新的工作目录保存样例，别覆盖已有同名文件。命令成功后再执行下一条；失败时先修正报错，不把错误 JSON 当作下一步场景。

## 1. 写简报

```sh
python -m ds start --example brief > brief.json
python -m ds draft brief.json --json
python -m ds draft brief.json --scene-only > scene.json
```

第一个命令提供**明确选择的教学样例**：25岁成年女性、灰白旧建筑、奶油白衬衫和深蓝裤。
可先编辑 `brief.json` 再执行后两条；不会自动把这些设定带入其他任务。
`draft --json` 显示缺项与修法；`--scene-only` 输出可传入下一步的场景对象。
主体外貌和瞬时表情/生理状态分别填写，没有选择的内容继续留空，不能通过“预设”静默补齐。

最小格式如下，填写之后会继续提示剩余缺项：

```json
{
  "profile": "portrait",
  "goal": "女生在螺旋楼梯上回眸",
  "subjects": ["a"],
  "fields": {
    "aspect_ratio": {"status": "specified", "value": "3:4"}
  }
}
```

`subjects` 是 ID 数组，具体描述放 `fields["subjects.a.appearance"]`。
`fields` 的点路径是一个完整键，不要改写成逐层嵌套的 `subjects: {a: ...}`。
每个值使用 `{ "status": "specified", "value": ... }`，尚未确认的值保持 `unknown`。

## 2. 选人物素材，再选构图

```sh
python -m ds assets list --dimension expression --query 欣喜 --json
python -m ds assets show emotion-beat-anticipation-first --json
python -m ds assets show gaze-camera --json
python -m ds assets show phys-breath-held-throat --json
python -m ds start --example selections > selections.json
python -m ds assets compose scene.json --selections selections.json > selected.json
python -m ds template show open-curve-stair-close --json
python -m ds start --example params > params.json
python -m ds template preview selected.json open-curve-stair-close --params params.json
python -m ds template apply selected.json open-curve-stair-close --params params.json > ready.json
```

样例选值是“欣喜期待｜回应前一刻”、看向成像镜头、轻微停住换气的可见线索。
屏息不是“欣喜”的必然生理反应，这只是三项独立的示范选择；不用它就从 selections 中移除。
选值不会替你添加人物或改变身份。

模板先要求已声明的旋梯、画幅和人物，再提供构图。**完整支撑结构**放在简报或场景顶层的 `production`：

```json
{
  "production": {
    "blocking": {
      "objects": {
        "stair": {"kind": "support", "label": "螺旋楼梯"}
      },
      "actors": {
        "a": {"support": {"target": "object:stair", "weight": "both"}}
      }
    }
  }
}
```

- `a` 必须对应已有的人物 ID；`stair` 是稳定的物件 ID，可按需改名。
- `objects` 是字典，不是数组。字典键不带 `object:`；`target` 引用才带该前缀。
- `kind` 支持 `prop`（道具）、`support`（承重物），这里用 `support`。
- `weight` 可用 `left`、`right`、`both`，分别表示左侧、右侧、双侧承重。
- 对现有场景单改支撑关系，可将这段 JSON 的 `production` 内部保存为补丁，执行 `ds revise SCENE --production PATCH`。不要拿完整简报当修订补丁。
- `ds start --example blocking` 也可随时导出以上完整结构。

本例的模板参数是：

```json
{"actor":"a","stair":"stair","actor_side":"right","actor_height":0.55}
```

先看 `preview` 的差异，确认再 `apply`。如果已有构图文案，模板会拒绝静默覆盖。
仅确认要替换的路径可显式加 `--replace composition.description` 等参数；以报错和 `template show` 的路径为准。
`--replace` 不解除锁定，也不能绕过人物、画幅、遮挡等冲突。

## 3. 校验、导出、交接

```sh
python -m ds validate ready.json --strict --json
python -m ds compile ready.json --out handoff.json
```

第二条命令执行完整交付和协调检查；成功且 `prompt_scope=delivery_admitted` 才能正式投送。
从 `handoff.json` 取出 `prompt` 字段，与已绑定的参考图、必需的结构化控制条件一并交给外部生成器，不把审计字段当成提示词。
不带 `--out` 或严格交付参数的普通 `compile` 只是规格预览，即使能输出文字也不能替代正式投送。
DS 不调用生成服务，也不处理外部账号或凭证。若生成器支持区域布局，可另用 `ds layout-map ready.json` 查看结构，按生成器接口提交；仅靠文本描述的框位仍须成图后核查。

### 成图后核对

将实际生成的本地原图路径替换 `actual.png`，使用同一最终场景及交付回执，先导出复查计划：

```sh
python -m ds frame-review ready.json --handoff handoff.json --artifact-image actual.png --json > review-plan.json
```

从 `review-plan.json` 复制 `observation_template` 到 `observations.json`，保留 `plan_id`、`artifact_sha256` 与各检查项 ID。逐项看实际图，填写 `pass`、`fail` 或 `unknown`，记录实见细节；未观察的保持 unknown。再严格验收：

```sh
python -m ds frame-review ready.json --handoff handoff.json --artifact-image actual.png --observed observations.json --strict-production --json
```

只有实际观察和交付绑定通过才算验收成功。不要把模板中的未知项默认改成 pass。更改场景或重新生成后重新导出对应回执、计划和观察记录；DS 的文件绑定核对不等于自动看图。

### 特别检查：人物尺度、机位与表情

`actor_height=0.55` 指**人物全身高度约为画高的55%**，不是面积55%。近距离从相邻上方梯段斜俯拍，右下人物与对侧环境形成配重；台阶线避开眼睛、鞋尖留边。
只有明确要建筑大远景时，另选 `spiral-stair-scale`（默认12%），不能同时承诺细微表情。

对实际图按 `review-plan.json` 逐项记录，未观察的项留 `unknown`。
人物实际尺度超出当前规定的容差时，尺度项记失败；其他项通过不能替代此项验收。
CLI 的参数校验通过，只说明规格合法，不是生成结果已经满足规格。
