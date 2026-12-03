import hashlib
import json
import re
from pathlib import Path
from threading import RLock
from uuid import uuid4

from sqlalchemy import create_engine, text

from schemas.models import TraceRecord

RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
VISIBLE_BYTES = 4096


class TraceFiles:
    def __init__(self, root: Path):
        self.root = root
        self.payloads = root / "payloads"
        self.payloads.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()

    def path(self, run_id: str) -> Path:
        if not RUN_ID.fullmatch(run_id):
            raise ValueError("Invalid run ID")
        return self.root / f"{run_id}.jsonl"

    def read(self, run_id: str, *, full: bool = False) -> list[dict]:
        with self.lock:
            path = self.path(run_id)
            if not path.exists():
                return []
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
            if full:
                for row in rows:
                    for field, digest in row.pop("payload_sha256", {}).items():
                        row[field] = (self.payloads / digest).read_text(encoding="utf-8")
            return sorted(rows, key=lambda item: item["step_id"])

    def append(self, record: TraceRecord, *, metadata_only: bool = False) -> bool:
        with self.lock:
            rows = self.read(record.run_id)
            row = record.model_dump(mode="json")
            if any(old["step_id"] == record.step_id and old["agent"] == record.agent and old["kind"] == record.kind for old in rows):
                return False
            hashes = {}
            for field in ("input", "output"):
                raw = row[field].encode("utf-8")
                if metadata_only:
                    row[field] = ""
                elif len(raw) > VISIBLE_BYTES:
                    digest = hashlib.sha256(raw).hexdigest()
                    path = self.payloads / digest
                    if not path.exists():
                        temporary = self.payloads / uuid4().hex
                        temporary.write_bytes(raw)
                        temporary.replace(path)
                    hashes[field] = digest
                    row[field] = raw[:VISIBLE_BYTES].decode("utf-8", errors="ignore")
            if hashes:
                row["payload_sha256"] = hashes
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            with self.path(record.run_id).open("a", encoding="utf-8") as file:
                file.write(line + "\n")
            print(line, flush=True)
            return True

    def recent(self, count: int = 50) -> list[dict]:
        files = sorted(self.root.glob("*.jsonl"), key=lambda path: path.stat().st_mtime, reverse=True)[:count]
        return [row for path in files for row in self.read(path.stem)]

    def writable(self) -> bool:
        probe = self.root / (".probe-" + uuid4().hex)
        try:
            probe.touch(exist_ok=False)
            return True
        except OSError:
            return False
        finally:
            probe.unlink(missing_ok=True)


class TraceIndex:
    def __init__(self, url):
        self.engine = create_engine(url, pool_pre_ping=True, pool_size=3, pool_timeout=3,
                                    connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000"}, hide_parameters=True)

    def write(self, run_id: str, rows: list[dict]) -> None:
        status, kind = "running", "validate"
        for item in rows:
            if item["agent"] == "orchestrator" and item["kind"] == "decision":
                if item["output"] == "niches":
                    kind = "discover"
                if item["output"] in {"done", "failed", "stopped_budget", "awaiting_approval"}:
                    status = item["output"]
                elif status == "awaiting_approval":
                    status = "running"
        with self.engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO traces_index (run_id, cost, latency, status, kind) VALUES (:run_id,:cost,:latency,:status,:kind)
                ON CONFLICT (run_id) DO UPDATE SET cost=EXCLUDED.cost, latency=EXCLUDED.latency, status=EXCLUDED.status, kind=EXCLUDED.kind
            """), {"run_id": run_id, "cost": sum(row["cost_usd"] for row in rows),
                   "latency": sum(row["latency_ms"] for row in rows), "status": status, "kind": kind})

    def ping(self) -> bool:
        with self.engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar_one() == 1

    def close(self) -> None:
        self.engine.dispose()
