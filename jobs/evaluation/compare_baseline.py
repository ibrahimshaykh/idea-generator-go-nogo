"""Compare an evaluation result with the stored baseline. Exit 1 on regression (pipeline stops, nothing promoted).
Usage: compare_baseline.py --result eval_result.log --baseline eval/behaviour/baseline.json
The result log's LAST line is a JSON object: {"verdict_agreement": 0.8, "dangerous_go_rate": 0.0, "behaviour_pass_rate": 1.0}.
"""

import argparse
import json
import sys

HIGHER_IS_BETTER = {"verdict_agreement": 0.02, "behaviour_pass_rate": 0.0}
LOWER_IS_BETTER = {"dangerous_go_rate": 0.0}  # "system said GO where humans said NO-GO" may never grow


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--baseline", required=True)
    a = ap.parse_args()
    result = json.loads([ln for ln in open(a.result, encoding="utf-8").read().splitlines() if ln.strip()][-1])
    base = json.load(open(a.baseline, encoding="utf-8"))
    bad = []
    for k, tol in HIGHER_IS_BETTER.items():
        if result[k] < base[k] - tol:
            bad.append(f"{k}: {result[k]} < baseline {base[k]} (tolerance {tol})")
    for k, tol in LOWER_IS_BETTER.items():
        if result[k] > base[k] + tol:
            bad.append(f"{k}: {result[k]} > baseline {base[k]}")
    print("REGRESSION\n" + "\n".join(bad) if bad else "evaluation within baseline")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
