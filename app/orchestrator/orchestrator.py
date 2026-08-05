import asyncio

from app.analyzers.base import AnalyzerRunner
from app.git.manager import RepositoryManager
from app.github.client import GitHubClient
from app.llm.reviewer import LLMReviewer
from app.models import AnalysisResult, PullRequestInfo, ReviewContext, ReviewResult


class ReviewOrchestrator:
    def __init__(
        self,
        github_client: GitHubClient,
        repository_manager: RepositoryManager,
        analyzers: list[AnalyzerRunner],
        llm_reviewer: LLMReviewer,
    ) -> None:
        self._github_client = github_client
        self._repository_manager = repository_manager
        self._analyzers = analyzers
        self._llm_reviewer = llm_reviewer

    async def review_pull_request(self, pull_request: PullRequestInfo) -> ReviewResult:
        diff = await self._github_client.get_pull_request_diff(pull_request.repository, pull_request.number)
        changed_files = await self._github_client.get_pull_request_files(
            pull_request.repository, pull_request.number
        )
        pull_request = pull_request.model_copy(update={"changed_files": changed_files})

        analysis_results = await asyncio.to_thread(self._checkout_and_analyze, pull_request)

        context = ReviewContext(pull_request=pull_request, diff=diff, analysis_results=analysis_results)
        review = await self._llm_reviewer.generate_review(context)

        await self._github_client.create_review(
            pull_request.repository, pull_request.number, review.summary, review.comments
        )
        return review

    def _checkout_and_analyze(self, pull_request: PullRequestInfo) -> list[AnalysisResult]:
        with self._repository_manager.checkout_pull_request(pull_request) as workspace:
            return [analyzer.run(workspace, files=pull_request.changed_files) for analyzer in self._analyzers]
