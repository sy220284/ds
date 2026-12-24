# 相机观感参考（不是相机仿真）

相机观感是一组**独立、可选的影调与调色意图**，归属 SceneSpec 的既有 `grading` 维度。
它与构图风格、实际焦距/感光区/景深、主体身份、场景布光、天气及素材固有色不同。
没有选择就没有相机观感，原有编译/默认人物配置不变。
选择后仍不调用相机、RAW 解码器、LUT、外部图片生成器或后期处理器，不保证成图达到同厂商效果。

## 相机观感组合

| 方法 ID | 可调的初始意图 | 厂商参考来源 |
|---|---|---|
| `ds-camera-look-neutral-baseline` | 所有 DS 观感档为 0；不施加额外相机风格，保留现有影调 | DS 原创中性对照 |
| `ds-camera-look-canon-portrait` | 略柔反差，高光与暗部过渡、轻柔的可见局部肤质；原肤色和结构不变 | [Canon EOS 5D Mark II Picture Style](https://support.usa.canon.com/kb/s/article/ART167865) |
| `ds-camera-look-canon-neutral` | 克制的反差及彩度，保留可编辑层次 | [Canon EOS 5D Mark II Picture Style](https://support.usa.canon.com/kb/s/article/ART167865) |
| `ds-camera-look-nikon-flat` | 较低反差，高光和暗部过渡较完整；不是扩大真实动态范围 | [Nikon D850 Picture Controls](https://onlinemanual.nikonimglib.com/d850/en/13_image_enhancement_01.html) |
| `ds-camera-look-nikon-portrait` | 中性轮廓与圆润亮暗转折，保留指定皮肤微纹理 | [Nikon D850 Picture Controls](https://onlinemanual.nikonimglib.com/d850/en/13_image_enhancement_01.html) |
| `ds-camera-look-pentax-bright` | 在已有色板允许的范围内，较鲜明反差和相对明净中间调；不换天气/天空色与固有色 | [Pentax Custom Image](https://www.ricoh-imaging.co.jp/english/products/custom_image/index.html)、[K-1](https://www.ricoh-imaging.co.jp/english/products/k-1/feature/06.html) |
| `ds-camera-look-pentax-muted` | 收敛成像彩度与反差，保持轮廓和材质区别 | [Pentax Custom Image 调整](https://www.ricoh-imaging.co.jp/english/products/custom_image/parameter/index.html)、[K-1](https://www.ricoh-imaging.co.jp/english/products/k-1/feature/06.html) |

所有参数是 DS 独立设计的有界整数意图档 `-2..2`，**不是厂商参数刻度、实验测得的精确曲线、曝光档、色温或图像像素指标**。
0 意为沿用作者已有观感；正负只指中间调、反差、彩度、高光/暗部层次保留、轮廓锐化感的方向；
已有固定配色（包括显式彩度）、固有色、灯光、天气和局部后期优先。
人像方法另外要求显式 `actor_a`（已有主体 ID）和 `skin_region`（face/neck/hands，原本显露的皮肤），
`skin_detail` 与原肤色、皮肤结构、既有痕迹、遮挡分离，不增人、不美白、不模糊身份主体。
实际成图应查看这些部位是否符合作者所需；未知可见性不由语言模型猜成画面事实。

## CLI 操作：仍走已有方法、参数推荐与原子组合

```sh
ds method list --query 相机观感 --json
ds method schema ds-camera-look-pentax-bright --json
ds method render ds-camera-look-nikon-flat --json
ds recommend SCENE.json --method ds-camera-look-canon-neutral --json
ds method apply SCENE.json ds-camera-look-canon-neutral --params PARAMS.json --json
```

例如 Nikon Portrait 的 PARAMS.json 需要明确已有 a 主体的具体肤质区域：

```json
{"actor_a":"a","skin_region":"face","skin_detail":0,"highlight":1}
```

用 `recommend --method ... --params PARAMS.json` 检查绑定、上下文和锁；
将确定的 `recommended.parameters` 用同一 `method apply` 回放。组合时用 existing `ds recommend ... --selections`，
和 `ds method compose ... --selections`，不需要另一个 solver。
非摄影媒介、明确整幅灰阶（非零彩度或彩色厂家参考）、明确不可见肤质区域不适用；
没有充分绑定依据或已有不可无损覆盖的整幅 grading 时不报 ready。

`fields.grading.value.camera_look` 存储 {method, parameters} 的完整已校验选择，编译照单投影视觉文字，
模型提示不包含厂家、版本、来源 URL、方法 ID 或未授权的真实 RAW 配置。额外 `grain` 可以独立保存；
既有其他 grading 不是可以被覆盖的空白：需要明确处理（例如先 revise 当前 grading；锁仍有效），而不是叠写两套相反影调。
`ds-aesthetic-grain-halation` 如明确作为独立成像痕迹，可在已有相机观感后用 `--append` 或组合追加；
明确不同的既有 grain 需要复核，不能静默替换。单独给出的 `{"grain":"..."}` 仍可与同一相机观感合并。
对应的 camera-look 结构不能降级为 composition plan 的一条普通文字层；用户可使用普通构图方法控制几何，
再独立应用影调。与只控制几何/焦点/材质的风格方案可一起用；
当另一风格方案已经明确占用整幅 grading（如另一个完整影调或彩色处理），组合应返回需复核/冲突而不是覆盖。
如原 `post` 已明确声明整幅反差/彩度的相反调整或直接禁止某调整，已知的精确短句（例如
全幅 scope 的“降低饱和度”，或“极强全画面反差和浓重暗部，严禁收敛反差”）与非零观感档相反时需要先复核，
不能以新观感覆盖旧后期。仅识别直接独立、未引用的受控短句和明确整幅 scope；不是任意自然语言的语义解析器，
局部后期/独立颗粒、0档或不相反的调整不因此被拒绝。已有显式非摄影媒介、确切整幅黑白冲突、
选定且明确不入画的肤质区域属于已知不可用，应直接禁用候选，而不浪费有界参数检索。
该保留规则不声称从自由文案判断所有审美或物理冲突。

## 真实相机 RAW 的外部处理（目前仅设计边界）

Darktable 的 camera-specific styles 主要以相机内 JPEG 观感为参考的显影编辑起点；
RawTherapee 的 DCP/相机输入 ICC 是依 RAW native RGB、精确机型和配置版本选择的转换，
某些 DCP 另带独立的 tone curve 与 creative LookTable。参见
[Darktable styles 文档](https://docs.darktable.org/usermanual/5.6/en/module-reference/utility-modules/lighttable/styles/)、
[RawTherapee 色彩管理文档](https://rawpedia.pixls.us/color_management/)。
前期只读实测对 Canon EOS 5D、Nikon D700 的两份 CC0 真实 RAW
分别运行匹配配置，表明校准与创意曲线/色表的变化不同；不代表 D850、K-1 等本页参考已精确复刻。
未来若接已有真实 RAW，显式外部 adapter 需要识别实际文件色域/相机/版本、许可和 profile 匹配，
区分 RAW 校准与创意观感；不得将相机 RAW 输入 ICC/DCP 施加于已编码的 sRGB 生图。
本目录不包含厂商曲线、二进制、LUT、第三方配置或渲染模型。

验证仅是规格层：实际 CLI 推荐、回放、严格协调编译、边界与兼容性测试；未对本次七项进行真实生图，不保证审美效果。
