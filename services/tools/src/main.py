from fastapi import FastAPI

app = FastAPI(title="tools")
SERVICE = "tools"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready() -> dict:
    return {"ready": True}


@app.post("/fetch")
def fetch(body: dict) -> dict:
    """THIN-SLICE STUB for M5. The real tool layer (allow-list, robots.txt, rate limits, sanitiser) is Stream B."""
    return {"url": body.get("url"), "status": "stub", "text": ""}
