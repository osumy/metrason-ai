"""Export the real conversation log (user prompts & assistant responses) to Markdown.

Usage:
    python -m scripts.export_chat_transcript --input <path/to/transcript.jsonl> --output docs/chat-transcript.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

SECRET_PATTERN = re.compile(r"(gho_[A-Za-z0-9_]+|ghp_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]+)")


def _redact(text: str) -> str:
    return SECRET_PATTERN.sub("[REDACTED_TOKEN]", text)


def export_transcript(input_path: Path, output_path: Path) -> int:
    """Convert JSONL conversation transcript into readable Markdown."""
    turns: list[tuple[str, str]] = []
    with input_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            role = str(rec.get("role") or rec.get("type") or "").lower()
            source = str(rec.get("source") or "").upper()
            content = rec.get("content") or rec.get("text") or rec.get("message") or ""
            if isinstance(content, list):
                parts = []
                for p in content:
                    if isinstance(p, dict) and p.get("type") == "text":
                        parts.append(str(p.get("text", "")))
                    elif isinstance(p, str):
                        parts.append(p)
                content = "\n".join(parts)
            if not isinstance(content, str) or not content.strip():
                continue
            if role in ("user", "user_request", "user_input") and (not source or source == "USER_EXPLICIT"):
                cleaned = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", content, flags=re.S)
                cleaned = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", cleaned, flags=re.S)
                cleaned = re.sub(r"</?USER_REQUEST>", "", cleaned).strip()
                if cleaned and not cleaned.startswith("The following is a <SYSTEM_MESSAGE>"):
                    turns.append(("User", _redact(cleaned)))
            elif role in ("assistant", "model", "planner_response"):
                cleaned = content.strip()
                if cleaned:
                    turns.append(("Assistant (Aria)", _redact(cleaned)))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Conversation Transcript (Vibe-Coding Session)",
        "",
        "Faithful export of the prompts and assistant responses used to design, implement,",
        "verify, critique, and package the `metrason-ai` project.",
        "",
        f"> Exported turns: **{len(turns)}**",
        "",
        "---",
        "",
    ]
    for idx, (speaker, body) in enumerate(turns, start=1):
        lines.append(f"## Turn {idx} — {speaker}")
        lines.append("")
        lines.append(body)
        lines.append("")
        lines.append("---")
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return len(turns)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export JSONL transcript to Markdown")
    parser.add_argument("--input", required=True, help="Path to transcript.jsonl")
    parser.add_argument("--output", default="docs/chat-transcript.md", help="Output Markdown path")
    args = parser.parse_args()
    count = export_transcript(Path(args.input), Path(args.output))
    print(f"Exported {count} turns to {args.output}")


if __name__ == "__main__":
    main()
