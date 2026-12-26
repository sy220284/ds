# 逐镜人物可见性

系列人物资料与本镜入画内容分开控制。SceneSpec、身份档案、参考绑定和所有锁继续保存完整人物；编译器只对**本镜提示词**做明确范围投影。新版统一输出遵守同一规则，旧样式参数兼容但不再改变新结果。

## 整个人物出画

```json
{
  "framing": {
    "status": "specified",
    "value": {
      "description": "空站台建立镜头",
      "excluded": ["subject:a"]
    }
  }
}
```

`subject:a` 整人出画，提示词不再输出 a 的外貌、衣装、表情、姿态、身份档案和动作块。支持 `subjects.a`，旧单主体别名用 `character` 或 `subject:main`。嵌套的 `framing.value.controls.excluded` 同样识别。保留在画内人物明确看向画外 a 的视线目标，不为 a 新增人物描写。

`visible` 仍为**必须入画**清单，不是“只显示这些”的白名单。仅写 `visible:["subjects.a.left_hand"]` 不会删除脸部或其他人物。 编译时，列表里的明确人物部位标识会转成所属人物的可读称呼，例如“蓝衣旅人的左手”；原始字段与自由文本保留不变。

## 局部镜头

```json
{
  "framing": {
    "status": "specified",
    "value": {
      "description": "手握信件与袖口的细节镜头",
      "subject_visibility": {
        "a": {
          "mode": "partial",
          "parts": ["hands", "cuffs"],
          "include_fields": ["clothing_detail"]
        }
      }
    }
  }
}
```

- `mode:partial` 明确“本镜仅显示这些部位”；`parts` 必填。选值通过 `ds schema --json` 的 `frame_visibility.parts` 查看。
- `hands` 保留手势、适用肤色/肤质；`eyes` 保留眼型、虹膜、眼睑与视线；`cuffs` 保留结构化服装中区域明确为袖口的条目。
- 广义 `appearance`、`clothing`、`pose`、`action` 可能包含画外部位，partial 默认不投送这些整段文字。不会从一句话中猜测提取一半。
- `include_fields` 显式追加当前人物的属性名，并原样保留该字段全文。例如确认 `clothing_detail` 整段仅写袖口后才选择它。不能填写另一人物字段或全局字段路径。
- 单侧 `left_hand` 保留结构化 blocking 中的左手接触，不自动保留双手的整段手势。需要作者明确的单侧文字时，可选择 `include_fields:["hand_gesture"]`。
- 部位组与子部位一致校验：`hands` 包含左右手；明确写了左右手也满足 `visible:subjects.a.hands`。若只露左手，不能同时排除双手；排除面部也不能再要求左眼入画。左右单侧不会互相替代。 双耳支持 `ears/left_ear/right_ear`，单侧精细耳饰不能用另一侧可见充当载体证明；明确出画的旧精细耳饰只在本镜投影省略。新选眼神、眼睑、局部动态等已确认可见端点全部出画的素材会被拒绝，未知景别不是出画证明。
- `interaction.gaze_targets` 中明确的视线目标按注视者是否保留眼部投送；画内人物看向画外人物仍保留目标。跨人物的整段动作描述不随之保留，也不会补出画外人物的外貌。
- `mode:full` 表示本镜正常使用人物描述，不强制全身景别；`mode:offscreen` 表示整人出画。

越肩双人镜头可设 a 为 `partial/shoulders`、b 为 `full`，各自作用于自己的字段，不交换身份。

## 不改变作者资料

编译结果中的 `scene` 与 `sections` 保持完整；`frame_projection.omitted` 逐项列出没有投送本镜的内容。省略不解除锁，也不删除资料。下一镜从系列基准重新读取范围，不继承上一镜出画状态。

全局自由文本（`goal`、`scene`、`composition`、`camera.angle` 等）仍原样保留。例如原稿写“在人物左前侧平视”而本镜改为空站台，需要作者同步调整这段全局描述；编译器不猜测作者是否还要保留原机位。扩展布局的“保留锚点”和明确出画冲突继续报错，需同步调整布局。

整人出画又要求其手入画、未声明人物、无效部位、跨人物 `include_fields` 都会在校验阶段失败，不输出半成品提示词。没有声明本功能时，原有三种投影保持不变。
