# hege

**hege** is a local quality gate for source code. The name is the Chinese word **合格**: acceptable, fit to use.

AI tools now write a large share of everyday code. The useful question is whether that code is acceptable. hege answers with deterministic checks that run on your machine, without a paid API.

中文说明见 [README.zh-CN.md](README.zh-CN.md)。现有项目调研见 [docs/survey.md](docs/survey.md)。

## What “合格” means

A file or directory is acceptable when all of the following are true:

1. Every checked file parses.
2. There are no **critical** or **error** findings.
3. The score is at least the minimum (default **75** out of 100).

The score starts at 100. Each finding subtracts points:

| Severity | Points |
| --- | ---: |
| critical | 30 |
| error | 16 |
| warning | 2 |
| info | 1 |

合格 is a quality gate. A passing result still needs a human or a test suite to confirm the program does the right thing. Read the reasons.

## What it checks

- Syntax / parse for Python, JavaScript, and TypeScript
- Unused imports
- Placeholder leftovers such as `TODO`, `FIXME`, and `... existing code ...`
- Invented names and hallucinated standard-library or JavaScript APIs
- Missing error handling around common I/O and parse calls
- Swallowed exceptions (`except: pass`, empty `catch`)
- Insecure defaults: `eval`, `pickle`, unsafe YAML load, `verify=False`, shell execution, hardcoded secrets
- Cyclomatic complexity, nesting, and very long functions
- Pasted license text and copyleft SPDX markers
- Tests: discovered by default; executed only with `--run-tests`

By default hege only parses the code under review. Syntax compile is the smoke check. Running tests executes project code, so use `--run-tests` only on code you trust.

## Install

Python 3.10 or newer. Node.js 22 or newer is needed for JavaScript and TypeScript syntax checks.

```bash
pip install -e .
```

The `hege` script is installed into your Python scripts directory. You can also run:

```bash
python -m hege samples/acceptable.py
```

## Usage

```bash
hege samples/acceptable.py
hege samples/bad_ai_style.py
hege path/to/project --json
hege path/to/project --min-score 80
hege path/to/project --run-tests
```

Exit codes:

| Code | Meaning |
| ---: | --- |
| 0 | 合格 / pass |
| 1 | 不合格 / fail |
| 2 | The path does not exist or the command could not run |

Library use:

```python
from hege import check_path

report = check_path("samples/acceptable.py")
print(report.passed, report.score, report.reasons)
```

## Samples

| File | Expected result |
| --- | --- |
| `samples/acceptable.py` | pass |
| `samples/bad_ai_style.py` | fail |
| `samples/acceptable.js` | pass |
| `samples/bad_ai_style.js` | fail |
| `samples/acceptable.ts` | pass |

```bash
python -m unittest discover -s tests -v
```

## Limitations

- hege judges quality. Authorship is outside its scope.
- A passing score means the gate passed. Correctness, completeness, and product fit still need tests and review.
- Hallucinated APIs are checked against the Python standard library and a small set of common JavaScript mistakes. Third-party packages that are not installed are reported as unresolved imports.
- TypeScript is stripped and then syntax-checked. Full type checking is a separate step.
- License checks look for pasted license text and SPDX markers. Use ScanCode or a legal review for a complete license audit.
- `--run-tests` executes code. Use it only on code you trust.
- The checker is heuristic. False positives and false negatives are both possible.

## Survey

[docs/survey.md](docs/survey.md) lists the public GitHub projects inspected before this tool was written, what each one checks, and the gap hege fills.

## License

MIT. See [LICENSE](LICENSE).
