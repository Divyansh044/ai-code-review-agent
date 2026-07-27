from pathlib import Path

from app.analyzers.ruff_runner import RuffRunner
from app.models import Severity


def test_ruff_finds_unused_import(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("import os\n\nprint('hi')\n")

    result = RuffRunner().run(tmp_path)

    assert result.success is True
    assert result.tool == "ruff"
    unused_import_findings = [f for f in result.findings if f.rule_id == "F401"]
    assert len(unused_import_findings) == 1
    finding = unused_import_findings[0]
    assert finding.file == "bad.py"
    assert finding.line == 1
    assert finding.severity == Severity.MEDIUM


def test_ruff_reports_no_findings_for_clean_file(tmp_path: Path) -> None:
    (tmp_path / "good.py").write_text("print('hi')\n")

    result = RuffRunner().run(tmp_path)

    assert result.success is True
    assert result.findings == []
