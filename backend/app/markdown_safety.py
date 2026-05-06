from __future__ import annotations

import re
import unicodedata
from html import unescape
from urllib.parse import unquote


SAFE_MARKDOWN_LINK_SCHEMES = {"http", "https", "mailto"}
SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")


def _strip_scheme_noise(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = "".join(
        char
        for char in normalized
        if unicodedata.category(char) not in {"Cc", "Cf"} and not char.isspace()
    )
    return normalized


def _decoded_destination(value: str) -> str:
    decoded = value.strip()
    for _ in range(3):
        next_decoded = unquote(unescape(decoded))
        if next_decoded == decoded:
            break
        decoded = next_decoded
    return _strip_scheme_noise(decoded)


def _safe_markdown_destination(value: str) -> bool:
    decoded = _decoded_destination(value)
    match = SCHEME_RE.match(decoded)
    return bool(match and match.group(1).casefold() in SAFE_MARKDOWN_LINK_SCHEMES)


def _find_closing_bracket(value: str, start: int) -> int | None:
    depth = 1
    escaped = False
    for index in range(start, len(value)):
        char = value[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "[":
            depth += 1
            continue
        if char == "]":
            depth -= 1
            if depth == 0:
                return index
    return None


def _find_closing_paren(value: str, start: int) -> int | None:
    depth = 1
    escaped = False
    for index in range(start, len(value)):
        char = value[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "(":
            depth += 1
            continue
        if char == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


def sanitize_markdown_links(
    value: str,
    *,
    preserve_safe_links: bool = True,
    image_replacement: str | None = None,
) -> str:
    previous = value
    for _ in range(4):
        sanitized = _sanitize_markdown_links_once(
            previous,
            preserve_safe_links=preserve_safe_links,
            image_replacement=image_replacement,
        )
        if sanitized == previous:
            return sanitized
        previous = sanitized
    return previous


def _sanitize_markdown_links_once(
    value: str,
    *,
    preserve_safe_links: bool,
    image_replacement: str | None,
) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        is_image = value[index] == "!" and index + 1 < len(value) and value[index + 1] == "["
        is_link = value[index] == "["
        if not is_image and not is_link:
            output.append(value[index])
            index += 1
            continue

        label_start = index + 2 if is_image else index + 1
        label_end = _find_closing_bracket(value, label_start)
        if label_end is None or label_end + 1 >= len(value) or value[label_end + 1] != "(":
            output.append(value[index])
            index += 1
            continue

        destination_start = label_end + 2
        destination_end = _find_closing_paren(value, destination_start)
        if destination_end is None:
            output.append(value[index])
            index += 1
            continue

        label = sanitize_markdown_links(
            value[label_start:label_end],
            preserve_safe_links=False,
            image_replacement=image_replacement,
        )
        destination = value[destination_start:destination_end]
        if is_image:
            output.append(image_replacement if image_replacement is not None else label)
        elif preserve_safe_links and _safe_markdown_destination(destination):
            output.append(f"[{label}]({destination.strip()})")
        else:
            output.append(label)
        index = destination_end + 1

    return "".join(output)


def sanitize_gm_private_markdown(value: str) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    text = sanitize_markdown_links(text, preserve_safe_links=True)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()
