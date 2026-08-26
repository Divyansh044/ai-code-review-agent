# AI Code Review Agent

An automated pull-request review system that analyzes Python code changes on GitHub and
posts structured, actionable feedback directly on the PR.

When a PR is opened or updated, a GitHub webhook hits this app's FastAPI server. The
app fetches the PR diff via the GitHub API, checks out the PR branch locally, runs
[Ruff](https://docs.astral.sh/ruff/) for code-quality/formatting issues and
[Semgrep](https://semgrep.dev/) for insecure or risky patterns, then hands the diff and
findings to an LLM that acts as a senior reviewer — filtering noise, assigning severity,
and explaining issues in plain language. The resulting review is posted back to the PR
through the GitHub API.

Stack: FastAPI, Pydantic, GitPython, Ruff, Semgrep, the OpenAI API, Docker, AWS EC2.

## Status

Under active, incremental development. The core pipeline is fully wired up and
functional end-to-end (webhook → GitHub API → repo checkout → static analysis → LLM
review → posted back to the PR); what's left is deployment and a formal evaluation
framework.

Implemented:

- Core Pydantic data models (`app/models/`): `RepositoryInfo`, `PullRequestInfo`,
  `AnalysisResult`/`Finding`, `ReviewContext`, `ReviewResult`/`ReviewComment`.
- Typed settings loaded from `.env` (`app/core/config.py`).
- A FastAPI app with a `/health` endpoint (`app/main.py`).
- GitHub webhook ingestion (`app/webhooks/`): HMAC signature verification and
  `pull_request` event parsing (`opened`/`synchronize`/`reopened`).
- A GitHub API client (`app/github/`): fetch a PR's changed files and diff, post a
  review with inline comments.
- A repository manager (`app/git/`): shallow-fetches just a PR's commit into a temp
  workspace and cleans it up afterward.
- Static analysis runners (`app/analyzers/`): Ruff and Semgrep, scoped to a PR's
  changed files, with a small bundled Semgrep ruleset.
- LLM review generation (`app/llm/`): builds a review prompt from the diff and
  findings, calls OpenAI's structured-outputs API to get back a validated
  `ReviewResult`.
- Orchestration (`app/orchestrator/`): wires all of the above into one flow, triggered
  from the webhook route via a FastAPI background task so GitHub's response-time limit
  isn't blocked by the LLM call.

Not yet built: Docker + AWS EC2 deployment (currently only runnable locally, e.g. via
`ngrok` for a real webhook test), and the evaluation framework (labeled dataset +
precision/usefulness scoring).

## Local development

```bash
uv sync
cp .env.example .env  # fill in GITHUB_TOKEN, GITHUB_WEBHOOK_SECRET, OPENAI_API_KEY
uv run uvicorn app.main:app --reload
```

Then check `GET http://127.0.0.1:8000/health`.

Run tests with:

```bash
uv run pytest
```
