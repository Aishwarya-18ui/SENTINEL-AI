"""Document loader and frontmatter parser for SRE Markdown runbooks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any


DEFAULT_RUNBOOKS_DIR = Path(__file__).resolve().parent / "runbooks"


@dataclass
class RunbookDocument:
    """Structured representation of a Markdown SRE troubleshooting runbook."""

    id: str
    title: str
    category: str
    severity_default: str
    service: str
    tags: list[str] = field(default_factory=list)
    symptoms: list[str] = field(default_factory=list)
    recommended_tools: list[str] = field(default_factory=list)
    risk_level: str = "LOW"
    content: str = ""
    sections: dict[str, str] = field(default_factory=dict)
    file_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert the runbook document to a plain serializable dictionary."""
        return asdict(self)


def _strip_quotes(value: str) -> str:
    """Remove surrounding single or double quotes from a scalar YAML value."""
    value = value.strip()
    if len(value) >= 2 and (
        (value.startswith('"') and value.endswith('"'))
        or (value.startswith("'") and value.endswith("'"))
    ):
        return value[1:-1]
    return value


def parse_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML-style frontmatter and return (metadata, markdown_body)."""
    normalized = raw_text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized.strip()

    end_idx = normalized.find("\n---\n", 4)
    if end_idx == -1:
        return {}, normalized.strip()

    frontmatter_block = normalized[4:end_idx]
    body = normalized[end_idx + 5 :].strip()

    metadata: dict[str, Any] = {}
    current_list_key: str | None = None

    for raw_line in frontmatter_block.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue

        if current_list_key and re.match(r"^\s+-\s+", line):
            item = re.sub(r"^\s+-\s+", "", line, count=1)
            metadata[current_list_key].append(_strip_quotes(item))
            continue

        if ":" in line:
            key, raw_val = line.split(":", 1)
            key = key.strip()
            val = raw_val.strip()
            current_list_key = None

            if not val:
                metadata[key] = []
                current_list_key = key
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                metadata[key] = (
                    [_strip_quotes(part) for part in inner.split(",") if part.strip()]
                    if inner
                    else []
                )
            else:
                metadata[key] = _strip_quotes(val)

    return metadata, body


def parse_markdown_sections(body: str) -> dict[str, str]:
    """Split Markdown body by level-2 headings (## Heading) into a section map."""
    sections: dict[str, str] = {}
    current_heading: str | None = None
    buffer: list[str] = []

    for line in body.splitlines():
        if line.startswith("## "):
            if current_heading is not None:
                sections[current_heading] = "\n".join(buffer).strip()
            current_heading = line[3:].strip()
            buffer = []
        elif current_heading is not None:
            buffer.append(line)

    if current_heading is not None:
        sections[current_heading] = "\n".join(buffer).strip()

    return sections


def load_runbook(file_path: Path | str) -> RunbookDocument:
    """Load and parse a single Markdown runbook file into a RunbookDocument."""
    path = Path(file_path)
    raw_text = path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw_text)
    sections = parse_markdown_sections(body)

    return RunbookDocument(
        id=str(meta.get("id", path.stem.upper())),
        title=str(meta.get("title", path.stem)),
        category=str(meta.get("category", "general")),
        severity_default=str(meta.get("severity_default", "MEDIUM")),
        service=str(meta.get("service", "unknown")),
        tags=[str(t) for t in meta.get("tags", [])],
        symptoms=[str(s) for s in meta.get("symptoms", [])],
        recommended_tools=[str(t) for t in meta.get("recommended_tools", [])],
        risk_level=str(meta.get("risk_level", "LOW")).upper(),
        content=body,
        sections=sections,
        file_path=str(path),
    )


def load_all_runbooks(runbooks_dir: Path | str | None = None) -> list[RunbookDocument]:
    """Load all *.md runbook files from the specified directory, sorted by filename."""
    target_dir = Path(runbooks_dir) if runbooks_dir else DEFAULT_RUNBOOKS_DIR
    if not target_dir.exists():
        return []

    return [load_runbook(path) for path in sorted(target_dir.glob("*.md"))]
