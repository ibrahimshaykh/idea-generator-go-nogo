"""Coarse niche tagging by keyword taxonomy. M7 (services/analyst) later clusters and NAMES niches from embeddings; this gives every card a
deterministic starting tag so filters by niche work from day one and coverage can be measured per niche.
"""

from __future__ import annotations

import re

TAXONOMY: dict[str, tuple[str, ...]] = {
    "ai-ml": (
        "llm",
        "gpt",
        "machine learning",
        "neural",
        "ai assistant",
        "chatbot",
        "rag",
        "embedding",
        "diffusion",
        "copilot",
        "openai",
        "ai-powered",
        "ai ",
    ),
    "developer-tools": (
        "cli",
        "sdk",
        "compiler",
        "debugger",
        "linter",
        "ide",
        "git ",
        "code review",
        "library",
        "framework",
        "api client",
        "terminal",
        "vscode",
    ),
    "devops-infra": (
        "kubernetes",
        "docker",
        "devops",
        "deploy",
        "ci/cd",
        "terraform",
        "observability",
        "monitoring",
        "infrastructure",
        "paas",
        "container",
        "kubectl",
        "helm",
    ),
    "productivity": (
        "productivity",
        "to-do",
        "todo",
        "task",
        "note-taking",
        "notes",
        "calendar",
        "scheduling",
        "workflow",
        "automation",
        "time tracking",
        "habit",
        "reminder",
        "journal",
    ),
    "education": ("learn", "course", "education", "student", "flashcard", "tutor", "teach", "school", "study", "language learning"),
    "health-fitness": ("health", "fitness", "workout", "meditation", "sleep", "nutrition", "mental", "medical", "wellness", "diet"),
    "fintech": (
        "finance",
        "finances",
        "financial",
        "budget",
        "invoice",
        "invoicing",
        "payment",
        "banking",
        "crypto",
        "trading",
        "expense",
        "accounting",
        "bookkeeping",
        "money",
        "stripe",
        "tax",
    ),
    "ecommerce": ("e-commerce", "ecommerce", "shop", "marketplace", "inventory", "checkout", "dropship", "retail", "storefront"),
    "privacy-security": (
        "privacy",
        "security",
        "encryption",
        "password",
        "vpn",
        "authentication",
        "2fa",
        "vulnerability",
        "tracker blocker",
        "secrets",
    ),
    "social-community": ("social", "community", "forum", "chat", "messaging", "dating", "friends", "newsletter", "creator", "network"),
    "creative-media": ("video", "music", "photo", "design", "podcast", "image", "audio", "editor", "art", "drawing", "animation"),
    "games": ("game", "gaming", "multiplayer", "puzzle", "minecraft", "chess", "steam", "roguelike"),
    "travel-lifestyle": ("travel", "recipe", "food", "restaurant", "trip", "map", "hotel", "parking", "home", "pet"),
    "hardware-iot": ("iot", "raspberry", "arduino", "sensor", "smart home", "esp32", "hardware", "robot", "drone", "3d print"),
    "web-publishing": ("blog", "cms", "website builder", "static site", "no-code", "low-code", "landing page", "seo", "markdown"),
}
DEFAULT = "general"


def classify(text: str) -> list[str]:
    """Up to two niches whose keywords match most often (a card may sit between niches); `general` when nothing matches."""
    lowered = f" {text.lower()} "
    scores: dict[str, int] = {}
    for niche, words in TAXONOMY.items():
        hits = sum(
            len(
                re.findall(
                    r"(?<![a-z])" + re.escape(word.strip()) + (r"(?![a-z])" if word.endswith(" ") or word.isalpha() else ""), lowered
                )
            )
            for word in words
        )
        if hits:
            scores[niche] = hits
    ranked = sorted(scores, key=lambda n: (-scores[n], n))
    return ranked[:2] or [DEFAULT]
