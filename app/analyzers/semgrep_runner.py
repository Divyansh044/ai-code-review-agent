import json
import subprocess
from pathlib import Path
from typing import Any

from app.models import AnalysisResult, Finding, Severity

TIMEOUT_SECONDS = 120

DEFAULT_CONFIG = str(Path(__file__).parent / "rules" / "python_security.yml")

_SEVERITY_MAP = {
    "INFO": Severity.LOW,
    "WARNING": Severity.MEDIUM,
    "ERROR": Severity.HIGH,
}


def _parse_semgrep_json(raw: str) -> list[Finding]:
    data: dict[str, Any] = json.loads(raw)
    findings = []
    for item in data["results"]:
        raw_severity = item["extra"]["severity"]
        findings.append(
            Finding(
                tool="semgrep",
                rule_id=item["check_id"],
                file=item["path"],
                line=item["start"]["line"],
                message=item["extra"]["message"],
                severity=_SEVERITY_MAP.get(raw_severity, Severity.MEDIUM),
            )
        )
    return findings


class SemgrepRunner:
    def __init__(self, config: str = DEFAULT_CONFIG) -> None:
        self._config = config

    def run(self, path: Path, files: list[str] | None = None) -> AnalysisResult:
        targets = files if files else ["."]
        try:
            result = subprocess.run(
                ["semgrep", "scan", "--config", self._config, "--json", *targets],
                cwd=path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return AnalysisResult(tool="semgrep", success=False, error="semgrep timed out")

        try:
            findings = _parse_semgrep_json(result.stdout)
        except (json.JSONDecodeError, KeyError):
            return AnalysisResult(
                tool="semgrep", success=False, error=result.stderr or "failed to parse semgrep output"
            )

        return AnalysisResult(tool="semgrep", success=True, findings=findings)
