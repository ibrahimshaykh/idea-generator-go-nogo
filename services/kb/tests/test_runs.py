from fastapi.testclient import TestClient
from m6.index import MemoryIndex
from m6.main import create_app


def test_an_ingestion_run_is_recorded_once() -> None:
    index = MemoryIndex()
    client = TestClient(create_app(index))
    run = {
        "run_id": "r1",
        "source": "github",
        "added": 2,
        "dropped": 1,
        "started_at": "2026-12-03T00:00:00Z",
        "finished_at": "2026-12-03T00:01:00Z",
    }
    for _ in range(2):
        assert client.post("/runs", json=run).status_code == 200
    assert list(index.runs) == ["r1"]
