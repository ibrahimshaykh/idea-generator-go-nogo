import os

import httpx
from fastapi import FastAPI

app = FastAPI(title="orchestrator")
SERVICE = "orchestrator"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


KB = os.environ["KB_URL"]
SCORER = os.environ["SCORER_URL"]
VERDICT = os.environ["VERDICT_URL"]
DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]


@app.get("/ready")
def ready() -> dict:
    with httpx.Client(timeout=2) as c:
        for u in (KB, SCORER, VERDICT):
            c.get(f"{u}/health").raise_for_status()
    return {"ready": True}


@app.post("/run")
def run(body: dict) -> dict:
    with httpx.Client(timeout=10) as c:
        ev = c.post(f"{KB}/search", json={"query": body["idea"]}).json()
        scores = [c.post(f"{SCORER}/score", json={"dimension": d, "idea": body["idea"], "evidence": ev["items"]}).json() for d in DIMS]
        v = c.post(
            f"{VERDICT}/verdict", json={"goal": body.get("goal", "portfolio"), "scores": {s["dimension"]: s["score"] for s in scores}}
        ).json()
    return {"idea": body["idea"], "evidence": ev["items"], "scores": scores, "verdict_card": v}
