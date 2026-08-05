import logging

from app.analyzers.ruff_runner import RuffRunner
from app.analyzers.semgrep_runner import SemgrepRunner
from app.core.config import Settings
from app.git.manager import RepositoryManager
from app.github.client import GitHubClient
from app.llm.reviewer import LLMReviewer
from app.models import PullRequestInfo
from app.orchestrator.orchestrator import ReviewOrchestrator

logger = logging.getLogger(__name__)


async def run_review(pull_request: PullRequestInfo, settings: Settings) -> None:
    async with GitHubClient(token=settings.github_token) as github_client:
        orchestrator = ReviewOrchestrator(
            github_client=github_client,
            repository_manager=RepositoryManager(settings.github_token),
            analyzers=[RuffRunner(), SemgrepRunner()],
            llm_reviewer=LLMReviewer(settings.openai_api_key, settings.openai_model),
        )
        try:
            review = await orchestrator.review_pull_request(pull_request)
            logger.info(
                "Posted review for %s#%d: %d comment(s)",
                pull_request.repository.full_name,
                pull_request.number,
                len(review.comments),
            )
        except Exception:
            logger.exception(
                "Failed to review %s#%d",
                pull_request.repository.full_name,
                pull_request.number,
            )
