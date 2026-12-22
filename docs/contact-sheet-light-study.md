# 单人肖像布光组图：六张独立画面与可选六格排版

先用同一份单人底稿规划六张独立图，再按镜头编号为已有图规划一张对照页。每张的提示词只对应一个画面；组图不是一次生图提示词，也不替换六张原图。

## 一、只更换布光

`build_light_study(scene)` 接受合法的单人肖像 SceneSpec。选择中性场景、近正面机位，确保眼窝、鼻影、双颊与发际可见。不要在场景、目标或风格文字里另写固定光线。底稿可以省略 `production.delivery`；如已声明，须是 `{"count": 1, "independent": true}`，原有尺寸、文件格式和其他交付要求会保留。

六条规格共用人物外貌、发型、服装、姿态、取景、画幅、相机与参考绑定。工具只替换 `fields.light`，并在需要时补上单图交付声明。亮度基准、主灯尺寸、柔光附件、色温与低强度补光共用；主灯方位、仰角和影调目标按镜头改变。工具会拒绝已锁定的布光和独立光线参考，以免两套光线同时有效。

以下位置使用默认的两列三行排版；选择三列两行时，镜头顺序仍相同。

| 页内位置 | `shot_id` | 光型 | 对照点 |
| --- | --- | --- | --- |
| 1 行 1 列 | `front-soft` | 正面柔光 | 两颊明度接近，鼻影较浅 |
| 1 行 2 列 | `loop` | 环形鼻影光 | 鼻翼短影与颊影分离 |
| 2 行 1 列 | `rembrandt` | 伦勃朗光 | 暗侧眼下保留小块三角亮面 |
| 2 行 2 列 | `split` | 分割光 | 鼻梁附近形成半脸明暗交界 |
| 3 行 1 列 | `butterfly` | 蝴蝶光 | 鼻下阴影靠中心且近似对称 |
| 3 行 2 列 | `rim` | 逆向轮廓光 | 发丝与肩缘出现窄亮边 |

每条 `shots` 记录包含 `shot_id`、`label`、完整 `scene`、编译后的单图 `prompt`、单图 `manifest` 和规格检查 `issues`。首轮预算是六张计划图，本工具实际生成 0 张、模型调用 0 次。有真实生成需要时，发送每条提示词和一致的身份/构图参考，另外固定可控制的模型版本、配置与种子。

## 二、用 shot_id 绑定排版

`plan_contact_sheet(images, aspect_ratio=study["source_aspect_ratio"])` 需要一个恰有六个镜头 ID 的映射。每一项填写 `id`（该张图的不重复标识）、`width_px`、`height_px`、`frame_count: 1`、`independent: true`。键的输入顺序不影响位置。不要把一张已拼好的图拆成六个 ID；这里需要六张原始独立图的元数据。

宽高比必须与底稿取景完全一致。尺寸不同时，格子使用最小来源图的尺寸，其余图等比缩小；没有裁切、拉伸或放大。结果只是排版坐标：`layout` 是对照页宽高、外边距和格距，`slots` 记录对照页中每个来源的位置。行列从 1 起算，`box_px` 是页内左上坐标系的 `[x, y, 宽, 高]`，单位为像素。光型标题随条目保留，不写进单图。无效输入抛出 `ContactSheetError`；调用方可读取 `code`、`path` 和可选的 `details`。

`layout` 使用“列数 x 行数”：默认 `"2x3"`（两列三行），也可明确选择 `"3x2"`（三列两行）。两种布局都保持六张独立单帧图，按先从左到右、再从上到下的顺序排列；布局不改变单图的画幅、内容或镜头次序。`aspect_ratio` / CLI `--ratio` 始终指每张来源图的宽高比，不是整页宽高比。其他布局字符串或非字符串值会报 `CONTACT_SHEET_LAYOUT`。

默认外边距 32 px、格距 16 px。排版和 PNG 组装均可传入 `margin_px=0, gap_px=0` 得到无缝版；两项各接受 0 至 4096 的整数像素。六张方图无缝排成两列三行时，整页为 2:3；排成三列两行时，整页为 3:2。例如六张 512×512 原图可分别得到 1024×1536 或 1536×1024 的页面。非方形原图仍保留原比例，整页比例随之变化。

实际图片仍需另行核对：是否确为独立图、人物和裁切是否保持、六种影调是否可读、有没有重复成图。这两个函数只检查作者填入的规格和元数据，不读图片、不查文件、不合成页面。

## 从仓库根目录离线试跑

```sh
python - <<'PY'
import json
from pathlib import Path
from ds.contact_sheet import build_light_study, plan_contact_sheet

scene = json.loads(Path("examples/one-factor/synthetic-studio.json").read_text(encoding="utf-8"))
scene["goal"] = "虚构人物固定正面姿态，比较面部影调。"
for path, value in {
    "scene": "中性灰背景的虚构影棚",
    "composition": "脸在画幅中线，保留头发与双肩",
    "framing": "肩上近景，两侧眼睛与脸颊入画",
    "aspect_ratio": "4:5",
    "light": "中性柔光底稿",
    "subjects.a.pose": "坐直，脸朝镜头",
    "subjects.a.gaze": "看向镜头",
}.items():
    scene["fields"][path]["value"] = value

study = build_light_study(scene)
images = {
    shot["shot_id"]: {
        "id": f"synthetic-image-{i}", "width_px": 800, "height_px": 1000,
        "frame_count": 1, "independent": True,
    }
    for i, shot in enumerate(reversed(study["shots"]), start=1)
}
sheet = plan_contact_sheet(images, aspect_ratio=study["source_aspect_ratio"])
print([(tile["shot_id"], tile["row"], tile["column"]) for tile in sheet["slots"]])
PY
```

示例里的图片记录是合成数字，不需要也不会创建图片。

## 创意示例：同一个人、同一座灯塔

这组是灯塔主题习作，不是单变量实验，页内次序也不是时间线。[合成底稿](lighthouse-contact-sheet-base.json)锁定人物、发型、服装、构图、裁切、画幅和机位；[六镜计划](lighthouse-contact-sheet-beats.json)只允许布光、场景、时段、姿态和视线变化。按页从左到右、从上到下依次为：

| 第一列 | 第二列 |
| --- | --- |
| 正面柔光 `front-soft` | 分割光 `split` |
| 逆向轮廓光 `rim` | 朝画面右的侧脸剪影 `right-profile-silhouette` |
| 格栅条光 `slatted-stripes` | 提灯上照 `lantern-uplight` |

用已有入口离线编译六条独立提示词：

```sh
python -m ds series-plan docs/lighthouse-contact-sheet-base.json \
  --beats docs/lighthouse-contact-sheet-beats.json --delivery --json
```

为这组排版时，沿用返回的 `shots` 中 `id` 的顺序，不按文件名排序：

```python
order = [shot["id"] for shot in series["shots"]]
sheet = plan_contact_sheet(images, aspect_ratio="1:1", shot_order=order, margin_px=0, gap_px=0)
```

其中 `series` 是已解析的编译结果，`images` 是按这六个 ID 提供的已有图元数据。`shot_order` 也可用于其他六镜题材，恰需六个不重复的有效 ID；传入后使用自定顺序，不套用经典布光的光型标题。

## 可选：把六张本地原图组装成 PNG

只有准备实际对照页时才提供文件路径。调用 `assemble_contact_sheet(images, image_paths, output, aspect_ratio=..., shot_order=..., layout="3x2")`，其中 `image_paths` 是同一批六个 `shot_id` 到本地文件路径的映射，`output` 是尚不存在的 `.png` 路径；未传 `shot_order` 时仍使用经典布光顺序，未传 `layout` 时仍为两列三行。此入口需要可选的 Pillow，单纯的排版规划无需安装。

组装时核对六个文件各自的实际宽高和帧数，拒绝复用同一文件、未应用的旋转标记、非 RGB/RGBA 或不一致的色彩标记。来源支持 PNG、JPEG、WebP；读图时保持原像素通道与共同的色彩标记。摆放整图，只有尺寸不同才按比例最近邻缩小，不增加新颜色、不裁切、不套滤镜；原图始终不变。单张来源和对照页分别有 9600 万像素的上限；超过上限仍可只规划坐标。成功时一次性写出新 PNG，不覆盖现有文件，也不上传内容。实图身份、实际构图一致性和光型表现仍需要目视验收。

用命令行离线拼图：`ds contact-sheet IMAGES.json --ratio W:H --files PATHS.json --output new-sheet.png`。路径表以镜头 ID 为键；若用了自定义排版，用 `--order` 明写六个 ID。不提供 `--files` 和 `--output` 时只计算坐标。

复刻无缝参考图时加 `--margin 0 --gap 0`。横向三列两行示例：

```sh
python -m ds contact-sheet IMAGES.json --ratio 1:1 --layout 3x2 \
  --files PATHS.json --output new-landscape-sheet.png --margin 0 --gap 0 --json
```

六张方形原图将得到 3:2 页面；改为 `--layout 2x3` 或省略该参数，保持原来的两列三行。`plan_contact_sheet(..., layout="3x2")` 使用同一布局规则，无需打开图片或安装 Pillow。改变拼版布局不会把主题习作变成单变量实验，具体比较哪些维度仍由各镜头规格决定。
