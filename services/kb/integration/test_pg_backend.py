"""Integration test for the Postgres + Qdrant backend. NOT part of the CI targets (CI has no Postgres/Qdrant): run it against the cluster.

    kubectl -n idea-validator port-forward svc/postgres 15432:5432 &  kubectl -n idea-validator port-forward svc/qdrant 16333:6333 &
    KB_PG_DSN="host=$FWD_HOST port=15432 dbname=idea_validator user=app password=..." QDRANT_URL=http://$FWD_HOST:16333 \
        python -m pytest services/kb/integration -q --import-mode=importlib

It proves parity with the in-memory backend (same cards -> same top results), filters, idempotent writes and index versioning.
"""

import importlib.util
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
DSN, QDRANT = os.environ.get("KB_PG_DSN"), os.environ.get("QDRANT_URL")
pytestmark = pytest.mark.skipif(not (DSN and QDRANT), reason="set KB_PG_DSN and QDRANT_URL (cluster port-forwards) to run")

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if "m6" not in sys.modules:
    src = ROOT / "services" / "kb" / "src"
    spec = importlib.util.spec_from_file_location("m6", src / "__init__.py", submodule_search_locations=[str(src)])
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules["m6"] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]

NOW = datetime(2026, 12, 1, tzinfo=UTC)
PREFIX = "card_fe"  # test cards live in their own id range and are removed afterwards


def make(n: int, name: str, summary: str, source: str = "hackernews", niche: str = "productivity", published: str = "2026-10-01") -> dict:
    return {
        "id": f"{PREFIX}{n:02x}",
        "name": name,
        "summary": summary,
        "problem": "",
        "customer": "",
        "niche_tags": [niche],
        "stage": "launched",
        "funding_usd": None,
        "source": source,
        "url": f"https://integration.example/{n}",
        "published_at": published,
        "fetched_at": "2026-11-30",
        "text": f"{name}. {summary} " + "More descriptive text about the product and who it is for. " * 3,
        "sources": [{"platform": source, "url": f"https://integration.example/{n}", "fetched_at": "2026-11-30"}],
    }


CORPUS = [
    make(1, "Remindly", "Invoice reminders for freelancers who chase late payments", niche="fintech", published="2026-10-05"),
    make(
        2, "Kubeview", "A dashboard to monitor Kubernetes clusters and pods", source="github", niche="devops-infra", published="2025-03-01"
    ),
    make(3, "Flashly", "Flashcards with spaced repetition to learn a language", source="devto", niche="education", published="2026-06-10"),
    make(4, "Parkr", "Find free parking spots near campus before class", niche="travel-lifestyle", published="2026-09-01"),
    make(
        5,
        "Budgetly",
        "Personal budget tracker for students with simple expense categories",
        source="github",
        niche="fintech",
        published="2024-01-15",
    ),
]


@pytest.fixture(scope="module")
def pg():
    from m6.index import MemoryIndex
    from m6.pg import PgIndex

    index = PgIndex(DSN, QDRANT, clock=lambda: NOW)
    index._query("DELETE FROM cards WHERE id LIKE %s", (PREFIX + "%",))
    memory = MemoryIndex(clock=lambda: NOW)
    memory.add_cards(CORPUS)
    index.add_cards(CORPUS)
    yield index, memory
    index._query("DELETE FROM cards WHERE id LIKE %s", (PREFIX + "%",))
    index._qdrant.post(
        "/collections/chunks/points/delete?wait=true",
        json={"filter": {"must": [{"key": "card_id", "match": {"any": [c["id"] for c in CORPUS]}}]}},
    )


def ids(result: dict) -> list[str]:
    return [i["card_id"] for i in result["items"]]


@pytest.mark.parametrize(
    "query", ["invoice reminders for freelancers", "monitor kubernetes pods", "flashcards to learn a language", "kubeview"]
)
def test_pg_matches_the_memory_backend(pg, query: str) -> None:
    index, memory = pg
    got = [c for c in ids(index.search(query, k=5)) if c.startswith(PREFIX)]
    want = ids(memory.search(query, k=5))
    assert got[:1] == want[:1] and set(got) == set(want)


def test_filters_run_in_postgres_and_qdrant(pg) -> None:
    index, _ = pg
    # the cluster holds the real snapshot too, so the queries are specific enough for the test cards to rank among thousands of others
    assert f"{PREFIX}01" in ids(index.search("Remindly invoice reminders freelancers late payments", k=5, niche=["fintech"]))
    assert f"{PREFIX}05" in ids(index.search("Budgetly personal budget tracker students expense categories", k=5, niche=["fintech"]))
    wrong_niche = index.search("Budgetly personal budget tracker students expense categories", k=20, niche=["devops-infra"])
    assert f"{PREFIX}05" not in ids(wrong_niche)
    only_old = index.search("Budgetly personal budget tracker students", k=20, source=["github"], date_to="2024-12-31")
    assert ids(only_old).count(f"{PREFIX}05") == 1 and all(i["published_at"] <= "2024-12-31" for i in only_old["items"])


def test_chunk_ids_embed_the_card_id_and_quotes_are_substrings(pg) -> None:
    index, _ = pg
    for item in index.search("flashcards", k=5)["items"]:
        assert item["evidence_id"].split("#")[0] == item["card_id"]
        chunk = index._chunks_for([item["evidence_id"]])[item["evidence_id"]]
        assert item["quote"] in chunk["text"]


def test_rewriting_a_card_is_idempotent_and_bumps_the_version_once(pg) -> None:
    index, _ = pg
    before = index._query("SELECT count(*) FROM chunks WHERE card_id LIKE %s", (PREFIX + "%",))[0][0]
    version = index.version
    index.add_card(CORPUS[0])
    after = index._query("SELECT count(*) FROM chunks WHERE card_id LIKE %s", (PREFIX + "%",))[0][0]
    assert after == before and index.version == version + 1
    assert len([p for p in index.search("invoice reminders", k=20)["items"] if p["card_id"] == f"{PREFIX}01"]) == 1  # no duplicate points


def test_stats_and_competitor_check(pg) -> None:
    index, _ = pg
    stats = index.stats()
    assert stats["cards"] >= 5 and stats["chunks"] >= 10
    assert index.check_competitors(["Remindly", "Ghostapp"])["missing"] == ["Ghostapp"]
    assert index.get_card(f"{PREFIX}02")["text"].startswith("Kubeview.")


def test_a_content_update_never_overwrites_the_niches_m7_assigned(pg) -> None:
    index, _ = pg
    index._query("UPDATE cards SET niche_tags = ARRAY['m7-niche'], niche = NULL WHERE id = %s", (f"{PREFIX}03",))
    index.load_cards()
    changed = {**CORPUS[2], "summary": "Flashcards with spaced repetition, now with audio", "niche_tags": ["education"]}
    index.add_card(changed)
    assert index._query("SELECT niche_tags FROM cards WHERE id = %s", (f"{PREFIX}03",))[0][0] == ["m7-niche"]
    assert index.cards[f"{PREFIX}03"]["niche_tags"] == ["m7-niche"]
