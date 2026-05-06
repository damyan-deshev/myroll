from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path

from backend.app.markdown_safety import sanitize_markdown_links


ADVENTURE_IMPORT_SUFFIXES = {".md", ".markdown", ".txt"}


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


MAX_ADVENTURE_UPLOAD_BYTES = _int_env("MYROLL_ADVENTURE_MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
MAX_ADVENTURE_DECODED_CHARS = _int_env("MYROLL_ADVENTURE_MAX_DECODED_CHARS", 8_000_000)
MAX_ADVENTURE_LINE_CHARS = _int_env("MYROLL_ADVENTURE_MAX_LINE_CHARS", 20_000)
MAX_ADVENTURE_SECTIONS = _int_env("MYROLL_ADVENTURE_MAX_SECTIONS", 2_000)
MAX_ADVENTURE_HEADING_DEPTH = _int_env("MYROLL_ADVENTURE_MAX_HEADING_DEPTH", 6)
MAX_ADVENTURE_SECTION_BODY_CHARS = _int_env("MYROLL_ADVENTURE_MAX_SECTION_BODY_CHARS", 300_000)
MAX_ADVENTURE_CORPUS_BODY_CHARS = _int_env("MYROLL_ADVENTURE_MAX_CORPUS_BODY_CHARS", 30_000)
MAX_ADVENTURE_PREVIEW_CHARS = _int_env("MYROLL_ADVENTURE_MAX_PREVIEW_CHARS", 80_000)
MAX_ADVENTURE_PARSE_SECONDS = float(os.environ.get("MYROLL_ADVENTURE_MAX_PARSE_SECONDS", "5"))
MAX_ADVENTURE_TITLE_CHARS = 160
MAX_ADVENTURE_REASON_CHARS = 500
MAX_ADVENTURE_EXCERPT_CHARS = 500

BLOCKING_EXTRACTION_FLAGS = {
    "body_over_corpus_card_cap",
    "empty_body",
    "no_headings",
    "single_giant_root",
    "unclosed_fence",
    "suspicious_fence_span",
    "parser_failure",
    "invalid_utf8",
    "section_body_over_storage_cap",
    "dirty_html",
}

INFORMATIONAL_EXTRACTION_FLAGS = {
    "contains_table",
    "contains_image",
    "contains_code_fence",
    "heading_depth_jump",
    "duplicate_heading_path",
}

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]*(```+|~~~+)")
HTML_RE = re.compile(r"</?[a-zA-Z][^>]*>")
IMAGE_RE = re.compile(r"!\[[^\]]*]\([^)]*\)|<img\b[^>]*>", re.IGNORECASE)
TABLE_RE = re.compile(r"^\s*\|.+\|\s*$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class ParsedAdventureSection:
    section_key: str
    order_index: int
    depth: int
    heading: str
    heading_path: list[str]
    body: str
    body_hash: str
    parent_index: int | None
    start_line: int | None
    end_line: int | None
    block_type: str
    extraction_flags: list[str]


@dataclass(frozen=True)
class ParsedAdventureDocument:
    source_hash: str
    decoded_char_count: int
    extraction_flags: list[str]
    sections: list[ParsedAdventureSection]


class AdventureImportError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def safe_display_text(value: str | None, *, fallback: str = "", limit: int = MAX_ADVENTURE_TITLE_CHARS) -> str:
    raw = (value or fallback or "").strip()
    cleaned = CONTROL_RE.sub("", raw)
    cleaned = WHITESPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        cleaned = fallback.strip() or "Untitled"
    return html.escape(cleaned[:limit], quote=False)


def safe_audit_reason(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = CONTROL_RE.sub("", value.strip())
    if not cleaned:
        return None
    return html.escape(cleaned[:MAX_ADVENTURE_REASON_CHARS], quote=False)


def validate_adventure_suffix(filename: str) -> None:
    if Path(filename).suffix.lower() not in ADVENTURE_IMPORT_SUFFIXES:
        raise AdventureImportError("unsupported_adventure_file_type", "Adventure import accepts .md, .markdown, or .txt files")


def decode_adventure_bytes(content: bytes) -> str:
    if len(content) > MAX_ADVENTURE_UPLOAD_BYTES:
        raise AdventureImportError("adventure_upload_too_large", "Adventure import file is too large")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AdventureImportError("invalid_utf8", "Adventure import file must be UTF-8 text") from exc
    if len(text) > MAX_ADVENTURE_DECODED_CHARS:
        raise AdventureImportError("adventure_text_too_large", "Adventure import text is too large")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_key_part(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"[^\w]+", "-", normalized, flags=re.UNICODE).strip("-")
    return normalized or "section"


def _section_key(source_id: str, import_revision: int, heading_path: list[str], ordinal: int, body_hash: str) -> str:
    path_key = "/".join(_normalize_key_part(part) for part in heading_path)
    return f"{import_revision}:{ordinal:04d}:{path_key}:{body_hash[:12]}:{uuid.uuid5(uuid.NAMESPACE_URL, f'{source_id}:{import_revision}:{ordinal}:{path_key}:{body_hash}').hex[:12]}"


def _flagged(flags: set[str], *values: str) -> list[str]:
    for value in values:
        flags.add(value)
    return sorted(flags)


def _section_flags(body: str, *, no_headings: bool, unclosed_fence: bool, suspicious_fence_span: bool) -> list[str]:
    flags: set[str] = set()
    stripped = body.strip()
    if not stripped:
        flags.add("empty_body")
    if no_headings:
        flags.add("no_headings")
    if len(body) > MAX_ADVENTURE_SECTION_BODY_CHARS:
        flags.add("section_body_over_storage_cap")
    if len(body) > MAX_ADVENTURE_CORPUS_BODY_CHARS:
        flags.add("body_over_corpus_card_cap")
    if unclosed_fence:
        flags.add("unclosed_fence")
    if suspicious_fence_span:
        flags.add("suspicious_fence_span")
    if HTML_RE.search(body):
        flags.add("dirty_html")
    if IMAGE_RE.search(body):
        flags.add("contains_image")
    if "```" in body or "~~~" in body:
        flags.add("contains_code_fence")
    if any(TABLE_RE.match(line) for line in body.splitlines()):
        flags.add("contains_table")
    if len(body) > MAX_ADVENTURE_SECTION_BODY_CHARS:
        raise AdventureImportError("section_body_too_large", "Adventure section body exceeds storage cap")
    return sorted(flags)


def _check_parse_time(started_at: float) -> None:
    if time.monotonic() - started_at > MAX_ADVENTURE_PARSE_SECONDS:
        raise AdventureImportError("parser_timeout", "Adventure markdown parser timed out")


def parse_adventure_markdown(text: str, *, source_id: str, import_revision: int = 1) -> ParsedAdventureDocument:
    started_at = time.monotonic()
    source_flags: set[str] = set()
    lines = text.split("\n")
    if any(len(line) > MAX_ADVENTURE_LINE_CHARS for line in lines):
        raise AdventureImportError("line_too_long", "Adventure import contains a line over the maximum length")

    heading_records: list[dict[str, object]] = []
    in_fence = False
    fence_started_at: int | None = None
    previous_heading_depth = 0
    for lineno, line in enumerate(lines, start=1):
        if lineno % 250 == 0:
            _check_parse_time(started_at)
        if FENCE_RE.match(line):
            in_fence = not in_fence
            fence_started_at = lineno if in_fence else None
        if in_fence:
            continue
        match = HEADING_RE.match(line)
        if not match:
            continue
        depth = len(match.group(1))
        heading = safe_display_text(match.group(2), fallback="Untitled section")
        if depth > MAX_ADVENTURE_HEADING_DEPTH:
            raise AdventureImportError("heading_depth_too_deep", "Adventure import heading depth is too deep")
        if previous_heading_depth and depth > previous_heading_depth + 1:
            source_flags.add("heading_depth_jump")
        previous_heading_depth = depth
        heading_records.append({"line": lineno, "depth": depth, "heading": heading})
        if len(heading_records) > MAX_ADVENTURE_SECTIONS:
            raise AdventureImportError("too_many_sections", "Adventure import contains too many sections")

    unclosed_fence = in_fence
    if unclosed_fence:
        source_flags.add("unclosed_fence")
    suspicious_fence_span = bool(fence_started_at and len(lines) - fence_started_at > 300)
    if suspicious_fence_span:
        source_flags.add("suspicious_fence_span")

    sections: list[ParsedAdventureSection] = []
    path_stack: dict[int, str] = {}
    index_stack: dict[int, int] = {}
    path_counts: dict[str, int] = {}

    if not heading_records:
        body = text
        body_hash = hash_text(body)
        flags = _section_flags(body, no_headings=True, unclosed_fence=unclosed_fence, suspicious_fence_span=suspicious_fence_span)
        if len(body) > MAX_ADVENTURE_CORPUS_BODY_CHARS:
            flags = sorted(set(flags) | {"single_giant_root"})
        section_key = _section_key(source_id, import_revision, ["Imported text"], 0, body_hash)
        return ParsedAdventureDocument(
            source_hash=hash_text(text),
            decoded_char_count=len(text),
            extraction_flags=sorted(source_flags | {"no_headings"}),
            sections=[
                ParsedAdventureSection(
                    section_key=section_key,
                    order_index=0,
                    depth=0,
                    heading="Imported text",
                    heading_path=["Imported text"],
                    body=body,
                    body_hash=body_hash,
                    parent_index=None,
                    start_line=1 if text else None,
                    end_line=len(lines),
                    block_type="front_matter",
                    extraction_flags=sorted(set(flags) | {"single_giant_root"}),
                )
            ],
        )

    if heading_records[0]["line"] != 1 and "\n".join(lines[: int(heading_records[0]["line"]) - 1]).strip():
        body = "\n".join(lines[: int(heading_records[0]["line"]) - 1]).strip("\n")
        body_hash = hash_text(body)
        flags = _section_flags(body, no_headings=False, unclosed_fence=False, suspicious_fence_span=False)
        section_key = _section_key(source_id, import_revision, ["Front Matter"], 0, body_hash)
        sections.append(
            ParsedAdventureSection(
                section_key=section_key,
                order_index=0,
                depth=0,
                heading="Front Matter",
                heading_path=["Front Matter"],
                body=body,
                body_hash=body_hash,
                parent_index=None,
                start_line=1,
                end_line=int(heading_records[0]["line"]) - 1,
                block_type="front_matter",
                extraction_flags=flags,
            )
        )

    for record_index, record in enumerate(heading_records):
        _check_parse_time(started_at)
        order_index = len(sections)
        depth = int(record["depth"])
        heading = str(record["heading"])
        start_line = int(record["line"])
        body_start = start_line
        next_line = int(heading_records[record_index + 1]["line"]) if record_index + 1 < len(heading_records) else len(lines) + 1
        body = "\n".join(lines[body_start: next_line - 1]).strip("\n")
        body_hash = hash_text(body)
        for stale_depth in [item for item in path_stack if item >= depth]:
            path_stack.pop(stale_depth, None)
            index_stack.pop(stale_depth, None)
        parent_depths = [item for item in index_stack if item < depth]
        parent_index = index_stack[max(parent_depths)] if parent_depths else None
        path_stack[depth] = heading
        index_stack[depth] = order_index
        heading_path = [path_stack[item] for item in sorted(path_stack) if item <= depth]
        path_key = "\u241f".join(heading_path)
        path_counts[path_key] = path_counts.get(path_key, 0) + 1
        flags = _section_flags(body, no_headings=False, unclosed_fence=False, suspicious_fence_span=False)
        if "heading_depth_jump" in source_flags:
            flags = sorted(set(flags) | {"heading_depth_jump"})
        section_key = _section_key(source_id, import_revision, heading_path, order_index, body_hash)
        sections.append(
            ParsedAdventureSection(
                section_key=section_key,
                order_index=order_index,
                depth=depth,
                heading=heading,
                heading_path=heading_path,
                body=body,
                body_hash=body_hash,
                parent_index=parent_index,
                start_line=start_line,
                end_line=next_line - 1,
                block_type="adventure_section",
                extraction_flags=flags,
            )
        )

    duplicate_paths = {key for key, count in path_counts.items() if count > 1}
    if duplicate_paths:
        source_flags.add("duplicate_heading_path")
        sections = [
            section
            if "\u241f".join(section.heading_path) not in duplicate_paths
            else ParsedAdventureSection(
                section_key=section.section_key,
                order_index=section.order_index,
                depth=section.depth,
                heading=section.heading,
                heading_path=section.heading_path,
                body=section.body,
                body_hash=section.body_hash,
                parent_index=section.parent_index,
                start_line=section.start_line,
                end_line=section.end_line,
                block_type=section.block_type,
                extraction_flags=sorted(set(section.extraction_flags) | {"duplicate_heading_path"}),
            )
            for section in sections
        ]

    return ParsedAdventureDocument(
        source_hash=hash_text(text),
        decoded_char_count=len(text),
        extraction_flags=sorted(source_flags),
        sections=sections,
    )


def sanitize_adventure_query(value: str, *, limit: int = 200) -> str:
    return CONTROL_RE.sub("", value.strip())[:limit]


def sanitize_adventure_markdown_for_preview(value: str) -> str:
    clipped = value[:MAX_ADVENTURE_PREVIEW_CHARS]
    clipped = re.sub(r"<img\b[^>]*>", "[image disabled]", clipped, flags=re.IGNORECASE)
    clipped = HTML_RE.sub("", clipped)
    return sanitize_markdown_links(clipped, preserve_safe_links=True, image_replacement="[image disabled]")


def section_has_blocking_flags(flags_json: str | list[str]) -> bool:
    flags = flags_json if isinstance(flags_json, list) else json.loads(flags_json or "[]")
    return bool(BLOCKING_EXTRACTION_FLAGS & {str(flag) for flag in flags})
