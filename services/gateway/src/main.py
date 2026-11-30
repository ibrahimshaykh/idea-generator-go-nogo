import os
import uuid

import httpx
from fastapi import FastAPI

app = FastAPI(title="gateway")
SERVICE = "gateway"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


ORCH = os.environ["ORCHESTRATOR_URL"]
RUNS: dict = {}


@app.get("/ready")
def ready() -> dict:
    httpx.get(f"{ORCH}/health", timeout=2).raise_for_status()
    return {"ready": True}


@app.post("/validate")
def validate(body: dict | None = None) -> dict:
    """THIN SLICE: one hard-coded idea travels gateway -> orchestrator -> kb/scorer -> verdict -> card."""
    idea = (body or {}).get("idea", "CSV export assistant for student teams")
    rid = f"run_{uuid.uuid4().hex[:8]}"
    RUNS[rid] = httpx.post(f"{ORCH}/run", json={"idea": idea, "goal": "portfolio"}, timeout=20).json()
    return {"run_id": rid}


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    return RUNS[run_id]
