# ds｜画面规格命令行

将作者提供的内容转为有构图、光影与空间关系的画面规格和提示词。ds 离线运行，不调用生图服务，也不能替代真实成图的审美判断。

## 开始使用

需要 Python 3.14.x，在仓库根目录直接运行，无须登录或安装核心依赖。

```sh
python -m ds start
```

如需安装命令行，且本机已安装 setuptools 和 wheel：

```sh
python -m pip install --no-index --no-deps --no-build-isolation .
```

安装后用 `ds` 替换 `python -m ds`。

## 第一次创作

**1. 描述画面。** 用自然语言写人物、行动、环境和明确要求；衣装等重要细节可以一并说明。

```sh
python -m ds create "雨后玻璃屋顶折射冷暖光，人物在近处回望" --count 3 --out candidates.json
```

**2. 选一个候选。** 检查候选的画面设计与待确认事项，按实际序号选择。

```sh
python -m ds choose candidates.json --number 1 --out scene.json
```

若显示待确认，先核对原文，有误先修订。仅在确实接受原文时执行：

```sh
python -m ds confirm-intent scene.json --accept-prose --out confirmed.json
```

此后都使用最新选定的场景（这里可能是 confirmed.json）。

**3. 导出最终提示词。**

```sh
python -m ds compile scene.json --out handoff.json
```

回执中的 `prompt` 供外部生图使用；有精确布局要求时还应使用回执中的相应结构。直接 `compile scene.json` 仅是规格预览，不是最终交付。严格导出失败不会保存文件，先处理报告中的实际问题。`--out` 不覆盖原文件。

**4. 外部成图后，可选复查。** 如需实际图像文件核验，先安装可选依赖：

```sh
python -m pip install ".[review]"
python -m ds frame-review scene.json --handoff handoff.json --artifact-image actual.png --json > review-plan.json
```

使用实际图片、最新规格及回执，按清单记录真实观察；再加 `--observed observations.json --strict-production` 复查。CLI 核对文件与观察证据，不自主观看图片。

## 默认值与按需精修

- 默认画幅 9:16；明确画幅优先。创作入口不自动指定年龄、发型、姿态、服装或道具；未知内容原文保留，不凭有限词表阻断。
- 人物、衣装、动作和环境由作者或智能体提供。设计建议仅补未指定的画面关系。
- 想调整构图时使用 `ds recommend scene.json --atlas --out recommendations.json`，按报告给出的可执行指令选择或补齐条件。
- 视觉方向：`ds style-preset list` 查看统一目录；`ds style-preset apply --brief "简报" --preset ID` 或应用到已有规格，无需绑定场景对象。专业几何选值使用 `recommend` 和 `method`。
- 多人、静物和场景同样使用 `ds create "原文"`。智能体可用 `ds create --brief brief.json --out candidates.json` 输入开放结构化简报（`profile`、`goal`、`fields`，明确主体时添加 `subjects`）。

## 更多信息

- [完整命令参考](docs/usage-reference.md) · [完整实操教程](docs/first-task.md)
- [一句话创作与纠偏](docs/create.md) · [自适应构图](docs/intent-driven-composition.md)
- [全部命令](docs/usage-reference.md)或运行 `python -m ds --help`；智能体用 `ds start --json` 获取结构化教程。
- [真实成图对照](evaluation/blind-review/README.md)：第一轮 4 胜 2 负、138∶137，尚不能证明成图质量稳定提升。

## 许可协议

自有代码采用 [MIT-NC（MIT No Claude）](LICENSE)：在 MIT 基础条款之外禁止 Claude 及 Anthropic 运营的模型、代理、集成与服务使用。此前已授予的权利及第三方独立许可不变。
