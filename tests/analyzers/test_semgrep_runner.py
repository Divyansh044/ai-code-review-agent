import json
import shutil
from pathlib import Path

import pytest

from app.analyzers.semgrep_runner import SemgrepRunner, _parse_semgrep_json
from app.models import Severity

CANNED_SEMGREP_OUTPUT = json.dumps(
    {
        "results": [
            {
                "check_id": "E.some.namespace.use-of-eval",
                "path": "bad.py",
                "start": {"line": 2, "col": 12},
                "end": {"line": 2, "col": 28},
                "extra": {"message": "Avoid eval()", "severity": "ERROR"},
            },
            {
                "check_id": "E.some.namespace.hardcoded-secret-assignment",
                "path": "config.py",
                "start": {"line": 4, "col": 1},
                "end": {"line": 4, "col": 21},
                "extra": {"message": "Possible hardcoded secret", "severity": "WARNING"},
            },
        ],
        "errors": [],
    }
)


def test_parse_semgrep_json_maps_fields_and_severity() -> None:
    findings = _parse_semgrep_json(CANNED_SEMGREP_OUTPUT)

    assert len(findings) == 2

    eval_finding = findings[0]
    assert eval_finding.tool == "semgrep"
    assert eval_finding.rule_id == "E.some.namespace.use-of-eval"
    assert eval_finding.file == "bad.py"
    assert eval_finding.line == 2
    assert eval_finding.severity == Severity.HIGH

    secret_finding = findings[1]
    assert secret_finding.severity == Severity.MEDIUM


@pytest.mark.skipif(shutil.which("semgrep") is None, reason="semgrep is not installed on PATH")
def test_semgrep_runner_detects_eval_end_to_end(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("def run(user_input):\n    return eval(user_input)\n")

    result = SemgrepRunner().run(tmp_path)

    assert result.success is True
    assert result.tool == "semgrep"
    assert any(f.rule_id.endswith("use-of-eval") for f in result.findings)


@pytest.mark.skipif(shutil.which("semgrep") is None, reason="semgrep is not installed on PATH")
def test_semgrep_runner_scopes_scan_to_given_files(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("def run(user_input):\n    return eval(user_input)\n")
    (tmp_path / "also_bad.py").write_text("def run2(user_input):\n    return eval(user_input)\n")

    result = SemgrepRunner().run(tmp_path, files=["bad.py"])

    assert result.success is True
    assert {f.file for f in result.findings} == {"bad.py"}
