from jobs.evaluation.run_eval import summarize


def test_confusion_matrix_counts_dangerous_go_and_per_class_rates():
    report = summarize([
        {"expected": "NO-GO", "actual": "GO", "behaviour_pass": True},
        {"expected": "GO", "actual": "GO", "behaviour_pass": True},
        {"expected": "PIVOT", "actual": "PIVOT", "behaviour_pass": False},
    ])
    assert report["dangerous_go_rate"] == 1 / 3
    assert report["verdict_agreement"] == 2 / 3
    assert report["behaviour_pass_rate"] == 2 / 3
    assert report["confusion_matrix"]["NO-GO"]["GO"] == 1
    assert report["per_class"]["GO"] == {"precision": .5, "recall": 1}
