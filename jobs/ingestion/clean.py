"""Cleaning (harness/10 step 1): strip markup, normalise whitespace/Unicode, scrub private data (Guide 5), drop too-short records."""

from __future__ import annotations

import html
import re
import unicodedata

MIN_TEXT_CHARS = 40
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<![\w/.:-])\+?\d[\d\s().-]{7,}\d(?![\w/-]|\.\d)")  # a trailing sentence period is fine, a decimal point is not
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CODE_FENCE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`([^`]*)`")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
HTML_TAG = re.compile(r"<[^>]+>")
TAGS = (
    r"img|a|p|div|span|br|h[1-6]|ul|ol|li|table|thead|tbody|tr|td|th|picture|source|svg|details|summary"
    r"|sup|sub|b|i|em|strong|code|pre|center|video|iframe|script|style"
)
# a tag cut off by truncation: no closing `>` follows, so everything up to the next `<` (or the end) is tag debris
DANGLING_TAG = re.compile(r"<\s*/?\s*(?:" + TAGS + r")\b[^<>]*(?=<|$)", re.I)
BARE_URL = re.compile(r"https?://\S+")
MD_NOISE = re.compile(r"(^|\n)\s{0,3}(#{1,6}|>|[-*+]|\d+\.)\s+")
EMPHASIS = re.compile(r"(\*\*|__|\*|_|~~)")
SPACES = re.compile(r"[ \t ]+")
BLANKS = re.compile(r"\n{3,}")
BADGE_LINE = re.compile(r"^\s*(\[!\[.*)$", re.M)
BLOCK_TAG = re.compile(r"</?(p|br|li|div|h\d|pre|ul|ol)[^>]*>", re.I)


def _scrub_phone(match: re.Match[str]) -> str:
    text = match.group(0)
    digits = sum(c.isdigit() for c in text)
    if ISO_DATE.search(text) or not 9 <= digits <= 15:
        return text
    return "[phone]"


def scrub_pii(text: str) -> str:
    """Remove emails and phone numbers: the KB never stores private contact data."""
    return PHONE.sub(_scrub_phone, EMAIL.sub("[email]", text))


def strip_markup(text: str) -> str:
    text = html.unescape(text)
    text = CODE_FENCE.sub(" ", text)
    text = BADGE_LINE.sub("", text)
    text = IMAGE.sub(" ", text)
    text = LINK.sub(r"\1", text)
    text = INLINE_CODE.sub(r"\1", text)
    text = BLOCK_TAG.sub("\n", text)
    text = HTML_TAG.sub(" ", text)
    text = DANGLING_TAG.sub(" ", text)
    text = BARE_URL.sub(" ", text)
    text = MD_NOISE.sub(r"\1", text)
    return EMPHASIS.sub("", text)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch)[0] != "C")
    text = SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return BLANKS.sub("\n\n", text).strip()


def clean_text(raw: str) -> str:
    """markup -> unicode/whitespace -> PII, in that order (PII last, so an address revealed by unescaping is still caught)."""
    return scrub_pii(normalise(strip_markup(raw or "")))


def too_short(text: str) -> bool:
    return len(text) < MIN_TEXT_CHARS
