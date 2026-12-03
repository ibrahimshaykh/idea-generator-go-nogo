# Evaluation

Supply JSONL cases in `eval/labelled/`. Each case has an `idea` string or a `{title, text}` object, a `profile` matching the gateway profile contract, and a human-reviewed `human_verdict`. The idea text should name its target user. The expected verdict must be GO, PIVOT, NO-GO, or INSUFFICIENT_EVIDENCE.

Set `GATEWAY_URL` and `AGENTOPS_URL` and run `python jobs/evaluation/run_eval.py`. The report records agreement, class precision and recall, the confusion matrix, dangerous GO, and trace checks. Establish `eval/behaviour/baseline.json` from the agreed labelled set before enabling the nightly regression comparison. The Job uses the same CLI and prints the summary to its log.
