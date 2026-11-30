from fastapi import FastAPI

app = FastAPI(title="scorer")
SERVICE = "scorer"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


SCORES = {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0, "feasibility": 4.0, "risk": 3.5, "learning": 4.5}


@app.get("/ready")
def ready() -> dict:
    return {"ready": True}


@app.post("/score")
def score(body: dict) -> dict:
    dim = body.get("dimension", "demand_pain")
    return {
        "dimension": dim,
        "score": SCORES[dim],
        "confidence": 0.7,
        "evidence_ids": ["card_8f21#c2", "card_77a1#c0"],
        "features": {"n_sources": 3},
        "reason": "stub score citing card_8f21#c2 and card_77a1#c0",
        "rubric_version": f"{dim}@v1",
        "model": "stub@v0",
        "abstained": False,
    }
