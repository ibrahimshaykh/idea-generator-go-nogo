from decimal import Decimal as D

from fastapi import FastAPI

app = FastAPI(title="verdict")
SERVICE = "verdict"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
WEIGHTS = {"startup": [25, 20, 20, 15, 15, 5], "portfolio": [15, 15, 15, 25, 10, 20], "course_project": [10, 10, 15, 35, 10, 20]}


@app.get("/ready")
def ready() -> dict:
    return {"ready": True}


@app.post("/verdict")
def verdict(body: dict) -> dict:
    """THIN-SLICE STUB: weighted score only (sum(w*s)/5). The real M11 lives in services/verdict/src (Stream A)."""
    w = [D(x) for x in WEIGHTS[body.get("goal", "portfolio")]]
    s = [D(str(body["scores"][d])) for d in DIMS]
    score = sum(a * b for a, b in zip(w, s)) / D(5)
    v = "GO" if score >= 70 else ("PIVOT" if score >= 50 else "NO-GO")
    return {"verdict": v, "stability": "STABLE", "score": float(round(score, 2)), "stub": True}
