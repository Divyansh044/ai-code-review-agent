from pathlib import Path
from typing import Protocol

from app.models import AnalysisResult


class AnalyzerRunner(Protocol):
    def run(self, path: Path, files: list[str] | None = None) -> AnalysisResult: ...
