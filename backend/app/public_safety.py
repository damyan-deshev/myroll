from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import AdventureSource, AdventureSourceSection, CampaignMemoryEntry, Entity, SessionRecap
from backend.app.markdown_safety import sanitize_markdown_links
from backend.app.review_rule_packs import find_phrase_rule_matches, load_phrase_rules


SENSITIVITY_REASONS = {"spoiler", "gm_only_motive", "unrevealed_clue", "future_plan", "private_note", "other"}
PRIVATE_REFERENCE_MIN_CHARS = 5
PRIVATE_REFERENCE_WORD_RE = re.compile(r"\w+", re.UNICODE)


PUBLIC_SAFETY_WARNING_RULES = load_phrase_rules("public_safety.json", "publicSafetyWarnings")


def canonical_public_content(title: str | None, body_markdown: str) -> str:
    title_text = unicodedata.normalize("NFC", (title or "").strip()).replace("\r\n", "\n").replace("\r", "\n")
    body_text = unicodedata.normalize("NFC", body_markdown.strip()).replace("\r\n", "\n").replace("\r", "\n")
    return f"{title_text}\n---MYROLL-PUBLIC-BODY---\n{body_text}"


def public_content_hash(title: str | None, body_markdown: str) -> str:
    return hashlib.sha256(canonical_public_content(title, body_markdown).encode("utf-8")).hexdigest()


def _excerpt(value: str, start: int, end: int, radius: int = 32) -> str:
    left = max(0, start - radius)
    right = min(len(value), end + radius)
    return value[left:right].strip()


def _normalize_private_reference_term(value: str | None) -> str | None:
    normalized = unicodedata.normalize("NFKC", (value or "").strip())
    normalized = re.sub(r"\s+", " ", normalized)
    if len(normalized) < PRIVATE_REFERENCE_MIN_CHARS:
        return None
    if not any(len(match.group(0)) >= PRIVATE_REFERENCE_MIN_CHARS for match in PRIVATE_REFERENCE_WORD_RE.finditer(normalized)):
        return None
    return normalized


def private_reference_terms(db: Session, campaign_id: str) -> list[str]:
    terms_by_key: dict[str, str] = {}

    def add_term(value: str | None) -> None:
        normalized = _normalize_private_reference_term(value)
        if normalized:
            terms_by_key.setdefault(normalized.casefold(), normalized)

    entities = db.scalars(select(Entity).where(Entity.campaign_id == campaign_id, Entity.visibility != "public_known"))
    for entity in entities:
        for value in (entity.name, entity.display_name):
            add_term(value)
    recaps = db.scalars(select(SessionRecap).where(SessionRecap.campaign_id == campaign_id, SessionRecap.public_safe.is_(False)))
    for recap in recaps:
        add_term(recap.title)
    memories = db.scalars(select(CampaignMemoryEntry).where(CampaignMemoryEntry.campaign_id == campaign_id, CampaignMemoryEntry.public_safe.is_(False)))
    for memory in memories:
        add_term(memory.title)
    adventure_sources = db.scalars(select(AdventureSource).where(AdventureSource.campaign_id == campaign_id))
    for source in adventure_sources:
        add_term(source.title)
        add_term(source.original_filename)
    adventure_sections = db.scalars(
        select(AdventureSourceSection)
        .join(AdventureSource, AdventureSource.id == AdventureSourceSection.source_id)
        .where(AdventureSource.campaign_id == campaign_id)
    )
    for section in adventure_sections:
        add_term(section.heading)
    return sorted(terms_by_key.values(), key=str.casefold)


def scan_public_safety_text(
    *,
    title: str | None,
    body_markdown: str,
    private_terms: Iterable[str] = (),
) -> tuple[list[dict[str, str]], str]:
    text = canonical_public_content(title, body_markdown)
    warnings: list[dict[str, str]] = []
    seen_phrase_codes: set[str] = set()
    for rule, start, end in find_phrase_rule_matches(text, PUBLIC_SAFETY_WARNING_RULES):
        if rule.code in seen_phrase_codes:
            continue
        seen_phrase_codes.add(rule.code)
        warnings.append(
            {
                "code": rule.code,
                "severity": rule.severity,
                "message": rule.message,
                "matched_text": _excerpt(text, start, end),
                "rule_pack": rule.rule_pack,
                "matched_phrase": rule.phrase,
            }
        )
    private_matches: list[tuple[int, int]] = []
    normalized_terms = [
        normalized
        for term in private_terms
        if (normalized := _normalize_private_reference_term(term))
    ]
    for normalized in sorted(set(normalized_terms), key=lambda item: (-len(item), item.casefold())):
        match = re.search(rf"(?<!\w){re.escape(normalized)}(?!\w)", text, flags=re.IGNORECASE)
        if match:
            if any(match.start() >= start and match.end() <= end for start, end in private_matches):
                continue
            private_matches.append((match.start(), match.end()))
            warnings.append(
                {
                    "code": "private_reference",
                    "severity": "high",
                    "message": "Matches a private-only campaign reference.",
                    "matched_text": _excerpt(text, match.start(), match.end()),
                }
            )
    return warnings, public_content_hash(title, body_markdown)


def warning_ack_required(warnings: list[dict[str, str]]) -> bool:
    severities = [str(warning.get("severity") or "") for warning in warnings]
    return any(severity in {"high", "medium"} for severity in severities) or severities.count("low") >= 3


def warnings_for_storage(warnings: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {
            "code": str(warning.get("code") or "unknown_warning"),
            "severity": str(warning.get("severity") or "low"),
            "message": str(warning.get("message") or "Public-safety warning."),
        }
        for warning in warnings
    ]


def sanitize_public_markdown(value: str) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    text = sanitize_markdown_links(text, preserve_safe_links=False)
    lines: list[str] = []
    for raw_line in text.split("\n"):
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", raw_line)
        lines.append(line.rstrip())
    return "\n".join(lines).strip()
