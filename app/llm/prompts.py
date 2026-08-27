from app.models import AnalysisResult, ReviewContext

SYSTEM_PROMPT = """\
You are a senior software engineer performing a code review on a GitHub pull request.

You are given the PR's diff and raw findings from automated static analysis tools \
(Ruff, Semgrep). Use both together: the diff for context, the findings as a starting \
point - not the final word. Filter out noise and false positives, assign your own \
severity to each issue you keep, and explain each issue in clear, practical language a \
developer can act on. Only comment on things that genuinely matter; do not pad the \
review with trivial nitpicks. Provide a short overall summary and recommendation. \
    put atmost 3 comments for top priority issues. Format your response in markdown, with a clear summary at the top, followed by a list of comments for each issue you found. Each comment should include the file name, line number, severity (low, medium, high), and a clear explanation of the issue and how to fix it. If there are no issues, say so clearly."""


def _format_findings(analysis_results: list[AnalysisResult]) -> str:
    lines = []
    for result in analysis_results:
        if not result.success:
            lines.append(f"- [{result.tool}] analysis failed: {result.error}")
            continue
        if not result.findings:
            lines.append(f"- [{result.tool}] no findings")
            continue
        for finding in result.findings:
            lines.append(
                f"- [{finding.tool}:{finding.rule_id}] {finding.file}:{finding.line} "
                f"({finding.severity.value}) {finding.message}"
            )
    return "\n".join(lines) if lines else "(no static analysis findings)"


def build_messages(context: ReviewContext) -> list[dict[str, str]]:
    pr = context.pull_request

    user_content = f"""\
Pull Request: {pr.title} (#{pr.number}) by {pr.author}
Branch: {pr.head_ref} -> {pr.base_ref}

Description:
{pr.body or "(no description provided)"}

Diff:
{context.diff}

Static analysis findings:
{_format_findings(context.analysis_results)}
"""

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
