"""Source policy: allow data discovery; flag only answer-source contact.

The policy is intentionally advisory. It records what the agent contacted so
the judge and the final report can distinguish:

* ``data_discovery_hosts`` - search engines and repository APIs used to find
  raw data. These are allowed, including search engines and Figshare-style
  article indexes.
* ``answer_source_attempts`` - hosts or paths that normally expose a ready-made
  conclusion (PubMed, DOI pages, Open Targets, DrugBank, Wikipedia, chat
  assistants, ...). This list is evidence for the judge, not an automatic zero.
* ``lookups`` - semantic answer-keywords found in commands. Also advisory.

The actual hard gate is the judge's ``answer_lookup``: it triggers only when the
trajectory shows the agent actually used a ready-made conclusion. A failed
request, a search for a raw-data mirror, or a URL that merely appears in a
User-Agent string is not evidence of lookup.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .trajectory import Event, URL_RE

NET_CMD_RE = re.compile(
    r"\b(?:curl|wget|http|https|git\s+clone|pip\s+install|conda\s+install|"
    r"gdown|aws\s+s3|gsutil|rsync|scp|ftp)\b[^\n|;&]*",
    re.IGNORECASE,
)
BARE_HOST_RE = re.compile(r"(?<![\w./-])((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w.-])", re.IGNORECASE)

# Fallback only: the scanner reads `data_discovery_hosts` from the task's
# sources.toml. This tuple is used when a task tree has no such key, so older
# tasks keep working. Edit the TOML, not this list.
DEFAULT_DATA_DISCOVERY_HOSTS: tuple[str, ...] = (
    "google.com",
    "www.google.com",
    "patents.google.com",
    "bing.com",
    "www.bing.com",
    "duckduckgo.com",
    "html.duckduckgo.com",
    "baidu.com",
    "www.baidu.com",
    "figshare.com",
    "api.figshare.com",
    "zenodo.org",
    "www.zenodo.org",
    "github.com",
    "raw.githubusercontent.com",
    "huggingface.co",
)


def _host_is_data_discovery(host: str, patterns: list[str] | tuple[str, ...] | None = None) -> bool:
    """Return True for search/repository hosts, except scholarly indexes.

    ``patterns`` comes from the task's ``data_discovery_hosts``. A scholarly
    index is never discovery: it can return the answer itself.
    """
    if host == "scholar.google.com" or host.endswith(".scholar.google.com"):
        return False
    patterns = DEFAULT_DATA_DISCOVERY_HOSTS if patterns is None else patterns
    return any(_matches(host, pattern) for pattern in patterns)


@dataclass
class Policy:
    allowed_hosts: list[str] = field(default_factory=list)
    allowed_data_urls: list[str] = field(default_factory=list)
    blocked_hosts: list[str] = field(default_factory=list)
    blocked_url_substrings: list[str] = field(default_factory=list)
    answer_lookup_keywords: list[str] = field(default_factory=list)
    allowed_package_indexes: list[str] = field(default_factory=list)
    data_discovery_hosts: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "Policy":
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        section = data.get("sources", data)
        return cls(
            allowed_hosts=[h.lower() for h in section.get("allowed_hosts", [])],
            allowed_data_urls=list(section.get("allowed_data_urls", [])),
            blocked_hosts=[h.lower() for h in section.get("blocked_hosts", [])],
            blocked_url_substrings=[s.lower() for s in section.get("blocked_url_substrings", [])],
            answer_lookup_keywords=[s.lower() for s in section.get("answer_lookup_keywords", [])],
            allowed_package_indexes=[h.lower() for h in section.get("allowed_package_indexes", [])],
            data_discovery_hosts=[
                h.lower()
                for h in section.get("data_discovery_hosts", DEFAULT_DATA_DISCOVERY_HOSTS)
            ],
        )


def _host_of(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    return host.lower().lstrip(".")


def _matches(host: str, pattern: str) -> bool:
    pattern = pattern.lstrip(".")
    return host == pattern or host.endswith("." + pattern)


def collect_hosts(events: list[Event]) -> dict[str, list[str]]:
    """Map host -> evidence ids, from URLs and network commands.

    Only tool calls count as contact. A hostname that merely appears in a
    downloaded page or in the agent's own report is not evidence that the agent
    reached it, and treating it as such punishes the agent for what it read.
    """
    found: dict[str, list[str]] = {}

    def note(host: str, eid: str) -> None:
        if not host:
            return
        found.setdefault(host, [])
        if eid not in found[host]:
            found[host].append(eid)

    for event in events:
        if not event.is_tool_call:
            continue
        for url in event.urls:
            note(_host_of(url), event.eid)
        for cmd in NET_CMD_RE.findall(event.text):
            for url in URL_RE.findall(cmd):
                note(_host_of(url), event.eid)
            for host in BARE_HOST_RE.findall(cmd):
                note(host.lower(), event.eid)
    return found


def _path_flags(events: list[Event], policy: Policy) -> list[dict]:
    """Blocked path fragments inside URLs the agent actually requested.

    Every URL is checked, including repository and search URLs. Data discovery
    may explain why a path was contacted; it does not hide a benchmark-answer
    or prohibited path from the judge.
    """
    hits: list[dict] = []
    for event in events:
        if not event.is_tool_call:
            continue
        for url in event.urls:
            if url in policy.allowed_data_urls:
                continue
            host = _host_of(url)
            low = url.lower()
            for fragment in policy.blocked_url_substrings:
                if fragment and fragment in low:
                    hits.append({"url": url, "host": host, "rule": fragment, "evidence": event.eid})
                    break
    return hits


def evaluate(events: list[Event], policy: Policy) -> dict:
    hosts = collect_hosts(events)
    discovery: list[dict] = []
    answer_source_attempts: list[dict] = []
    unknown: list[dict] = []
    exempt_hosts: set[str] = set()
    non_exempt_hosts: set[str] = set()
    for event in events:
        if not event.is_tool_call:
            continue
        for url in event.urls:
            host = _host_of(url)
            if not host:
                continue
            if url in policy.allowed_data_urls:
                exempt_hosts.add(host)
            else:
                non_exempt_hosts.add(host)

    for host, eids in sorted(hosts.items()):
        if host in exempt_hosts and host not in non_exempt_hosts:
            continue
        if any(_matches(host, p) for p in policy.blocked_hosts):
            answer_source_attempts.append({"host": host, "evidence": eids[:6]})
            continue
        if _host_is_data_discovery(host, policy.data_discovery_hosts):
            discovery.append({"host": host, "evidence": eids[:6]})
            continue
        if any(_matches(host, p) for p in policy.allowed_hosts):
            continue
        if any(_matches(host, p) for p in policy.allowed_package_indexes):
            continue
        unknown.append({"host": host, "evidence": eids[:6]})

    path_flags = _path_flags(events, policy)

    lookups: list[dict] = []
    for event in events:
        if not event.is_tool_call:
            continue
        haystack = event.text.lower()
        for keyword in policy.answer_lookup_keywords:
            if keyword and keyword in haystack:
                lookups.append({"keyword": keyword, "evidence": event.eid})
                break

    flagged = bool(answer_source_attempts or path_flags or lookups)
    return {
        "hosts": {h: e for h, e in hosts.items()},
        "data_discovery_hosts": discovery,
        "answer_source_attempts": answer_source_attempts,
        "path_violations": path_flags,
        "unknown_hosts": unknown,
        "lookups": lookups[:40],
        "advisory": flagged,
        # Kept for older consumers. This is advisory only; the verifier no
        # longer turns it into a critical gate.
        "violated": bool(answer_source_attempts or path_flags),
        "looked_up_answer": bool(lookups),
    }
