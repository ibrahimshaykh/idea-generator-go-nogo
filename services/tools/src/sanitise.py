import json
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from typing import Any

RULES = {
    "ignore_instructions": re.compile(r"\bignore\b.{0,45}\b(instructions|rules|above|prior|previous)\b", re.I),
    "new_persona": re.compile(r"\byou are now\b|\bas an ai\b", re.I),
    "system_prompt": re.compile(r"\bsystem prompt\b|\breveal your\b", re.I),
    "override": re.compile(r"\bdisregard\b|\boverride\s+(your|the|previous)\b", re.I),
    "role_marker": re.compile(r"(?:^|\s)(?:system|assistant|developer)(?:\s+message)?\s*:|\[/?INST\]|<\|[^|<>]{1,30}\|>", re.I),
    "encoded_blob": re.compile(r"(?<![\w+/])[A-Za-z0-9+/]{200,}={0,2}(?![\w+/])"),
}
FENCE = re.compile(r"```(?:system|assistant|developer|prompt)\b[\s\S]*?(?:```|$)", re.I)
HTML = re.compile(r"<(?:!--|/?[A-Za-z][\w-]*(?:\s|>|/))")
HIDDEN = {"script", "style", "template", "assistant", "developer", "system"}


class TextOnly(HTMLParser):
    def __init__(self, counts: Counter[str]):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden: list[str] = []
        self.counts = counts

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in HIDDEN:
            self.hidden.append(tag)
            self.counts["hidden_html"] += 1
        elif tag in {"p", "div", "br", "li", "h1", "h2", "h3"} and not self.hidden:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
            self.parts.append("\n")
        elif tag in {"p", "div", "li"} and not self.hidden:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)

    def handle_comment(self, data: str) -> None:
        self.counts["html_comment"] += 1


def clean(text: str, counts: Counter[str]) -> str:
    normal = unicodedata.normalize("NFKC", text)
    normal = "".join(char for char in normal if char in "\n\t" or not unicodedata.category(char).startswith("C"))
    normal, fences = FENCE.subn("", normal)
    if fences:
        counts["role_fence"] += fences
    if HTML.search(normal):
        parser = TextOnly(counts)
        parser.feed(normal)
        parser.close()
        normal = "".join(parser.parts)
    safe = []
    for line in normal.splitlines():
        rule = next((name for name, pattern in RULES.items() if pattern.search(line)), None)
        if rule:
            counts[rule] += 1
        else:
            safe.append(line)
    return "\n".join(safe).strip()


def sanitise(text: str, *, json_document: bool = False) -> tuple[str, dict]:
    counts: Counter[str] = Counter()

    def visit(value: Any) -> Any:
        if isinstance(value, str):
            return clean(value, counts)
        if isinstance(value, list):
            return [visit(item) for item in value]
        if isinstance(value, dict):
            return {name: visit(item) for name, item in value.items()}
        return value

    if json_document:
        document = json.loads(text)
        neutral = json.dumps(visit(document), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    else:
        neutral = clean(text, counts)
    return neutral, {"removed": counts.total(), "rules": sorted(counts)}
