"""M6i tests (harness/10): dedupe by URL variants, idempotent double run, near-duplicate merge, cross-platform linking, malformed records,
PII scrubber, snapshot <-> manifest, audit thresholds. No network."""

import json
from pathlib import Path
from typing import Any

import pytest

from jobs.ingestion.audit import audit
from jobs.ingestion.canonical import canonical_url, card_id, dedupe_key
from jobs.ingestion.clean import clean_text, scrub_pii, strip_markup, too_short
from jobs.ingestion.mapping import split_title, to_candidate
from jobs.ingestion.niches import classify
from jobs.ingestion.pipeline import MemoryStore, ingest, jaccard, shingles
from jobs.ingestion.snapshot import read_snapshot, verify_manifest, write_snapshot

TOPICS = [
    "kubernetes deploy",
    "flashcards learn",
    "budget invoice",
    "video editor",
    "game puzzle",
    "privacy password",
    "travel recipe",
    "sql dashboard",
    "chat community",
    "workout health",
    "shop store",
    "blog markdown",
    "robot sensor",
]


def raw(platform: str = "hackernews", n: int = 1, **over: Any) -> dict[str, Any]:
    base = {
        "id": f"{platform}-{n}",
        "platform": platform,
        "page_url": f"https://news.ycombinator.com/item?id={n}" if platform == "hackernews" else f"https://github.com/acme/tool{n}",
        "product_url": f"https://tool{n}.example.com/" if platform == "hackernews" else "",
        "title": f"Show HN: Tool{n} - invoice reminders for freelancers",
        "body": "Freelancers struggle to chase late payments. Tool sends polite reminders automatically and tracks who has paid.",
        "published_at": "2026-10-01",
        "fetched_at": "2026-12-01T00:00:00Z",
        "signals": {},
    }
    return {**base, **over}


# ------------------------------------------------------------------ canonical urls and keys


@pytest.mark.parametrize(
    "variant",
    [
        "https://Example.com/app",
        "http://example.com/app/",
        "https://www.example.com/app?utm_source=hn&utm_medium=x",
        "https://example.com/app#pricing",
        "https://example.com/app?ref=producthunt",
    ],
)
def test_url_variants_collapse_to_one_key(variant: str) -> None:
    assert dedupe_key(variant) == dedupe_key("https://example.com/app")


def test_github_identifies_a_repo_by_owner_and_name_only() -> None:
    keys = {
        dedupe_key(u)
        for u in ("https://github.com/Acme/Tool", "http://www.github.com/acme/tool.git", "https://github.com/acme/tool/tree/main/docs")
    }
    assert len(keys) == 1


def test_different_queries_stay_different_and_ids_are_stable() -> None:
    assert dedupe_key("https://example.com/a?id=1") != dedupe_key("https://example.com/a?id=2")
    assert card_id(dedupe_key("https://example.com/app")) == card_id(dedupe_key("http://example.com/app/"))
    assert canonical_url("https://news.ycombinator.com/item?id=42&p=2") == "https://news.ycombinator.com/item?id=42"


# ------------------------------------------------------------------ cleaning


def test_pii_scrubber_removes_emails_and_phones_but_not_dates_or_counts() -> None:
    text = "Mail me at jane.doe+x@mail.example.org or call +1 (415) 555-0132. Launched 2026-11-10 with 12,000 users."
    out = scrub_pii(text)
    assert "@" not in out and "555" not in out and "[email]" in out and "[phone]" in out
    assert "2026-11-10" in out and "12,000" in out


def test_markup_is_stripped() -> None:
    out = clean_text("<p>Hello <b>world</b></p>\n```py\nsecret = 1\n```\n[docs](https://x.io) ![badge](https://img) **bold** &amp; more")
    assert "<" not in out and "secret" not in out and "https" not in out and "docs" in out and "& more" in out


def test_truncated_tags_are_removed_but_comparisons_survive() -> None:
    out = clean_text('Usage notes here.\n\n<img src="docs/a.png" alt="screenshot of the settings pa')
    assert "<" not in out and "img" not in out and out.startswith("Usage notes here.")
    assert clean_text("a tool where x < y holds and the rest of this sentence is long enough") != ""


def test_short_text_is_rejected() -> None:
    assert too_short("tiny") and not too_short("x" * 40)
    assert strip_markup("a  b") == "a  b"


# ------------------------------------------------------------------ mapping


def test_title_split_and_prefix_removal() -> None:
    assert split_title("Show HN: Foo - a thing for bar") == ("Foo", "a thing for bar")
    assert split_title("Show HN: A tool that does the thing")[0] == "A tool that does the thing"


def test_candidate_is_a_valid_idea_card_with_a_card_prefixed_id() -> None:
    candidate, reason = to_candidate(raw())
    assert reason is None and candidate is not None
    card = candidate["card"]
    assert card["id"].startswith("card_") and card["source"] == "hackernews" and card["url"] == "https://tool1.example.com"
    assert "show hn" not in card["text"].lower()
    assert card["customer"] == "freelancers" and "struggle" in card["problem"]


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"title": "", "body": ""}, "too_short"),
        ({"page_url": "", "product_url": ""}, "no_url"),
        ({"page_url": "ftp://x", "product_url": ""}, "no_url"),
    ],
)
def test_malformed_records_are_skipped_and_counted(over: dict[str, Any], reason: str) -> None:
    store = MemoryStore()
    result = ingest([raw(**over), raw(n=2)], store)
    assert result.added == 1 and result.dropped == 1 and result.reasons[reason] == 1 and len(store) == 1


# ------------------------------------------------------------------ idempotency, near duplicates, linking


def test_second_run_adds_zero_cards() -> None:
    records = [
        raw(
            n=i,
            title=f"Show HN: Product{i} - unique idea number {i} about topic{i}",
            body=f"Body {i} describes problem {i} in detail for users.",
        )
        for i in range(30)
    ]
    store = MemoryStore()
    first = ingest(records, store)
    count = len(store)
    second = ingest(records, store)
    assert first.added == 30 and count == 30
    assert second.added == 0 and len(store) == count and second.dropped == 30


def test_changed_text_updates_the_card_instead_of_duplicating() -> None:
    store = MemoryStore()
    ingest([raw()], store)
    changed = ingest([raw(body="Completely new description of the same product with far more detail about what it does.")], store)
    assert changed.updated == 1 and changed.added == 0 and len(store) == 1
    assert "far more detail" in next(iter(store.cards.values()))["card"]["text"]


def test_near_duplicate_in_the_same_source_is_dropped() -> None:
    store = MemoryStore()
    a = raw(n=1, title="Show HN: Foo - a small tool", body="A small tool that reminds freelancers about unpaid invoices every week.")
    b = raw(n=2, title="Show HN: Foo - a small tool", body="A small tool that reminds freelancers about unpaid invoices every week!")
    result = ingest([a, b], store)
    assert result.added == 1 and result.reasons["near_duplicate"] == 1 and len(store) == 1


def test_same_product_on_two_platforms_becomes_one_card_with_two_sources() -> None:
    store = MemoryStore()
    hn = raw(product_url="https://github.com/acme/tool1", title="Show HN: Tool1 - invoice reminders for freelancers")
    gh = raw("github", 1, title="tool1", body="Invoice reminders for freelancers. Sends polite reminders and tracks who paid.")
    result = ingest([hn, gh], store)
    assert result.added == 1 and result.linked == 1 and len(store) == 1
    entry = next(iter(store.cards.values()))
    assert {s["platform"] for s in entry["sources"]} == {"hackernews", "github"}


def test_same_name_and_tagline_on_different_platforms_links_without_a_shared_url() -> None:
    store = MemoryStore()
    a = raw(title="Show HN: Remindly - invoice reminders for freelancers", product_url="https://remindly.example.com")
    b = raw(
        "devto",
        7,
        page_url="https://dev.to/x/remindly",
        product_url="",
        title="Remindly - invoice reminders for freelancers",
        body="Invoice reminders for freelancers, built in public.",
    )
    result = ingest([a, b], store)
    assert len(store) == 1 and result.linked == 1


def test_jaccard_and_shingles_basics() -> None:
    assert jaccard(shingles("hello world"), shingles("hello world")) == 1.0
    assert jaccard(shingles("hello world"), shingles("zzzzzzzzzzz")) < 0.2
    assert jaccard(set(), {"a"}) == 0.0


def test_niche_tagging() -> None:
    assert classify("A Kubernetes operator for self-hosted deployments")[0] == "devops-infra"
    assert classify("Flashcards to learn a language")[0] == "education"
    assert classify("zzz qqq") == ["general"]


# ------------------------------------------------------------------ snapshot, manifest, audit


def test_snapshot_roundtrip_matches_the_manifest(tmp_path: Path) -> None:
    store = MemoryStore()
    ingest(
        [
            raw(n=i, title=f"Show HN: P{i} - idea {i} for students", body=f"Students need help with task {i}; this solves it in a new way.")
            for i in range(12)
        ],
        store,
    )
    manifest = write_snapshot(store, tmp_path, created_at="2026-12-01T00:00:00Z")
    assert manifest["count"] == 12 and manifest["per_source"] == {"hackernews": 12} and verify_manifest(tmp_path) == []
    rebuilt = read_snapshot(tmp_path)
    assert len(rebuilt) == 12 and rebuilt.cards.keys() == store.cards.keys()
    again = write_snapshot(rebuilt, tmp_path, created_at="2026-12-01T00:00:00Z")
    assert again["sha256"] == manifest["sha256"]  # byte-stable: a refresh gives a reviewable diff
    (tmp_path / "cards.jsonl").write_text("tampered\n", encoding="utf-8")
    assert verify_manifest(tmp_path)


def test_snapshot_lines_never_contain_raw_html_or_emails(tmp_path: Path) -> None:
    store = MemoryStore()
    ingest([raw(body="<script>x</script><p>Contact bob@example.com for the thing that helps teams plan sprints better.</p>")], store)
    write_snapshot(store, tmp_path)
    body = (tmp_path / "cards.jsonl").read_text(encoding="utf-8")
    assert "<script" not in body and "bob@example.com" not in body


def test_audit_thresholds_fail_small_and_pass_big() -> None:
    small = MemoryStore()
    ingest([raw()], small)
    assert audit(small)["failures"]
    big = MemoryStore()
    platforms = ["hackernews", "github", "devto"]
    records = []
    for i in range(1600):
        platform = platforms[i % 3]
        records.append(
            raw(
                platform,
                i,
                page_url=f"https://example.org/{platform}/{i}",
                product_url="",
                title=f"Distinct{i} product{i} - unique offer {i * 7919}",
                body=f"Unique body {i * 104729} about {TOPICS[i % len(TOPICS)]} {i}.",
            )
        )
    ingest(records, big)
    report = audit(big)
    assert (
        report["cards"] >= 1500
        and report["duplicate_url_keys"] == 0
        and report["cards_without_url"] == 0
        and len(report["per_source"]) == 3
    )
    assert report["failures"] == [], report["failures"]


def test_committed_snapshot_is_consistent_when_present() -> None:
    directory = Path(__file__).resolve().parents[3] / "data" / "snapshot"
    if not (directory / "cards.jsonl").exists():
        pytest.skip("snapshot not committed yet")
    assert verify_manifest(directory) == []
    manifest = json.loads((directory / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["count"] == len(read_snapshot(directory))
