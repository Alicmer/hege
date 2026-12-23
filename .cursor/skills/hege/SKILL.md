---
name: hege
description: >
  Self-check source code with the local hege quality gate before declaring
  work done. Use when finishing a coding task, before saying the work is
  complete, or when asked whether Python, JavaScript, or TypeScript is
  acceptable (合格). Includes a visual report card and a Markdown summary.
---

# hege quality gate

hege decides whether source code is **合格** (acceptable): every checked file
parses, there are no critical or error findings, and the score is at least
75/100. It runs locally. Default mode **parses** the code and does **not**
execute it.

Use this skill before you tell the user the work is done.

## When to run

- After you change Python, JavaScript, or TypeScript.
- Before you say a task is complete.
- When the user asks whether the code is acceptable.

Skip generated vendor trees (`node_modules`, `.venv`, `dist`) — hege already
ignores those directories.

## How to run

From the project that contains hege, or after `pip install -e .`:

```bash
hege report path/to/changed/code --out hege-report
```

If `hege` is not on `PATH`:

```bash
python -m hege report path/to/changed/code --out hege-report
```

Check a single file or a directory. Leave `--run-tests` off unless the user
asked to execute tests **and** the code is trusted. Running tests executes
project code.

## How to read the result

| Exit code | Meaning |
| ---: | --- |
| 0 | 合格 / pass |
| 1 | 不合格 / fail |
| 2 | Path missing or the command could not run |

The command writes:

- `hege-report/hege-report.svg` — report card image
- `hege-report/hege-report.png` — same card as PNG
- `hege-report/hege-report.html` — single-file HTML report
- `hege-report/hege-report.md` — Markdown summary

Stdout is the Markdown summary, ready to paste.

合格 requires all of:

1. Every checked file parses.
2. No **critical** or **error** findings.
3. Score ≥ 75 (unless a different `--min-score` was requested).

A passing score is a quality gate. It does not prove the program is correct.

## Before you say you are done

1. Run `hege report` on the files you changed.
2. If the verdict is **不合格**, fix the blocking findings and run it again.
3. Include the Markdown summary in your final reply.
4. Point to the report card image (`hege-report.svg` or `hege-report.png`) and
   the HTML report.
5. Do not claim the work is done while hege still reports 不合格, unless the
   user explicitly accepts the remaining findings.

Do not execute the checked code as part of this self-check.
