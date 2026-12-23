# GitHub Action example

`hege.yml` runs hege on every pull request, uploads the report card, and comments the Markdown summary on the pull request.

Copy the workflow into the repository you want to gate:

```bash
mkdir -p .github/workflows
cp examples/github-action/hege.yml .github/workflows/hege.yml
```

The job needs:

- Python 3.10+
- Node.js 22+ for JavaScript and TypeScript syntax checks
- `pull-requests: write` so the summary can be posted as a comment

Default mode parses the code. It does not pass `--run-tests`, so the checked project is not executed.

This example lives under `examples/` so it is documented without posting comments from this repository's own pull requests. Copy it into `.github/workflows/` when you want the comment on your pull requests.
