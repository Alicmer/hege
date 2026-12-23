# hege

![合格示例的 hege 报告卡](docs/report-card-pass.png)

**hege** 是一个在本地运行的代码质量门禁。名字取自「合格」。

现在越来越多的代码由 AI 生成。需要自动判断的是：这段代码是否合格。hege 用可复现的本地检查回答这个问题，并且不需要付费 API。

English documentation: [README.md](README.md)。调研笔记：[docs/survey.md](docs/survey.md)。

不合格示例的报告卡见 [docs/report-card-fail.png](docs/report-card-fail.png)。

## 「合格」是什么意思

一个文件或目录同时满足下面三条，才判定为合格：

1. 被检查的文件都能解析。
2. 没有 **critical** 或 **error** 级别的问题。
3. 分数不低于最低分（默认 **75** / 100）。

分数从 100 起扣：

| 级别 | 扣分 |
| --- | ---: |
| critical | 30 |
| error | 16 |
| warning | 2 |
| info | 1 |

合格是质量门禁。通过检查之后，仍需要测试或人工确认程序做对了事。请阅读报告里的原因。

## 检查内容

- Python、JavaScript、TypeScript 的语法 / 解析
- 未使用的导入
- `TODO`、`FIXME`、`... existing code ...` 这类占位残留
- 未定义的名字，以及明显不存在的标准库或 JavaScript API
- 常见 I/O 和解析调用缺少错误处理
- 吞掉异常（`except: pass`、空的 `catch`）
- 不安全默认值：`eval`、`pickle`、不安全的 YAML 加载、`verify=False`、shell 执行、硬编码密钥
- 圈复杂度、嵌套深度、过长函数
- 粘贴进源码的许可证文本，以及 copyleft SPDX 标记
- 测试：默认只发现测试文件；加上 `--run-tests` 才会执行

默认情况下，hege 只解析被检查的代码。语法编译就是冒烟检查。执行测试会运行项目代码，因此只对你信任的代码使用 `--run-tests`。

## 安装

需要 Python 3.10 或更新版本。检查 JavaScript / TypeScript 语法需要 Node.js 22 或更新版本。

```bash
pip install -e .
```

也可以直接运行：

```bash
python -m hege samples/acceptable.py
```

## 用法

```bash
hege samples/acceptable.py
hege samples/bad_ai_style.py
hege path/to/project --json
hege path/to/project --min-score 80
hege path/to/project --run-tests
```

生成可分享的报告卡（SVG、PNG、单文件 HTML 和 Markdown）：

```bash
hege report samples/acceptable.py --out hege-report
hege report samples/bad_ai_style.py --out hege-report
```

`hege report` 会把 Markdown 摘要打印到标准输出，便于贴进 Pull Request 评论。同时写出：

| 文件 | 内容 |
| --- | --- |
| `hege-report.svg` | 报告卡图片 |
| `hege-report.png` | 同一张卡的 PNG |
| `hege-report.html` | 单文件 HTML 报告 |
| `hege-report.md` | Markdown 摘要 |

报告卡展示合格 / 不合格、0–100 分、按类别分组的问题（占位残留、吞掉异常、虚构依赖、硬编码密钥等），以及文件列表。

退出码：

| 代码 | 含义 |
| ---: | --- |
| 0 | 合格 |
| 1 | 不合格 |
| 2 | 路径不存在，或命令无法运行 |

作为库使用：

```python
from hege import check_path

report = check_path("samples/acceptable.py")
print(report.passed, report.score, report.reasons)
```

## Agent Skill

编程助手可以在宣布完成之前，用 [SKILL.md](SKILL.md) 做自检。

1. 让助手能读到 `SKILL.md`。仓库里还有一份副本：`.cursor/skills/hege/SKILL.md`。
2. 改过 Python、JavaScript 或 TypeScript 之后，运行 `hege report <path>`。
3. 如果结果是不合格，先修掉阻断问题，再重新生成报告。
4. 在最终回复里附上 Markdown 摘要和报告卡。
5. 除非用户要求执行测试，并且代码可信，否则不要加 `--run-tests`。

在 hege 仍判定不合格时，不要宣布工作已经完成，除非用户明确接受剩余问题。

## GitHub Action

示例工作流在 [examples/github-action/hege.yml](examples/github-action/hege.yml)。它会在 Pull Request 上运行 hege，上传报告卡，并把 Markdown 摘要评论到 PR 上。

```bash
mkdir -p .github/workflows
cp examples/github-action/hege.yml .github/workflows/hege.yml
```

该任务需要 `pull-requests: write` 才能发表评论。默认只解析代码，不会执行被检查的项目。说明见 [examples/github-action/README.md](examples/github-action/README.md)。

## 示例

| 文件 | 预期结果 |
| --- | --- |
| `samples/acceptable.py` | 合格 |
| `samples/bad_ai_style.py` | 不合格 |
| `samples/acceptable.js` | 合格 |
| `samples/bad_ai_style.js` | 不合格 |
| `samples/acceptable.ts` | 合格 |

已提交的报告卡：

- 合格：[docs/report-card-pass.png](docs/report-card-pass.png)、[docs/report-card-pass.svg](docs/report-card-pass.svg)
- 不合格：[docs/report-card-fail.png](docs/report-card-fail.png)、[docs/report-card-fail.svg](docs/report-card-fail.svg)

```bash
python -m unittest discover -s tests -v
```

## 局限

- hege 判断的是质量。代码由谁写成，不在它的判断范围内。
- 通过分数表示这道门禁通过了。正确性、完整性和是否适合某个产品，仍需要测试和审查。
- 幻觉 API 检查针对 Python 标准库，以及一组常见的 JavaScript 误用。当前环境里没有安装的第三方包，会报告为无法解析的导入。
- TypeScript 会先去掉类型再做语法检查。完整类型检查是另一步。
- 许可证检查寻找粘贴的许可证文本和 SPDX 标记。完整的许可证审计请使用 ScanCode 或法律审查。
- `--run-tests` 会执行代码，只应对你信任的代码使用。
- 这些检查是启发式的，可能误报，也可能漏报。
- PNG 会优先使用本机已有的 SVG 光栅化工具；没有这些工具时，使用内置的回退绘制。

## 调研

写这个工具之前，查阅过的公开 GitHub 项目、它们各自检查什么，以及 hege 要补上的缺口，都记在 [docs/survey.md](docs/survey.md)。

## 许可证

MIT。见 [LICENSE](LICENSE)。
