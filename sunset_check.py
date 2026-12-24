#!/usr/bin/env python3
"""Find OpenAI model IDs and endpoints in your code that OpenAI is shutting down.

Zero dependencies. Python 3.8+.

    python sunset_check.py path/to/repo
    python sunset_check.py . --json
    python sunset_check.py . --fail-within 60   # CI: fail if a shutdown is <= 60 days away

Data source: https://developers.openai.com/api/docs/deprecations
(table "Upcoming deprecations", checked 2026-12-24).
Not detected: the Jan 11, 2027 change for EU data residency with service_tier fast/priority
(it depends on account settings, not on a model name).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence

SOURCE_URL = "https://developers.openai.com/api/docs/deprecations"
DATA_CHECKED = "2026-12-24"

TTS_NOTE = "the replacement can't run on /v1/audio/speech, so the call itself has to move to the Realtime API"
TRANSCRIBE = "gpt-live-transcribe or gpt-transcribe"

# shutdown date -> {model id: replacement}
# Every row of the "Upcoming deprecations" model table, copied as written.
MODELS: Dict[str, Dict[str, str]] = {
    "2027-01-06": {
        "tts-1": "gpt-realtime-2.1-mini",
        "tts-1-hd": "gpt-realtime-2.1-mini",
        "gpt-4o-mini-tts": "gpt-realtime-2.1-mini",
        "gpt-4o-mini-tts-2025-03-20": "gpt-realtime-2.1-mini",
        "gpt-4o-mini-tts-2025-12-15": "gpt-realtime-2.1-mini",
    },
    "2027-01-14": {
        "gpt-4o": "gpt-6-luna",
        "gpt-4o-2024-08-06": "gpt-6-luna",
        "gpt-4o-2024-11-20": "gpt-6-luna",
        "gpt-4o-mini": "gpt-6-luna",
        "gpt-4o-mini-2024-07-18": "gpt-6-luna",
        "gpt-4.1": "gpt-6-luna",
        "gpt-4.1-2025-04-14": "gpt-6-luna",
        "gpt-4.1-mini": "gpt-6-luna",
        "gpt-4.1-mini-2025-04-14": "gpt-6-luna",
    },
    "2027-01-20": {
        "gpt-realtime": "gpt-realtime-2.1",
        "gpt-realtime-2025-08-28": "gpt-realtime-2.1",
        "gpt-audio": "gpt-audio-1.5",
        "gpt-audio-2025-08-28": "gpt-audio-1.5",
        "gpt-4o-audio": "gpt-audio-1.5",
        "gpt-4o-realtime": "gpt-realtime-2.1",
        "gpt-realtime-mini": "gpt-realtime-2.1-mini",
        "gpt-realtime-mini-2025-12-15": "gpt-realtime-2.1-mini",
        "gpt-audio-mini": "gpt-audio-1.5",
        "gpt-audio-mini-2025-12-15": "gpt-audio-1.5",
        "gpt-4o-mini-realtime": "gpt-realtime-2.1-mini",
        "gpt-4o-mini-audio": "gpt-audio-1.5",
        "gpt-4o-mini-transcribe-2025-03-20": "gpt-4o-mini-transcribe-2025-12-15",
    },
    "2027-02-01": {
        "gpt-5.5-cyber-preview": "the most capable cyber model available to you",
    },
    "2027-02-10": {
        "gpt-image-2": "gpt-image-2.6-sunburst or gpt-image-2.6-flare",
        "gpt-image-2-2026-04-21": "gpt-image-2.6-sunburst or gpt-image-2.6-flare",
    },
    "2027-02-26": {
        "whisper-1": TRANSCRIBE,
        "gpt-4o-transcribe": TRANSCRIBE,
        "gpt-4o-mini-transcribe": TRANSCRIBE,
        "gpt-4o-mini-transcribe-2025-12-15": TRANSCRIBE,
        "gpt-4o-transcribe-diarize": TRANSCRIBE,
    },
    "2027-04-01": {
        "gpt-5.3-codex": "gpt-6.2-sol",
        "gpt-5.4-nano": "gpt-6-luna",
        "gpt-5.4-nano-2026-03-17": "gpt-6-luna",
        "gpt-5.1": "gpt-6.2-sol",
        "gpt-5.1-2025-11-13": "gpt-6.2-sol",
    },
    "2027-06-01": {
        "gpt-realtime-2": "gpt-realtime-2.1",
        "gpt-live-1": "gpt-live-1.1",
    },
}

NOTES: Dict[str, str] = {m: TTS_NOTE for m in MODELS["2027-01-06"]}
NOTES["gpt-4o-mini-transcribe-2025-03-20"] = (
    "the listed replacement gpt-4o-mini-transcribe-2025-12-15 itself shuts down on 2027-02-26; "
    "move straight to gpt-live-transcribe or gpt-transcribe to migrate once")


class Rule(NamedTuple):
    date: str
    pattern: "re.Pattern[str]"
    label: str
    replacement: str
    note: str


# Endpoints and SDK calls (not model names).
ENDPOINT_RULES: List[Rule] = [
    Rule("2027-02-26", re.compile(r"/v1/audio/translations\b"), "/v1/audio/translations",
         "/v1/realtime/translations", ""),
    Rule("2027-02-26", re.compile(r"\baudio\.translations\.create\b"), "audio.translations.create (SDK)",
         "/v1/realtime/translations", ""),
]

# Any token that looks like a model id: letters, digits, dot, dash, underscore.
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
PREVIEW_SUFFIX = re.compile(r"-preview(-\d{4}-\d{2}-\d{2})?$")

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "vendor", ".venv", "venv", "env", "__pycache__",
    "dist", "build", ".next", ".nuxt", "target", ".tox", ".mypy_cache", ".pytest_cache",
    "coverage", ".idea", ".vscode",
}
TEXT_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rb", ".php", ".java", ".kt",
    ".kts", ".swift", ".cs", ".rs", ".dart", ".scala", ".ex", ".exs", ".lua", ".sh", ".bash",
    ".zsh", ".ps1", ".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".properties", ".tf", ".hcl", ".sql", ".md", ".mdx", ".txt", ".html", ".vue", ".svelte",
    ".astro", ".liquid", ".ipynb", ".xml", ".gradle",
}
TEXT_NAMES = {"Dockerfile", "Makefile", "Procfile", ".env", ".env.example", ".env.local"}
MAX_BYTES = 2_000_000

LOOKUP: Dict[str, str] = {m: d for d, ms in MODELS.items() for m in ms}


class Finding(NamedTuple):
    path: str
    line: int
    column: int
    match: str
    shutdown: str
    replacement: str
    note: str
    text: str


def classify(token: str) -> Optional[str]:
    """Return the deprecated model id that `token` refers to, or None."""
    if token in LOOKUP:
        return token
    base = PREVIEW_SUFFIX.sub("", token)  # gpt-4o-realtime-preview-2024-12-17 -> gpt-4o-realtime
    if base != token and base in LOOKUP:
        return base
    return None


def scan_text(text: str, path: str) -> Iterator[Finding]:
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in TOKEN.finditer(line):
            tok = m.group(0).rstrip(".-_")
            model = classify(tok)
            if model is None:
                continue
            date = LOOKUP[model]
            yield Finding(path, lineno, m.start() + 1, tok, date, MODELS[date][model],
                          NOTES.get(model, ""), line.strip()[:200])
        for rule in ENDPOINT_RULES:
            for m in rule.pattern.finditer(line):
                yield Finding(path, lineno, m.start() + 1, rule.label, rule.date, rule.replacement,
                              rule.note, line.strip()[:200])


def iter_files(root: str) -> Iterator[str]:
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            if ext in TEXT_EXT or name in TEXT_NAMES or name.startswith(".env"):
                yield os.path.join(dirpath, name)


def scan_path(root: str) -> List[Finding]:
    out: List[Finding] = []
    for path in iter_files(root):
        try:
            if os.path.getsize(path) > MAX_BYTES:
                continue
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        rel = os.path.relpath(path, root) if os.path.isdir(root) else path
        out.extend(scan_text(text, rel))
    return out


def days_left(date: str, today: dt.date) -> int:
    return (dt.date.fromisoformat(date) - today).days


def render_text(findings: Sequence[Finding], today: dt.date) -> str:
    if not findings:
        return f"No deprecated OpenAI models or endpoints found (data checked {DATA_CHECKED}).\n"
    lines: List[str] = []
    for date in sorted({f.shutdown for f in findings}):
        group = [f for f in findings if f.shutdown == date]
        left = days_left(date, today)
        when = f"{left} days left" if left > 0 else ("today" if left == 0 else f"shut down {-left} days ago")
        lines.append(f"\nShutdown {date} ({when}): {len(group)} hit(s)")
        for f in group:
            lines.append(f"  {f.path}:{f.line}:{f.column}  {f.match}  ->  {f.replacement}")
            if f.note:
                lines.append(f"      note: {f.note}")
    lines.append(f"\nSource: {SOURCE_URL} (checked {DATA_CHECKED})")
    return "\n".join(lines).lstrip("\n") + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Find OpenAI models and endpoints scheduled for shutdown.")
    p.add_argument("paths", nargs="*", default=["."], help="files or directories to scan (default: .)")
    p.add_argument("--json", action="store_true", help="print findings as JSON")
    p.add_argument("--fail-within", type=int, metavar="DAYS",
                   help="exit 1 if any hit shuts down within DAYS days (or already has)")
    p.add_argument("--today", help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    findings: List[Finding] = []
    for root in args.paths:
        if not os.path.exists(root):
            print(f"sunset_check: no such path: {root}", file=sys.stderr)
            return 2
        findings.extend(scan_path(root))

    if args.json:
        print(json.dumps({"source": SOURCE_URL, "checked": DATA_CHECKED,
                          "findings": [f._asdict() for f in findings]}, indent=2))
    else:
        sys.stdout.write(render_text(findings, today))

    if args.fail_within is not None and any(days_left(f.shutdown, today) <= args.fail_within for f in findings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
