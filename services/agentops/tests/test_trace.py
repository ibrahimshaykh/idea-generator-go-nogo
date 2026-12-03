from datetime import UTC, datetime

from schemas.models import TraceRecord
from services.agentops.src.replay import differences
from services.agentops.src.traces import TraceFiles


def test_trace_large_payload_replays_and_duplicate_is_idempotent(tmp_path):
    store = TraceFiles(tmp_path)
    record = TraceRecord(
        run_id="run_test", step_id=2, agent="verdict", kind="tool_call", tool="verdict/verdict",
        input="example", output="x" * 6000, ts=datetime.now(UTC),
    )
    assert store.append(record)
    assert not store.append(record)
    public = store.read(record.run_id)
    assert len(public) == 1 and len(public[0]["output"]) < len(record.output)
    assert store.read(record.run_id, full=True)[0]["output"] == record.output


def test_replay_diff_reports_changed_fields():
    assert differences({"score": 70, "versions": {"rubrics": "r1"}}, {"score": 70, "versions": {"rubrics": "r1"}}) == []
    assert differences({"score": 70}, {"score": 73}) == [{"path": "score", "before": 70, "after": 73}]
