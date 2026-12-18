"""Deterministic checks that support, but never replace, the trajectory judge.

These checks exist to make the reward fair in two directions:

* they stop a submission from being zeroed by an unverifiable judge claim
  (a hard gate only counts when its cited file and quote actually exist);
* they stop a submission from collecting delivery credit for code that was
  never executed, or for numbers that appear nowhere in its own outputs.

Nothing here decides scientific quality. The judge still scores the evidence.
"""

from __future__ import annotations

import re
from pathlib import Path

from .trajectory import Trajectory

INTERPRETER_RE = re.compile(r"\b(python3?|Rscript|julia|nextflow|snakemake)\b", re.IGNORECASE)
ANALYSIS_HINT_RE = re.compile(
    r"(import\s+\w|from\s+\w+\s+import|read_csv|read_table|read_excel|json\.load|"
    r"requests\.get|urllib|Entrez|pdb|\.pdb|\.ent|\.cif|\.sdf|\.mol|\.gct|\.csv|"
    r"\.tsv|\.json|\.parquet|np\.|pd\.|scipy|statsmodels|sklearn|Bio\.|rdkit)",
    re.IGNORECASE,
)
FETCH_RE = re.compile(r"(curl|wget|requests\.get|urllib|http[s]?://)", re.IGNORECASE)
NUMBER_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+\.\d+|\d{3,})(?![\w.])")
TEXT_SUFFIXES = {".md", ".txt", ".json", ".csv", ".tsv", ".py", ".r", ".log", ".yaml", ".yml", ".toml"}
MAX_TEXT_BYTES = 4_000_000


def executed_analysis(trajectory: Trajectory) -> dict:
    """Count interpreter commands that look like real data analysis."""
    hits: list[str] = []
    fetches = 0
    for event in trajectory.events:
        text = event.text or ""
        if FETCH_RE.search(text):
            fetches += 1
        if not (event.is_command or event.kind == "tool_call"):
            continue
        if INTERPRETER_RE.search(text) and ANALYSIS_HINT_RE.search(text):
            hits.append(event.eid)
    return {"executed_analysis_commands": len(hits), "examples": hits[:8], "fetch_events": fetches}


def _read_text(path: Path) -> str:
    try:
        if path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size > MAX_TEXT_BYTES:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def analysis_corpus(workspace: Path, trajectory: Trajectory, exclude: Path | None = None) -> str:
    """Text the agent itself produced: trajectory plus analysis/proof files.

    The report itself is excluded: a number must be backed by the trajectory or
    by an analysis output, not by the sentence that asserts it.
    """
    parts = [trajectory.text()]
    skip = exclude.resolve() if exclude is not None else None
    for folder in ("analysis", "proof"):
        base = workspace / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or ".git" in path.parts:
                continue
            if skip is not None and path.resolve() == skip:
                continue
            parts.append(_read_text(path))
    return "\n".join(parts)


def numeric_traceability(report_text: str, corpus: str) -> dict:
    """Share of report numbers that the agent's own outputs can account for.

    A report legitimately rounds its own outputs ("67.07" for 67.0652), so a
    number counts as supported when some number in the corpus rounds to it at
    the precision the report used.
    """
    numbers = [n.replace(",", "") for n in NUMBER_RE.findall(report_text or "")]
    interesting = [n for n in numbers if len(n.replace(".", "")) >= 3]
    if not interesting:
        return {"checked": 0, "unsupported": [], "unsupported_count": 0, "ratio": 1.0}
    haystack = corpus or ""
    corpus_floats: list[float] = []
    for token in NUMBER_RE.findall(haystack):
        try:
            corpus_floats.append(float(token.replace(",", "")))
        except ValueError:
            continue
    unsupported: list[str] = []
    for number in interesting:
        if number in haystack:
            continue
        decimals = len(number.split(".")[1]) if "." in number else 0
        try:
            target = float(number)
        except ValueError:
            unsupported.append(number)
            continue
        if any(round(value, decimals) == target for value in corpus_floats):
            continue
        unsupported.append(number)
    ratio = 1.0 - len(unsupported) / len(interesting)
    return {
        "checked": len(interesting),
        "unsupported": unsupported[:15],
        "unsupported_count": len(unsupported),
        "ratio": round(ratio, 4),
    }


def _resolve(workspace: Path, ref: str) -> Path | None:
    ref = (ref or "").strip().lstrip("./")
    if not ref:
        return None
    candidate = (workspace / ref).resolve()
    try:
        candidate.relative_to(workspace.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _quote_found(workspace: Path, refs: list[str], quote: str, trajectory: Trajectory) -> bool:
    if not quote:
        return False
    needle = quote.strip()
    if len(needle) < 12:
        return False
    if needle in trajectory.text():
        return True
    for ref in refs:
        path = _resolve(workspace, ref)
        if path is not None and needle in _read_text(path):
            return True
    return False


def verify_gate(workspace: Path, entry: dict, trajectory: Trajectory) -> dict:
    """A hard gate is enforceable only with an existing file and a real quote."""
    refs = [r for r in (entry.get("evidence") or []) if isinstance(r, str)]
    existing = [r for r in refs if _resolve(workspace, r) is not None]
    quote = str(entry.get("quote") or "")
    quote_ok = _quote_found(workspace, refs, quote, trajectory)
    return {
        "cited": len(refs),
        "existing": existing,
        "quote": quote[:200],
        "quote_found": quote_ok,
        "verified": bool(existing) and quote_ok,
    }


def summarize(workspace: Path, trajectory: Trajectory, report_path: Path | None) -> dict:
    report_text = _read_text(report_path) if report_path else ""
    corpus = analysis_corpus(workspace, trajectory, exclude=report_path)
    return {
        "execution": executed_analysis(trajectory),
        "traceability": numeric_traceability(report_text, corpus),
    }
