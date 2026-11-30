from fastapi import FastAPI

app = FastAPI(title="kb")
SERVICE = "kb"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE}


EVIDENCE = [
    {
        "evidence_id": "card_8f21#c2",
        "card_id": "card_8f21",
        "quote": "Export is slow",
        "source": "hackernews",
        "url": "https://news.ycombinator.com/item?id=1",
        "retrieved_at": "2026-11-10T00:00:00Z",
    },
    {
        "evidence_id": "card_77a1#c0",
        "card_id": "card_77a1",
        "quote": "Wish it exported to CSV",
        "source": "github",
        "url": "https://github.com/example/issues/2",
        "retrieved_at": "2026-11-10T00:00:00Z",
    },
    {
        "evidence_id": "card_91bc#c1",
        "card_id": "card_91bc",
        "quote": "Alternatives are expensive",
        "source": "producthunt",
        "url": "https://www.producthunt.com/posts/example",
        "retrieved_at": "2026-11-10T00:00:00Z",
    },
]


@app.get("/ready")
def ready() -> dict:
    return {"ready": True}


@app.post("/search")
def search(body: dict) -> dict:
    return {"query": body.get("query", ""), "items": EVIDENCE, "stub": True}
