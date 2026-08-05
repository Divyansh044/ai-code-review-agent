import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.models import PullRequestInfo
from app.webhooks.router import get_review_runner
from tests.webhooks.sample_payloads import build_pull_request_payload

TEST_SECRET = "test-webhook-secret"


def _test_settings() -> Settings:
    return Settings(
        github_token="test-token",
        github_webhook_secret=TEST_SECRET,
        openai_api_key="test-key",
    )


class RecordingReviewRunner:
    def __init__(self) -> None:
        self.calls: list[PullRequestInfo] = []

    async def __call__(self, pull_request: PullRequestInfo, settings: Settings) -> None:
        self.calls.append(pull_request)


@pytest.fixture(autouse=True)
def override_settings():
    app.dependency_overrides[get_settings] = _test_settings
    yield
    del app.dependency_overrides[get_settings]


@pytest.fixture(autouse=True)
def fake_review_runner():
    # Overridden for every test in this file so the real run_review (which makes real
    # GitHub/OpenAI calls) never runs during the test suite - webhook tests only care
    # about signature verification and event filtering, not the review pipeline itself
    # (that's tests/orchestrator/test_orchestrator.py's job).
    recorder = RecordingReviewRunner()
    app.dependency_overrides[get_review_runner] = lambda: recorder
    yield recorder
    del app.dependency_overrides[get_review_runner]


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(TEST_SECRET.encode(), body, hashlib.sha256).hexdigest()


def post_event(client: TestClient, event: str, payload: dict, signed: bool = True):
    body = json.dumps(payload).encode()
    headers = {"X-GitHub-Event": event, "Content-Type": "application/json"}
    if signed:
        headers["X-Hub-Signature-256"] = sign(body)
    return client.post("/webhook/github", content=body, headers=headers)


def test_opened_pull_request_is_accepted(client: TestClient) -> None:
    response = post_event(client, "pull_request", build_pull_request_payload("opened"))
    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "pull_request": 42, "action": "opened"}


def test_synchronize_pull_request_is_accepted(client: TestClient) -> None:
    response = post_event(client, "pull_request", build_pull_request_payload("synchronize"))
    assert response.status_code == 202


def test_closed_pull_request_action_is_ignored(client: TestClient) -> None:
    response = post_event(client, "pull_request", build_pull_request_payload("closed"))
    assert response.status_code == 200
    assert response.json()["status"] == "ignored"


def test_ping_event_is_ignored(client: TestClient) -> None:
    response = post_event(client, "ping", {"zen": "Keep it logically awesome."})
    assert response.status_code == 200
    assert response.json() == {"status": "ignored", "reason": "ping"}


def test_unhandled_event_type_is_ignored(client: TestClient) -> None:
    response = post_event(client, "issues", {"action": "opened"})
    assert response.status_code == 200
    assert response.json()["status"] == "ignored"


def test_invalid_signature_is_rejected(client: TestClient) -> None:
    payload = build_pull_request_payload("opened")
    body = json.dumps(payload).encode()
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-Hub-Signature-256": "sha256=" + "0" * 64,
    }
    response = client.post("/webhook/github", content=body, headers=headers)
    assert response.status_code == 401


def test_missing_signature_is_rejected(client: TestClient) -> None:
    response = post_event(client, "pull_request", build_pull_request_payload("opened"), signed=False)
    assert response.status_code == 401


def test_accepted_pull_request_schedules_review(
    client: TestClient, fake_review_runner: RecordingReviewRunner
) -> None:
    post_event(client, "pull_request", build_pull_request_payload("opened"))

    assert len(fake_review_runner.calls) == 1
    assert fake_review_runner.calls[0].number == 42


def test_ignored_pull_request_action_does_not_schedule_review(
    client: TestClient, fake_review_runner: RecordingReviewRunner
) -> None:
    post_event(client, "pull_request", build_pull_request_payload("closed"))

    assert fake_review_runner.calls == []
