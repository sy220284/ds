# 单人肖像布光对照：六条独立提示词

从同一份单人底稿分别编译六种布光。每条提示词只对应一张单图，ds 不生成或拼接图片。

## 只更换布光

`light-study SCENE --json`（Python: `ds.light_study.build_light_study(scene)`）接受合法的单人肖像 SceneSpec。选择中性场景、近正面机位，确保眼窝、鼻影、双颊与发际可见。不要在场景、目标或风格文字里另写固定光线。底稿可以省略 `production.delivery`；如已声明，须是 `{"count": 1, "independent": true}`，原有尺寸、文件格式和其他交付要求会保留。

`detail_level: core` 的合法底稿可以省略可选 `fields.light`，工具为各独立规格填入本轮布光，
不会反写底稿或补齐无关字段。已有布光锁、固定光线参考与单图交付限制仍然有效。

六条独立规格共用人物外貌、发型、服装、姿态、取景、画幅、相机与参考绑定。工具只替换 `fields.light`，并在需要时补上单图交付声明。亮度基准、主灯尺寸、柔光附件、色温与低强度补光共用；主灯方位、仰角和影调目标按镜头改变。工具会拒绝已锁定的布光和独立光线参考，以免两套光线同时有效。

| 对照顺序 | `shot_id` | 光型 | 对照点 |
| --- | --- | --- | --- |
| 1 | `front-soft` | 正面柔光 | 两颊明度接近，鼻影较浅 |
| 2 | `loop` | 环形鼻影光 | 鼻翼短影与颊影分离 |
| 3 | `rembrandt` | 伦勃朗光 | 暗侧眼下保留小块三角亮面 |
| 4 | `split` | 分割光 | 鼻梁附近形成半脸明暗交界 |
| 5 | `butterfly` | 蝴蝶光 | 鼻下阴影靠中心且近似对称 |
| 6 | `rim` | 逆向轮廓光 | 发丝与肩缘出现窄亮边 |

每条 `shots` 记录包含 `shot_id`、`label`、完整 `scene`、编译后的单图 `prompt`、单图 `manifest` 和规格检查 `issues`。首轮预算是六张计划图，本工具实际生成 0 张、模型调用 0 次。有真实生成需要时，发送每条提示词和一致的身份/构图参考，另外固定可控制的模型版本、配置与种子。

## 灯塔主题：逐镜设计

[合成底稿](lighthouse-series-base.json)锁定人物、发型、服装、构图、取景、画幅和机位。[六镜计划](lighthouse-series-beats.json)允许显式改变场景、时段、姿态、视线与布光。这是主题习作，不是单变量实验；镜头次序用于查找，不要求按同一故事时间线排列。示例中六镜的作者目的已逐字审阅，故每镜附有与 `purpose` 完全相同的 `accept_prose`。自定义镜头时，先不加 `--delivery` 预览当前待确认原文，核对语义及规格后再为该镜填写对应的 `accept_prose`；不能借用示例确认，也不能用确认代替解决明确冲突。

```sh
python -m ds series-plan docs/lighthouse-series-base.json \
  --beats docs/lighthouse-series-beats.json --delivery --json > scene-plan.json
python -m ds series-review scene-plan.json --json
```

每条提示词交给出图工具单独生成。核对同一人物、构图或布光表现时，按各独立镜头 ID 填写[成图验收回执](series-artifact-review.md)。

## 只比较影调

使用 `python -m ds light-study SCENE --mode tonality --json` 生成高长调、中长调和低短调三份独立规格。可保留已锁定的布光和光线参考。每份规格会同步 `grading` 和构图计划中的全幅影调层，局部作用域保持原样。若影调或含全幅影调层的构图已锁定，需先明确修订底稿。普通布光对照仍要求光线可修改。
