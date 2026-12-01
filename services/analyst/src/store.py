"""Where M7 reads cards from and writes its result to.

`SnapshotSource` reads data/snapshot (tests, offline demo). `PgStore` reads the KB's Postgres tables and writes `niches`,
`niche_stats` and `cards.niche` / `cards.niche_tags`, replacing the keyword-taxonomy tags the ingestion job assigned (those only
exist so filters work before M7 has run). The KB's in-memory card metadata is refreshed through its `/admin/reload` endpoint after
a write."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol


class Source(Protocol):
    def load_cards(self) -> list[dict[str, Any]]: ...

    def save(self, result: dict[str, Any]) -> None: ...


class SnapshotSource:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.saved: dict[str, Any] | None = None

    def load_cards(self) -> list[dict[str, Any]]:
        cards = []
        for line in (self.directory / "cards.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                data = json.loads(line)
                data["n_sources"] = max(1, len(data.get("sources", [])))
                cards.append(data)
        return cards

    def save(self, result: dict[str, Any]) -> None:
        self.saved = result  # the snapshot is read-only: results live in memory only


class PgStore:
    def __init__(self, dsn: str) -> None:
        import psycopg2

        self._dsn = dsn
        self._connect = psycopg2.connect

    def load_cards(self) -> list[dict[str, Any]]:
        with self._connect(self._dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT c.id, c.name, c.one_liner, c.problem, c.text, c.published_at, c.stage, c.funding_usd, c.source, c.url,
                          (SELECT count(*) FROM card_sources s WHERE s.card_id = c.id)
                   FROM cards c ORDER BY c.id"""
            )
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "summary": r[2],
                    "problem": r[3],
                    "text": r[4],
                    "published_at": r[5].isoformat() if r[5] else None,
                    "stage": r[6],
                    "funding_usd": r[7],
                    "source": r[8],
                    "url": r[9],
                    "n_sources": max(1, int(r[10])),
                }
                for r in cur.fetchall()
            ]

    def save(self, result: dict[str, Any]) -> None:
        import psycopg2.extras

        with self._connect(self._dsn) as conn, conn.cursor() as cur:
            cur.execute("UPDATE cards SET niche = NULL")
            cur.execute("DELETE FROM niche_stats")
            cur.execute("DELETE FROM niches")
            niches = result["niches"]
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO niches (id, name, size, trend_slope, status) VALUES %s",
                [(n["id"], n["name"], n["size"], n["trend_slope"], n["status"]) for n in niches]
                + [("misc", "misc", len(result["misc"]), 0, "flat")],
            )
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO niche_stats (niche_id, month, launches, mentions) VALUES %s",
                [(n["id"], row["month"], row["launches"], row["mentions"]) for n in niches for row in n["series"]],
            )
            psycopg2.extras.execute_values(
                cur,
                "UPDATE cards SET niche = v.niche, niche_tags = string_to_array(v.tags, ',') "
                "FROM (VALUES %s) AS v(id, niche, tags) WHERE cards.id = v.id",
                [(card_id, niche, ",".join(result["tags"][card_id])) for card_id, niche in result["assignment"].items()],
            )
