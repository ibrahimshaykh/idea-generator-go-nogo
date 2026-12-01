"""Apply the pooled relevance judgements to queries.jsonl and validate them against the snapshot.

Every id must exist and satisfy its query's filters. Method (TREC-style pooling): for each non-exact query the union of the top 10 of all
four systems (vector, keyword, hybrid, hybrid+rerank) was shown to the labeller, who judged each candidate by reading its name and summary.
Pooling over all systems means no single mode is favoured by the labels. The judgements below are the committed result; this script keeps
them reproducible and re-validated. Ids are written without the `card_` prefix.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
SNAPSHOT = HERE.parents[1] / "data" / "snapshot" / "cards.jsonl"

JUDGED: dict[str, str] = {
    "q11": """
        de5bd29dbaf9 f8fb19f932b6 519609d73a59 2a50726024bc 000d749307e2 84b203448f0b b3b28948710c
        82a489f681a2 14219d9b9122 c8fd86004020 61bde76c7fad b57134e8588f
    """,
    "q12": """
        4e3edecca9bb 1322cd90adeb f91051f006a0
    """,
    "q13": """
        50c3475546c4 c2104f0aba86 a7b4a57eb51f 2c122fe18ac8 2f41c785ba65 f6766eed5d83
    """,
    "q14": """
        40cd4bcbc0fb c9d7563704d8 cdff7cfdceac 2fadf8309287 d1dd5ddecea3
    """,
    "q15": """
        58cd1cbddafa 02fcda436a2b 6b61a3376df3 7ca090f61f95 67b187c4b90b 68ca55579deb 8f61b9e3754e
        002f3ab6a752 5b407c6ca3bc 1577a76e3202 96ba56d3add7 c2c267d7b416
    """,
    "q16": """
        c37165a31cd3 f2ab1e535bc4
    """,
    "q17": """
        0e49f7926cc3 51b018976659 5b0813f4685f 304f83ddc023 981297c7d1cb 37e8bdca242b 21d02ee08654
        53fa06ab2a6a 24d4802df302 4692e16830db 5b81e5e31f48 82754f8142ad 4e22cd949d89 689703252e07
        b3ae79e30511
    """,
    "q18": """
        fa241fa24be3 c9bd6a3916c9 4ad4729e6ad2 30dd4701487c ce438523965c 8e7f586b7534 86d0483ba0b1
        27f4f6d236eb 3fee2d89b5f7
    """,
    "q19": """
        1c61b56f3a1c 71a3ff2c4b9f c9af607ccd55 340933904743 69299f508e27 6f34cd2626b9 f8526e264101
    """,
    "q20": """
        d9575f302076 6b5bfa307845 903fe2377208 7acd7c5c3491
    """,
    "q21": """
        27572fdc0055
    """,
    "q22": """
        61bde76c7fad c8fd86004020
    """,
    "q23": """
        cdff7cfdceac c9d7563704d8
    """,
    "q24": """
        1322cd90adeb f91051f006a0
    """,
    "q25": """
        fa241fa24be3 27f4f6d236eb 3fee2d89b5f7 8e7f586b7534 55d55e94bc72
    """,
    "q26": """
        4692e16830db 0e49f7926cc3
    """,
    "q27": """
        d49b010f974d 1d94935e9d22
    """,
    "q28": """
        0c71d9fa3c6a 20d22a092010 340933904743 4b8095b28f08 bdbbe117f838 f113a171bfb6 cc05a5190049
        f8526e264101 be99c9a76722 e196e556e161 8b8f625959da 69299f508e27 e3d0f76a695c c9af607ccd55
        45f7ab570f78 6f34cd2626b9
    """,
    "q29": """
        0e49f7926cc3 24d4802df302 5b0813f4685f 4692e16830db 94338f21bcde 197415bba98e 689703252e07
        267abf36d5ee 61b77eeb9610 b3ae79e30511 40ca5701cc5c 4e22cd949d89 21d02ee08654 5b81e5e31f48
        37e8bdca242b
    """,
    "q30": """
        d9575f302076 99eee07e9b27 5e380f8449e4 903fe2377208 12d03fb09add 2f41c785ba65 f6766eed5d83
        a7b4a57eb51f 6b5bfa307845
    """,
    "q31": """
        3fee2d89b5f7 fa241fa24be3 30dd4701487c 86d0483ba0b1 6bb6af651f71 a29904944518 190e856ae54d
        ce438523965c 27f4f6d236eb
    """,
}


def load_cards() -> dict[str, dict]:
    return {c["id"]: c for c in (json.loads(line) for line in SNAPSHOT.read_text(encoding="utf-8").splitlines() if line.strip())}


def problems(queries: list[dict], cards: dict[str, dict]) -> list[str]:
    out = []
    for q in queries:
        f = q.get("filters") or {}
        for cid in q["relevant_card_ids"]:
            card = cards.get(cid)
            if card is None:
                out.append(f"{q['id']}: {cid} is not in the snapshot")
                continue
            platforms = {s["platform"] for s in card["sources"]} | {card["source"]}
            when = card["published_at"] or card["fetched_at"]
            if f.get("source") and not platforms & set(f["source"]):
                out.append(f"{q['id']}: {cid} fails the source filter")
            if f.get("niche") and not set(card["niche_tags"]) & set(f["niche"]):
                out.append(f"{q['id']}: {cid} fails the niche filter ({card['niche_tags']})")
            if f.get("date_from") and when < f["date_from"]:
                out.append(f"{q['id']}: {cid} fails date_from")
            if f.get("date_to") and when > f["date_to"]:
                out.append(f"{q['id']}: {cid} fails date_to")
    return out


def main() -> int:
    path = HERE / "queries.jsonl"
    queries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for q in queries:
        if q["id"] in JUDGED:
            q["relevant_card_ids"] = ["card_" + i for i in JUDGED[q["id"]].split()]
    issues = problems(queries, load_cards())
    print("\n".join(issues) if issues else f"{len(queries)} queries validated against the snapshot")
    if not issues:
        path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queries), encoding="utf-8", newline="\n")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
