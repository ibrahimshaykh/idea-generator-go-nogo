# I6: why every niche was "flat" (2026-12-10)

Real run of the analyst on `data/snapshot/cards.jsonl` (2151 cards, 45 niches, 22 cards in `misc`). A niche is "rising" only if
its normalised slope is above 0.05 **and** the Mann-Kendall p-value is below 0.10 over 12 months.

| Run date used | Rising | Flat | Saturated |
|---|---|---|---|
| 2026-12-01, before the fix | 0 | 45 | 0 |
| 2026-12-01, after the fix | 1 | 44 | 0 |

## Causes

1. **Code bug (fixed locally).** The trend window included the current month. On 1 December that month has no cards, which pulls
   every slope down. `services/analyst/src/analysis.py` now classifies complete months only. The 25 analyst tests pass.
2. **Data limit: uneven collection.** December 2025 to April 2026 holds far more cards per month (51 to 98) than May to November
   2026 (16 to 42), mostly from dev.to. Most niches therefore look level or falling. This reflects how the snapshot was collected,
   so the thresholds were not changed to hide it.
3. **Data limit: no funding data.** 0 of 2151 cards have `funding_usd`, and "saturated" needs at least 3 funded cards in a niche.
   It can never be assigned with this snapshot. The sources used (GitHub, Hacker News, dev.to) do not publish funding.
