# 视觉方向

视觉方向只描述构图意图、光色、质感与表现媒介。固定内容组合与需要预先绑定人物、动作、道具的第二套风格入口已退役。没有已有窗户时也可选择柔侧光，不假设窗户存在。

```sh
ds style-preset list --json
ds style-preset show soft-side-light --json
ds style-preset apply --brief '女生在车站蹲身系鞋带' --preset soft-side-light --json
ds style-preset apply scene.json --preset soft-side-light --json
```

目录与 `directions` 共用一份视觉定义。更细的构图关系、具体镜头、光源与数值由 `recommend` 和 `method` 选择；真实结构证据和明确作者锁仍须保留。方向应用输出统一的专业提示词，不生成图片，也不声称实际成图效果。
