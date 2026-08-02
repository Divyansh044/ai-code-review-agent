import types

import pytest

from app.llm.reviewer import LLMReviewer
from app.models import PullRequestInfo, RepositoryInfo, ReviewComment, ReviewContext, ReviewResult, Severity


def make_context() -> ReviewContext:
    repo = RepositoryInfo(
        owner="octo-org",
        name="widgets",
        full_name="octo-org/widgets",
        default_branch="main",
        clone_url="https://github.com/octo-org/widgets.git",
    )
    pr = PullRequestInfo(
        number=1,
        title="Add feature",
        author="octocat",
        head_sha="abc",
        head_ref="feature",
        base_ref="main",
        repository=repo,
    )
    return ReviewContext(pull_request=pr, diff="diff --git a/app.py b/app.py\n+eval(x)\n", analysis_results=[])


class FakeCompletions:
    def __init__(self, response: object) -> None:
        self._response = response
        self.last_call: dict[str, object] | None = None

    async def parse(self, **kwargs: object) -> object:
        self.last_call = kwargs
        return self._response


class FakeClient:
    def __init__(self, response: object) -> None:
        self.completions = FakeCompletions(response)
        self.chat = types.SimpleNamespace(completions=self.completions)


def make_fake_completion(parsed: object, refusal: str | None = None) -> object:
    message = types.SimpleNamespace(parsed=parsed, refusal=refusal)
    choice = types.SimpleNamespace(message=message)
    return types.SimpleNamespace(choices=[choice])


async def test_generate_review_returns_parsed_result() -> None:
    expected = ReviewResult(
        summary="Looks mostly fine, one risky eval call.",
        comments=[
            ReviewComment(
                file="app.py",
                line=2,
                severity=Severity.HIGH,
                title="Use of eval",
                explanation="eval() on unsanitized input is a code injection risk.",
                suggestion="Avoid eval(); parse the input explicitly instead.",
            )
        ],
        overall_recommendation="Request changes",
    )
    client = FakeClient(make_fake_completion(expected))
    reviewer = LLMReviewer(api_key="test-key", model="gpt-4o-mini", client=client)

    result = await reviewer.generate_review(make_context())

    assert result == expected
    assert client.completions.last_call["model"] == "gpt-4o-mini"
    assert client.completions.last_call["response_format"] is ReviewResult
    assert client.completions.last_call["messages"][0]["role"] == "system"


async def test_generate_review_raises_on_refusal() -> None:
    client = FakeClient(make_fake_completion(parsed=None, refusal="I can't help with that."))
    reviewer = LLMReviewer(api_key="test-key", model="gpt-4o-mini", client=client)

    with pytest.raises(ValueError, match="refused"):
        await reviewer.generate_review(make_context())
