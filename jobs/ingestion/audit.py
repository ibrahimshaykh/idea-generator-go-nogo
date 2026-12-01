"""`python -m jobs.ingestion.audit [--dir data/snapshot]`: JSON acceptance counts (harness/10). Exit 1 below threshold."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from .pipeline import MemoryStore
from .snapshot import SNAPSHOT_DIR, read_snapshot

MIN_CARDS, MIN_SOURCES, MIN_PLATFORMS, MIN_NICHES, MIN_PER_NICHE = 1500, 3, 2, 12, 30


def audit(store: MemoryStore) -> dict[str, Any]:
    entries = list(store.cards.values())
    per_niche = Counter(tag for e in entries for tag in e["card"]["niche_tags"][:1])  # primary niche only
    keys = [e["dedupe_key"] for e in entries]
    report = {
        "cards": len(entries),
        "per_source": dict(sorted(Counter(e["card"]["source"] for e in entries).items())),
        "per_platform": dict(sorted(Counter(s["platform"] for e in entries for s in e["sources"]).items())),
        "per_niche": dict(sorted(per_niche.items(), key=lambda kv: -kv[1])),
        "duplicate_url_keys": len(keys) - len(set(keys)),
        "cards_without_url": sum(1 for e in entries if not e["card"].get("url")),
        "multi_platform_cards": sum(1 for e in entries if len({s["platform"] for s in e["sources"]}) > 1),
    }
    report["niches_with_min_cards"] = sum(1 for n, c in per_niche.items() if c >= MIN_PER_NICHE and n != "general")
    report["failures"] = [
        message
        for ok, message in (
            (report["cards"] >= MIN_CARDS, f"cards {report['cards']} < {MIN_CARDS}"),
            (len(report["per_source"]) >= MIN_SOURCES, f"sources {len(report['per_source'])} < {MIN_SOURCES}"),
            (len(report["per_platform"]) >= MIN_PLATFORMS, f"platforms {len(report['per_platform'])} < {MIN_PLATFORMS}"),
            (
                report["niches_with_min_cards"] >= MIN_NICHES,
                f"niches with >= {MIN_PER_NICHE} cards: {report['niches_with_min_cards']} < {MIN_NICHES}",
            ),
            (report["duplicate_url_keys"] == 0, "duplicate url keys present"),
            (report["cards_without_url"] == 0, "cards without url present"),
        )
        if not ok
    ]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobs.ingestion.audit")
    parser.add_argument("--dir", type=Path, default=SNAPSHOT_DIR)
    args = parser.parse_args(argv)
    report = audit(read_snapshot(args.dir))
    print(json.dumps(report, indent=2))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
