from app.llm.prompts import build_messages
from app.models import AnalysisResult, Finding, PullRequestInfo, RepositoryInfo, ReviewContext, Severity


def make_context() -> ReviewContext:
    repo = RepositoryInfo(
        owner="octo-org",
        name="widgets",
        full_name="octo-org/widgets",
        default_branch="main",
        clone_url="https://github.com/octo-org/widgets.git",
    )
    pr = PullRequestInfo(
        number=7,
        title="Add retry logic",
        body="Fixes flaky requests under load.",
        author="octocat",
        head_sha="abc123",
        head_ref="feature/retry",
        base_ref="main",
        repository=repo,
    )
    findings = [
        Finding(
            tool="ruff",
            rule_id="F401",
            file="app.py",
            line=1,
            message="`os` imported but unused",
            severity=Severity.LOW,
        )
    ]
    analysis_results = [AnalysisResult(tool="ruff", success=True, findings=findings)]
    diff = "diff --git a/app.py b/app.py\n+import os\n"
    return ReviewContext(pull_request=pr, diff=diff, analysis_results=analysis_results)


def test_build_messages_includes_pr_diff_and_findings() -> None:
    messages = build_messages(make_context())

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"

    user_content = messages[1]["content"]
    assert "Add retry logic" in user_content
    assert "octocat" in user_content
    assert "Fixes flaky requests under load." in user_content
    assert "import os" in user_content
    assert "F401" in user_content
    assert "unused" in user_content


def test_build_messages_handles_missing_body_and_no_findings() -> None:
    repo = RepositoryInfo(
        owner="octo-org",
        name="widgets",
        full_name="octo-org/widgets",
        default_branch="main",
        clone_url="https://github.com/octo-org/widgets.git",
    )
    pr = PullRequestInfo(
        number=1,
        title="Tiny fix",
        author="octocat",
        head_sha="abc",
        head_ref="fix",
        base_ref="main",
        repository=repo,
    )
    context = ReviewContext(pull_request=pr, diff="diff --git a/x b/x\n", analysis_results=[])

    messages = build_messages(context)
    user_content = messages[1]["content"]

    assert "no description provided" in user_content
    assert "no static analysis findings" in user_content
