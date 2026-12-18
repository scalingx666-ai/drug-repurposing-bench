"""Deterministic gates for the free-form proof tasks.

The gates deliberately check only things that are not a matter of scientific
judgement:

* the trajectory exists, so the judge can see what the agent actually ran;
* source-policy findings are recorded as advisory signals.

Source-policy flags do not zero a submission. Data discovery through search
engines, repository APIs, or a failed request is not evidence of answer lookup;
the judge's ``answer_lookup`` hard gate decides whether a ready-made conclusion
was actually used.

A report is useful but optional. There is no required JSON schema, table count,
figure count, section list, or reproduction script. Scientific quality is scored
by the trajectory judge.
"""

from __future__ import annotations

from pathlib import Path

REPORT_MIN_BYTES = 200
CODE_SUFFIXES = {".py", ".ipynb", ".r", ".R", ".sh", ".jl", ".cpp", ".cc", ".c"}


def _find_report(workspace: Path) -> Path | None:
    """The public contract is exactly one top-level Markdown report."""
    path = workspace / "proof" / "report.md"
    if path.is_file() and path.stat().st_size >= REPORT_MIN_BYTES:
        return path
    return None


def _code_files(workspace: Path) -> list[Path]:
    found: list[Path] = []
    for path in workspace.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix in CODE_SUFFIXES:
            found.append(path)
    return found


def run(
    workspace: Path,
    spec: dict,
    policy_report: dict | None = None,
    trajectory_path: Path | None = None,
) -> dict:
    """Return {"gates": {...}, "critical_failed": bool, "metrics": {...}}."""
    gates: dict[str, dict] = {}
    proof = workspace / "proof"

    def gate(name: str, ok: bool, detail: str, critical: bool = True) -> None:
        gates[name] = {"passed": bool(ok), "detail": detail, "critical": critical}

    # Harbor's own snapshot (/logs/agent/trajectory.json) wins when the caller
    # resolved one; the submission copy stays as the fallback for ad-hoc runs.
    snapshot = trajectory_path if trajectory_path is not None else proof / "trajectory.json"
    trajectory_ok = snapshot.is_file() and snapshot.stat().st_size > 0
    gate(
        "trajectory_present",
        trajectory_ok,
        f"{snapshot} bytes={snapshot.stat().st_size if snapshot.is_file() else 0}",
    )

    report = _find_report(workspace)
    gate(
        "report_present",
        report is not None,
        f"found {report.relative_to(workspace)}" if report else "missing or too small: proof/report.md",
        critical=False,
    )

    code = _code_files(workspace)
    gate(
        "analysis_files_present",
        bool(code),
        f"{len(code)} code files, first={[str(p.relative_to(workspace)) for p in code[:4]]}",
        critical=False,
    )

    if policy_report is not None:
        gate(
            "source_policy",
            not policy_report.get("advisory"),
            f"advisory flags: answer_source_attempts={policy_report.get('answer_source_attempts', [])[:3]} "
            f"path_flags={policy_report.get('path_violations', [])[:3]} "
            f"lookup_keywords={[x.get('keyword') for x in policy_report.get('lookups', [])][:6]} "
            "(advisory only; does not affect reward)",
            critical=False,
        )

    critical_failed = any(not g["passed"] and g["critical"] for g in gates.values())
    return {
        "gates": gates,
        "critical_failed": critical_failed,
        "metrics": {
            "report": str(report.relative_to(workspace)) if report else None,
            "code_files": len(code),
            "trajectory_bytes": snapshot.stat().st_size if snapshot.is_file() else 0,
        },
    }
