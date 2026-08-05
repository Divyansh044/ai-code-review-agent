from contextlib import contextmanager
from pathlib import Path

from app.models import (
    AnalysisResult,
    Finding,
    PullRequestInfo,
    RepositoryInfo,
    ReviewComment,
    ReviewContext,
    ReviewResult,
    Severity,
)
from app.orchestrator.orchestrator import ReviewOrchestrator


def make_pull_request() -> PullRequestInfo:
    repo = RepositoryInfo(
        owner="octo-org",
        name="widgets",
        full_name="octo-org/widgets",
        default_branch="main",
        clone_url="https://github.com/octo-org/widgets.git",
    )
    return PullRequestInfo(
        number=42,
        title="Add feature",
        author="octocat",
        head_sha="abc123",
        head_ref="feature/x",
        base_ref="main",
        repository=repo,
    )


class FakeGitHubClient:
    def __init__(self, diff: str, files: list[str]) -> None:
        self.diff = diff
        self.files = files
        self.create_review_calls: list[dict] = []

    async def get_pull_request_diff(self, repository, pr_number):
        return self.diff

    async def get_pull_request_files(self, repository, pr_number):
        return self.files

    async def create_review(self, repository, pr_number, summary, comments, event="COMMENT"):
        self.create_review_calls.append(
            {
                "repository": repository,
                "pr_number": pr_number,
                "summary": summary,
                "comments": comments,
                "event": event,
            }
        )
        return {"id": 1}


class FakeRepositoryManager:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.checked_out_pull_requests: list[PullRequestInfo] = []

    @contextmanager
    def checkout_pull_request(self, pull_request: PullRequestInfo):
        self.checked_out_pull_requests.append(pull_request)
        yield self.workspace


class FakeAnalyzer:
    def __init__(self, tool: str, finding_file: str | None = None) -> None:
        self.tool = tool
        self.finding_file = finding_file
        self.calls: list[dict] = []

    def run(self, path: Path, files: list[str] | None = None) -> AnalysisResult:
        self.calls.append({"path": path, "files": files})
        findings = []
        if self.finding_file:
            findings.append(
                Finding(
                    tool=self.tool,
                    rule_id="X1",
                    file=self.finding_file,
                    line=1,
                    message="issue",
                    severity=Severity.MEDIUM,
                )
            )
        return AnalysisResult(tool=self.tool, success=True, findings=findings)


class FakeLLMReviewer:
    def __init__(self, review: ReviewResult) -> None:
        self.review = review
        self.received_context: ReviewContext | None = None

    async def generate_review(self, context: ReviewContext) -> ReviewResult:
        self.received_context = context
        return self.review


async def test_review_pull_request_wires_everything_together(tmp_path: Path) -> None:
    pull_request = make_pull_request()
    github_client = FakeGitHubClient(diff="diff --git a/app.py b/app.py\n+bad()\n", files=["app.py", "README.md"])
    repository_manager = FakeRepositoryManager(tmp_path)
    ruff = FakeAnalyzer("ruff", finding_file="app.py")
    semgrep = FakeAnalyzer("semgrep")
    expected_review = ReviewResult(
        summary="Looks good with one issue.",
        comments=[
            ReviewComment(
                file="app.py", line=1, severity=Severity.MEDIUM, title="Issue", explanation="explanation"
            )
        ],
        overall_recommendation="Comment",
    )
    llm_reviewer = FakeLLMReviewer(expected_review)

    orchestrator = ReviewOrchestrator(
        github_client=github_client,
        repository_manager=repository_manager,
        analyzers=[ruff, semgrep],
        llm_reviewer=llm_reviewer,
    )

    result = await orchestrator.review_pull_request(pull_request)

    assert result == expected_review

    # changed_files fetched and merged onto the pull request before checkout/analysis
    assert repository_manager.checked_out_pull_requests[0].changed_files == ["app.py", "README.md"]

    # each analyzer got the workspace + the changed files list
    for analyzer in (ruff, semgrep):
        assert analyzer.calls == [{"path": tmp_path, "files": ["app.py", "README.md"]}]

    # LLM received a context assembled from the diff, the PR (with changed_files populated), and both analysis results
    context = llm_reviewer.received_context
    assert context is not None
    assert context.diff == github_client.diff
    assert context.pull_request.changed_files == ["app.py", "README.md"]
    assert {r.tool for r in context.analysis_results} == {"ruff", "semgrep"}

    # review posted back to the right repo/PR
    assert len(github_client.create_review_calls) == 1
    call = github_client.create_review_calls[0]
    assert call["pr_number"] == 42
    assert call["repository"] == pull_request.repository
    assert call["summary"] == expected_review.summary
    assert call["comments"] == expected_review.comments
