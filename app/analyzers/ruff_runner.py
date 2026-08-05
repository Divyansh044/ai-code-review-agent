import json
import os
import subprocess
from pathlib import Path

from app.models import AnalysisResult, Finding, Severity

TIMEOUT_SECONDS = 120

_SECURITY_PREFIX = "S"
_CORRECTNESS_PREFIX = "F"


def _map_severity(code: str) -> Severity:
    if code.startswith(_SECURITY_PREFIX):
        return Severity.HIGH
    if code.startswith(_CORRECTNESS_PREFIX):
        return Severity.MEDIUM
    return Severity.LOW


class RuffRunner:
    def run(self, path: Path, files: list[str] | None = None) -> AnalysisResult:
        targets = files if files else ["."]
        try:
            result = subprocess.run(
                ["ruff", "check", "--output-format=json", *targets],
                cwd=path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return AnalysisResult(tool="ruff", success=False, error="ruff timed out")

        try:
            violations = json.loads(result.stdout)
        except json.JSONDecodeError:
            return AnalysisResult(tool="ruff", success=False, error=result.stderr or "failed to parse ruff output")

        findings = []
        for violation in violations:
            rule_id = violation.get("code") or "unknown"
            findings.append(
                Finding(
                    tool="ruff",
                    rule_id=rule_id,
                    file=os.path.relpath(violation["filename"], path),
                    line=violation["location"]["row"],
                    message=violation["message"],
                    severity=_map_severity(rule_id),
                )
            )
        return AnalysisResult(tool="ruff", success=True, findings=findings)
