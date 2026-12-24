# 测试覆盖、依赖和例子门禁

这套门禁仅证明离线规格/CLI 的已执行路径，不是成图质量证据。安装 `.[review,dev]` 才需要 Pillow、pyflakes 和 coverage.py；正常 CLI 没有新增运行时依赖。

## 覆盖数据不是测试点名数量

CI 在 Python 3.14.x 启用 coverage.py 的 statement（可执行行）与 branch 两套独立计数。配置使用 `patch = ["subprocess"]`、独立数据文件、显式 `coverage combine`，包含实际 `python -m ds` 子进程；源码和已安装的同版本包路径映射到同一文件。不能用覆盖工具报告的**综合**百分比冒充两项独立指标。

先运行一个**只启动真实已安装 CLI、不导入 ds 的父脚本**，在临时目录中检查 version、help、method schema、assets show。合并后的数据须包含 CLI、methods、assets 的执行行及分支，否则门禁失败（例如 coverage 仅放在 PYTHONPATH 而未正确安装，可能无法自动测子进程）。再运行全量 unittest（包含例子工作流），合并全部原始数据。CI 上传覆盖 JSON、文本报告、独立统计和依赖/导入报告；仅合成样例、源代码覆盖数据，不包含参考照片或成图。

本地复现（POSIX，使用安装了开发依赖的 Python 3.14 环境）：

```sh
python -m pip install ".[review,dev]"
mkdir -p coverage-artifacts
tmpdir=$(mktemp -d)
export COVERAGE_RCFILE="$PWD/pyproject.toml"
export COVERAGE_FILE="$tmpdir/.coverage"
python -m coverage run tools/quality_cli_smoke.py
python -m coverage combine
python -m coverage json -o coverage-artifacts/installed-cli.json
python tools/quality_coverage.py coverage-artifacts/installed-cli.json --cli-proof
python -m coverage run -m unittest discover -s tests
python -m coverage combine --append
python -m coverage json -o coverage-artifacts/coverage.json
python -m coverage report > coverage-artifacts/coverage.txt
python tools/quality_coverage.py coverage-artifacts/coverage.json --baseline docs/coverage-baseline.json
```

`docs/coverage-baseline.json` 保存真实测量版本、测试范围、覆盖工具版本与未四舍五入的分子/分母。基线 89f5d8b 的 1600 项测试全部通过：执行行 16,438 / 17,630（93.24%），分支 7,814 / 8,936（87.44%），95 个 package 文件，含真实 CLI 子进程。此基线未计入本次新增例子工作流及已安装 CLI 独立证明。首次与整合后的 CI 统一命令收集比较证据；不同测试范围（例如新增完整示例工作流）和不同代码分母不能直接宣称升降是质量变化。该批 CI 暂报告差值而非武断设百分比。后续对同一测量范围、经验证绿灯的整合版本确认新基线后，加 `--ratchet` 封住两项比率的回退（按整数分数比较，不读舍入后的显示值）。行为回归始终是阻断项；不得靠改统计范围来过门禁。

## 依赖与导入

```sh
python tools/quality_imports.py --smoke
```

AST 静态检查全部 package modules（含数据包的 init），区分模块/类顶层的 eager import、函数内局部 import、常规 `TYPE_CHECKING` 分支。**禁止 eager 循环与新增非 CLI 模块反向依赖 CLI 的边**（已有例外在 `docs/import-baseline.json`，实际消除后收紧）。全位置运行时 *可能* 的 SCC 是诊断，不是实际初始化调用链；登记原有环，新增/扩大的局部环应评审，而不是机械搬空所有延迟导入。AST 不能推断任意动态 importlib；因此再逐个用新的 Python 进程导入所有模块，并按固定 seed 多次混序导入，核对真实初始化错误。导入报告不作为行为覆盖率（避免仅 import 增加覆盖数字）。

## 示例清单

`docs/examples-manifest.json` 枚举原有全部 33 个文件（28 JSON，另 Python/demo 和合成 Markdown 资料），声明：

- `path` 是仓库内相对路径，`kind` 是实际用途；`requires` 列出同工作流已有输入。
- `expected` 说明该文件应实现的状态，`workflow` 指向可执行步骤。
- 10 个完整 SceneSpec 先 `validate --strict`，再 `compile --delivery --require-coordination`。3 个示例基底**应当**在严格模式因缺少字段失败，之后运行实际 preset/template 应用并通过交付。简报、beats、options、patch、bindings 和 plan 走各自入口，而非伪装成 SceneSpec。
- 工作流步骤使用参数数组而非 shell，检查真实退出码及实际请求的字段值/选择，不能把原样返回的合法旧场景算作编辑成功。变体同时检查选择域、唯一值组合、非基准及每个候选的严格 CLI 校验；系列逐镜核对 ID、目标、已指定变化和交接状态；在独立临时目录传递中间结果。模板/素材选择有明确参数；合成 Markdown 通过 ZIP 导入和检索/回查验证。外部生成不在此例子门禁内。

添加示例时需同时补清单和实际可执行步骤，不允许仅列路径而跳过文件的入口。保持旧的示例路径。单独运行：

```sh
python -m unittest discover -s tests -p test_example_manifest.py
```
