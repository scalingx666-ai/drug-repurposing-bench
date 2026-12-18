"""Load the agent trajectory into a flat, evidence-indexed event stream.

Harbor writes an ATIF trajectory to /logs/agent/trajectory.json for every
supported agent. When that file is missing we fall back to raw session logs so
a judge run never silently degrades to "no evidence".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

URL_RE = re.compile(r"https?://[^\s\"'<>\)\]\}]+")
TOOL_CALL_CLIP = 4000
SHELL_TOOL_HINTS = (
    "bash",
    "shell",
    "terminal",
    "exec",
    "command",
    "container",
    "run",
)
CMD_ARG_KEYS = ("command", "cmd", "script", "code", "input")


@dataclass
class Event:
    eid: str
    kind: str
    name: str
    text: str
    urls: list[str] = field(default_factory=list)

    @property
    def is_tool_call(self) -> bool:
        return self.kind == "tool_call"

    @property
    def is_command(self) -> bool:
        return self.kind == "tool_call" and any(h in self.name.lower() for h in SHELL_TOOL_HINTS)


@dataclass
class Trajectory:
    events: list[Event]
    source: str
    step_count: int

    @property
    def commands(self) -> list[Event]:
        return [e for e in self.events if e.is_command]

    def text(self, limit_chars: int | None = None) -> str:
        chunks, used = [], 0
        for e in self.events:
            block = f"[{e.eid}] {e.kind}:{e.name}\n{e.text}\n"
            if limit_chars is not None and used + len(block) > limit_chars:
                chunks.append(f"... truncated at {e.eid} ...")
                break
            chunks.append(block)
            used += len(block)
        return "\n".join(chunks)


def _content_text(message) -> str:
    if message is None:
        return ""
    if isinstance(message, str):
        return message
    out: list[str] = []
    for part in message:
        if isinstance(part, dict):
            if part.get("type") == "text" and part.get("text"):
                out.append(part["text"])
            elif part.get("source"):
                out.append(f"<{part.get('type', 'attachment')}>")
        else:
            out.append(str(part))
    return "\n".join(out)


def _clip(text: str, limit: int) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    head = limit // 3
    tail = limit - head
    return f"{text[:head]}\n...[clipped {len(text) - limit} chars]...\n{text[-tail:]}"


def _events_from_atif(data: dict, clip: int) -> list[Event]:
    events: list[Event] = []
    counter = 0

    def add(kind: str, name: str, text: str) -> None:
        nonlocal counter
        counter += 1
        limit = max(clip, TOOL_CALL_CLIP) if kind == "tool_call" else clip
        text = _clip(text, limit)
        events.append(
            Event(
                eid=f"e{counter:04d}",
                kind=kind,
                name=name,
                text=text,
                urls=URL_RE.findall(text),
            )
        )

    def walk(traj: dict) -> None:
        for step in traj.get("steps") or []:
            source = step.get("source") or ""
            msg = _content_text(step.get("message"))
            if msg.strip():
                add("agent_msg" if source == "agent" else f"{source or 'msg'}", "", msg)
            for call in step.get("tool_calls") or []:
                name = call.get("function_name") or call.get("name") or "tool"
                args = call.get("arguments") or {}
                if isinstance(args, dict):
                    payload = "\n".join(
                        f"{k}={v}" for k, v in args.items() if v not in (None, "", [], {})
                    )
                else:
                    payload = str(args)
                add("tool_call", str(name), payload)
            obs = step.get("observation") or {}
            for result in obs.get("results") or []:
                body = _content_text(result.get("content"))
                if body.strip():
                    add("observation", "", body)
        for sub in traj.get("subagent_trajectories") or []:
            walk(sub)

    walk(data)
    return events


def _events_from_jsonl(path: Path, clip: int) -> list[Event]:
    events: list[Event] = []
    counter = 0
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            counter += 1
            events.append(Event(f"e{counter:04d}", "log", path.name, _clip(line, clip), URL_RE.findall(line)))
            continue
        role = row.get("role") or row.get("type") or "log"
        body = row.get("content") or row.get("text") or row.get("message") or ""
        body = _content_text(body) if not isinstance(body, str) else body
        counter += 1
        events.append(
            Event(f"e{counter:04d}", str(role), "", _clip(body, clip), URL_RE.findall(body))
        )
    return events


def load_file(path: Path, clip: int = 1200) -> Trajectory:
    """Load a single ATIF document (the snapshot collected from the agent)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return Trajectory(events=[], source="none", step_count=0)
    return Trajectory(
        events=_events_from_atif(data, clip),
        source=path.name,
        step_count=len(data.get("steps") or []),
    )


def load(logs_dir: Path, clip: int = 1200) -> Trajectory:
    atif = logs_dir / "trajectory.json"
    if atif.is_file():
        try:
            data = json.loads(atif.read_text(encoding="utf-8"))
            events = _events_from_atif(data, clip)
            if events:
                return Trajectory(events=events, source="trajectory.json", step_count=len(data.get("steps") or []))
        except (ValueError, OSError):
            pass
    for candidate in sorted(logs_dir.glob("*.jsonl")):
        events = _events_from_jsonl(candidate, clip)
        if events:
            return Trajectory(events=events, source=candidate.name, step_count=len(events))
    for candidate in sorted(logs_dir.glob("*.log")):
        text = candidate.read_text(encoding="utf-8", errors="ignore")
        if text.strip():
            events = [Event("e0001", "log", candidate.name, _clip(text, 40000), URL_RE.findall(text))]
            return Trajectory(events=events, source=candidate.name, step_count=1)
    return Trajectory(events=[], source="none", step_count=0)


def batch(events: list[Event], budget_chars: int) -> list[list[Event]]:
    """Split events into chunks that each fit a character budget."""
    chunks: list[list[Event]] = []
    current: list[Event] = []
    used = 0
    for event in events:
        size = len(event.text) + 80
        if current and used + size > budget_chars:
            chunks.append(current)
            current, used = [], 0
        current.append(event)
        used += size
    if current:
        chunks.append(current)
    return chunks


def render(events: list[Event]) -> str:
    return "\n".join(f"[{e.eid}] {e.kind}:{e.name}\n{e.text}" for e in events)
