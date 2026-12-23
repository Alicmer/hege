# hege

**hege** 是一个在本地运行的代码质量门禁。名字取自「合格」。

现在越来越多的代码由 AI 生成。需要自动判断的是：这段代码是否合格。hege 用可复现的本地检查回答这个问题，并且不需要付费 API。

English documentation: [README.md](README.md)。调研笔记：[docs/survey.md](docs/survey.md)。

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

## 示例

| 文件 | 预期结果 |
| --- | --- |
| `samples/acceptable.py` | 合格 |
| `samples/bad_ai_style.py` | 不合格 |
| `samples/acceptable.js` | 合格 |
| `samples/bad_ai_style.js` | 不合格 |
| `samples/acceptable.ts` | 合格 |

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

## 调研

写这个工具之前，查阅过的公开 GitHub 项目、它们各自检查什么，以及 hege 要补上的缺口，都记在 [docs/survey.md](docs/survey.md)。

## 许可证

MIT。见 [LICENSE](LICENSE)。
