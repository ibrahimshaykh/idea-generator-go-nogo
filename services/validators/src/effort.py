"""Bottom-up effort estimate (harness/13): core features x a per-feature hours table, plus a 20 % integration margin.

Each category also names the skills it needs, which feed `skill_match_ratio` (feasibility) and `skill_overlap_ratio` (learning).
The table is data, not a model: the numbers are student-project hours for a competent first version (not production hardening) and
are documented in the report."""

from __future__ import annotations

from dataclasses import dataclass

INTEGRATION_MARGIN = 0.20
DEFAULT_HOURS = 12.0
DEFAULT_FEATURES = 3  # an idea with no stated features is assumed to need three default-sized features


@dataclass(frozen=True)
class Category:
    name: str
    keywords: tuple[str, ...]
    hours: float
    skills: tuple[str, ...]
    needs_gpu: bool = False


CATEGORIES: tuple[Category, ...] = (
    Category("mobile", ("mobile", "android", "ios", "app store"), 40, ("mobile",)),
    Category("realtime", ("real-time", "realtime", "chat", "live ", "collaborat", "multiplayer"), 30, ("backend", "frontend")),
    Category(
        "ml", ("classif", "predict", "recommend", "machine learning", "nlp", "detect", "train", "fine-tun"), 30, ("python", "ml"), True
    ),
    Category("llm", ("llm", "gpt", "chatbot", "summar", "assistant", "rag ", "generat"), 24, ("python", "llm")),
    Category(
        "payments",
        ("checkout", "subscription", "stripe", "billing", "accept payment", "process payment", "pay online", "payment gateway"),
        20,
        ("backend", "payments"),
    ),
    Category("auth", ("login", "sign in", "sign-in", "account", "auth", "register"), 16, ("backend",)),
    Category("scraping", ("scrape", "scraping", "crawl", "fetch pages"), 16, ("python",)),
    Category("devops", ("deploy", "kubernetes", "docker", "ci/cd", "self-host", "cluster"), 16, ("devops",)),
    Category("dashboard", ("dashboard", "analytics", "report", "chart", "visualiz"), 14, ("frontend", "sql")),
    Category("integrations", ("integrat", "api", "sync", "import", "export", "webhook", "connect"), 14, ("backend",)),
    Category("ui", ("page", "screen", "ui", "interface", "web app", "frontend", "website"), 14, ("frontend",)),
    Category("search", ("search", "filter", "query", "find"), 12, ("backend",)),
    Category("crud", ("manage", "track", "list", "create", "save", "database", "store", "log "), 12, ("backend", "sql")),
    Category("notifications", ("notify", "notification", "reminder", "email", "alert", "push"), 8, ("backend",)),
)

SKILL_SYNONYMS: dict[str, frozenset[str]] = {
    "backend": frozenset("python java node nodejs go golang django flask fastapi spring backend rust ruby php express".split()),
    "frontend": frozenset("react vue angular svelte html css javascript typescript frontend nextjs".split()),
    "mobile": frozenset("android ios flutter swift kotlin mobile react-native".split()),
    "ml": frozenset("ml machine-learning pytorch tensorflow sklearn scikit-learn ai data-science".split()),
    "llm": frozenset("llm openai langchain prompt prompt-engineering rag ai".split()),
    "sql": frozenset("sql postgres postgresql mysql sqlite database".split()),
    "devops": frozenset("docker kubernetes devops linux aws cloud terraform ci-cd".split()),
    "payments": frozenset("stripe payments".split()),
    "python": frozenset(["python"]),
}
COMPUTE_RANK = {"laptop": 0, "free_gpu": 1, "paid": 2}


def classify(feature: str) -> Category | None:
    lowered = f" {feature.lower()} "
    return next((c for c in CATEGORIES if any(k in lowered for k in c.keywords)), None)


def skills_in(text: str) -> list[str]:
    """Skill areas of every category the text mentions: for ideas whose feature list names none."""
    lowered = f" {text.lower()} "
    return sorted({skill for c in CATEGORIES if any(k in lowered for k in c.keywords) for skill in c.skills})


def estimate(core_features: list[str]) -> dict[str, object]:
    """{hours, breakdown, skills, needs_gpu}: hours includes the integration margin."""
    features = [f for f in core_features if f and f.strip()]
    breakdown: list[tuple[str, float]] = []
    skills: set[str] = set()
    needs_gpu = False
    for feature in features or ["feature"] * DEFAULT_FEATURES:
        category = classify(feature) if features else None
        hours = category.hours if category else DEFAULT_HOURS
        breakdown.append((category.name if category else "general", hours))
        if category:
            skills.update(category.skills)
            needs_gpu = needs_gpu or category.needs_gpu
    raw = sum(h for _, h in breakdown)
    return {
        "hours": round(raw * (1 + INTEGRATION_MARGIN), 1),
        "breakdown": breakdown,
        "skills": sorted(skills),
        "needs_gpu": needs_gpu,
    }


def skills_covered(required: list[str], have: list[str]) -> float:
    """Share of the required skill areas the student has at least one matching skill for."""
    if not required:
        return 1.0
    owned = {s.lower().strip() for s in have}
    return sum(1 for skill in required if owned & SKILL_SYNONYMS.get(skill, frozenset([skill]))) / len(required)


def compute_fit(needs_gpu: bool, compute: str) -> float:
    need = 1 if needs_gpu else 0
    have = COMPUTE_RANK.get(compute, 0)
    if have >= need:
        return 1.0
    return 0.5 if need - have == 1 else 0.0
